#!/usr/bin/env python3
"""Preflight one exact JSON field replacement and optionally write a fresh submission copy."""

import argparse
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
from math import isfinite
import os
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile

from validate_assessment import parse_json, pointer_slot, review_path
from validate_execution_gate import authorize


def fields(value, label, expected):
    if not isinstance(value, dict):
        raise ValueError(f"{label}: expected an object")
    missing = sorted(set(expected) - value.keys())
    extra = sorted(value.keys() - set(expected))
    if missing or extra:
        raise ValueError(f"{label}: missing fields {missing}; unsupported fields {extra}")


def text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label}: expected nonempty text")
    return value


def round_trip_float(token):
    value = float(token)
    try:
        if isfinite(value) and Decimal(token) == Decimal(repr(value)):
            return value
    except InvalidOperation:
        pass
    raise ValueError(f"JSON number cannot be copied without rounding: {token}")


def snapshot_slot(root, locator, label):
    name = text(locator["file"], f"{label}.file")
    pointer = text(locator["pointer"], f"{label}.pointer")
    checksum = text(locator["sha256"], f"{label}.sha256")
    if not re.fullmatch(r"[0-9a-f]{64}", checksum):
        raise ValueError(f"{label}.sha256: expected a lowercase SHA-256 digest")
    try:
        raw = review_path(root, name).read_bytes()
        if sha256(raw).hexdigest() != checksum:
            raise ValueError("file SHA-256 does not match the approved snapshot")
        document = parse_json(raw.decode("utf-8"), parse_float=round_trip_float)
        parent, key = pointer_slot(document, pointer)
    except (OSError, RuntimeError, ValueError) as error:
        raise ValueError(f"{label} {name}#{pointer}: {error}") from error
    return document, parent, key


def output_path(root, name):
    relative = Path(text(name, "output"))
    if relative.is_absolute() or ".." in relative.parts or relative.suffix != ".json":
        raise ValueError("output: use a new .json file path relative to the submission root")
    parent = (root / relative.parent).resolve()
    if not parent.is_relative_to(root) or not parent.is_dir():
        raise ValueError("output: parent must be an existing directory within the submission root")
    path = parent / relative.name
    if path.exists() or path.is_symlink():
        raise ValueError("output: destination already exists")
    return path


def prepare(root, proposal):
    fields(proposal, "instruction", ("schema_version", "action", "target", "source", "output"))
    if type(proposal["schema_version"]) is not int or proposal["schema_version"] != 1:
        raise ValueError("schema_version: expected integer 1")
    if proposal["action"] != "replace":
        raise ValueError("action: expected replace")
    target = proposal["target"]
    source = proposal["source"]
    fields(target, "target", ("file", "pointer", "sha256", "old_value"))
    fields(source, "source", ("file", "pointer", "sha256"))
    document, parent, key = snapshot_slot(root, target, "target")
    _, evidence, evidence_key = snapshot_slot(root, source, "source")
    if json.dumps(parent[key], sort_keys=True) != json.dumps(target["old_value"], sort_keys=True):
        raise ValueError(f"target {target['file']}#{target['pointer']}: value does not match old_value")
    destination = output_path(root, proposal["output"])
    parent[key] = evidence[evidence_key]
    return destination, json.dumps(document, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def write_new(destination, content):
    with NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=destination.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(content)
            handle.close()
            os.link(temporary, destination)
        finally:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="submission root")
    parser.add_argument("instruction", help="JSON instruction path relative to the submission root")
    parser.add_argument("--apply", action="store_true", help="write the new copy after preflight")
    parser.add_argument("--execution-approval", type=Path, help="independent authorization required for --apply")
    parser.add_argument("--execution-approval-sha256", help="authorization digest from the independent channel")
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        raw = review_path(root, args.instruction).read_bytes()
        proposal = parse_json(raw.decode("utf-8"), parse_float=round_trip_float)
        destination, content = prepare(root, proposal)
        if args.apply:
            gate = authorize(root, raw, args.execution_approval, args.execution_approval_sha256, "material_copy")
            write_new(destination, content)
    except (OSError, RuntimeError, KeyError, TypeError, ValueError) as error:
        print(f"{args.instruction}: {error}", file=sys.stderr)
        return 1
    status = f"applied (execution approval {gate['approval_sha256']})" if args.apply else "ready for preflight only"
    print(f"{args.instruction}: {status} {proposal['target']['file']}#{proposal['target']['pointer']}"
          f" -> {destination.relative_to(root)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
