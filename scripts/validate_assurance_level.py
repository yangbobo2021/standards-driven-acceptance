"""Check the project-approved DO-178C level, objectives and bound verification evidence."""
from hashlib import sha256
import re

from validate_assessment import same_json


FAA_PROFILE = "faa-ac-20-115d"
DO178C = re.compile(r"\b(?:DO[\s\-‐‑–—]*178[\s\-]*C|ED[\s\-‐‑–—]*12[\s\-]*C)\b", re.I)
LEVEL_MARKER = re.compile(r"(?:\b(?:level|DAL)\s*[-:]?\s*|等级\s*)([A-E])\b", re.I)


def required(value, message):
    if not value:
        raise ValueError(message)


class AssuranceLevel:
    def __init__(self, scope):
        self.scope = scope
        self.expect = scope.validator.expect

    def validate(self, record, approved, contract, conditions, observations):
        target = record["scope"]
        label = "/release_assurance"
        description = (target["standard"], target["claim"])
        if not (record["profile"] == FAA_PROFILE or any(DO178C.search(text) for text in description)
                or any("software_assurance" in item for item in (record, approved, contract))):
            return
        try:
            required(record["profile"] == FAA_PROFILE, "DO-178C claims require the FAA profile and approved software level")
            for item, name in ((record, "assessment"), (approved, "release approval"), (contract, "quality contract")):
                required(isinstance(item.get("software_assurance"), dict), f"missing software_assurance in {name}")
            declared = record["software_assurance"]
            authorization = approved["software_assurance"]
            independent = contract["software_assurance"]
            level, claim = declared["level"], declared["claim"]
            required(level in ("A", "B", "C", "D", "E")
                     and claim in ("selected_objectives", "all_applicable_objectives"),
                     "state the assigned DO-178C level and scope of the objective claim")
            required(all(item.get("level") == level and item.get("claim") == claim
                         for item in (authorization, independent)),
                     "declared, independently approved, and contracted software level and claim must agree")
            explicit = {marker.upper() for text in description for marker in LEVEL_MARKER.findall(text)}
            required(not explicit or explicit == {level}, "written DO-178C level contradicts the independently approved level")
            self.basis(target, level, authorization, approved)
            register_ref = authorization["objective_register"]
            register_file = register_ref.partition("#")[0]
            sources = approved["sources"]
            register_bytes = self.scope.checked_file(register_file, sources[register_file])
            register_digest = sha256(register_bytes).hexdigest()
            required(register_digest == independent["objective_register_sha256"],
                     "quality contract must pin the independently approved objective register")
            register = self.scoped_source(register_ref, target, level, sources)
            required(register.get("claim") == claim, "objective register claim differs from the approved scope")
            if claim == "all_applicable_objectives":
                self.text(authorization, "applicability_review")
                review = self.scoped_source(authorization["applicability_review"], target, level, sources)
                required(review.get("complete") is True and review.get("register_sha256") == register_digest,
                         "all applicable objectives require an independently reviewed complete applicability record")
                self.text(review, "reviewer")
                required(review["reviewer"] != approved["submitted_by"], "applicability review must be independent")
                self.original(review["basis"], sources)
            self.objectives(register, level, target, approved, authorization, conditions, observations)
        except (OSError, RuntimeError, KeyError, TypeError, ValueError, AttributeError) as error:
            self.expect(False, label, f"independent DO-178C level and applicable objective evidence required: {error}")

    def text(self, item, field):
        value = item.get(field)
        required(isinstance(value, str) and value.strip(), f"provide {field}")
        return value

    def original(self, reference, files):
        path = reference.partition("#")[0]
        data = self.scope.checked_file(path, files[path])
        self.scope.validator.reference(reference, "/release_assurance/original")
        return data

    def scoped_source(self, ref, target, level, files):
        item = self.scope.object(self.scope.value(ref, files))
        required(all(item.get(key) == target[key] for key in ("candidate", "environment"))
                 and item.get("level") == level, "level record must match the candidate and environment")
        return item

    def basis(self, target, level, authorization, approved):
        sources = approved["sources"]
        assignment = self.scoped_source(authorization["allocation"], target, level, sources)
        self.text(assignment, "allocated_by")
        self.original(assignment["basis"], sources)
        plan = self.scoped_source(authorization["accepted_plan"], target, level, sources)
        self.text(plan, "accepted_by")
        required(plan.get("allocation") == authorization["allocation"]
                 and plan.get("frozen_plan_sha256") == approved["frozen_plan"]["sha256"],
                 "accepted plan must bind the assignment and the frozen verification plan")
        self.original(plan["basis"], sources)

    def objectives(self, register, level, target, approved, authorization, conditions, observations):
        objectives = self.scope.object(register["objectives"])
        evidence = self.scope.object(authorization["verification"])
        required(objectives or (level == "E" and register["claim"] == "all_applicable_objectives"),
                 "approved applicable objective register is empty")
        if level == "A":
            kinds = {self.scope.object(item).get("kind") for item in objectives.values()}
            required({"requirements_based", "mcdc"} <= kinds,
                     "Level A requires requirements-based and MC/DC objective evidence in the approved register")
        used = set()
        for objective, item in objectives.items():
            label = f"/release_assurance/objectives/{objective}"
            try:
                item = self.scope.object(item)
                required(item["kind"] in ("requirements_based", "mcdc", "other"),
                         "unknown objective evidence kind")
                self.original(item["basis"], approved["sources"])
                keys = item["conditions"]
                required(isinstance(keys, list) and keys and all(isinstance(key, str) for key in keys)
                         and len(keys) == len(set(keys)) and set(keys) <= conditions.keys(),
                         "every applicable objective must map to approved, checked release conditions")
                independent = item["independent"]
                required(type(independent) is bool, "state whether this objective requires independent verification")
                required(level != "A" or item["kind"] != "mcdc" or independent,
                         "DO-178C Level A MC/DC evidence requires independent verification")
                for key in keys:
                    used.add(key)
                    self.verification(objective, key, item, target, approved, evidence[key], conditions[key],
                                      observations[key])
            except (OSError, RuntimeError, KeyError, TypeError, ValueError, AttributeError) as error:
                self.expect(False, label, str(error))
        required(set(evidence) == used, "verification index must cover exactly the mapped objective conditions")

    def verification(self, objective, key, item, target, approved, ref, condition, observation):
        captures = approved["captures"]
        fact = self.scope.object(self.scope.value(ref, captures, pointer_required=True))
        receipt = self.scope.object(self.scope.value(observation, captures, pointer_required=True))
        required(fact.get("condition") == key and fact.get("requirement") == condition[0]
                 and same_json(fact.get("state"), condition[1]["state"])
                 and all(fact.get(name) == target[name] for name in ("candidate", "environment"))
                 and fact.get("run_id") == receipt["run_id"],
                 "objective evidence must bind the same candidate, environment, condition and approved run")
        required(isinstance(fact.get("objectives"), list) and objective in fact["objectives"],
                 "original verification evidence lacks its approved objective reference")
        author = self.text(fact, "author")
        verifier = self.text(fact, "verifier")
        if item["independent"]:
            required(verifier not in (author, approved["submitted_by"]), "verification must be independent of author and submitter")
        original = self.original(fact["original"], captures)
        required(fact["original"].partition("#")[0] != ref.partition("#")[0],
                 "identify the original verification artifact separately from its index")
        if item["kind"] == "mcdc":
            if item.get("method") == "llvm":
                vectors = self.original(fact["vectors"], captures)
                self.llvm(original.decode("utf-8"), vectors.decode("utf-8"))
            elif item.get("method") == "approved_review":
                required(condition[1]["method"] == "reviewed_evidence",
                         "approved MC/DC credit requires the independent reviewed-evidence condition")
                self.original(item["accepted_credit"], approved["sources"])
            else:
                raise ValueError("MC/DC requires an original LLVM report or approved alternative evidence")

    def llvm(self, report, vectors):
        totals = [line.split() for line in report.splitlines() if line.startswith("TOTAL ")]
        required("MC/DC Conditions" in report and len(totals) == 1 and len(totals[0]) >= 4,
                 "provide the original LLVM MC/DC summary")
        try:
            total, missed = map(int, totals[0][-3:-1])
        except ValueError as error:
            raise ValueError("invalid LLVM MC/DC counts") from error
        required(total > 0 and missed == 0, f"LLVM MC/DC covers {total - missed}/{total} conditions")
        covered = 0
        for decision in vectors.split("MC/DC Decision Region")[1:]:
            count = re.search(r"Number of Conditions:\s*(\d+)", decision)
            required(count and "Executed MC/DC Test Vectors:" in decision, "provide each native MC/DC vector table")
            width = int(count[1])
            expected = set(range(1, width + 1))
            rows = {}
            for key, columns, outcome in re.findall(r"\|\s*(\d+)\s+\{\s*([FT-](?:\s*,\s*[FT-])*)\s*=\s*([FT])\s*\}", decision):
                labels = re.findall(r"[FT-]", columns)
                required(key not in rows and len(labels) == width, "invalid original MC/DC vector table")
                rows[key] = (labels, outcome)
            pairs = set()
            for number, left, right in re.findall(r"C(\d+)-Pair:\s*covered:\s*\((\d+),(\d+)\)", decision):
                index = int(number)
                required(index in expected and left in rows and right in rows, "native MC/DC pair references an unknown vector or condition")
                a, b = rows[left], rows[right]
                required(a[1] != b[1] and {a[0][index - 1], b[0][index - 1]} == {"F", "T"},
                         "native MC/DC pair does not change its condition and decision result")
                pairs.add(index)
            required(bool(expected) and pairs == expected, "native MC/DC vectors lack an independent pair")
            covered += len(pairs)
        required(covered == total, "native MC/DC vector tables do not match the summary condition count")
