#!/usr/bin/env python3
"""Check the exact location of one proposed edit to a pre-freeze JSON draft."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

from validate_assessment import parse_json, pointer_value, review_path


def draft_file(root, name):
    if (not isinstance(name, str) or name != name.strip()
            or re.search(r"[\\#*\x00-\x1f\x7f]", name)
            or any(part in ("", ".", "..") for part in name.split("/"))):
        raise ValueError("/file: expected one exact relative path")
    path = root
    for component in name.split("/"):
        if not any(entry.name == component for entry in path.iterdir()):
            raise FileNotFoundError(f"no exact directory entry for {component!r}")
        path = path / component
        if path.is_symlink():
            raise ValueError(f"symbolic link alias at {component!r}")
    if not path.is_file():
        raise ValueError("expected a regular file")
    return path


def draft_json(root, name, *, parse_float=None):
    if not isinstance(name, str) or not name.endswith(".json"):
        raise ValueError("/file: expected one exact relative JSON path")
    try:
        raw = draft_file(root, name).read_bytes()
        document = parse_json(raw.decode("utf-8"), parse_float=parse_float)
    except (OSError, RuntimeError, ValueError) as error:
        raise ValueError(f"/file {name}: {error}") from error

    return document, sha256(raw).hexdigest()


def parent_object(document, pointer, name):
    try:
        parent = document if pointer == "" else pointer_value(document, pointer)
        if not isinstance(parent, dict):
            raise ValueError("parent must be an existing JSON object")
    except ValueError as error:
        raise ValueError(f"/parent_pointer in {name}: {error}") from error
    return parent


def validate_child_key(key):
    if (not isinstance(key, str) or not key or key != key.strip()
            or re.search(r"[/#*\x00-\x1f\x7f]", key)):
        raise ValueError("/child_key: expected one literal object key")


def validate_location(root, location):
    fields = {"file", "parent_pointer", "child_key", "action"}
    if not isinstance(location, dict):
        raise ValueError("location: expected one object")
    if set(location) != fields:
        raise ValueError(f"location: missing {sorted(fields - location.keys())}, "
                         f"unexpected {sorted(location.keys() - fields)}")
    name = location["file"]
    document, digest = draft_json(root, name)
    parent = parent_object(document, location["parent_pointer"], name)
    key = location["child_key"]
    validate_child_key(key)
    action = location["action"]
    if action not in ("add", "replace"):
        raise ValueError("/action: expected add or replace")
    if action == "add" and key in parent:
        raise ValueError(f"/child_key {key!r}: already exists for add")
    if action == "replace" and key not in parent:
        raise ValueError(f"/child_key {key!r}: must exist for replace")
    return {"status": "verified", "location": location, "file_sha256": digest}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="pre-freeze draft root")
    parser.add_argument("location", help="JSON file containing one location object, relative to the draft root")
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        location = parse_json(review_path(root, args.location).read_text(encoding="utf-8"))
        result = validate_location(root, location)
    except (OSError, RuntimeError, ValueError) as error:
        print(json.dumps({"status": "invalid", "reason": str(error)}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
