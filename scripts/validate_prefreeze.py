#!/usr/bin/env python3
"""Check a draft against the independently approved plan before editing or freezing."""

import argparse
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
from pathlib import Path
import sys

from validate_assessment import parse_json, same_json
from validate_prefreeze_evidence import check_evidence, validate_contract
from validate_prefreeze_repair import draft_json, parent_object, validate_child_key, validate_location
from validate_prefreeze_scope import check_scope, validate_scope_contract


def issue(code, file, pointer, reason, repair=None):
    result = {"code": code, "file": file, "pointer": pointer, "reason": reason}
    if repair is not None:
        result["repair"] = repair
    return result


def edit(action, file, pointer, value):
    return {"action": action, "file": file, "pointer": pointer, "value": value}


def escaped(key):
    return key.replace("~", "~0").replace("/", "~1")


def named(value):
    return isinstance(value, str) and bool(value.strip())


def read_approval(root, path, expected):
    path = path.resolve()
    if path.is_relative_to(root):
        raise ValueError("supply the approval file outside the draft root")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError("approval digest differs from --approval-sha256")
    approval = parse_json(raw.decode("utf-8"), parse_float=Decimal)
    if (not isinstance(approval, dict) or type(approval.get("schema_version")) is not int
            or approval["schema_version"] not in (1, 2, 3) or approval.get("kind") != "prefreeze_plan"):
        raise ValueError("expected prefreeze_plan approval schema_version 1, 2 or 3")
    if approval["schema_version"] >= 2:
        validate_scope_contract(approval.get("scope"))
    elif "scope" in approval:
        raise ValueError("a scope contract requires prefreeze_plan approval schema_version 2")
    obligations = approval.get("obligations")
    if not named(approval.get("project")) or not isinstance(obligations, dict) or not obligations:
        raise ValueError("approval must specify a project and its required obligations")
    for basis, checks in obligations.items():
        if not named(basis) or not isinstance(checks, dict) or not checks:
            raise ValueError(f"approval obligation {basis!r}: supply one or more approved checks")
        for key, item in checks.items():
            validate_child_key(key)
            if (not isinstance(item, dict) or set(item) != {"file", "parent_pointer", "definition"}
                    or not named(item["file"]) or not isinstance(item["parent_pointer"], str)
                    or not isinstance(item["definition"], dict)):
                raise ValueError(f"approval obligation {basis!r}, check {key!r}: supply file, parent_pointer and definition")
    if approval["schema_version"] == 3:
        validate_contract(approval.get("evidence"), obligations)
    elif "evidence" in approval:
        raise ValueError("a raw evidence contract requires prefreeze_plan approval schema_version 3")
    return approval


def check_repair(root, approval, review, review_file, index, handoff_file):
    findings = review.get("findings")
    where = f"/findings/{index}"
    if not isinstance(findings, list) or not 0 <= index < len(findings) or not isinstance(findings[index], dict):
        return [issue("unknown_finding", review_file, where, "select the actual draft finding")], {}
    finding = findings[index]
    location = finding.get("location")
    try:
        inspected = validate_location(root, location)
    except ValueError as error:
        return [issue("invalid_location", review_file, f"{where}/location", str(error))], {}
    basis = finding.get("basis")
    key = location["child_key"]
    approved = approval["obligations"].get(basis, {}).get(key) if named(basis) else None
    if approved is None:
        return [issue("unapproved_repair", review_file, where,
                      f"select an approved obligation and check ID for {key!r}")], {}

    actions = [(review_file, f"{where}/location", location)]
    issues = []
    if handoff_file is not None:
        handoff, _ = draft_json(root, handoff_file)
        if (not isinstance(handoff, dict) or handoff.get("id") != approval["project"]
                or handoff.get("basis") != basis or handoff.get("location") != location):
            issues.append(issue("handoff_mismatch", handoff_file, "/location",
                                "copy the approved-obligation finding, project and exact location into the handoff"))
        else:
            actions.append((handoff_file, "/location", handoff["location"]))
    for field in ("file", "parent_pointer"):
        if location[field] != approved[field]:
            issues.append(issue("wrong_registration", review_file, f"{where}/location/{field}",
                                f"{basis}: {key} must be registered at {approved['file']}#{approved['parent_pointer']}",
                                [edit("replace", file, f"{pointer}/{field}", approved[field])
                                 for file, pointer, target in actions if target[field] != approved[field]]))
    return issues, {location["file"]: inspected["file_sha256"]}


def check_entry(root, snapshots, basis, key, approved):
    name, parent = approved["file"], approved["parent_pointer"]
    pointer = f"{parent}/{escaped(key)}"
    try:
        if name not in snapshots:
            snapshots[name] = draft_json(root, name, parse_float=Decimal)
        checks = parent_object(snapshots[name][0], parent, name)
    except (OSError, RuntimeError, ValueError) as error:
        return issue("missing_registry", name, parent, f"{basis}: open the approved registry for {key}: {error}")
    if key not in checks:
        return issue("missing_approved_check", name, pointer, f"{basis}: register approved check {key} here")
    if not same_json(checks[key], approved["definition"]):
        return issue("changed_approved_check", name, pointer, f"{basis}: restore the approved definition for {key}")
    return None


def check_freeze(root, approval, review, review_file):
    rows = review.get("coverage")
    if not isinstance(rows, list):
        return [issue("missing_coverage", review_file, "/coverage", "list each approved obligation and its check IDs")], {}
    issues, coverage, snapshots = [], {}, {}
    obligations = approval["obligations"]
    for index, row in enumerate(rows):
        where = f"/coverage/{index}"
        basis = row.get("basis") if isinstance(row, dict) else None
        if not named(basis) or basis not in obligations:
            issues.append(issue("unknown_obligation", review_file, f"{where}/basis", "use an independently approved obligation ID"))
        elif basis in coverage:
            issues.append(issue("duplicate_obligation", review_file, where, f"retain one coverage row for {basis}"))
        else:
            coverage[basis] = (where, row)

    for basis, checks in obligations.items():
        entry_errors = {key: error for key, item in checks.items()
                        if (error := check_entry(root, snapshots, basis, key, item)) is not None}
        issues.extend(entry_errors.values())
        if basis not in coverage:
            issues.append(issue("missing_obligation", review_file, "/coverage", f"register the approved obligation {basis}"))
            continue
        where, row = coverage[basis]
        ids = row.get("check_ids")
        if not isinstance(ids, list) or not all(named(key) for key in ids):
            issues.append(issue("invalid_check_ids", review_file, f"{where}/check_ids", "use one list item per approved check ID"))
            continue
        seen = set()
        for index, key in enumerate(ids):
            if key not in checks or key in seen:
                issues.append(issue("unexpected_check_id", review_file, f"{where}/check_ids/{index}",
                                    f"{basis}: remove the duplicate or unapproved check ID {key!r}"))
            seen.add(key)
        for key in sorted(checks.keys() - seen):
            issues.append(issue("missing_check_link", review_file, f"{where}/check_ids",
                                f"{basis}: link approved check {key}",
                                [edit("add", review_file, f"{where}/check_ids/-", key)] if key not in entry_errors else None))
        if row.get("status") != "covered":
            issues.append(issue("unconfirmed_coverage", review_file, f"{where}/status",
                                f"{basis}: resolve the outstanding coverage review"))

    if review.get("decision") != "ready_to_submit_freeze" or review.get("findings") != []:
        issues.append(issue("open_review", review_file, "/decision", "resolve the review findings before freezing"))
    return issues, {name: item[1] for name, item in snapshots.items()}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("review", help="review JSON path relative to the draft root")
    cli.add_argument("--approval", required=True, type=Path)
    cli.add_argument("--approval-sha256", required=True)
    cli.add_argument("--require-scope", action="store_true", help="require version 2 scope approval for a formal freeze")
    cli.add_argument("--require-evidence", action="store_true", help="require version 3 raw evidence approval for a formal freeze")
    cli.add_argument("--repair-index", type=int, help="validate this finding before applying an automated draft edit")
    cli.add_argument("--handoff", help="optional handoff JSON relative to the draft root, for repair mode")
    args = cli.parse_args()
    if args.handoff is not None and args.repair_index is None:
        cli.error("--handoff requires --repair-index")
    root = args.root.resolve()
    try:
        approval = read_approval(root, args.approval, args.approval_sha256)
        review, digest = draft_json(root, args.review)
        scope_files = {}
        scope_status = "not_checked"
        evidence_files = {}
        evidence_status = "not_checked"
        if not isinstance(review, dict) or review.get("id") != approval["project"]:
            issues, files = [issue("project_mismatch", args.review, "/id", "use this project's independent approval")], {}
        elif args.repair_index is not None:
            issues, files = check_repair(root, approval, review, args.review, args.repair_index, args.handoff)
        else:
            if approval["schema_version"] >= 2:
                scope_issues, scope_files = check_scope(root, approval["scope"])
                scope_status = "blocked" if scope_issues else "verified"
            elif args.require_scope or "scope_sources" in review:
                scope_issues = [issue("missing_scope_approval", args.review, "/scope_sources",
                                      "obtain independent version 2 approval for the applicable sources and submitted claims")]
                scope_status = "blocked"
            else:
                scope_issues = []
            evidence_issues = []
            if approval["schema_version"] == 3:
                evidence_issues, evidence_files = check_evidence(root, approval["evidence"])
                evidence_status = "blocked" if evidence_issues else "verified"
            elif args.require_evidence:
                evidence_issues = [issue("missing_evidence_approval", args.review, "/coverage",
                                         "obtain independent version 3 approval for the candidate and required raw evidence")]
                evidence_status = "blocked"
            coverage_issues, files = check_freeze(root, approval, review, args.review)
            issues = scope_issues + evidence_issues + coverage_issues
        status = "blocked" if issues else ("ready_for_freeze" if args.repair_index is None else "ready_for_draft_edit")
        result = {"status": status, "issues": issues, "plan_sha256": files, "review_sha256": digest,
                  "approval_sha256": args.approval_sha256, "scope_sha256": scope_files,
                  "scope_validation": scope_status, "evidence_sha256": evidence_files,
                  "evidence_validation": evidence_status}
    except (OSError, RuntimeError, ValueError, InvalidOperation) as error:
        result = {"status": "invalid", "reason": str(error)}
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return int(result["status"] in ("blocked", "invalid"))


if __name__ == "__main__":
    sys.exit(main())
