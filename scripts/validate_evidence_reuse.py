"""Verify the independently approved boundary for reusing one old execution."""
import re

from validate_assessment import same_json
from validate_bundle_reuse import RECEIPT_TEMPLATE_INVENTORY, check_bundle_contract, validate_bundle_reuse


DOWNLOAD_PREFIX = "static_html_download_prefix_v1"
KEYBOARD_OBSERVATION = {"method": "raw_json_equal", "source": "browser_keyboard_trace"}
KEYBOARD_POINTERS = {"/pages", "/focus_before"}
DOWNLOAD_HELPER = re.compile(
    rb'^function downloadReceipt\(id\) \{\n'
    rb'  const link = document\.createElement\("a"\);\n'
    rb'  link\.download = "[A-Za-z0-9._-]+";\n'
    rb'  link\.href = "data:text/plain," \+ encodeURIComponent\((?P<prefix>"[A-Za-z0-9 :._-]{1,40}" \+ )?id\);\n'
    rb'  link\.click\(\);\n'
    rb'\}$',
    re.MULTILINE,
)


def without_download_prefix(raw):
    helpers = list(DOWNLOAD_HELPER.finditer(raw))
    if len(helpers) != 1:
        raise ValueError("identify the single supported static download helper in each candidate")
    helper = helpers[0]
    if helper["prefix"] is None:
        return raw
    begin, end = helper.span("prefix")
    return raw[:begin] + raw[end:]


def validate_reuse(scope, approval, condition, key, requirement, review_evidence):
    binding = scope.object(condition.get("run_binding", {}))
    if "reuse" not in binding:
        return
    request = scope.object(binding["reuse"])
    method, source, reference = (request.get(field) for field in ("method", "source_candidate", "impact"))
    if method not in (DOWNLOAD_PREFIX, RECEIPT_TEMPLATE_INVENTORY):
        raise ValueError("use a supported cross-candidate impact verification method or retest this condition")
    if (condition["method"] != "exact_json" or not same_json(condition.get("observation"), KEYBOARD_OBSERVATION)
            or set(scope.object(condition["expected"])) != KEYBOARD_POINTERS):
        raise ValueError("this reuse method requires direct keyboard page and focus observations")
    target = approval["scope"]
    if not isinstance(source, str) or not re.fullmatch(r"[0-9a-f]{64}", source) or source == target["candidate"]:
        raise ValueError("identify the different source candidate by its original SHA-256")
    if not isinstance(reference, str) or reference not in review_evidence:
        raise ValueError("index the condition's independently approved change-impact evidence in the formal check")
    captures = approval["captures"]
    impact = scope.object(scope.value(reference, captures, pointer_required=True))
    expected = {"id": key, "requirement": requirement, "state": condition["state"], "method": method,
                "source_candidate": source, "target_candidate": target["candidate"],
                "environment": target["environment"], "original": binding["original"], "run_id": binding["run_id"],
                "reviewer": approval["independent_reviewer"]}
    if any(field not in impact or not same_json(impact[field], value) for field, value in expected.items()):
        raise ValueError("impact evidence must match the independent reviewer, condition, original run, both candidates and environment")
    if method == RECEIPT_TEMPLATE_INVENTORY:
        return {**request, **validate_bundle_reuse(scope, captures, impact, source, target["candidate"])}
    old_path, new_path = impact.get("previous_artifact"), impact.get("current_artifact")
    if captures.get(old_path) != source or captures.get(new_path) != target["candidate"]:
        raise ValueError("independently pin both impact artifacts to their actual candidate SHA-256, or retest this condition")
    previous = scope.checked_file(old_path, source)
    current = scope.checked_file(new_path, target["candidate"])
    if without_download_prefix(previous) != without_download_prefix(current):
        raise ValueError("actual candidate bytes changed outside the allowed download text prefix; retest this condition on the new candidate")
    return request


def check_contract_reuse(scope, key, rule, deployment, target):
    reuse = scope.reuse.get(key)
    if reuse is None:
        return
    policy = scope.object(rule.get("cross_candidate_reuse", {}))
    if policy.get("method") != reuse["method"]:
        raise ValueError("the independent quality contract must allow this condition's cross-candidate reuse method")
    if rule["method"] != "raw_json_equal" or rule.get("source") != KEYBOARD_OBSERVATION["source"]:
        raise ValueError("cross-candidate reuse must preserve the independent keyboard observation method")
    if reuse["method"] == RECEIPT_TEMPLATE_INVENTORY:
        check_bundle_contract(reuse, policy, deployment)
        return
    artifact = policy["artifact"]
    if (not isinstance(artifact, str) or not artifact.lower().endswith(".html")
            or deployment["artifacts"] != {artifact: target["candidate"]} or deployment["configurations"] != {}):
        raise ValueError("the approved reuse must bind the complete single-HTML deployment to the current candidate")
