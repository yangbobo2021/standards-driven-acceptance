"""Reconcile actual version sources and submission claims with independent approval."""

from decimal import Decimal
import re

from validate_assessment import pointer_value
from validate_prefreeze_repair import draft_json


def text(value):
    return isinstance(value, str) and bool(value.strip())


def location(reference):
    if text(reference):
        name, separator, pointer = reference.partition("#")
        if name and separator and pointer.startswith("/"):
            return name, pointer
    raise ValueError("scope references must use a file and exact JSON Pointer")


def references(values):
    if not isinstance(values, list) or not values or not all(text(ref) for ref in values):
        raise ValueError("provide one or more scope references")
    if len(set(values)) != len(values):
        raise ValueError("scope references must be unique within each list")
    return {location(ref)[0] for ref in values}


def validate_scope_contract(scope):
    fields = {"standard_version", "version_authority", "sources", "version_refs", "claims"}
    if not isinstance(scope, dict) or set(scope) != fields:
        raise ValueError("scope approval must specify standard_version, version_authority, sources, version_refs and claims")
    if not text(scope["standard_version"]) or not text(scope["version_authority"]):
        raise ValueError("identify the approved standard version and who can confirm its applicability")
    sources, claims = scope["sources"], scope["claims"]
    if (not isinstance(sources, dict) or not sources
            or not all(text(checksum) and re.fullmatch(r"[0-9a-f]{64}", checksum) for checksum in sources.values())):
        raise ValueError("scope sources must map authoritative file names to lowercase SHA-256 digests")
    used = references(scope["version_refs"])
    if not isinstance(claims, list) or not claims:
        raise ValueError("scope approval must identify each submitted claim and its approved wording")
    claim_refs = set()
    for item in claims:
        if (not isinstance(item, dict) or set(item) != {"reference", "approved_text", "approval_basis"}
                or not text(item["approved_text"])):
            raise ValueError("a scope claim must specify a reference, approved_text and approval_basis")
        location(item["reference"])
        if item["reference"] in claim_refs:
            raise ValueError("each submitted claim reference must be unique")
        claim_refs.add(item["reference"])
        used.update(references(item["approval_basis"]))
    if used != set(sources):
        raise ValueError("scope source digests must cover the authoritative version and claim approval references")


def check_scope(root, scope):
    issues, snapshots = [], {}
    blocked_files = set()
    blocked_refs = set()

    def snapshot(file):
        if file not in snapshots:
            snapshots[file] = draft_json(root, file, parse_float=Decimal)
        return snapshots[file]

    def source_error(ref, error):
        file, pointer = location(ref)
        issues.append({"code": "unverified_scope_source", "file": file, "pointer": pointer,
                       "reason": str(error), "repair": [{"action": "restore_approved_source_or_reapprove", "reference": ref}]})

    def inspect(ref, *, require_text=False):
        file, pointer = location(ref)
        if file in blocked_files or ref in blocked_refs:
            return None, False
        try:
            document, digest = snapshot(file)
            if file in scope["sources"] and digest != scope["sources"][file]:
                raise ValueError("bytes differ from the independently approved source")
        except (OSError, RuntimeError, ValueError) as error:
            blocked_files.add(file)
            source_error(ref, error)
            return None, False
        try:
            value = pointer_value(document, pointer)
            if require_text and not text(value):
                raise ValueError("expected a nonempty text value at the registered field")
            return value, True
        except ValueError as error:
            blocked_refs.add(ref)
            source_error(ref, error)
            return None, False

    versions = {}
    for ref in scope["version_refs"]:
        value, verified = inspect(ref, require_text=True)
        if verified:
            versions[ref] = value
    expected_version = scope["standard_version"]
    if len(versions) == len(scope["version_refs"]) and any(value != expected_version for value in versions.values()):
        ref = next(ref for ref, value in versions.items() if value != expected_version)
        file, pointer = location(ref)
        issues.append({"code": "standard_version_conflict", "file": file, "pointer": pointer,
                       "reason": "applicable version sources must agree with the independently approved version",
                       "approved_version": expected_version, "observed_versions": versions,
                       "repair": [{"action": "confirm_effective_version", "authority": scope["version_authority"],
                                   "references": list(versions),
                                   "required": "obtain the effective version decision, reconcile its sources and renew the scope approval"}]})

    for claim in scope["claims"]:
        basis_results = [inspect(ref) for ref in claim["approval_basis"]]
        actual, verified = inspect(claim["reference"], require_text=True)
        if verified and all(ok for _, ok in basis_results) and actual != claim["approved_text"]:
            file, pointer = location(claim["reference"])
            issues.append({"code": "claim_outside_approval", "file": file, "pointer": pointer,
                           "reason": "the submitted claim differs from the wording independently approved for this scope",
                           "actual": actual, "approval_basis": claim["approval_basis"],
                           "repair": [{"action": "replace", "file": file, "pointer": pointer,
                                       "value": claim["approved_text"]}],
                           "alternative": "for a wider claim, approve every additional applicable obligation and obtain its evidence first"})

    return issues, {file: saved[1] for file, saved in snapshots.items()}
