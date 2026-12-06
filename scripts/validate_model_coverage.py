"""Derive required traces from a pinned test model, then check execution evidence."""
from collections import defaultdict, deque
from itertools import product
import json
from pathlib import Path
import sys

from validate_assessment import parse_json, same_json


def require(condition, message):
    if not condition:
        raise ValueError(message)


def obj(value):
    require(isinstance(value, dict), "expected a JSON object")
    return value


def axis_rows(axis):
    names = axis["fields"]
    require(isinstance(names, list) and names and all(isinstance(name, str) and name for name in names)
            and len(names) == len(set(names)), "each product axis needs distinct input field names")
    if "integer_range" in axis:
        low, high = axis["integer_range"]
        require(len(names) == 1 and type(low) is int and type(high) is int and low <= high,
                "an integer range needs one field and ordered integer bounds")
        return names, ((value,) for value in range(low, high + 1))
    rows = axis["values"]
    require(isinstance(rows, list) and bool(rows) and all(isinstance(row, list) and len(row) == len(names) for row in rows),
            "axis values must match the declared input fields")
    return names, rows


def derive(model):
    require(type(model["schema_version"]) is int and model["schema_version"] == 1, "expected test-model schema version 1")
    require(type(model["observe_state"]) is bool, "declare whether resulting states are directly observed")
    initial = model["initial"]
    states = set(model["states"])
    require(isinstance(initial, str) and initial in states and all(isinstance(state, str) and state for state in states),
            "declare the initial state and its state domain")
    edges = obj(model["transitions"])
    outgoing = defaultdict(list)
    for name, edge in sorted(edges.items()):
        require(name and edge["from"] in states and edge["to"] in states, "transition source and destination must be declared")
        obj(edge["input"])
        require("expected" in edge, "declare the expected output of each model transition")
        outgoing[edge["from"]].append(name)
    prefix = {initial: ()}
    queue = deque([initial])
    while queue:
        current = queue.popleft()
        for name in outgoing[current]:
            destination = edges[name]["to"]
            if destination not in prefix:
                prefix[destination] = (*prefix[current], name)
                queue.append(destination)
    unreachable = sorted(states - prefix.keys())
    require(not unreachable, f"declared states have no path from the initial state: {unreachable!r}")
    items = {}

    def add(key, spec, trace):
        require(key not in items, f"duplicate derived coverage item {key}")
        items[key] = {"basis": spec["basis"], "trace": trace}

    def serial(path):
        return [{"input": edges[name]["input"], "output": edges[name]["expected"], "state": edges[name]["to"]}
                for name in path]

    rules = obj(model["rules"])
    require(rules, "declare at least one model coverage rule")
    for rule_id, spec in sorted(rules.items()):
        require(rule_id and isinstance(spec["basis"], str) and spec["basis"].strip(),
                "every coverage rule needs an approved requirements or hazard reference")
        kind = spec["kind"]
        if kind in ("transitions", "sequences"):
            length = 1 if kind == "transitions" else spec["length"]
            require(type(length) is int and length >= 1, "sequence length must be a positive integer")
            pending = [(state, ()) for state in sorted(prefix)]
            for _ in range(length):
                pending = [(edges[edge]["to"], (*path, edge)) for state, path in pending for edge in outgoing[state]]
            require(pending, f"no feasible traces for rule {rule_id}")
            for _, path in pending:
                add(rule_id + "/" + "/".join(path), spec, serial((*prefix[edges[path[0]]["from"]], *path)))
        elif kind == "product":
            axes = [axis_rows(axis) for axis in spec["axes"]]
            names = [name for fields, _ in axes for name in fields]
            fixed = obj(spec["fixed"])
            require(axes and len(set(names + list(fixed))) == len(names) + len(fixed),
                    "input product needs axes with distinct fields outside fixed inputs")
            require(spec["from"] in prefix and spec["to"] in states, "input product needs reachable source and declared destination")
            require(("expected" in spec) != ("expected_from" in spec), "declare one output rule for the input product")
            if "expected_from" in spec:
                require(spec["expected_from"] in set(names + list(fixed)), "output field must exist in the model input")
            preparation = serial(prefix[spec["from"]])
            for index, combination in enumerate(product(*(rows for _, rows in axes))):
                inputs = dict(fixed)
                inputs.update(zip(names, (value for row in combination for value in row), strict=True))
                result = inputs[spec["expected_from"]] if "expected_from" in spec else spec["expected"]
                add(f"{rule_id}/{index}", spec, [*preparation, {"input": inputs, "output": result, "state": spec["to"]}])
        else:
            raise ValueError(f"unsupported model coverage rule {kind!r}")
    return items


def check_traces(model, items, capture):
    observed = obj(capture["traces"])
    missing = sorted(items.keys() - observed.keys())
    invalid, failed = [], []
    for key in sorted(items.keys() & observed.keys()):
        frames = observed[key]
        trace = items[key]["trace"]
        if not isinstance(frames, list) or len(frames) != len(trace):
            invalid.append(key)
            continue
        if any(not isinstance(row, dict) or type(row.get("ordinal")) is not int or row["ordinal"] != index
               or type(row.get("session")) not in (int, str) or row["session"] == ""
               or not same_json(row.get("input"), step["input"])
               for index, (row, step) in enumerate(zip(frames, trace, strict=True))):
            invalid.append(key)
            continue
        if len({row["session"] for row in frames}) != 1:
            invalid.append(key)
            continue
        if any("output" not in row or not same_json(row["output"], step["output"])
               or (model["observe_state"] and row.get("state") != step["state"])
               for row, step in zip(frames, trace, strict=True)):
            failed.append(key)
    return missing, invalid, failed


if __name__ == "__main__":
    try:
        items = derive(parse_json(Path(sys.argv[1]).read_text(encoding="utf-8")))
        print(json.dumps(items, ensure_ascii=False, sort_keys=True, indent=2))
    except (OSError, IndexError, TypeError, KeyError, ValueError, AttributeError) as error:
        sys.exit(f"test model: {error}")
