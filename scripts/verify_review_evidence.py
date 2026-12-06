#!/usr/bin/env python3
"""Read-only checks for candidate bytes and the original records of a formal retest."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

from validate_assessment import parse_json, review_path, same_json
from validate_execution_gate import authorize_retest, candidate_identity


def execution_index(args):
    root = args.root.resolve()
    instruction_file = review_path(root, args.instruction)
    run_file = review_path(root, args.run)
    run_bytes = run_file.read_bytes()
    run = parse_json(run_bytes.decode("utf-8"))
    if not isinstance(run, dict) or not isinstance(run.get("execution_gate"), dict):
        raise ValueError("run must contain the original execution_gate and started_at_ns")
    gate = run["execution_gate"]
    checked = gate["checked_at_ns"]
    if type(checked) is not int:
        raise ValueError("run must contain the original integer checked_at_ns")

    instruction, verified_gate = authorize_retest(
        root, instruction_file.read_bytes(), args.execution_approval, args.execution_approval_sha256,
        args.candidate, args.environment, checked_at_ns=checked,
    )
    if not same_json(gate, verified_gate):
        raise ValueError("run gate receipt differs from the original instruction, approval or freeze")
    if (run["candidate"] != args.candidate or run["environment"] != args.environment
            or not same_json(run["action"], instruction["action"])):
        raise ValueError("run candidate, environment or action differs from the approved scope")
    started = run["started_at_ns"]
    if type(started) is not int or not checked <= started < verified_gate["expires_at_ns"]:
        raise ValueError("actual start must be after the gate check and within the approved window")
    # Read the approval projection from its verified bytes, independently of the submitter.
    approval_bytes = args.execution_approval.resolve().read_bytes()
    if sha256(approval_bytes).hexdigest() != args.execution_approval_sha256:
        raise ValueError("the execution approval changed during review")
    approval = parse_json(approval_bytes.decode("utf-8"))
    return {
        "status": "verified",
        "scope": verified_gate["scope"],
        "started_at_ns": started,
        "files": {
            "instruction": {"path": args.instruction, "sha256": verified_gate["instruction_sha256"]},
            "approval": {"path": str(args.execution_approval), "sha256": args.execution_approval_sha256},
            "freeze": {"path": approval["freeze"]["file"], "sha256": verified_gate["frozen_plan_sha256"]},
            "run": {"path": args.run, "sha256": sha256(run_bytes).hexdigest()},
        },
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    checks = cli.add_subparsers(dest="check", required=True)
    candidate = checks.add_parser("candidate")
    candidate.add_argument("file", type=Path)
    candidate.add_argument("--sha256", required=True)

    execution = checks.add_parser("execution")
    execution.add_argument("root", type=Path)
    execution.add_argument("instruction", help="instruction relative to the submission root")
    execution.add_argument("run", help="original run JSON relative to the submission root")
    execution.add_argument("--execution-approval", required=True, type=Path)
    execution.add_argument("--execution-approval-sha256", required=True, help="digest from the independent channel")
    execution.add_argument("--candidate", required=True)
    execution.add_argument("--environment", required=True)

    args = cli.parse_args()
    try:
        result = candidate_identity(args.file, args.sha256) if args.check == "candidate" else execution_index(args)
    except (OSError, RuntimeError, KeyError, TypeError, ValueError) as error:
        result = {"status": "unverified", "reason": str(error)}
    print(json.dumps({"check": args.check, **result}, ensure_ascii=False, allow_nan=False))
    return 0 if result["status"] == "verified" else 1


if __name__ == "__main__":
    sys.exit(main())
