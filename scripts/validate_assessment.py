#!/usr/bin/env python3
"""Validate a formal acceptance review record with Python's standard library."""

import argparse
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit


BLOCKERS = ("fail", "insufficient_evidence", "invalid_submission")
CHECK_STATUSES = ("pass", "fail", "insufficient_evidence", "not_applicable")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON field: {key}")
        result[key] = value
    return result


def reject_constant(value):
    raise ValueError(f"invalid JSON constant: {value}")


def parse_json(text, *, parse_float=None):
    return json.loads(text, object_pairs_hook=unique_object, parse_constant=reject_constant, parse_float=parse_float)


def read_json(path):
    return parse_json(path.read_text(encoding="utf-8"))


def review_path(root, name):
    path = Path(name)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError("use a file path relative to the submission root")
    full = (root / path).resolve()
    if not full.is_relative_to(root) or not full.is_file():
        raise ValueError("file must exist within the submission root")
    return full


def pointer_slot(value, pointer):
    """Resolve a non-root JSON Pointer to its existing container and key."""
    if not isinstance(pointer, str) or not pointer.startswith("/"):
        raise ValueError("use an exact JSON Pointer starting with /")
    for token in pointer[1:].split("/"):
        if re.search(r"~[^01]|~$", token):
            raise ValueError("invalid JSON field pointer escape")
        key = token.replace("~1", "/").replace("~0", "~")
        parent = value
        if isinstance(parent, dict) and key in parent:
            value = parent[key]
        elif isinstance(parent, list) and re.fullmatch(r"0|[1-9][0-9]*", key) and int(key) < len(parent):
            key = int(key)
            value = parent[key]
        else:
            raise ValueError("JSON field pointer does not resolve")
    return parent, key


def verify_reference(root, reference):
    if reference.startswith(("https://", "http://")):
        url = urlsplit(reference)
        if not url.hostname or url.username or url.password or any(c.isspace() for c in reference):
            raise ValueError("use an HTTP(S) URL with a hostname and without credentials")
        if url.port == 0:
            raise ValueError("use a valid server port")
        return

    name, separator, anchor = reference.partition("#")
    path = review_path(root, name)
    if not separator:
        return
    if anchor.startswith("/"):
        pointer_slot(read_json(path), anchor)
        return
    match = re.fullmatch(r"L([1-9][0-9]*)(?:-L([1-9][0-9]*))?", anchor)
    if not match:
        raise ValueError("use #L12, #L12-L15, or a JSON field pointer")
    start, end = int(match[1]), int(match[2] or match[1])
    if not start <= end <= len(path.read_text(encoding="utf-8").splitlines()):
        raise ValueError("line locator does not resolve")


class Validator:
    def __init__(self, root):
        self.root = root
        self.errors = []

    def expect(self, valid, location, message):
        if not valid:
            self.errors.append(f"{location}: {message}")

    def obj(self, value, location):
        self.expect(isinstance(value, dict), location, "expected an object")
        return value if isinstance(value, dict) else {}

    def array(self, value, location):
        self.expect(isinstance(value, list), location, "expected an array")
        return value if isinstance(value, list) else []

    def text(self, value, location):
        valid = isinstance(value, str) and bool(value.strip())
        self.expect(valid, location, "expected nonempty text")
        return value if valid else ""

    def fields(self, obj, location, *names):
        for name in names:
            self.text(obj.get(name), f"{location}/{name}")

    def choices(self, obj, field, location, choices):
        value = self.text(obj.get(field), f"{location}/{field}")
        self.expect(value in choices, f"{location}/{field}", f"expected one of {', '.join(choices)}")
        return value

    def reference(self, value, location):
        value = self.text(value, location)
        if value:
            try:
                verify_reference(self.root, value)
            except (OSError, RuntimeError, ValueError) as error:
                self.expect(False, location, f"{value!r}: {error}")

    def references(self, value, location, required=False):
        items = self.array(value, location)
        self.expect(not required or bool(items), location, "at least one reference is required")
        for index, item in enumerate(items):
            self.reference(item, f"{location}/{index}")

    def indexed(self, value, location, field):
        seen = set()
        for index, item in enumerate(self.array(value, location)):
            where = f"{location}/{index}"
            obj = self.obj(item, where)
            key = self.text(obj.get(field), f"{where}/{field}")
            self.expect(key not in seen, f"{where}/{field}", "duplicate identifier")
            seen.add(key)
            yield key, obj, where

    def obligations(self, scope):
        scope = self.obj(scope, "/scope_review")
        status = self.choices(scope, "status", "/scope_review", ("complete", "incomplete"))
        self.fields(scope, "/scope_review", "reason")
        self.references(scope.get("sources"), "/scope_review/sources", required=status == "complete")
        if scope.get("frozen_plan") is not None or status == "complete":
            self.reference(scope.get("frozen_plan"), "/scope_review/frozen_plan")
        obligations = {}
        routes = {
            "required": ("planned", "reused", "missing"),
            "advisory": ("planned", "reused", "none"),
            "not_applicable": ("none",),
            "unresolved": ("missing",),
        }
        for key, obj, where in self.indexed(scope.get("obligations"), "/scope_review/obligations", "id"):
            applicability = self.choices(obj, "applicability", where, tuple(routes))
            route = self.choices(obj, "route", where, routes.get(applicability, ("missing",)))
            self.fields(obj, where, "reason")
            self.reference(obj.get("basis"), f"{where}/basis")
            if route in ("planned", "reused"):
                self.reference(obj.get("reference"), f"{where}/reference")
            else:
                self.expect(obj.get("reference") is None, f"{where}/reference", "expected null")
            self.expect(status != "complete" or applicability != "unresolved", where,
                        "unresolved applicability requires an incomplete scope review")
            obligations[key] = (applicability, route)
        self.expect(status != "complete" or bool(obligations), "/scope_review/obligations",
                    "a complete scope review lists its obligations")
        return status, obligations

    def checks(self, value, obligations):
        statuses = {}
        for key, check, where in self.indexed(value, "/checks", "requirement"):
            self.expect(key in obligations, f"{where}/requirement", "unknown obligation")
            applicability, route = obligations.get(key, ("", ""))
            status = self.choices(check, "status", where, CHECK_STATUSES)
            self.fields(check, where, "reason")
            self.references(check.get("evidence"), f"{where}/evidence", required=status in ("pass", "fail"))
            if applicability in ("required", "unresolved"):
                self.expect(status != "not_applicable", f"{where}/status", "obligation still requires a decision")
                if applicability == "unresolved" or route == "missing":
                    self.expect(status in BLOCKERS[:2], f"{where}/status", "unresolved or unmapped obligation")
            if applicability == "not_applicable":
                self.expect(status == "not_applicable", f"{where}/status", "obligation is out of scope")
            if applicability in ("required", "unresolved") or status == "pass":
                location = f"{where}/evidence_sufficiency"
                sufficiency = self.obj(check.get("evidence_sufficiency"), location)
                state = self.choices(sufficiency, "status", location, ("sufficient", "insufficient"))
                self.fields(sufficiency, location, "covered", "reasoning")
                gaps = self.array(sufficiency.get("gaps"), f"{location}/gaps")
                for index, gap in enumerate(gaps):
                    self.text(gap, f"{location}/gaps/{index}")
                self.expect(bool(gaps) == (state == "insufficient"), f"{location}/gaps",
                            "record gaps exactly when evidence is insufficient")
                self.expect(status != "pass" or state == "sufficient", location, "pass requires sufficient evidence")
                self.expect(status != "insufficient_evidence" or state == "insufficient", location,
                            "a pending check must identify an evidence gap")
            statuses[key] = status
        for key, (applicability, _) in obligations.items():
            if applicability in ("required", "unresolved"):
                self.expect(key in statuses, "/checks", f"missing check for {key!r}")
        return statuses

    def findings(self, value, obligations):
        findings = {}
        for key, obj, where in self.indexed(value, "/findings", "id"):
            kind = self.choices(obj, "kind", where, BLOCKERS)
            self.fields(obj, where, "location", "basis", "observed", "impact", "fix")
            requirement = None
            if "requirement" in obj:
                requirement = self.text(obj["requirement"], f"{where}/requirement")
                self.expect(requirement in obligations, f"{where}/requirement", "unknown obligation")
            findings[key] = (kind, requirement)
        return findings

    def conflicts(self, value, obligations, checks, findings):
        for key, obj, where in self.indexed(value, "/evidence_conflicts", "id"):
            requirement = self.text(obj.get("requirement"), f"{where}/requirement")
            self.expect(obligations.get(requirement, ("", ""))[0] in ("required", "unresolved"),
                        f"{where}/requirement", "expected a required or unresolved obligation")
            status = self.choices(obj, "status", where, ("open", "closed"))
            self.fields(obj, where, "reason")
            self.references(obj.get("supporting"), f"{where}/supporting", required=True)
            self.references(obj.get("contrary"), f"{where}/contrary", required=True)
            self.references(obj.get("closure_evidence"), f"{where}/closure_evidence", required=status == "closed")
            if status == "open":
                kind, linked = findings.get(key, (None, None))
                self.expect(checks.get(requirement) in BLOCKERS[:2] and kind in BLOCKERS[:2] and linked == requirement, where,
                            "open conflict requires a blocking check and matching finding")

    def validate(self, value):
        record = self.obj(value, "")
        version = record.get("schema_version")
        self.expect(type(version) is int and version == 1, "/schema_version", "expected integer 1")
        self.fields(record, "", "case_id", "profile", "reviewer")
        scope = self.obj(record.get("scope"), "/scope")
        self.fields(scope, "/scope", "candidate", "standard", "environment", "claim")
        scope_status, obligations = self.obligations(record.get("scope_review"))
        checks = self.checks(record.get("checks"), obligations)
        findings = self.findings(record.get("findings"), obligations)
        self.conflicts(record.get("evidence_conflicts"), obligations, checks, findings)

        blockers = set(findings.values())
        kinds = {kind for kind, _ in blockers}
        for key, (kind, requirement) in findings.items():
            if requirement is not None and kind in BLOCKERS[:2]:
                allowed = BLOCKERS[:1] if kind == "fail" else BLOCKERS[:2]
                self.expect(checks.get(requirement) in allowed, "/findings",
                            f"{key!r} conflicts with its check status")
        for key, (applicability, _) in obligations.items():
            status = checks.get(key)
            if applicability in ("required", "unresolved") and status in BLOCKERS[:2]:
                self.expect((status, key) in blockers, "/findings", f"missing {status} finding for {key!r}")
                kinds.add(status)
        if scope_status == "incomplete":
            self.expect("insufficient_evidence" in kinds, "/findings", "missing scope gap finding")
            kinds.add("insufficient_evidence")
        decision = next((kind for kind in BLOCKERS if kind in kinds), "pass")
        self.expect(record.get("decision") == decision, "/decision", f"expected {decision}")
        if "release_eligibility" in record:
            expected = "eligible" if decision == "pass" else "blocked"
            self.expect(record["release_eligibility"] == expected, "/release_eligibility", f"expected {expected}")
            self.expect("release_authorization" in record, "/release_authorization", "expected an object or null")
        if record.get("release_authorization") is not None:
            location = "/release_authorization"
            authorization = self.obj(record["release_authorization"], location)
            self.fields(authorization, location, "authorizer", "candidate", "scope", "at")
            self.reference(authorization.get("basis"), f"{location}/basis")
            self.expect(authorization.get("candidate") == scope.get("candidate"), f"{location}/candidate",
                        "authorization candidate differs from the reviewed candidate")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="submission root")
    parser.add_argument("--record", default="review/assessment.json", help="record path relative to root")
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        record = read_json(review_path(root, args.record))
    except (OSError, RuntimeError, ValueError) as error:
        print(f"{args.record}: {error}", file=sys.stderr)
        return 1
    validator = Validator(root)
    validator.validate(record)
    if validator.errors:
        print("\n".join(validator.errors), file=sys.stderr)
        return 1
    print(f"{args.record}: valid record ({record['decision']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
