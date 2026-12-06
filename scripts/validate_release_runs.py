"""Require independent per-condition run and pre-execution evidence for release."""

from pathlib import Path

from validate_assessment import parse_json, pointer_value, review_path, same_json
from verify_review_evidence import verify_execution


def action_covers(condition_id, expected, assertion, legacy_fields):
    if "conditions" in assertion:
        if not same_json(assertion["conditions"].get(condition_id), expected):
            raise ValueError("the approved action did not include this condition and complete assertion")
        return
    values = expected["expected"]
    if (not isinstance(values, dict) or not values or not isinstance(legacy_fields, dict)
            or set(legacy_fields) != set(values)):
        raise ValueError("supply an exact original action pointer for each approved expected field")
    if any(not same_json(pointer_value(assertion, legacy_fields[key]), value) for key, value in values.items()):
        raise ValueError("a mapped original action field differs from the corresponding approved value")


def verify_execution_binding(scope, approval_dir, approved, requirement, condition_id, condition, binding):
    target = approved["scope"]
    candidate = scope.evidence_candidate(condition_id, target)
    reference = binding["original"]
    if approved.get("quality_evidence", {}).get(condition_id) != reference:
        raise ValueError("reference this condition's independently approved same-run original")
    name, marker, pointer = reference.partition("#")
    if not marker or not pointer:
        raise ValueError("original needs the execution receipt path and exact observation pointer")
    receipt = scope.object(scope.value(name, approved["captures"]))
    observation = scope.object(pointer_value(receipt, pointer))
    expected_origin = {
        "id": condition_id, "requirement": requirement, "state": condition["state"],
        "run_id": binding["run_id"], "candidate": candidate, "environment": target["environment"],
    }
    if any(key not in observation or not same_json(observation[key], value)
           for key, value in expected_origin.items()):
        raise ValueError("same-run original does not match this condition's approved run, candidate or environment")

    permit = scope.object(binding["execution_approval"])
    approval_path = review_path(approval_dir, permit["file"])
    if approval_path.is_relative_to(scope.root):
        raise ValueError("the execution approval must be outside the release submission root")
    instruction_file = review_path(scope.root, binding["instruction"])
    run_root = instruction_file.parent
    instruction, gate, freeze_path = verify_execution(
        run_root, instruction_file.read_bytes(), receipt, approval_path, permit["sha256"],
        candidate, target["environment"],
    )
    # Use the immutable freeze from that execution, not the plan assembled for current release.
    freeze_file = review_path(run_root, freeze_path).relative_to(scope.root).as_posix()
    frozen = scope.object(parse_json(scope.checked_file(freeze_file, gate["frozen_plan_sha256"]).decode("utf-8")))
    expected = {"id":condition_id, "requirement":requirement, "state":condition["state"],
                "method":condition["method"], "expected":condition["expected"]}
    if "observation" in condition:
        expected["observation"] = condition["observation"]
    original_condition = scope.object(frozen.get("conditions", {})).get(condition_id)
    if not isinstance(original_condition, dict) or any(
            key not in original_condition or not same_json(original_condition[key], value)
            for key, value in expected.items()):
        raise ValueError("the original pre-execution freeze lacks this condition and complete assertion")
    action = instruction["action"]
    if not same_json(frozen.get("frozen_action"), action):
        raise ValueError("the original frozen action differs from the independently approved instruction")
    action_covers(condition_id, original_condition, action["assertion"], binding.get("legacy_assertion_fields"))


def validate_condition_runs(scope, record, approved, approval_path):
    expect = scope.validator.expect
    if approved["schema_version"] != 2:
        expect(False, "/release_scope/approval/schema_version",
               "formal release requires approval schema_version 2 with per-condition run bindings")
        return
    rows = {row["id"]: row for row in record["release_scope"]["conditions"]}
    approval_dir = approval_path.resolve().parent
    for requirement, obligation in approved["obligations"].items():
        for condition_id, condition in obligation["conditions"].items():
            location = f"/release_scope/conditions/{condition_id}/run_binding"
            try:
                binding = scope.object(condition["run_binding"])
                run_id = binding["run_id"]
                if not isinstance(run_id, str) or not run_id.strip() or run_id not in approved["runs"]:
                    raise ValueError("identify this condition's independently approved run")
                submitted_ref = rows[condition_id]["observation"]
                if submitted_ref != binding["observation"]:
                    raise ValueError("restore this condition's independently approved observation reference")
                observation = scope.object(scope.value(submitted_ref, approved["captures"], pointer_required=True))
                if observation["run_id"] != run_id:
                    raise ValueError(f"submitted observation does not match the condition's approved run {run_id!r}")
                if condition["method"] == "exact_json":
                    verify_execution_binding(scope, approval_dir, approved, requirement, condition_id, condition, binding)
            except (OSError, RuntimeError, KeyError, TypeError, ValueError, AttributeError) as error:
                expect(False, location, f"{requirement}: {error}; recover the approved originals for this condition, "
                       "or retest only this condition and necessary triggers if they are unavailable")
