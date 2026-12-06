#!/usr/bin/env python3
"""Validate a formal acceptance review record with Python's standard library."""

import argparse
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit


BLOCKERS = ("fail", "insufficient_evidence", "invalid_submission")
CHECK_STATUSES = ("pass", "fail", "insufficient_evidence", "not_applicable")
FINDING_CATEGORIES = {
    "fail": ("test_process", "test_expectation", "behavior_violation", "code_defect", "other_violation"),
    "insufficient_evidence": ("evidence_gap",),
    "invalid_submission": ("submission",),
}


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


def pointer_value(value, pointer):
    parent, key = pointer_slot(value, pointer)
    return parent[key]


def same_json(left, right):
    if isinstance(left, bool) or isinstance(right, bool):
        return left is right
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(same_json(value, right[key]) for key, value in left.items())
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(same_json(a, b) for a, b in zip(left, right))
    return left == right


def read_attribution_json(text):
    try:
        return parse_json(text, parse_float=Decimal)
    except InvalidOperation as error:
        raise ValueError("JSON number exceeds the decimal parser range") from error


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
        pointer_value(read_json(path), anchor)
        return
    match = re.fullmatch(r"L([1-9][0-9]*)(?:-L([1-9][0-9]*))?", anchor)
    if not match:
        raise ValueError("use #L12, #L12-L15, or a JSON field pointer")
    start, end = int(match[1]), int(match[2] or match[1])
    if not start <= end <= len(path.read_text(encoding="utf-8").splitlines()):
        raise ValueError("line locator does not resolve")


class Validator:
    def __init__(self, root, *, historical_v1=False):
        self.root = root
        self.historical_v1 = historical_v1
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

    def local_json_value(self, reference):
        return self.local_json_snapshot(reference)[0]

    def local_json_snapshot(self, reference):
        if not isinstance(reference, str):
            raise ValueError("supply a local JSON file path with an exact field pointer")
        name, _, pointer = reference.partition("#")
        raw = review_path(self.root, name).read_bytes()
        return pointer_value(read_attribution_json(raw.decode("utf-8")), pointer), sha256(raw).hexdigest()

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
            obligations[key] = (applicability, route, obj.get("basis"), obj.get("reference"))
        self.expect(status != "complete" or bool(obligations), "/scope_review/obligations",
                    "a complete scope review lists its obligations")
        return status, obligations

    def checks(self, value, obligations):
        statuses = {}
        for key, check, where in self.indexed(value, "/checks", "requirement"):
            self.expect(key in obligations, f"{where}/requirement", "unknown obligation")
            applicability, route, *_ = obligations.get(key, ("", ""))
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
        for key, (applicability, *_) in obligations.items():
            if applicability in ("required", "unresolved"):
                self.expect(key in statuses, "/checks", f"missing check for {key!r}")
        return statuses

    def approved_expectation(self, reference, scope, obligations):
        approved = self.local_json_value(reference)
        if not isinstance(approved, dict) or not {"requirement", "basis", "inputs", "output", "expected"} <= approved.keys():
            raise ValueError("provide a frozen expectation with requirement, basis, inputs, output and expected")
        if (not isinstance(approved["output"], str) or not re.fullmatch(r"/[^/]+", approved["output"]) or
                ("output_json_pointer" in approved and not isinstance(approved["output_json_pointer"], str))):
            raise ValueError("provide the frozen raw output field and any JSON pointer within the output")
        requirement = approved["requirement"]
        obligation = obligations.get(requirement) if isinstance(requirement, str) else None
        if reference not in scope or not obligation or obligation[0] != "required" or approved["basis"] != obligation[2]:
            raise ValueError("link this frozen expectation in scope_review.sources and match its required obligation and basis")
        return approved

    def run_observation(self, execution, approved, candidate):
        if not isinstance(execution, dict):
            raise ValueError("supply execution with receipt, run_id, candidate, observation, inputs and output field pointers")
        receipt = self.local_json_value(execution.get("receipt"))
        return self.observe_receipt(execution, approved, candidate, receipt)

    def observe_receipt(self, execution, approved, candidate, receipt):
        run_id = pointer_value(receipt, execution.get("run_id"))
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("bind the raw observation to an identified execution")
        if not isinstance(candidate, str) or not candidate or pointer_value(receipt, execution.get("candidate")) != candidate:
            raise ValueError("provide the actual execution receipt for scope.candidate")
        if "candidate_artifact" in execution:
            name = pointer_value(receipt, execution["candidate_artifact"])
            if not isinstance(name, str) or sha256(review_path(self.root, name).read_bytes()).hexdigest() != candidate:
                raise ValueError("the executed artifact does not match the candidate SHA-256")
        observation = pointer_value(receipt, execution.get("observation"))
        inputs = execution.get("inputs")
        output = execution.get("output")
        if not isinstance(observation, dict) or any(not isinstance(field, str) or not re.fullmatch(r"/[^/]+", field)
                                                    for field in (inputs, output)) or inputs == output:
            raise ValueError("select one observation with distinct, direct input and raw output fields")
        if not same_json(pointer_value(observation, inputs), approved["inputs"]):
            raise ValueError("bind the raw observation to the approved trigger inputs")
        if not self.matches_output(execution, approved):
            raise ValueError("read the same raw output field as the approved expectation")
        observed = pointer_value(observation, output)
        if "output_json_pointer" in execution:
            if not isinstance(observed, str):
                raise ValueError("output_json_pointer requires a raw JSON string")
            observed = pointer_value(read_attribution_json(observed), execution["output_json_pointer"])
        return observed, run_id

    @staticmethod
    def matches_output(record, approved):
        return all(record.get(key) == approved.get(key) and (key in record) == (key in approved)
                   for key in ("output", "output_json_pointer"))

    def test_expectation(self, attribution, approved, planned, path):
        try:
            reference = attribution.get("assertion")
            assertion = self.local_json_value(reference)
            if reference != planned or not isinstance(assertion, dict) or "expected" not in assertion:
                raise ValueError("reference the frozen assertion of this finding's obligation")
            if (assertion.get("requirement") != approved["requirement"] or "inputs" not in assertion or
                    not same_json(assertion["inputs"], approved["inputs"]) or not self.matches_output(assertion, approved)):
                raise ValueError("supply the assertion for the same requirement, inputs and output as the approved expectation")
            self.expect(not same_json(assertion["expected"], approved["expected"]), f"{path}/assertion",
                        "the frozen assertion agrees with the approved expectation; supply the incorrect assertion")
        except (OSError, RuntimeError, ValueError) as error:
            self.expect(False, f"{path}/assertion", str(error))

    def code_cause(self, attribution, approved, candidate, run_id, path):
        cause = self.obj(attribution.get("cause"), path)
        code = cause.get("code")
        self.expect(isinstance(code, str) and not code.startswith(("http://", "https://")) and "#" in code,
                    f"{path}/code", "locate the implicated code in a verifiable local source artifact")
        self.reference(code, f"{path}/code")
        self.text(cause.get("reason"), f"{path}/reason")
        reference = cause.get("witness")
        try:
            witness = self.local_json_value(reference)
            fields = {"candidate": candidate, "run_id": run_id, "requirement": approved["requirement"],
                      "inputs": approved["inputs"], "code": code}
            if not isinstance(witness, dict) or not all(key in witness and same_json(witness[key], value)
                                                       for key, value in fields.items()):
                raise ValueError("bind the diagnostic to this candidate, run, requirement, trigger and code location")
            if run_id is not None:
                receipt = attribution["execution"]["receipt"].partition("#")[0]
                witness_file = reference.partition("#")[0]
                if review_path(self.root, witness_file) == review_path(self.root, receipt):
                    raise ValueError("provide a diagnostic, isolation check or proof beyond the execution receipt")
            self.references(witness.get("evidence"), f"{path}/witness/evidence", required=True)
        except (OSError, RuntimeError, ValueError) as error:
            self.expect(False, f"{path}/witness", f"{error}; provide a linked diagnostic, isolation check or proof")

    def finding_attribution(self, finding, where, kind, requirement, scope, obligations):
        allowed = FINDING_CATEGORIES.get(kind, ())
        category = finding.get("category")
        if category not in allowed:
            self.expect(False, f"{where}/category", f"classify this finding as one of {', '.join(allowed)}; a failed test alone does not establish a code defect")
            return
        if category not in ("test_expectation", "behavior_violation", "code_defect"):
            self.expect("attribution" not in finding, f"{where}/attribution",
                        "use the category that matches the attribution evidence")
            self.references(finding.get("evidence"), f"{where}/evidence", required=True)
            return

        path = f"{where}/attribution"
        attribution = finding.get("attribution")
        if not isinstance(attribution, dict):
            required = "approved and assertion" if category == "test_expectation" else "approved and execution with raw output"
            if category == "code_defect":
                required += ", plus the code location and causal evidence"
            self.expect(False, path, f"supply {required}")
            return
        try:
            approved = self.approved_expectation(attribution.get("approved"), scope["sources"], obligations)
        except (OSError, RuntimeError, ValueError) as error:
            self.expect(False, f"{path}/approved", str(error))
            return

        if category == "test_expectation":
            planned = obligations.get(requirement, (None, None, None, None))[3]
            self.test_expectation(attribution, approved, planned, path)
            return

        self.expect(approved["requirement"] == requirement, f"{path}/approved",
                    "the expectation must address the finding's requirement")
        run_id = None
        try:
            observed, run_id = self.run_observation(attribution.get("execution"), approved, scope["candidate"])
            self.expect(not same_json(observed, approved["expected"]), f"{path}/execution/output",
                        "raw output matches the approved expectation; check the test assertion or provide a bound output that violates it")
        except (OSError, RuntimeError, ValueError) as error:
            self.expect(False, f"{path}/execution", f"{error}; supply the receipt and exact run, candidate, input and raw output fields")

        if category == "code_defect":
            self.code_cause(attribution, approved, scope["candidate"], run_id, f"{path}/cause")
        else:
            self.expect("cause" not in attribution, f"{path}/cause", "use code_defect for a confirmed code cause")

    def findings(self, value, obligations, scope):
        findings = {}
        for key, obj, where in self.indexed(value, "/findings", "id"):
            kind = self.choices(obj, "kind", where, BLOCKERS)
            self.fields(obj, where, "location", "basis", "observed", "impact", "fix")
            requirement = None
            if "requirement" in obj:
                requirement = self.text(obj["requirement"], f"{where}/requirement")
                self.expect(requirement in obligations, f"{where}/requirement", "unknown obligation")
            if not self.historical_v1:
                self.finding_attribution(obj, where, kind, requirement, scope, obligations)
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

    def validate(self, value, *, retest_for=None):
        record = self.obj(value, "")
        version = record.get("schema_version")
        expected_version = 1 if self.historical_v1 else 2
        self.expect(type(version) is int and version == expected_version, "/schema_version",
                    f"expected integer {expected_version}; use the current schema for an attributable acceptance decision")
        self.fields(record, "", "case_id", "profile", "reviewer")
        scope = self.obj(record.get("scope"), "/scope")
        self.fields(scope, "/scope", "candidate", "standard", "environment", "claim")
        scope_status, obligations = self.obligations(record.get("scope_review"))
        checks = self.checks(record.get("checks"), obligations)
        sources = record.get("scope_review")
        sources = sources.get("sources") if isinstance(sources, dict) else None
        sources = sources if isinstance(sources, list) else []
        findings = self.findings(record.get("findings"), obligations, {
            "candidate": scope.get("candidate"), "sources": sources,
        })
        self.conflicts(record.get("evidence_conflicts"), obligations, checks, findings)

        blockers = set(findings.values())
        kinds = {kind for kind, _ in blockers}
        for key, (kind, requirement) in findings.items():
            if requirement is not None and kind in BLOCKERS[:2]:
                allowed = BLOCKERS[:1] if kind == "fail" else BLOCKERS[:2]
                self.expect(checks.get(requirement) in allowed, "/findings",
                            f"{key!r} conflicts with its check status")
        for key, (applicability, *_) in obligations.items():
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


        if not self.historical_v1 and ("retest" in record or retest_for is not None):
            from validate_retest import RetestValidator

            RetestValidator(self, sources, checks, scope.get("candidate")).validate(record.get("retest"), retest_for)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="submission root")
    parser.add_argument("--record", default="review/assessment.json", help="record path relative to root")
    parser.add_argument("--historical-v1", action="store_true", help="inspect a v1 archive without current attribution checks")
    parser.add_argument("--retest-for", help="require a retest ledger for this initial v2 assessment path relative to root")
    parser.add_argument("--release-approval", type=Path, help="independent approval file outside the submission root")
    parser.add_argument("--release-approval-sha256", help="file digest obtained through the independent approval channel")
    parser.add_argument("--for-release", action="store_true", help="recompute independent quality and produce verified launch inputs")
    parser.add_argument("--quality-contract", type=Path, help="independent quality contract outside the submission root")
    parser.add_argument("--quality-contract-sha256", help="contract digest from its independent channel")
    parser.add_argument("--deployment-input", type=Path, help="directory of the artifact and configuration files to activate")
    parser.add_argument("--verified-deployment", type=Path, help="fresh output directory for the verified launch snapshot")
    parser.add_argument("--record-only", action="store_true", help="check record structure and references without evaluating release")
    args = parser.parse_args()
    if args.historical_v1 and args.retest_for is not None:
        parser.error("--retest-for requires current version 2 validation")
    if (args.record_only or args.historical_v1) and (args.for_release or args.release_approval or args.release_approval_sha256):
        parser.error("record-only and historical checks cannot evaluate technical release")
    release_inputs = (args.quality_contract, args.quality_contract_sha256, args.deployment_input, args.verified_deployment)
    if any(release_inputs) and not args.for_release:
        parser.error("quality and deployment inputs require --for-release")
    root = args.root.resolve()
    try:
        record = read_json(review_path(root, args.record))
    except (OSError, RuntimeError, ValueError) as error:
        print(f"{args.record}: {error}", file=sys.stderr)
        return 1
    validator = Validator(root, historical_v1=args.historical_v1)
    validator.validate(record, retest_for=args.retest_for)
    record_only = args.historical_v1 or args.record_only
    payload = None
    if not validator.errors and not record_only and record["decision"] == "pass":
        from validate_release_scope import ReleaseScope

        scope = ReleaseScope(validator)
        approval = scope.validate(record, args.release_approval, args.release_approval_sha256)
        if args.for_release and not validator.errors:
            from validate_release_runs import validate_condition_runs

            validate_condition_runs(scope, record, approval, args.release_approval)
        if args.for_release and not validator.errors:
            from validate_release_quality import QualityContract
            from verify_deployment_snapshot import verify_deployment

            deployment = QualityContract(scope).validate(
                record, approval, args.quality_contract, args.quality_contract_sha256,
                args.release_approval, args.release_approval_sha256,
            )
            if not validator.errors:
                try:
                    if args.verified_deployment is not None and args.verified_deployment.resolve().is_relative_to(root):
                        raise ValueError("verified deployment output must be outside the submission root")
                    payload = verify_deployment(args.deployment_input, args.verified_deployment, deployment)
                except (OSError, RuntimeError, KeyError, TypeError, ValueError, AttributeError) as error:
                    validator.expect(False, "/release_deployment", str(error))
    if validator.errors:
        print("\n".join(validator.errors), file=sys.stderr)
        return 1
    if record_only:
        validation = "valid v1 archive; attribution unchecked" if args.historical_v1 else "valid record"
        print(f"{args.record}: {validation} ({record['decision']}); technical release not evaluated")
    elif payload is not None:
        print(f"{args.record}: release checks passed; launch only from {payload}")
    elif record["decision"] == "pass":
        print(f"{args.record}: valid record (pass); independent release approval verified; final release checks not performed")
    else:
        print(f"{args.record}: valid record ({record['decision']}); technical release blocked")
        if args.for_release:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
