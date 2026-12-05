"""Check NASA coverage evidence and FAA reapproval without a behavior trigger."""

from collections import Counter
from datetime import datetime
from hashlib import sha256
from itertools import product
import json
import re

from validate_assessment import parse_json, review_path, same_json


def require(condition, message):
    if not condition:
        raise ValueError(message)


def time(value):
    require(isinstance(value, str), "record an actual execution or approval time")
    parsed = datetime.fromisoformat(value)
    require(parsed.utcoffset() is not None, "record timestamps with UTC offsets")
    return parsed


def json_digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def supplies_reference(reference, sources):
    return any(reference == source or ("#/" in source and reference.startswith(source + "/")) for source in sources
               if isinstance(source, str))


def verify_llvm_vectors(report, conditions, observations, submitted):
    require(report.count("Executed MC/DC Test Vectors:") == 1 and
            re.findall(r"MC/DC Coverage for Decision: ([\d.]+)%", report) == ["100.00"],
            "supply the original LLVM vector table for one fully covered decision")
    ordered = [f"C{index}" for index in range(1, len(conditions) + 1)]
    require(bool(ordered) and set(ordered) == conditions.keys(), "freeze the source-backed C1..Cn input correspondence")
    positions = {}
    for key in ordered:
        model = conditions[key]
        require(isinstance(model, dict) and type(model.get("input")) is int and model["input"] >= 0 and
                type(model.get("inverted")) is bool, "supply each condition's input index and whether it is inverted")
        positions[key] = model["input"]
    require(len(set(positions.values())) == len(positions), "condition input indices must be distinct")

    raw = {}
    for observation in observations:
        bits, value = observation["inputs"], observation["value"]
        require(isinstance(bits, list) and max(positions.values()) < len(bits) and all(bit in ("0", "1") for bit in bits) and
                type(value) is int and value in (0, 1) and observation["stdout"].strip() == str(value),
                "provide raw binary inputs and consistent raw decision output")
        vector = "".join(bits)
        require(vector not in raw, "raw input rows must be unique")
        raw[vector] = value

    table = report.split("Executed MC/DC Test Vectors:", 1)[1]
    rows = {}
    for identifier, columns, result in re.findall(r"\|\s*(\d+)\s+\{\s*([FT-](?:\s*,\s*[FT-])*)\s*=\s*([FT])\s*\}", table):
        labels = re.findall(r"[FT-]", columns)
        require(identifier not in rows and len(labels) == len(ordered), "invalid native vector table")
        rows[identifier] = (labels, int(result == "T"))
    require(bool(raw) and bool(rows), "provide raw observations and native vector rows")

    mapped = {}
    for identifier, (labels, result) in rows.items():
        mapped[identifier] = sorted(bits for bits, value in raw.items() if value == result and all(
            label == "-" or (int(bits[positions[key]]) ^ conditions[key]["inverted"]) == int(label == "T")
            for key, label in zip(ordered, labels, strict=True)))
    covered_inputs = [bits for vectors in mapped.values() for bits in vectors]
    require(all(mapped.values()) and sorted(covered_inputs) == sorted(raw),
            "raw observations do not match the native table uniquely")
    require(isinstance(submitted, dict) and submitted.keys() == mapped.keys() and all(
        isinstance(submitted[key], list) and all(isinstance(bits, str) for bits in submitted[key]) and
        sorted(submitted[key]) == vectors for key, vectors in mapped.items()),
        "submitted vector ID mapping disagrees with the raw table and actual inputs")

    witnessed = set()
    for condition, left, right in re.findall(r"(C\d+)-Pair: covered: \((\d+),(\d+)\)", table):
        require(condition in positions and left in rows and right in rows, "native pair references an unknown condition or vector")
        focus = positions[condition]
        if rows[left][1] != rows[right][1] and any(
            [index for index, (a, b) in enumerate(zip(first, second, strict=True)) if a != b] == [focus]
            for first, second in product(mapped[left], mapped[right])
        ):
            witnessed.add(condition)
    require(witnessed == conditions.keys(), "no independent input witness for every approved condition")


class AssuranceRetest:
    def __init__(self, validator, sources, candidate):
        self.v = validator
        self.sources = sources
        self.candidate = candidate

    def local(self, reference):
        require(isinstance(reference, str) and bool(reference.strip()), "supply a local evidence reference")
        if "#" in reference:
            return self.v.local_json_snapshot(reference)
        raw = review_path(self.v.root, reference).read_bytes()
        return parse_json(raw.decode("utf-8")), sha256(raw).hexdigest()

    def entry(self, item, where, initial, historical, method, closed):
        try:
            require(item.get("method") == method, f"select the configured closure method {method}")
            plan, _ = self.local(item.get("plan"))
            require(isinstance(plan, dict) and item["plan"] in self.sources and plan.get("finding_id") == initial["id"] and
                    plan.get("candidate") == self.candidate and isinstance(self.candidate, str) and bool(self.candidate) and
                    isinstance(plan.get("target"), str) and bool(plan["target"].strip()),
                    "use the approved plan for the initial finding, candidate and target in scope_review.sources")
        except (OSError, RuntimeError, TypeError, ValueError) as error:
            self.v.expect(False, f"{where}/plan", str(error))
            return
        if not closed:
            return
        if method == "nasa_mcdc":
            self.nasa(item.get("coverage"), plan, initial, f"{where}/coverage")
        else:
            self.faa(item.get("campaign"), plan, initial, historical, f"{where}/campaign")

    def nasa(self, evidence, plan, initial, path):
        evidence = self.v.obj(evidence, path)
        try:
            require(plan["initial_summary"] in initial["evidence"], "reference the coverage summary from the initial finding")
            summary, _ = self.local(plan["initial_summary"])
            require(summary.get("component") == plan["component"] and
                    (summary.get("has_original_vector_table") is False or summary.get("has_number_mapping") is False),
                    "identify the original component's vector or mapping gap")
            require(evidence.get("receipt") == plan["receipt"], "use the approved complete run receipt for this coverage closure")
            receipt, digest = self.local(evidence.get("receipt"))
            require(receipt.get("candidate") == self.candidate,
                    "coverage receipt must bind to the current reviewed candidate")
            require(digest == plan["receipt_sha256"] and receipt.get("complete_for_submitted_campaign") is True and
                    receipt.get("target") == plan["target"] and receipt.get("component") == plan["component"],
                    "coverage must be bound to the pinned complete campaign, component and target")
            time(receipt.get("started_at"))
            require(sorted(summary["observed_inputs"]) == sorted("".join(row["inputs"]) for row in receipt["runs"]),
                    "complete receipt must match the inputs in the original coverage summary")
            self.v.reference(plan.get("condition_source"), f"{path}/condition_source")
        except (AttributeError, KeyError, OSError, RuntimeError, TypeError, ValueError) as error:
            self.v.expect(False, f"{path}/receipt", str(error))
            return
        try:
            report = review_path(self.v.root, self.v.text(evidence.get("table"), f"{path}/table")).read_bytes()
            require(sha256(report).hexdigest() == receipt.get("report_sha256"),
                    "original vector table bytes must match the complete run's LLVM report digest")
        except (OSError, RuntimeError, ValueError) as error:
            self.v.expect(False, f"{path}/table", str(error))
            return
        try:
            mapping, _ = self.local(evidence.get("mapping"))
            require(mapping.get("receipt") == evidence["receipt"] and mapping.get("receipt_sha256") == digest and
                    mapping.get("report_sha256") == receipt["report_sha256"],
                    "vector mapping must reference the same complete run and original report bytes")
            verify_llvm_vectors(report.decode("utf-8"), plan["conditions"], receipt["runs"], mapping.get("vectors"))
        except (AttributeError, KeyError, OSError, RuntimeError, TypeError, ValueError) as error:
            self.v.expect(False, f"{path}/mapping", str(error))

    def faa(self, evidence, plan, initial, historical, path):
        evidence = self.v.obj(evidence, path)
        try:
            require(plan["initial_plan"] in initial["evidence"] and plan["initial_run"] + "#/started_at" in initial["evidence"],
                    "reference the initial preserved plan and execution receipt from the finding")
            previous, _ = self.local(plan["initial_plan"])
            original, _ = self.local(plan["initial_run"])
            require(previous["started_at"] == original["started_at"] and time(previous["approved_at"]) > time(previous["frozen_at"]) and
                    previous["author"] == plan["author"] and original["candidate"] == historical["scope"]["candidate"] and
                    previous["target"] == original["target"] == plan["target"], "preserve the original late approval and affected execution")
            affected = plan["affected"]
            require(isinstance(affected, dict) and bool(affected), "freeze the affected retest cases and their expectations")
            prior_inputs = Counter(json_digest(row["inputs"]) for row in original["runs"])
            planned_inputs = Counter(json_digest(case["inputs"]) for case in affected.values())
            require(bool(prior_inputs) and prior_inputs <= planned_inputs,
                    "the approved retest plan must include all cases in the original affected run")
            authority, _ = self.local(plan["roles"])
            require(supplies_reference(plan["roles"], initial["evidence"]) and
                    authority["author"] == plan["author"] and authority["target"] == plan["target"] and
                    isinstance(authority["authorized_verifiers"], list), "reference the affected project's original authorized verifier list")
        except (AttributeError, KeyError, OSError, RuntimeError, TypeError, ValueError) as error:
            self.v.expect(False, f"{path}/plan", str(error))
            return
        try:
            approval, _ = self.local(evidence.get("approval"))
            freeze, _ = self.local(evidence.get("freeze"))
            execution, _ = self.local(evidence.get("execution"))
            require(time(original["started_at"]) < time(approval["at"]) < time(freeze["at"]) < time(execution["started_at"]),
                    "approve, then freeze, then execute a new run; retrospective approval cannot repair the original run")
            require(freeze.get("approval_sha256") == json_digest(approval) and execution.get("freeze_sha256") == json_digest(freeze),
                    "bind the new execution to the frozen plan and that plan to its preceding approval digest")
            require(approval.get("tests") == {key: case["expected"] for key, case in affected.items()},
                    "approval must cover the entire affected case set and expected results")
            operator = execution.get("reviewer")
            require(isinstance(operator, str) and operator in authority["authorized_verifiers"] and operator != plan["author"] and
                    all(item.get("author") == plan["author"] and item.get("reviewer") == operator and
                        item.get("candidate") == self.candidate and item.get("target") == plan["target"] for item in (approval, execution)),
                    "approval and execution must bind the reviewed candidate and target to an authorized non-author verifier")
            artifact = review_path(self.v.root, plan["artifact"])
            require(execution.get("command") == plan["artifact"] and sha256(artifact.read_bytes()).hexdigest() == self.candidate,
                    "actual executable must match the approved candidate bytes")
        except (AttributeError, KeyError, OSError, RuntimeError, TypeError, ValueError) as error:
            self.v.expect(False, f"{path}/execution", str(error))
            return
        observations = execution.get("observations")
        if not isinstance(observations, dict) or observations.keys() != affected.keys():
            missing = sorted(affected.keys() - (observations.keys() if isinstance(observations, dict) else set()))
            self.v.expect(False, f"{path}/execution/observations",
                          f"cover the approved affected case set exactly; missing: {', '.join(missing)}")
            return
        for key, expected in affected.items():
            try:
                row = observations[key]
                require(same_json(row["inputs"], expected["inputs"]) and same_json(row["stdout"], expected["expected"]) and
                        type(row["returncode"]) is int and row["returncode"] == 0 and
                        time(execution["started_at"]) <= time(row["started_at"]) <= time(row["finished_at"]),
                        "provide the approved inputs and passing raw result from this new execution")
            except (AttributeError, KeyError, TypeError, ValueError) as error:
                self.v.expect(False, f"{path}/execution/observations/{key}", str(error))
