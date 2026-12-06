"""Check a multi-file candidate against a condition's approved data exception."""
from pathlib import PurePosixPath
import re

from validate_assessment import parse_json, same_json
from verify_deployment_snapshot import checked_manifest, deployment_files


RECEIPT_TEMPLATE_INVENTORY = "booking_template_inventory_v1"
RECEIPT_TEMPLATE = "receipt.json"


def candidate_bundle(scope, captures, name, candidate):
    if captures.get(name) != candidate:
        raise ValueError("independently pin this complete file manifest to its candidate SHA-256")
    raw = scope.checked_file(name, candidate)
    manifest = scope.object(parse_json(raw.decode("utf-8")))
    if type(manifest.get("version")) is not int or manifest["version"] != 1:
        raise ValueError("provide the original version 1 candidate file manifest")
    files = scope.object(manifest["files"])
    checked_manifest({"artifacts": files, "configurations": {}})
    site = PurePosixPath(name).parent / "site"
    root = scope.root / site
    if not root.is_dir() or root.resolve() != root:
        raise ValueError(f"restore the original regular-file candidate tree: {site}")
    actual = {name for name, _ in deployment_files(root)}
    missing, extra = sorted(files.keys() - actual), sorted(actual - files.keys())
    if missing or extra:
        raise ValueError(f"candidate tree {site} differs from its pinned manifest; missing={missing}, extra={extra}")
    for relative, checksum in files.items():
        path = (site / relative).as_posix()
        if captures.get(path) != checksum:
            raise ValueError(f"independently pin the original candidate file: {path}")
        scope.checked_file(path, checksum)
    return site, files


def validate_bundle_reuse(scope, captures, impact, source, target):
    dependency = impact.get("dependency_file")
    if not isinstance(dependency, str) or dependency not in captures:
        raise ValueError("restore the independently approved complete dependency list for this condition")
    try:
        raw = scope.checked_file(dependency, captures[dependency])
    except (OSError, ValueError) as error:
        raise ValueError(f"restore the independently approved complete dependency list at {dependency}: {error}") from error
    dependencies = scope.object(parse_json(raw.decode("utf-8")))
    if (type(dependencies.get("version")) is not int or dependencies["version"] != 1
            or dependencies.get("data_only_file") != RECEIPT_TEMPLATE):
        raise ValueError("provide the version 1 dependency list with the approved receipt data exception")
    paths = dependencies.get("keyboard_files")
    if (not isinstance(paths, list) or any(not isinstance(path, str) for path in paths)
            or len(set(paths)) != len(paths)):
        raise ValueError("enumerate unique keyboard dependency paths in the approved list")
    old_site, previous = candidate_bundle(scope, captures, impact["previous_manifest"], source)
    new_site, current = candidate_bundle(scope, captures, impact["current_manifest"], target)
    if previous.keys() != current.keys() or RECEIPT_TEMPLATE not in previous:
        raise ValueError("candidate file sets differ or the template is missing; review the file set before reusing this condition")
    expected = previous.keys() - {RECEIPT_TEMPLATE}
    missing, extra = sorted(expected - set(paths)), sorted(set(paths) - expected)
    if missing or extra:
        raise ValueError(f"dependency list differs from the complete candidate file inventory; missing={missing}, extra={extra}")
    changed = sorted(path for path in paths if previous[path] != current[path])
    if changed:
        raise ValueError(f"keyboard dependencies changed: {', '.join(changed)}; retest the keyboard condition")
    for site, files in ((old_site, previous), (new_site, current)):
        original = scope.checked_file((site / RECEIPT_TEMPLATE).as_posix(), files[RECEIPT_TEMPLATE])
        data = scope.object(parse_json(original.decode("utf-8")))
        prefix = data.get("prefix")
        if set(data) != {"prefix"} or not isinstance(prefix, str) or not re.fullmatch(r"[A-Za-z0-9 :._-]{0,40}", prefix):
            raise ValueError("the exempt receipt template must be data containing only the bounded text prefix")
    return {"verified_files": current, "dependency_sha256": captures[dependency]}


def check_bundle_contract(reuse, policy, deployment):
    expected = {"method": RECEIPT_TEMPLATE_INVENTORY, "dependency_sha256": reuse["dependency_sha256"],
                "receipt_template": RECEIPT_TEMPLATE}
    if not same_json(policy, expected):
        raise ValueError("the independent quality contract must pin this condition's verified dependency list and receipt data exception")
    if (not same_json(deployment["artifacts"], reuse["verified_files"]) or deployment["configurations"] != {}
            or deployment.get("executables", []) != []):
        raise ValueError("the independent launch contract must bind the complete verified candidate file set")
