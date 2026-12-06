"""Recompute formal pre-freeze checks from independently identified originals."""

from decimal import Decimal, InvalidOperation
from hashlib import sha256
import re
from tempfile import SpooledTemporaryFile
import xml.etree.ElementTree as ET
from zipfile import BadZipFile, ZipFile

from validate_assessment import parse_json, pointer_value, same_json
from validate_prefreeze_repair import draft_file


OPF = "{http://www.idpf.org/2007/opf}"
CONTAINER = "{urn:oasis:names:tc:opendocument:xmlns:container}"


def checksum(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value)


def field_map(value, *, nonempty=False):
    return (isinstance(value, dict) and (not nonempty or value)
            and all(pointer.startswith("/") for pointer in value))


def validate_contract(contract, obligations):
    if not isinstance(contract, dict) or set(contract) != {"candidate", "originals", "checks"}:
        raise ValueError("raw evidence approval needs candidate, originals and checks")
    candidate, originals, checks = (contract[key] for key in ("candidate", "originals", "checks"))
    if (not isinstance(candidate, dict) or set(candidate) != {"file", "sha256"}
            or not isinstance(candidate["file"], str) or not candidate["file"] or not checksum(candidate["sha256"])):
        raise ValueError("raw evidence approval needs the actual candidate file and SHA-256")
    if not isinstance(originals, dict) or not all(checksum(value) for value in originals.values()):
        raise ValueError("originals must map file paths to independently confirmed SHA-256 digests")
    if candidate["file"] in originals and originals[candidate["file"]] != candidate["sha256"]:
        raise ValueError("candidate and originals disagree on the candidate digest")
    if not isinstance(checks, dict) or checks.keys() != obligations.keys():
        raise ValueError("raw evidence rules must cover every independently approved obligation")
    for basis, registered in obligations.items():
        group = checks[basis]
        if not isinstance(group, dict) or group.keys() != registered.keys():
            raise ValueError(f"{basis}: raw evidence rules must cover every independently approved check")
        for key, rules in group.items():
            if not isinstance(rules, list) or not rules:
                raise ValueError(f"{basis}/{key}: provide at least one raw evidence rule")
            for rule in rules:
                validate_rule(rule, candidate["file"], basis, key)


def validate_rule(rule, candidate, basis, key):
    if not isinstance(rule, dict) or not isinstance(rule.get("file"), str) or not rule["file"]:
        raise ValueError(f"{basis}/{key}: specify an original file for each rule")
    if rule.get("method") == "file_sha256" and set(rule) == {"method", "file"}:
        return
    if rule.get("method") == "raw_json_equal":
        if (set(rule) == {"method", "file", "candidate_pointer", "bindings", "expected"}
                and isinstance(rule["candidate_pointer"], str) and rule["candidate_pointer"].startswith("/")
                and field_map(rule["bindings"]) and field_map(rule["expected"], nonempty=True)):
            return
    if rule.get("method") == "epub_metadata":
        fields = {"method", "file", "property", "expected"}
        original = rule["file"] != candidate
        if original:
            fields.add("reuse_ignoring_property")
        if (set(rule) == fields and isinstance(rule["property"], str) and rule["property"].strip()
                and isinstance(rule["expected"], list) and rule["expected"]
                and all(isinstance(value, str) and value.strip() for value in rule["expected"])
                and (not original or (isinstance(rule["reuse_ignoring_property"], str)
                                      and rule["reuse_ignoring_property"].strip()
                                      and rule["reuse_ignoring_property"] != rule["property"]))):
            return
    raise ValueError(f"{basis}/{key}: invalid approved raw evidence rule")


class EvidenceError(ValueError):
    def __init__(self, code, file, pointer, reason, action):
        super().__init__(reason)
        self.issue = {"code": code, "file": file, "pointer": pointer, "reason": reason, "repair": {"action": action}}


def file_error(code, file, reason, action):
    return EvidenceError(code, file, "", reason, action)


def stream_sha256(stream, snapshot=None):
    digest = sha256()
    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
        digest.update(chunk)
        if snapshot is not None:
            snapshot.write(chunk)
    return digest.hexdigest()


def xml_member(archive, name):
    if archive.getinfo(name).file_size > 16 * 1024 * 1024:
        raise ValueError("EPUB metadata XML exceeds the supported size")
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True))
    return ET.fromstring(archive.read(name), parser=parser)


def opf(archive):
    entries = archive.namelist()
    if len(entries) != len(set(entries)):
        raise ValueError("EPUB has duplicate member names")
    if archive.read("mimetype") != b"application/epub+zip":
        raise ValueError("expected an EPUB package")
    container = xml_member(archive, "META-INF/container.xml")
    (rootfile,) = container.findall(f"{CONTAINER}rootfiles/{CONTAINER}rootfile")
    name = rootfile.attrib["full-path"]
    package = xml_member(archive, name)
    metadata = package.find(f"{OPF}metadata")
    if package.tag != f"{OPF}package" or metadata is None:
        raise ValueError("missing OPF package metadata")
    return name, package, metadata


def metadata_values(metadata, prop):
    return [node.text for node in metadata.findall(f"{OPF}meta") if node.get("property") == prop]


def member_hashes(archive, exclude):
    hashes = {}
    for entry in archive.namelist():
        if entry != exclude:
            with archive.open(entry) as member:
                hashes[entry] = stream_sha256(member)
    return hashes


class Evidence:
    def __init__(self, root, contract):
        self.root = root
        self.candidate = contract["candidate"]
        self.pins = {**contract["originals"], self.candidate["file"]: self.candidate["sha256"]}
        self.checked = {}
        self.documents = {}

    def open(self, name, *, parse=False):
        try:
            path = draft_file(self.root, name)
            stream = path.open("rb")
        except FileNotFoundError as error:
            raise file_error("missing_raw_evidence", name, str(error), "recover_original_or_retest") from error
        except (OSError, RuntimeError, ValueError) as error:
            raise file_error("invalid_raw_evidence", name, str(error), "locate_readable_original") from error
        snapshot = None
        try:
            if name not in self.pins:
                raise file_error("unpinned_raw_evidence", name, "independent original digest is missing",
                                 "obtain_independent_original_digest")
            if parse:
                snapshot = SpooledTemporaryFile(max_size=8 * 1024 * 1024)
            actual = stream_sha256(stream, snapshot)
            if actual != self.pins[name]:
                raise file_error("raw_digest_mismatch", name, "bytes differ from the independently identified original",
                                 "recover_approved_bytes_or_reapprove_capture")
            self.checked[name] = actual
            if snapshot is None:
                return stream
            stream.close()
            snapshot.seek(0)
            return snapshot
        except BaseException:
            stream.close()
            if snapshot is not None:
                snapshot.close()
            raise

    def json_original(self, name):
        if name not in self.documents:
            with self.open(name, parse=True) as stream:
                self.documents[name] = parse_json(stream.read().decode("utf-8"), parse_float=Decimal)
        return self.documents[name]

    def json_check(self, name, rule):
        document = self.json_original(name)
        for pointer, expected in [(rule["candidate_pointer"], self.candidate["sha256"]), *rule["bindings"].items()]:
            try:
                bound = same_json(pointer_value(document, pointer), expected)
            except ValueError:
                bound = False
            if not bound:
                raise EvidenceError("wrong_raw_binding", name, pointer, "original lacks the approved candidate or run binding",
                                    "recover_original_for_approved_candidate_and_run")
        for pointer, expected in rule["expected"].items():
            try:
                actual = pointer_value(document, pointer)
            except ValueError as error:
                raise EvidenceError("missing_raw_value", name, pointer, str(error), "recover_observation_or_retest") from error
            if not same_json(actual, expected):
                raise EvidenceError("raw_criterion_failed", name, pointer, "actual raw value fails the approved criterion",
                                    "correct_only_this_requirement_and_retest")

    def epub_check(self, name, rule):
        with self.open(name, parse=True) as stream, ZipFile(stream) as book:
            path, package, metadata = opf(book)
            actual = metadata_values(metadata, rule["property"])
            pointer = f"{path}#metadata/{rule['property']}"
            if actual != rule["expected"]:
                raise EvidenceError("raw_criterion_failed", name, pointer, "actual OPF metadata fails the approved criterion",
                                    "correct_opf_metadata_and_retest")
            if "reuse_ignoring_property" not in rule:
                return
            prop = rule["reuse_ignoring_property"]
            with self.open(self.candidate["file"], parse=True) as current, ZipFile(current) as newer:
                newer_path, newer_package, newer_meta = opf(newer)
                for meta in (metadata, newer_meta):
                    for node in meta.findall(f"{OPF}meta"):
                        if node.get("property") == prop:
                            meta.remove(node)
                compatible = (path == newer_path and ET.tostring(package) == ET.tostring(newer_package)
                              and member_hashes(book, path) == member_hashes(newer, newer_path))
            if not compatible:
                raise EvidenceError("raw_reuse_scope_changed", self.candidate["file"], path,
                                    "changes exceed the approved EPUB metadata-only reuse scope",
                                    "retest_the_affected_expectation_on_current_candidate")

    def evaluate(self, rule):
        name = rule["file"]
        try:
            if rule["method"] == "raw_json_equal":
                self.json_check(name, rule)
            elif rule["method"] == "epub_metadata":
                self.epub_check(name, rule)
            else:
                with self.open(name):
                    pass
        except EvidenceError:
            raise
        except (OSError, ValueError, InvalidOperation, KeyError, BadZipFile, ET.ParseError) as error:
            raise file_error("invalid_raw_evidence", name, str(error), "recover_readable_original_or_retest") from error


def check_evidence(root, contract):
    evidence = Evidence(root, contract)
    try:
        with evidence.open(evidence.candidate["file"]):
            pass
    except EvidenceError as error:
        return [error.issue], evidence.checked

    grouped = {}
    for basis, checks in contract["checks"].items():
        for key, rules in checks.items():
            for rule in rules:
                try:
                    evidence.evaluate(rule)
                except EvidenceError as error:
                    item = error.issue
                    identity = (item["code"], item["file"], item["pointer"])
                    finding = grouped.setdefault(identity, {**item, "checks": []})
                    affected = {"obligation": basis, "check": key}
                    if affected not in finding["checks"]:
                        finding["checks"].append(affected)
                    break
    return list(grouped.values()), evidence.checked
