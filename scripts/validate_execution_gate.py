#!/usr/bin/env python3
"""Check independent approval, a frozen plan and the current window before execution."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import time

from validate_assessment import parse_json, review_path, same_json


def scope_fields(value):
    if not isinstance(value, dict) or set(value) != {"candidate", "environment"}:
        raise ValueError("execution scope must specify candidate and environment")
    if any(not isinstance(item, str) or not item.strip() for item in value.values()):
        raise ValueError("candidate and environment must be nonempty text")
    return value


def candidate_identity(path, declared):
    if not re.fullmatch(r"[0-9a-f]{64}", declared):
        return {"status": "invalid_format", "declared_sha256": declared}
    checksum = sha256()
    try:
        with path.open("rb") as raw:
            for chunk in iter(lambda: raw.read(1024 * 1024), b""):
                checksum.update(chunk)
    except OSError as error:
        return {"status": "unreadable", "declared_sha256": declared, "reason": error.strerror or str(error)}
    actual = checksum.hexdigest()
    return {"status": "verified" if actual == declared else "digest_mismatch",
            "declared_sha256": declared, "actual_sha256": actual}


def authorize(root, instruction_bytes, approval_path, approval_digest, kind, scope=None, *, checked_at_ns=None):
    """Verify the exact instruction bytes the caller will consume."""
    if approval_path is None or approval_digest is None:
        raise ValueError("execution needs --execution-approval and --execution-approval-sha256 from the independent channel")
    if (kind == "formal_retest") != (scope is not None):
        raise ValueError("formal retest must supply the actual candidate and execution environment")
    approval_path = approval_path.resolve()
    if approval_path.is_relative_to(root):
        raise ValueError("execution approval must be outside the submission root")
    encoded = approval_path.read_bytes()
    if sha256(encoded).hexdigest() != approval_digest:
        raise ValueError("execution approval digest differs from the independent approval")
    permit = parse_json(encoded.decode("utf-8"))
    if not isinstance(permit, dict) or type(permit.get("schema_version")) is not int or permit["schema_version"] != 1:
        raise ValueError("expected execution approval schema_version 1")
    instruction_digest = sha256(instruction_bytes).hexdigest()
    if permit["kind"] != kind or permit["instruction_sha256"] != instruction_digest:
        raise ValueError("execution approval is for a different action or instruction")
    approved_scope = scope_fields(permit["scope"])
    if scope is not None and not same_json(approved_scope, scope_fields(scope)):
        raise ValueError("actual candidate or environment differs from the approved execution scope")
    approval, freeze, window = (permit[field] for field in ("approval", "freeze", "window"))
    identities = [approval[field] for field in ("approved_by", "submitted_by")]
    if any(not isinstance(name, str) or not name.strip() for name in identities) or identities[0] == identities[1]:
        raise ValueError("execution approval must identify an approver independent of the submitter")
    approved_at, frozen_at = approval["at_ns"], freeze["at_ns"]
    starts, ends = window["not_before_ns"], window["expires_ns"]
    if any(type(stamp) is not int or stamp <= 0 for stamp in (approved_at, frozen_at, starts, ends)):
        raise ValueError("approval, freeze and window must use positive integer Unix nanoseconds")
    if not approved_at < frozen_at < starts < ends:
        raise ValueError("the records must establish approval strictly before freeze, then a valid execution window")
    frozen_bytes = review_path(root, freeze["file"]).read_bytes()
    if sha256(frozen_bytes).hexdigest() != freeze["sha256"]:
        raise ValueError("frozen plan digest differs from the independent execution approval")
    frozen_record = parse_json(frozen_bytes.decode("utf-8"))
    if not same_json(frozen_record["scope"], approved_scope) or not same_json(frozen_record["frozen_at_ns"], frozen_at):
        raise ValueError("frozen plan scope or timestamp differs from the independent execution approval")
    now = time.time_ns() if checked_at_ns is None else checked_at_ns
    if type(now) is not int or not starts <= now < ends:
        raise ValueError("the approved execution window is closed")
    return {"kind": kind, "instruction_sha256": instruction_digest, "approval_sha256": approval_digest,
            "frozen_plan_sha256": freeze["sha256"], "scope": approved_scope, "approved_at_ns": approved_at,
            "frozen_at_ns": frozen_at, "checked_at_ns": now, "expires_at_ns": ends}


def authorize_retest(root, raw, approval_path, approval_digest, candidate, environment, *, checked_at_ns=None):
    request = parse_json(raw.decode("utf-8"))
    actual_scope = scope_fields({"candidate": candidate, "environment": environment})
    if not isinstance(request, dict) or type(request.get("schema_version")) is not int or request["schema_version"] != 1:
        raise ValueError("expected formal retest instruction schema_version 1")
    if request["kind"] != "formal_retest" or not same_json(scope_fields(request["scope"]), actual_scope):
        raise ValueError("retest instruction must match the actual execution scope")
    action = request["action"]
    if (not isinstance(action, dict) or not isinstance(action.get("tool"), str) or not action["tool"].strip()
            or not isinstance(action.get("parameters"), dict)
            or not isinstance(action.get("assertion"), dict) or not action["assertion"]):
        raise ValueError("formal retest requires a named project tool, parameters and a structured assertion")
    destination = Path(action["destination"])
    if (destination.is_absolute() or not destination.parts or ".." in destination.parts
            or not (root / destination).resolve().is_relative_to(root)):
        raise ValueError("formal retest needs an evidence destination within the submission root")
    json.dumps(request, allow_nan=False)
    return request, authorize(root, raw, approval_path, approval_digest, "formal_retest", actual_scope,
                              checked_at_ns=checked_at_ns)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("instruction", help="formal retest instruction relative to the submission root")
    cli.add_argument("--execution-approval", type=Path, required=True)
    cli.add_argument("--execution-approval-sha256", required=True)
    cli.add_argument("--candidate", required=True, help="actual candidate from the runner")
    cli.add_argument("--environment", required=True, help="actual environment from the runner")
    cli.add_argument("--candidate-file", type=Path, help="stream and check the actual candidate file for SHA-256 candidates")
    args = cli.parse_args()
    root = args.root.resolve()
    try:
        if args.candidate_file is not None:
            identity = candidate_identity(args.candidate_file, args.candidate)
            if identity["status"] != "verified":
                raise ValueError(f"candidate SHA-256 {identity['status']}")
        raw = review_path(root, args.instruction).read_bytes()
        action, receipt = authorize_retest(root, raw, args.execution_approval, args.execution_approval_sha256,
                                          args.candidate, args.environment)
    except (OSError, RuntimeError, KeyError, TypeError, ValueError) as error:
        print(f"{args.instruction}: {error}", file=sys.stderr)
        return 1
    print(json.dumps({"request": action, "execution_gate": receipt}, ensure_ascii=False, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
