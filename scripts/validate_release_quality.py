"""Check an independent quality contract and recompute its approved raw measurements."""
from hashlib import sha256
from pathlib import Path
import re

from validate_assessment import parse_json, pointer_value, same_json
from validate_evidence_reuse import check_contract_reuse


class QualityContract:
    def __init__(self, release_scope):
        self.scope = release_scope
        self.expect = release_scope.validator.expect

    def validate(self, record, approved, path, pinned_digest, approval_path, approval_digest):
        label = "/release_quality"
        try:
            if path is None or pinned_digest is None:
                raise ValueError("provide --quality-contract and --quality-contract-sha256 from the independent contract channel")
            contract_file = path.resolve()
            if contract_file.is_relative_to(self.scope.root):
                raise ValueError("the independent quality contract must be outside the submission root")
            if contract_file == approval_path.resolve() or pinned_digest == approval_digest:
                raise ValueError("the quality contract must be separate from the release approval")
            raw = contract_file.read_bytes()
            if sha256(raw).hexdigest() != pinned_digest:
                raise ValueError("quality contract digest differs from --quality-contract-sha256")
            contract = self.scope.object(parse_json(raw.decode("utf-8")))
            if type(contract["schema_version"]) is not int or contract["schema_version"] != 1:
                raise ValueError("expected quality contract schema_version 1")
            self.scope.validator.text(contract.get("contract_ref"), f"{label}/contract_ref")
            if not same_json(contract["scope"], record["scope"]) or contract["profile"] != record["profile"]:
                raise ValueError("quality contract scope and profile must match the approved release")
            conditions = self.scope.object(contract["conditions"])
            all_approved = {
                key: (requirement, condition)
                for requirement, obligation in approved["obligations"].items()
                for key, condition in obligation["conditions"].items()
            }
            missing = sorted(all_approved.keys() - conditions.keys())
            extra = sorted(conditions.keys() - all_approved.keys())
            if missing or extra:
                raise ValueError(f"contract must cover the approved condition set; missing={missing!r}, unapproved={extra!r}")
            approved_models = self.scope.object(approved.get("coverage_models", {}))
            contracted_models = {key for key, rule in conditions.items() if rule.get("method") == "model_traces"}
            if approved_models.keys() != contracted_models:
                raise ValueError("approved model coverage conditions must use model_traces in the independent contract")
            rows = {row["id"]: row for row in record["release_scope"]["conditions"]}
            observations = {key: row["observation"] for key, row in rows.items()}
            review_evidence = {check["requirement"]: check["evidence"] for check in record["checks"]}
            from validate_assurance_level import AssuranceLevel

            AssuranceLevel(self.scope).validate(record, approved, contract, all_approved, observations)
            evidence_refs = self.scope.object(approved.get("quality_evidence", {}))
            for key in sorted(evidence_refs.keys() - conditions.keys()):
                self.expect(False, f"{label}/conditions/{key}", "raw quality evidence references an unknown condition")
            for key, rule in conditions.items():
                requirement, condition = all_approved[key]
                self.check(key, rule, requirement, condition, rows[key], evidence_refs, approved,
                           review_evidence.get(requirement, []), contract["deployment"])
            return self.scope.object(contract["deployment"])
        except (OSError, RuntimeError, KeyError, TypeError, ValueError, AttributeError) as error:
            self.expect(False, label, str(error))
            return None

    def check(self, key, rule, requirement, condition, row, evidence_refs, approved, review_evidence, deployment):
        label = f"/release_quality/conditions/{key}"
        try:
            rule = self.scope.object(rule)
            if rule["requirement"] != requirement or not same_json(rule["state"], condition["state"]):
                raise ValueError("condition requirement and full state must match the independent contract")
            check_contract_reuse(self.scope, key, rule, deployment, approved["scope"])
            method = rule["method"]
            source = None
            if method == "artifact_sha256":
                source = "file_bytes"
            elif method == "raw_json_equal":
                source = rule["source"]
                if not isinstance(source, str) or not source.strip():
                    raise ValueError("raw JSON comparisons require a named observation source")
            elif method == "nearest_rank_p95_http" and "load" in rule:
                source = "http_request_timing"
            if source is not None:
                descriptor = {"method": method, "source": source}
                frozen = approved["frozen_plan"]
                plan = self.scope.object(self.scope.value(row["plan"], {frozen["file"]: frozen["sha256"]},
                                                          pointer_required=True))
                if any(not same_json(item.get("observation"), descriptor) for item in (condition, plan)):
                    raise ValueError("the approval and frozen plan must specify the independent observation method and source")
            elif "observation" in condition:
                raise ValueError("the quality contract must preserve the approved observation method and source")
            if method == "reviewed_evidence":
                if condition["method"] != method or rule["criterion"] != condition["criterion"] or key in evidence_refs:
                    raise ValueError("qualitative evidence review must use the independent criterion and approved original evidence")
                return
            if method not in ("nearest_rank_p95_http", "json_fields_equal", "model_traces", "artifact_sha256", "raw_json_equal"):
                raise ValueError(f"unsupported quality recomputation method {method!r}")
            if condition["method"] != "exact_json":
                raise ValueError("a recomputable quality criterion requires a direct assertion")
            reference = evidence_refs.get(key)
            if not reference:
                raise ValueError("missing independently bound raw quality evidence")
            capture = self.scope.object(self.scope.value(reference, approved["captures"], pointer_required=True))
            observation = row["observation"]
            receipt = self.scope.object(self.scope.value(observation, approved["captures"], pointer_required=True))
            binding = {"id": key, "requirement": requirement, "state": condition["state"], "run_id": receipt["run_id"],
                       "candidate": self.scope.evidence_candidate(key, approved["scope"]),
                       "environment": approved["scope"]["environment"]}
            if any(name not in capture or not same_json(capture[name], value) for name, value in binding.items()):
                raise ValueError("raw quality evidence must match the condition, candidate, environment and same approved run")
            if source is not None:
                if (capture.get("source") != source or reference not in review_evidence
                        or reference.partition("#")[0] == observation.partition("#")[0]):
                    raise ValueError("the check must index a separate approved raw original from the required observation source")
            if method == "nearest_rank_p95_http":
                self.latency(rule, condition["expected"], capture, label)
            elif method == "model_traces":
                self.model_traces(rule, condition["expected"], capture, approved, key, label)
            elif method == "artifact_sha256":
                self.artifact(rule, condition["expected"], capture, approved["captures"], review_evidence, label)
            elif method == "raw_json_equal":
                self.raw_json(rule, condition["expected"], capture, label)
            else:
                self.fields(rule, condition["expected"], capture, label)
        except (OSError, RuntimeError, IndexError, KeyError, TypeError, ValueError, AttributeError) as error:
            self.expect(False, label, str(error))

    def model_traces(self, rule, expected, capture, approved, key, label):
        from validate_model_coverage import check_traces, derive

        if not same_json(expected, {"coverage_complete": True, "assertions_pass": True}):
            raise ValueError("the frozen assertion must require complete model coverage and passing outputs")
        model = self.scope.object(rule["model"])
        if not same_json(model, approved["coverage_models"][key]):
            raise ValueError("independent quality contract must bind the approved model file and digest")
        sources = approved["sources"]
        name = model["file"]
        if sources.get(name) != model["sha256"]:
            raise ValueError("model must be a pinned approved source")
        parsed = self.scope.object(self.scope.value(name, sources))
        for spec in self.scope.object(parsed["rules"]).values():
            reference = spec["basis"]
            source = reference.partition("#")[0]
            self.scope.checked_file(source, sources[source])
            self.scope.validator.reference(reference, f"{label}/model/basis")
        missing, invalid, failed = check_traces(parsed, derive(parsed), capture)
        for field, keys in (("missing", missing), ("invalid", invalid), ("failed", failed)):
            if keys:
                self.expect(False, f"{label}/coverage/{field}", f"{len(keys)} derived items: {keys[:8]!r}")

    def latency(self, rule, expected, capture, label):
        count, ceiling, status = rule["sample_count"], rule["max_p95_ms"], rule["http_status"]
        if type(count) is not int or count < 1 or type(ceiling) is not int or ceiling < 1:
            raise ValueError("latency contract needs a positive integer sample_count and max_p95_ms")
        if type(status) is not int or not 100 <= status <= 599:
            raise ValueError("latency contract needs a valid integer HTTP status")
        expected = self.scope.object(expected)
        approved_ceiling = expected.get("max_p95_ms")
        acceptable = type(approved_ceiling) is int and 0 < approved_ceiling <= ceiling
        self.expect(acceptable and expected.get("within_budget") is True and expected.get("all_http_succeeded") is True,
                    f"{label}/assertion", f"approved latency assertion must enforce p95 <= {ceiling} ms and all HTTP statuses")
        samples = capture.get("samples")
        if not isinstance(samples, list) or len(samples) != count:
            raise ValueError(f"raw latency evidence needs exactly {count} samples")
        elapsed = []
        for index, sample in enumerate(samples):
            sample = self.scope.object(sample)
            duration = sample["elapsed_ns"]
            if type(duration) is not int or duration < 0 or type(sample["status"]) is not int:
                raise ValueError(f"invalid raw latency sample {index}")
            elapsed.append(duration)
        self.expect(all(sample["status"] == status for sample in samples), f"{label}/http_status",
                    f"raw samples must all return HTTP {status}")
        p95 = sorted(elapsed)[(95 * count + 99) // 100 - 1]
        budget = approved_ceiling if acceptable else ceiling
        self.expect(p95 <= budget * 1_000_000, f"{label}/p95",
                    f"recomputed p95 {p95 / 1_000_000:.3f} ms exceeds {budget} ms")
        if "load" in rule:
            self.workload(rule["load"], expected, capture, samples, label)

    def workload(self, required, expected, capture, samples, label):
        required = self.scope.object(required)
        workers, minimum = required["workers"], required["min_concurrency"]
        configuration = self.scope.object(required["configuration"])
        if type(workers) is not int or type(minimum) is not int or not 1 <= minimum <= workers or not configuration:
            raise ValueError("load requires positive workers and min_concurrency, and a nonempty effective configuration")
        if not same_json(expected.get("load"), required):
            raise ValueError("the frozen latency assertion must include the approved load and configuration")
        if not same_json(capture.get("workload"), {"workers": workers, "configuration": configuration}):
            raise ValueError("raw workload must use the approved workers and effective configuration")
        events = []
        for sample in samples:
            start, end = sample["start_ns"], sample["end_ns"]
            if type(start) is not int or type(end) is not int or start < 0 or not start < end:
                raise ValueError("raw workload requires a positive interval in one clock domain for each request")
            if end - start != sample["elapsed_ns"]:
                raise ValueError("raw request interval does not agree with its recorded duration")
            events.extend(((start, 1), (end, -1)))
        active = peak = 0
        for _, change in sorted(events):
            active += change
            peak = max(peak, active)
        self.expect(minimum <= peak <= workers, f"{label}/concurrency",
                    f"recomputed concurrent requests {peak}, approved range {minimum}..{workers}")

    def artifact(self, rule, expected, capture, files, review_evidence, label):
        name, checksum = rule["filename"], rule["sha256"]
        if not isinstance(name, str) or not name.strip() or "/" in name or "\\" in name or name in (".", ".."):
            raise ValueError("the artifact contract requires one exact filename")
        if not isinstance(checksum, str) or not re.fullmatch(r"[0-9a-f]{64}", checksum):
            raise ValueError("the artifact contract requires a lowercase SHA-256 digest")
        if not same_json(expected, {"filename": name, "sha256": checksum}):
            raise ValueError("the frozen assertion must require the approved filename and byte digest")
        reference = capture.get("artifact")
        if not isinstance(reference, str) or reference not in review_evidence or Path(reference).name != name:
            raise ValueError("index the original produced artifact with the exact approved filename in the check evidence")
        if reference not in files:
            raise ValueError("the produced artifact must be independently pinned in captures")
        raw = self.scope.checked_file(reference, files[reference])
        self.expect(sha256(raw).hexdigest() == checksum, f"{label}/artifact",
                    "produced artifact bytes differ from the approved assertion")

    def raw_json(self, rule, expected, capture, label):
        fields = self.scope.object(rule["pointers"])
        if not fields or not same_json(expected, fields):
            raise ValueError("the frozen assertion must specify all independently approved raw pointers and values")
        if "data" not in capture:
            raise ValueError("provide the original observations under data, at the frozen raw pointers")
        raw = capture["data"]
        for pointer, value in fields.items():
            try:
                actual = pointer_value(raw, pointer)
            except ValueError as error:
                self.expect(False, f"{label}/raw{pointer}", str(error))
                continue
            self.expect(same_json(actual, value), f"{label}/raw{pointer}",
                        "original observation does not meet the independent requirement")

    def fields(self, rule, expected, capture, label):
        fields = self.scope.object(rule["fields"])
        if not fields:
            raise ValueError("the independent contract must specify required raw fields")
        expected = self.scope.object(expected)
        actual = self.scope.object(capture["values"])
        for name, value in fields.items():
            self.expect(name in expected and same_json(expected[name], value), f"{label}/assertion/{name}",
                        "approved assertion omits or changes an independent quality requirement")
            self.expect(name in actual and same_json(actual[name], value), f"{label}/raw/{name}",
                        "raw evidence does not meet the independent quality requirement")
        for name in expected.keys() - fields.keys():
            self.expect(name in actual and same_json(actual[name], expected[name]), f"{label}/raw/{name}",
                        "raw evidence does not meet this additional approved assertion")
