"""Check run-bound evidence, directed retests and profile-specific closure."""

from hashlib import sha256
import re

from validate_assessment import BLOCKERS, pointer_value, read_json, review_path, same_json
from validate_assurance_retest import AssuranceRetest


class RetestValidator:
    def __init__(self, validator, sources, checks, candidate):
        self.v = validator
        self.sources = sources
        self.checks = checks
        self.candidate = candidate

    def run(self, record, expectation, candidate, target, required, path):
        record = self.v.obj(record, path)
        execution = record.get("execution")
        try:
            if not isinstance(execution, dict):
                raise ValueError("supply execution with a receipt and field pointers")
            ref = execution.get("receipt")
            receipt, checksum = self.v.local_json_snapshot(ref)
            output, run_id = self.v.observe_receipt(execution, expectation, candidate, receipt)
            actual_target = pointer_value(receipt, execution.get("target"))
            verifier = pointer_value(receipt, execution.get("verifier"))
            if actual_target != target or not isinstance(verifier, str) or not verifier.strip():
                raise ValueError("identify the approved target and actual verifier in the run receipt")
            binding = {"run_id": run_id, "candidate": candidate, "target": target, "verifier": verifier, "receipt": ref,
                       "observation": execution["observation"], "receipt_sha256": checksum}
        except (OSError, RuntimeError, ValueError) as error:
            self.v.expect(False, f"{path}/execution", str(error))
            return None, None, {}

        usable = {}
        for kind, ref in self.v.obj(record.get("supplements"), f"{path}/supplements").items():
            try:
                item = self.v.local_json_value(ref)
                if not isinstance(item, dict) or not isinstance(item.get("binding"), dict):
                    raise ValueError("supply a supplement with a binding and payload")
                if item.get("kind") != kind:
                    raise ValueError("supplement kind does not match the required evidence")
                mismatches = [key for key, value in binding.items() if item["binding"].get(key) != value]
                if mismatches:
                    raise ValueError(f"supplement does not belong to this run: {', '.join(mismatches)}")
                if not isinstance(item.get("payload"), dict) or not item["payload"]:
                    raise ValueError("supply the original supplement payload")
                usable[kind] = item["payload"]
            except (OSError, RuntimeError, ValueError) as error:
                self.v.expect(False, f"{path}/supplements/{kind}", str(error))
        missing = sorted(set(required) - usable.keys())
        self.v.expect(not missing, f"{path}/supplements", f"missing usable same-run supplements: {', '.join(missing)}")
        return output, run_id, usable

    def kinds(self, plan, field, path):
        raw = self.v.array(plan.get(field), f"{path}/{field}")
        kinds = [self.v.text(value, f"{path}/{field}/{index}") for index, value in enumerate(raw)]
        self.v.expect(len(kinds) == len(set(kinds)), f"{path}/{field}", "supplement names must be unique")
        return kinds

    def artifact_digest(self, payload, path):
        if payload is None:
            return None
        try:
            name = self.v.text(payload.get("artifact"), f"{path}/artifact")
            artifact = review_path(self.v.root, name)
            actual = sha256(artifact.read_bytes()).hexdigest()
            if payload.get("sha256") != actual:
                raise ValueError("local artifact bytes do not match the recorded SHA-256")
            return actual
        except (OSError, RuntimeError, ValueError) as error:
            self.v.expect(False, path, str(error))
            return None

    def repaired_versions(self, plan, diagnosed, same_candidate, path):
        versions = self.v.obj(plan.get("versions"), f"{path}/plan/versions")
        for kind, digest in versions.items():
            self.v.expect(isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest), f"{path}/plan/versions/{kind}",
                          "use an approved SHA-256 digest")
        if same_candidate:
            old = {kind: self.artifact_digest(diagnosed.get(kind), f"{path}/diagnosis/supplements/{kind}")
                   for kind in versions}
            self.v.expect(any(digest is not None and digest != versions[kind] for kind, digest in old.items()),
                          f"{path}/plan/versions", "same candidate requires a verified repaired component or configuration")
        return versions

    def directed_runs(self, item, plan, approved, versions, prior_runs, path):
        required = [*self.kinds(plan, "retest_supplements", f"{path}/plan"), *versions]
        cases = self.v.obj(plan.get("scenarios"), f"{path}/plan/scenarios")
        trigger = cases.get("original")
        self.v.expect(isinstance(trigger, dict) and {"inputs", "expected"} <= trigger.keys() and
                      same_json(trigger["inputs"], approved["inputs"]) and same_json(trigger["expected"], approved["expected"]),
                      f"{path}/plan/scenarios/original", "freeze the initial trigger inputs and approved expected output")
        runs = self.v.obj(item.get("runs"), f"{path}/runs")
        self.v.expect("original" in runs, f"{path}/runs/original", "replay the original trigger on the repaired version")
        missing = sorted(cases.keys() - runs.keys())
        self.v.expect(not missing, f"{path}/runs", f"missing approved retest scenarios: {', '.join(missing)}")
        for label, entry in runs.items():
            location = f"{path}/runs/{label}"
            scenario = cases.get(label)
            if not isinstance(scenario, dict) or not {"inputs", "expected"} <= scenario.keys():
                self.v.expect(False, location, "use a scenario with inputs and expected output from the approved retest plan")
                continue
            result, run_id, payloads = self.run(entry, {**approved, "inputs": scenario["inputs"]}, self.candidate,
                                                plan["target"], required, location)
            if run_id is not None:
                self.v.expect(run_id not in prior_runs, f"{location}/execution/run_id", "use a new execution of the repaired version")
                self.v.expect(same_json(result, scenario["expected"]), f"{location}/execution/output",
                              "raw retest output does not satisfy the approved expectation")
            for kind, digest in versions.items():
                artifact_path = f"{location}/supplements/{kind}"
                actual = self.artifact_digest(payloads.get(kind), artifact_path)
                if actual is not None:
                    self.v.expect(actual == digest, artifact_path,
                                  "executed component or configuration SHA-256 differs from the approved repair")

    def entry(self, item, where, initial, historical):
        requirement = initial.get("requirement")
        if not isinstance(requirement, str) or not requirement:
            self.v.expect(False, f"{where}/id", "initial finding must identify its requirement")
            return
        closed = self.v.choices(item, "status", where, ("open", "closed")) == "closed"
        self.v.expect(self.checks.get(requirement) in (("pass",) if closed else BLOCKERS[:2]), f"{where}/status",
                      "an open finding must block its check; a closed finding requires a passing check")
        method = closure_method(initial, historical.get("profile"))
        if method != "behavior":
            AssuranceRetest(self.v, self.sources, self.candidate).entry(item, where, initial, historical, method, closed)
            return
        try:
            old_scope = historical["scope_review"]
            old_obligations = {obj["id"]: (obj["applicability"], obj["route"], obj["basis"], obj["reference"])
                               for obj in old_scope["obligations"]}
            old_candidate = historical["scope"]["candidate"]
            attribution = initial["attribution"]
            approved = self.v.approved_expectation(attribution["approved"], old_scope["sources"], old_obligations)
            old_execution = attribution["execution"]
            receipt = self.v.local_json_value(old_execution["receipt"])
            old_output, old_run_id = self.v.observe_receipt(old_execution, approved, old_candidate, receipt)
            if approved["requirement"] != requirement or same_json(old_output, approved["expected"]):
                raise ValueError("initial raw observation must demonstrate the referenced behavior violation")
            plan = self.v.local_json_value(item.get("plan"))
            if (not isinstance(plan, dict) or item["plan"] not in self.sources or plan.get("finding_id") != initial["id"] or
                    plan.get("fixed_candidate") != self.candidate or not isinstance(plan.get("target"), str) or not plan["target"].strip()):
                raise ValueError("reference an approved retest plan in scope_review.sources for this finding, target and repaired candidate")
            if pointer_value(receipt, plan.get("original_target")) != plan["target"]:
                raise ValueError("retest target must match the initial execution")
        except (KeyError, TypeError, AttributeError, OSError, RuntimeError, ValueError) as error:
            self.v.expect(False, f"{where}/plan", str(error))
            return

        required = self.kinds(plan, "diagnostic_supplements", f"{where}/plan")
        diagnosis = item.get("diagnosis")
        diagnosed, diagnostic_run = {}, None
        if closed or diagnosis is not None:
            result, diagnostic_run, diagnosed = self.run(diagnosis, approved, old_candidate, plan["target"],
                                                       required if closed else [], f"{where}/diagnosis")
            if diagnostic_run is not None:
                self.v.expect(same_json(result, old_output), f"{where}/diagnosis/execution/output",
                              "diagnostic execution must reproduce the initial failed observation")
        if closed:
            versions = self.repaired_versions(plan, diagnosed, self.candidate == old_candidate, where)
            self.directed_runs(item, plan, approved, versions, (old_run_id, diagnostic_run), where)

    def validate(self, value, expected_prior):
        record = self.v.obj(value, "/retest")
        prior = self.v.text(record.get("prior"), "/retest/prior")
        self.v.expect(expected_prior is None or prior == expected_prior, "/retest/prior", "use the requested initial assessment")
        if not prior:
            return
        try:
            historical = read_json(review_path(self.v.root, prior))
            if (not isinstance(historical, dict) or historical.get("schema_version") != 2 or
                    historical.get("decision") not in BLOCKERS):
                raise ValueError("provide the initial version 2 assessment with its original blocking decision")
            initial = [entry for entry in historical["findings"]
                       if closure_method(entry, historical.get("profile")) is not None]
            findings = {entry["id"]: entry for entry in initial}
            if len(findings) != len(initial) or any(not isinstance(key, str) or not key for key in findings):
                raise ValueError("initial findings in the closure scope must have unique identifiers")
            if not initial:
                raise ValueError("initial assessment has no finding supported by the current closure rules")
        except (KeyError, TypeError, AttributeError, OSError, RuntimeError, ValueError) as error:
            self.v.expect(False, "/retest/prior", str(error))
            return

        seen = set()
        for key, item, path in self.v.indexed(record.get("findings"), "/retest/findings", "id"):
            seen.add(key)
            if key not in findings:
                self.v.expect(False, f"{path}/id", "unknown original finding in the closure scope")
                continue
            self.entry(item, path, findings[key], historical)
        missing = sorted(findings.keys() - seen)
        self.v.expect(not missing, "/retest/findings", f"missing original findings: {', '.join(missing)}")


def closure_method(finding, profile):
    kind, category = finding.get("kind"), finding.get("category")
    if kind == "fail" and category in ("behavior_violation", "code_defect"):
        return "behavior"
    if profile == "nasa-std-8739-8b" and kind == "insufficient_evidence" and category == "evidence_gap":
        return "nasa_mcdc"
    if profile == "faa-ac-20-115d" and kind == "fail" and category == "test_process":
        return "faa_reapproval"
    return None
