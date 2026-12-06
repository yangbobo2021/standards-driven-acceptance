"""Reconcile a proposed technical release with independently supplied approval."""
from collections import defaultdict
from hashlib import sha256

from validate_assessment import parse_json, pointer_value, review_path, same_json
from validate_evidence_reuse import validate_reuse


class ReleaseScope:
    def __init__(self, validator):
        self.validator = validator
        self.root = validator.root
        self.files = {}
        self.reuse = {}

    def evidence_candidate(self, key, target):
        return self.reuse[key]["source_candidate"] if key in self.reuse else target["candidate"]

    def object(self, value):
        if not isinstance(value, dict):
            raise ValueError("expected a JSON object")
        return value

    def checked_file(self, name, expected):
        if name not in self.files:
            raw = review_path(self.root, name).read_bytes()
            self.files[name] = (raw, sha256(raw).hexdigest())
        raw, observed = self.files[name]
        if expected != observed:
            raise ValueError(f"{name}: digest differs from the independent approval")
        return raw

    def value(self, reference, files, *, pointer_required=False):
        name, separator, anchor = reference.partition("#")
        raw = self.checked_file(name, files[name])
        if not separator:
            if pointer_required:
                raise ValueError("supply the exact JSON pointer within the file")
            return parse_json(raw.decode("utf-8"))
        return pointer_value(parse_json(raw.decode("utf-8")), anchor)

    def validate(self, record, approval_path, pinned_digest):
        expect = self.validator.expect
        path = "/release_scope"
        if approval_path is None or pinned_digest is None:
            expect(False, path, "provide --release-approval and --release-approval-sha256 from an independent approval channel")
            return
        try:
            approval_file = approval_path.resolve()
            if approval_file.is_relative_to(self.root):
                raise ValueError("the independent approval must be supplied outside the submission root")
            raw = approval_file.read_bytes()
            if sha256(raw).hexdigest() != pinned_digest:
                raise ValueError("approval digest differs from --release-approval-sha256")
            approved = self.object(parse_json(raw.decode("utf-8")))
            if type(approved["schema_version"]) is not int or approved["schema_version"] not in (1, 2):
                raise ValueError("expected release approval schema_version 1 or 2")
            for field in ("approval_ref", "approved_by", "independent_reviewer", "submitted_by"):
                self.validator.text(approved.get(field), f"{path}/approval/{field}")
            expect(approved["submitted_by"] not in (approved["approved_by"], approved["independent_reviewer"]),
                   f"{path}/approval", "approval and independent review must be separate from the submitter")
            target = record["scope"]
            expect(same_json(target, approved["scope"]) and record["profile"] == approved["profile"],
                   f"{path}/approval/scope", "profile, candidate, environment, standard and claim must match the approval")
            objections = self.validator.array(approved.get("open_objections"), f"{path}/approval/open_objections")
            for index, objection in enumerate(objections):
                self.validator.text(objection, f"{path}/approval/open_objections/{index}")
                expect(False, f"{path}/approval/open_objections/{index}", f"resolve material scope objection: {objection}")

            source_files = self.object(approved["sources"])
            for name, expected in source_files.items():
                self.checked_file(name, expected)
            frozen = self.object(approved["frozen_plan"])
            plan_file = frozen["file"]
            self.checked_file(plan_file, frozen["sha256"])
            expect(record["scope_review"]["frozen_plan"] == plan_file, f"{path}/frozen_plan",
                   "formal review must reference the independently pinned frozen plan")
            self.object(approved["captures"])
            runs = self.validator.array(approved["runs"], f"{path}/approval/runs")
            for index, run in enumerate(runs):
                self.validator.text(run, f"{path}/approval/runs/{index}")
            deployment = self.object(approved["deployment"])
            inventory = self.object(self.value(deployment["file"], {deployment["file"]: deployment["sha256"]}))
            expect(all(inventory[key] == target[key] for key in ("candidate", "environment")),
                   f"{path}/deployment", "deployment inventory must match the candidate and environment")

            obligations = self.object(approved["obligations"])
            required, declared = self.scope(record, obligations, self.object(approved["source_units"]), source_files)
            reachable = []
            if "all_reachable" in declared.values():
                reachable = self.validator.array(inventory.get("reachable_states"), f"{path}/deployment/reachable_states")
                expect(bool(reachable) and all(isinstance(state, dict) for state in reachable),
                       f"{path}/deployment/reachable_states", "full coverage requires a nonempty reachable state inventory")
            evidence_by_requirement = {check["requirement"]: check["evidence"] for check in record["checks"]}
            submitted = self.object(record.get("release_scope"))
            rows = {}
            for key, row, where in self.validator.indexed(submitted.get("conditions"), f"{path}/conditions", "id"):
                rows[key] = (row, where)
            for key in sorted(rows.keys() - required.keys()):
                expect(False, rows[key][1], f"condition {key!r} was not approved")
            for key, (requirement, condition) in required.items():
                state = self.object(condition["state"])
                if declared[requirement] == "all_reachable":
                    expect(any(same_json(state, value) for value in reachable), f"{path}/approval/conditions/{key}",
                           "approved condition is outside the reachable state inventory")
                if key not in rows:
                    expect(False, f"{path}/conditions/{key}", f"{requirement}: missing required state {state!r}")
                    continue
                row, where = rows[key]
                expect(row.get("observation") in evidence_by_requirement.get(requirement, []), f"{where}/observation",
                       "link this condition's observation from the formal check evidence")
                self.condition(key, requirement, condition, row, where, approved,
                               evidence_by_requirement.get(requirement, []))
            for requirement, declaration in declared.items():
                if declaration == "all_reachable":
                    states = [item["state"] for req, item in required.values() if req == requirement]
                    expect(all(any(same_json(value, state) for state in states) for value in reachable),
                           f"{path}/approval/obligations/{requirement}/conditions", "approved full coverage omits a reachable state")
            return approved
        except (OSError, RuntimeError, KeyError, TypeError, ValueError, AttributeError) as error:
            expect(False, path, f"release approval or evidence unavailable: {error}")

    def scope(self, record, approved, units, files):
        expect = self.validator.expect
        path = "/release_scope/approval"
        linked = defaultdict(set)
        declared = {}
        required = {}
        reviewed = {row["id"]: row for row in record["scope_review"]["obligations"]}
        original_sources = record["scope_review"]["sources"]
        expect(bool(approved), f"{path}/obligations", "provide the independently approved obligations")
        for requirement, declaration in approved.items():
            self.object(declaration)
            label = f"{path}/obligations/{requirement}"
            applicability = self.validator.choices(declaration, "applicability", label, ("required", "advisory", "not_applicable"))
            sources = self.validator.array(declaration.get("sources"), f"{label}/sources")
            expect(bool(sources), f"{label}/sources", "every obligation must have an original basis")
            for ref in sources:
                linked[ref].add(requirement)
            review = reviewed.get(requirement, {})
            expect(bool(review), f"/scope_review/obligations/{requirement}", "approved obligation missing from formal scope")
            expect(review.get("applicability") == applicability and review.get("basis") in sources,
                   f"/scope_review/obligations/{requirement}", "applicability or original basis differs from approval")
            coverage = self.validator.choices(declaration, "coverage", label, ("explicit", "all_reachable") if applicability == "required" else ("none",))
            conditions = self.object(declaration["conditions"])
            expect(bool(conditions) == (applicability == "required"), f"{label}/conditions",
                   "every required obligation needs conditions; excluded and advisory obligations have no release conditions")
            if applicability == "not_applicable":
                self.validator.text(declaration.get("reason"), f"{label}/reason")
                exclusion = declaration["exclusion_evidence"]
                exclusion_file = exclusion.partition("#")[0]
                self.checked_file(exclusion_file, files[exclusion_file])
                self.validator.reference(exclusion, f"{label}/exclusion_evidence")
                expect(exclusion in original_sources, f"{label}/exclusion_evidence", "reference the approved exclusion evidence in the formal scope")
            for key, item in conditions.items():
                expect(key not in required, f"{label}/conditions/{key}", "condition ID must be unique")
                required[key] = (requirement, self.object(item))
            declared[requirement] = coverage
        for requirement in reviewed.keys() - approved.keys():
            expect(False, f"/scope_review/obligations/{requirement}", "adjudicate this obligation against the independent approval")
        for ref, disposition in units.items():
            source_file = ref.partition("#")[0]
            expect("#" in ref, f"{path}/source_units/{ref}", "use a precise original source location")
            self.checked_file(source_file, files[source_file])
            self.validator.reference(ref, f"{path}/source_units/{ref}")
            expect(ref in original_sources, f"{path}/source_units/{ref}", "source unit missing from formal scope")
            status = self.validator.choices(self.object(disposition), "status", f"{path}/source_units/{ref}", ("mapped", "context"))
            if status == "mapped":
                obligations = self.validator.array(disposition.get("requirements"), f"{path}/source_units/{ref}/requirements")
                expect(bool(linked[ref]) and set(obligations) == linked[ref], f"{path}/source_units/{ref}",
                       "source unit and obligation mappings disagree")
            else:
                self.validator.text(disposition.get("reason"), f"{path}/source_units/{ref}/reason")
                expect(not linked[ref], f"{path}/source_units/{ref}", "mapped source unit is marked as context")
        for ref in linked.keys() - units.keys():
            expect(False, f"{path}/source_units/{ref}", "obligation basis lacks an approved source disposition")
        for name in files.keys() - {ref.partition("#")[0] for ref in units}:
            expect(False, f"{path}/sources/{name}", "approved source has no reviewed source units")
        return required, declared

    def condition(self, key, requirement, approved, row, where, approval, review_evidence):
        expect = self.validator.expect
        target, frozen, captures, runs = (approval[field] for field in ("scope", "frozen_plan", "captures", "runs"))
        method = self.validator.choices(approved, "method", where, ("exact_json", "reviewed_evidence"))
        context = {"id": key, "requirement": requirement, "state": approved["state"], "method": method}
        if "observation" in approved:
            context["observation"] = approved["observation"]
        if method == "exact_json":
            context["expected"] = approved["expected"]
        else:
            context["criterion"] = self.validator.text(approved.get("criterion"), f"{where}/criterion")
        try:
            plan = self.object(self.value(row["plan"], {frozen["file"]: frozen["sha256"]}, pointer_required=True))
            expect(all(name in plan and same_json(plan[name], expected) for name, expected in context.items()),
                   f"{where}/plan", "frozen plan does not contain this complete condition and approved assertion")
            try:
                reuse = validate_reuse(self, approval, approved, key, requirement, review_evidence)
            except (OSError, RuntimeError, IndexError, KeyError, TypeError, ValueError, AttributeError) as error:
                expect(False, f"{where}/run_binding/reuse", f"{key}: {error}")
                return
            if reuse is not None:
                self.reuse[key] = reuse
            observation = self.object(self.value(row["observation"], captures, pointer_required=True))
            binding = {"id": key, "requirement": requirement, "state": approved["state"], "method": method,
                       "candidate": self.evidence_candidate(key, target), "environment": target["environment"]}
            bound = all(name in observation and same_json(observation[name], expected) for name, expected in binding.items())
            bound = bound and observation.get("run_id") in runs
            expect(bound, f"{where}/observation",
                   "original observation must match requirement, full state, candidate, environment and approved run")
            if not bound:
                return
            if method == "exact_json":
                expect("observed" in observation and same_json(observation["observed"], approved["expected"]),
                       f"{where}/observation/observed", "required-state observation differs from the approved value")
            elif method == "reviewed_evidence":
                expect(observation.get("criterion") == context["criterion"] and observation.get("decision") == "pass",
                       f"{where}/observation", "independent evidence review must pass the approved criterion")
                reviewer = self.validator.text(observation.get("reviewer"), f"{where}/observation/reviewer")
                expect(reviewer != approval["submitted_by"], f"{where}/observation/reviewer", "evidence reviewer must be separate from the submitter")
                self.validator.text(observation.get("reason"), f"{where}/observation/reason")
                raw = self.validator.array(observation.get("evidence"), f"{where}/observation/evidence")
                expect(bool(raw), f"{where}/observation/evidence", "identify the independently verified original evidence")
                for reference in raw:
                    name = reference.partition("#")[0]
                    original = self.checked_file(name, captures[name])
                    expect(sha256(original).hexdigest() != captures[row["observation"].partition("#")[0]],
                           f"{where}/observation/evidence", "cite original evidence separate from the review")
                    self.validator.reference(reference, f"{where}/observation/evidence")
        except (OSError, RuntimeError, KeyError, TypeError, ValueError, AttributeError) as error:
            expect(False, where, f"required condition {key!r} for {requirement}, state {approved['state']!r}: {error}")
