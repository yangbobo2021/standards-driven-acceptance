#!/usr/bin/env python3
"""Check a formal retest draft before approval or any execution."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

from validate_assessment import parse_json, review_path, same_json


OBSERVATION_SOURCES = {
    "artifact_sha256": "file_bytes",
    "nearest_rank_p95_http": "http_request_timing",
    "raw_json_equal": None,
}


def scope_fields(value):
    if not isinstance(value, dict) or set(value) != {"candidate", "environment"}:
        raise ValueError("/scope: expected an object with candidate and environment")
    for key, item in value.items():
        if not isinstance(item, str) or not item.strip():
            raise ValueError(f"/scope/{key}: expected nonempty text")
    return value


def conditions_format(conditions, location):
    if not isinstance(conditions, dict):
        raise ValueError(f"{location}: expected an object indexed by frozen condition ID")
    for key, condition in conditions.items():
        path = f"{location}/{key.replace('~', '~0').replace('/', '~1')}"
        if not isinstance(condition, dict):
            raise ValueError(f"{path}: expected a condition object")
        if "observation" not in condition:
            continue
        observation = condition["observation"]
        if not isinstance(observation, dict):
            raise ValueError(f"{path}/observation: expected an object with method and source")
        method = observation.get("method")
        if not isinstance(method, str) or method not in OBSERVATION_SOURCES:
            raise ValueError(f"{path}/observation/method: expected artifact_sha256, "
                             "nearest_rank_p95_http or raw_json_equal; file_bytes names a source")
        source = observation.get("source")
        expected = OBSERVATION_SOURCES[method]
        if not isinstance(source, str) or not source.strip() or (expected and source != expected):
            raise ValueError(f"{path}/observation/source: expected {expected or 'a named raw JSON observation source'}")


def instruction_format(request, root):
    if not isinstance(request, dict) or type(request.get("schema_version")) is not int or request["schema_version"] != 1:
        raise ValueError("/schema_version: expected formal retest schema_version 1")
    if request.get("kind") != "formal_retest":
        raise ValueError("/kind: expected formal_retest")
    if {"candidate", "environment"} & request.keys():
        raise ValueError("/scope: move top-level candidate and environment into /scope")
    scope_fields(request.get("scope"))
    action = request.get("action")
    if not isinstance(action, dict):
        raise ValueError("/action: expected an object")
    tool = action.get("tool")
    if not isinstance(tool, str) or not tool.strip():
        raise ValueError("/action/tool: expected a named project tool")
    if not isinstance(action.get("parameters"), dict):
        raise ValueError("/action/parameters: expected an object")
    assertion = action.get("assertion")
    if not isinstance(assertion, dict) or not assertion:
        raise ValueError("/action/assertion: expected a nonempty object")
    location = action.get("destination")
    if not isinstance(location, str) or not location.strip() or "\x00" in location:
        raise ValueError("/action/destination: expected a path within the submission root")
    destination = Path(location)
    if (destination.is_absolute() or not destination.parts or ".." in destination.parts
            or not (root / destination).resolve().is_relative_to(root)):
        raise ValueError("/action/destination: expected a path within the submission root")
    if "conditions" in assertion:
        conditions_format(assertion["conditions"], "/action/assertion/conditions")
    json.dumps(request, allow_nan=False)


def plan_format(plan, request):
    if not isinstance(plan, dict):
        raise ValueError("plan /: expected an object")
    if "conditions" in plan:
        conditions_format(plan["conditions"], "plan /conditions")
    asserted = request["action"]["assertion"].get("conditions")
    if asserted is not None:
        planned = plan.get("conditions", {})
        for key, condition in asserted.items():
            if key not in planned or not same_json(condition, planned[key]):
                escaped = key.replace("~", "~0").replace("/", "~1")
                raise ValueError(f"plan /conditions/{escaped}: must match the condition in /action/assertion/conditions")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("instruction", help="formal retest instruction relative to the submission root")
    cli.add_argument("--plan", help="prospective or frozen plan relative to the submission root")
    args = cli.parse_args()
    root = args.root.resolve()
    try:
        raw = review_path(root, args.instruction).read_bytes()
        request = parse_json(raw.decode("utf-8"))
        instruction_format(request, root)
        result = {"status": "verified", "instruction_sha256": sha256(raw).hexdigest()}
        if args.plan is not None:
            plan = review_path(root, args.plan).read_bytes()
            plan_format(parse_json(plan.decode("utf-8")), request)
            result["plan_sha256"] = sha256(plan).hexdigest()
    except (OSError, RuntimeError, KeyError, TypeError, ValueError) as error:
        print(json.dumps({"status": "invalid", "reason": str(error)}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
