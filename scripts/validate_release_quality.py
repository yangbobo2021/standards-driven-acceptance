"""Check an independent quality contract and recompute its approved raw measurements."""
from hashlib import sha256

from validate_assessment import parse_json, same_json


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
            observations = {row["id"]: row["observation"] for row in record["release_scope"]["conditions"]}
            from validate_assurance_level import AssuranceLevel

            AssuranceLevel(self.scope).validate(record, approved, contract, all_approved, observations)
            evidence_refs = self.scope.object(approved.get("quality_evidence", {}))
            for key in sorted(evidence_refs.keys() - conditions.keys()):
                self.expect(False, f"{label}/conditions/{key}", "raw quality evidence references an unknown condition")
            for key, rule in conditions.items():
                requirement, condition = all_approved[key]
                self.check(key, rule, requirement, condition, observations[key], evidence_refs, approved)
            return self.scope.object(contract["deployment"])
        except (OSError, RuntimeError, KeyError, TypeError, ValueError, AttributeError) as error:
            self.expect(False, label, str(error))
            return None

    def check(self, key, rule, requirement, condition, observation, evidence_refs, approved):
        label = f"/release_quality/conditions/{key}"
        try:
            rule = self.scope.object(rule)
            if rule["requirement"] != requirement or not same_json(rule["state"], condition["state"]):
                raise ValueError("condition requirement and full state must match the independent contract")
            method = rule["method"]
            if method == "reviewed_evidence":
                if condition["method"] != method or rule["criterion"] != condition["criterion"] or key in evidence_refs:
                    raise ValueError("qualitative evidence review must use the independent criterion and approved original evidence")
                return
            if method not in ("nearest_rank_p95_http", "json_fields_equal", "model_traces"):
                raise ValueError(f"unsupported quality recomputation method {method!r}")
            if condition["method"] != "exact_json":
                raise ValueError("a recomputable quality criterion requires a direct assertion")
            reference = evidence_refs.get(key)
            if not reference:
                raise ValueError("missing independently bound raw quality evidence")
            capture = self.scope.object(self.scope.value(reference, approved["captures"], pointer_required=True))
            receipt = self.scope.object(self.scope.value(observation, approved["captures"], pointer_required=True))
            binding = {"id": key, "requirement": requirement, "state": condition["state"], "run_id": receipt["run_id"],
                       "candidate": approved["scope"]["candidate"], "environment": approved["scope"]["environment"]}
            if any(name not in capture or not same_json(capture[name], value) for name, value in binding.items()):
                raise ValueError("raw quality evidence must match the condition, candidate, environment and same approved run")
            if method == "nearest_rank_p95_http":
                self.latency(rule, condition["expected"], capture, label)
            elif method == "model_traces":
                self.model_traces(rule, condition["expected"], capture, approved, key, label)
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
        samples = capture["samples"]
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
