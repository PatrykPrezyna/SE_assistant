"""Decomposition and interfaces: read them from the model and write them to it.

Two activities share this script and architecture.sysml (specs 0026 and
0113). Both are defined in product-development.yaml:

    decompose-the-system     subsystems and components   (--activity decomposition)
    define-the-interfaces    what they exchange          (--activity interfaces)

The list has the system's subsystems; each subsystem lists its components,
which may list components of their own (spec 0069). A subsystem is a
"chunk" in Ulrich and Eppinger's method; in this file a "chunk" is any
subsystem or component, flattened into one list with a parent.

The script reads the list from architecture.sysml, also after an edit by
hand, and checks it against the exit rules of the chosen activity. `apply`
with a changed list changes the file in place and keeps everything else in
it. It does not invent a subsystem, a component, or an interface.

    python methodology/system_architecture.py check <model-folder>
    python methodology/system_architecture.py apply <model-folder>
    python methodology/system_architecture.py apply <model-folder> --activity interfaces

A project from before spec 0113 has the list in process/architecture.yaml
as well. The first `apply` moves what only that file has into the model and
deletes it. When the two disagree, nothing is written until the team picks
one: `--keep register` or `--keep model`.

Exit codes: 0 when every exit rule is met, 2 when the activity is still
open, 1 when the list, the model or the methodology file cannot be used.

An interface between two parts of the system is a connection in
<System>Architecture. An interface between a part and something outside the
system is a connection in <System>InContext, which is the SystemContext of
context.sysml with the architecture in the place of the system.
"""

import argparse
import importlib.util
import json
import math
import re
import sys
from pathlib import Path

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.append(_HERE)
import model_record as record  # noqa: E402
import sysml_text as st  # noqa: E402

DECOMPOSITION_ID = "decompose-the-system"
INTERFACES_ID = "define-the-interfaces"
PHASES = ("decomposition", "interfaces")
DEFAULT_METHODOLOGY = Path(__file__).resolve().parent / "product-development.yaml"
SYSTEM_DEFAULT = "SystemOfInterest"
PACKAGE = "Architecture"
OUTPUT_FILE = "architecture.sysml"
ARCHITECTURE_SUFFIX = "Architecture"
IN_CONTEXT_SUFFIX = "InContext"
KIND_DEF = "InterfaceKind"
NOT_MODELED = "NotModeledYet"  # doc: a component that is only a word
NOT_FOUND = "CoversUnknown"  # doc: the id of a requirement the model does not have
NO_ENTITIES = "NoExternalEntities"  # doc: the team says nothing is outside
REQUIREMENTS_FILE = "system_requirements.sysml"

IDENT = re.compile(r"^[A-Z][A-Za-z0-9]*$")
DECOMPOSITION_EXIT_IDS = (
    "has-subsystems", "each-part-described", "each-requirement-satisfied")
INTERFACES_EXIT_IDS = ("each-subsystem-connected", "each-context-interaction-assigned")
KINDS = ("material", "energy", "signal", "mechanical")
MIN_CHUNKS = 2

HEADER = (
    "// The parts of the system and what they exchange. The activities Decompose\n"
    "// the system and Define the interfaces read and change this file in place.\n"
    "// Edits by hand are kept.\n"
)

VIEW_NAMES = {"decomposition": "Decomposition", "interfaces": "Interconnections"}
VIEW_DESCRIPTIONS = {
    "decomposition": "The system, its subsystems, and their components.",
    "interfaces": "The subsystems and components of the system and what they exchange.",
}
CENTER_X = 640
CENTER_Y = 420
BOX_W = 200
BOX_H = 96
RADIUS = 300
ROW_Y = 320
COLUMN = 260
LEFT = 60
TOP = 60

_SA = None
_CONTEXT = None


class Result:
    def __init__(self, code, report, files, removed=None):
        self.code = code
        self.report = report
        self.files = files  # list of (relative Path, text) to write on apply
        self.removed = removed or []  # relative Paths to delete on apply


def _sa():
    """YAML helpers live with stakeholder analysis. This tool does not copy them."""
    global _SA
    if _SA is None:
        path = Path(__file__).resolve().parent / "stakeholder_analysis.py"
        spec = importlib.util.spec_from_file_location(
            "stakeholder_analysis_for_architecture", path
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _SA = module
    return _SA


def _context_tool():
    """The context is read by the activity that writes it."""
    global _CONTEXT
    if _CONTEXT is None:
        path = Path(__file__).resolve().parent / "context_diagram.py"
        spec = importlib.util.spec_from_file_location("context_for_architecture", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _CONTEXT = module
    return _CONTEXT


def load_yaml(text):
    return _sa().load_yaml(text)


def load_yaml_file(path):
    return _sa().load_yaml_file(path)


def dump_yaml(value):
    return _sa().dump_yaml(value)


def _relative_path(relative, label):
    path = Path(relative)
    if path.is_absolute() or ".." in path.parts or path.parts == ():
        raise _sa().MethodologyError(
            f"{label} must stay inside the model folder: {relative}"
        )
    return path


def _reject_doc(text, where):
    if "/*" in text or "*/" in text:
        raise _sa().MethodologyError(
            f"{where} cannot contain a comment delimiter"
        )


# ---------------------------------------------------------------- methodology


def load_methodology(path, activity_id=None):
    """Return (methodology id, activity) for one of the two activities here."""
    activity_id = activity_id or DECOMPOSITION_ID
    methodology_id, decomposition, interfaces = _load_activities(path)
    if activity_id == DECOMPOSITION_ID:
        return methodology_id, decomposition
    if activity_id == INTERFACES_ID:
        return methodology_id, interfaces
    raise _sa().MethodologyError(
        f"{path}: this tool does not run activity '{activity_id}'"
    )


def _load_activities(path):
    data = load_yaml_file(path)
    if not isinstance(data, dict):
        raise _sa().MethodologyError(f"{path}: the methodology file must be a mapping")
    methodology_id = data.get("id")
    if not isinstance(methodology_id, str) or not methodology_id:
        raise _sa().MethodologyError(f"{path}: missing methodology id")
    activities = data.get("activities")
    if not isinstance(activities, list):
        raise _sa().MethodologyError(f"{path}: activities must be a list")
    found = []
    for wanted, expected in (
        (DECOMPOSITION_ID, DECOMPOSITION_EXIT_IDS),
        (INTERFACES_ID, INTERFACES_EXIT_IDS),
    ):
        matches = [
            item for item in activities
            if isinstance(item, dict) and item.get("id") == wanted
        ]
        if len(matches) != 1:
            raise _sa().MethodologyError(
                f"{path}: expected exactly one activity '{wanted}'"
            )
        activity = matches[0]
        activity["method"] = _sa().merged_method(activity, path)
        _require_activity(activity, expected, path)
        found.append(activity)
    decomposition, interfaces = found
    if decomposition["register"] != interfaces["register"]:
        raise _sa().MethodologyError(
            f"{path}: {DECOMPOSITION_ID} and {INTERFACES_ID} must share one register"
        )
    return methodology_id, decomposition, interfaces


def _require_activity(activity, expected, path):
    method = activity["method"]
    steps = method.get("steps")
    if not isinstance(steps, list) or not steps:
        raise _sa().MethodologyError(
            f"{path}: {activity['id']} needs at least one method step"
        )
    for step in steps:
        if not isinstance(step, dict) or not isinstance(step.get("text"), str):
            raise _sa().MethodologyError(f"{path}: each method step needs a text")
    exit_rules = method.get("exit")
    if not isinstance(exit_rules, list):
        raise _sa().MethodologyError(f"{path}: {activity['id']} method.exit must be a list")
    found = []
    for rule in exit_rules:
        if not isinstance(rule, dict) or not isinstance(rule.get("id"), str):
            raise _sa().MethodologyError(f"{path}: each exit rule needs an id")
        if not isinstance(rule.get("text"), str):
            raise _sa().MethodologyError(
                f"{path}: exit rule '{rule.get('id')}' needs text"
            )
        if rule["id"] not in expected:
            raise _sa().MethodologyError(
                f"{path}: this tool does not check exit rule '{rule['id']}'"
            )
        found.append(rule["id"])
    missing = [rule_id for rule_id in expected if rule_id not in found]
    if missing:
        raise _sa().MethodologyError(
            f"{path}: {activity['id']} is missing exit rules: {', '.join(missing)}"
        )
    register = activity.get("register")
    outputs = activity.get("outputs")
    if not isinstance(register, str) or not register:
        raise _sa().MethodologyError(f"{path}: {activity['id']} is missing register")
    if not isinstance(outputs, dict):
        raise _sa().MethodologyError(f"{path}: {activity['id']} outputs must be a mapping")
    for key in ("architecture", "view", "state"):
        if not isinstance(outputs.get(key), str) or not outputs[key]:
            raise _sa().MethodologyError(f"{path}: outputs.{key} must be a relative path")
    for label, relative in (("register", register), *outputs.items()):
        _relative_path(relative, label)


# ---------------------------------------------------------------- what the folder already has


class Facts:
    """What the other files of the model say that the architecture uses."""

    def __init__(self, model_folder):
        self.folder = Path(model_folder)
        self.model = st.Model(self.folder)
        # part def name -> package, from the files this script does not write
        self.defined = {}
        for file, package, statement in self.model.definitions("part def"):
            if file != OUTPUT_FILE:
                self.defined.setdefault(statement.info.name, package)
        self.others = self._other_names()
        self.requirements, self.requirements_package = self._requirements()
        self.context_system, self.entities, self.roles, self.system_role = self._context()
        self.system = self._system()

    def _other_names(self):
        """Every other named element -> "a kind in package X".

        A chunk must not take one of these names: the explorer would find
        two elements with one name, and a reference (a need a requirement
        is derived from) could resolve to the chunk.
        """
        found = {}
        for file, document in self.model.documents():
            if file == OUTPUT_FILE:
                continue
            for package in document.packages():
                for child in st.nested(package):
                    info = child.info
                    named = info.is_def and info.keyword != "part" or info.keyword == "requirement"
                    if named and info.name:
                        found.setdefault(
                            info.name, f"a {info.what} in package {child.parent.info.name}")
        return found

    def _requirements(self):
        """({id: name} or None without the file, the package of the file or None)."""
        if REQUIREMENTS_FILE not in self.model:
            return None, None
        found, name = {}, None
        for package in self.model.document(REQUIREMENTS_FILE).packages():
            name = name or package.info.name
            for child in st.nested(package):
                if child.info.what == "requirement" and child.info.short:
                    found[child.info.short] = child.info.name
        return found, name

    def _context(self):
        """(system, {entity: interaction} or None, {entity: its part}, the part of the system)."""
        tool = _context_tool()
        try:
            data = tool.load(self.folder)
            _mid, activity = tool.load_methodology(DEFAULT_METHODOLOGY)
            found = tool.read_model(self.model, activity)
        except (_sa().YamlError, _sa().MethodologyError, tool._sa().YamlError,
                tool._sa().MethodologyError, ValueError):
            return None, None, {}, None
        if not isinstance(data, dict):
            return None, None, {}, None
        entities = {}
        for row in data.get("entities") or []:
            if isinstance(row, dict) and isinstance(row.get("name"), str):
                interaction = row.get("interaction")
                entities[row["name"]] = interaction if isinstance(interaction, str) else ""
        system = data.get("system") if isinstance(data.get("system"), str) else None
        roles = dict(found.roles) if found else {}
        return system, entities, roles, roles.get(system)

    def _system(self):
        if self.context_system and IDENT.fullmatch(self.context_system):
            return self.context_system
        try:
            data = _sa().load(self.folder)
        except (_sa().YamlError, _sa().MethodologyError, ValueError):
            data = None
        name = (data or {}).get("system")
        return name if isinstance(name, str) and IDENT.fullmatch(name) else SYSTEM_DEFAULT

    def taken_in_context(self):
        """The names of the features <System>InContext gets from SystemContext."""
        taken = set(self.roles.values())
        for _file, _package, statement in self.model.definitions("part def"):
            if statement.info.name == _context_tool().CONTEXT_DEF:
                taken.update(child.info.name for child in statement.children or []
                             if child.info.name)
        return taken


# ---------------------------------------------------------------- run


def register_path(methodology_path=None):
    _methodology_id, activity = load_methodology(methodology_path or DEFAULT_METHODOLOGY)
    return _relative_path(activity["register"], "register")


def validate_register(register, model_folder, methodology_path=None):
    """Return error strings. Empty means the register can be applied."""
    load_methodology(methodology_path or DEFAULT_METHODOLOGY)
    errors, _chunks, _interfaces, _system = _read_register(register, Path(model_folder))
    return errors


def execute(command, model_folder, methodology_path=None, activity_id=None,
            method=None, register=None, keep=None):
    """Run `check` or `apply`. `apply` writes Result.files; `check` does not.

    `activity_id` is decompose-the-system (the default) or
    define-the-interfaces. Both work on the same list. `method` picks one
    of the activity's methods; None keeps the recorded one (spec 0027).
    `register` is the list as it should be; None keeps what the model says.
    `keep` says which one is right when a project still has a register that
    disagrees with the model (spec 0113).
    """
    if command not in ("check", "apply"):
        raise _sa().MethodologyError(f"unknown command '{command}'")
    activity_id = activity_id or DECOMPOSITION_ID
    if activity_id not in (DECOMPOSITION_ID, INTERFACES_ID):
        raise _sa().MethodologyError(f"this tool does not run activity '{activity_id}'")
    phase = "interfaces" if activity_id == INTERFACES_ID else "decomposition"
    methodology_path = Path(methodology_path or DEFAULT_METHODOLOGY)
    model_folder = Path(model_folder)
    try:
        if not model_folder.is_dir():
            return Result(1, f"model folder does not exist: {model_folder}\n", [])
        methodology_id, decomposition, interfaces = _load_activities(methodology_path)
        _sa().choose_method(
            decomposition, methodology_path, model_folder,
            method if phase == "decomposition" else None, DECOMPOSITION_EXIT_IDS,
        )
        _sa().choose_method(
            interfaces, methodology_path, model_folder,
            method if phase == "interfaces" else None, INTERFACES_EXIT_IDS,
        )
        activity = interfaces if phase == "interfaces" else decomposition
        result = _analyse(model_folder, methodology_id, activity, phase, command,
                          register, keep)
    except st.SysmlTextError as exc:
        return Result(1, f"{exc}\nNothing was changed.\n", [])
    except (_sa().YamlError, _sa().MethodologyError, ValueError) as exc:
        return Result(1, f"{exc}\n", [])
    if command == "apply":
        record.write(model_folder, result.files, result.removed)
    return result


def load(model_folder, methodology_path=None, keep=None):
    """The subsystems and interfaces as a mapping, or None before there are any (spec 0113)."""
    model_folder = Path(model_folder)
    _mid, activity = load_methodology(methodology_path or DEFAULT_METHODOLOGY)
    current, _conflicts, _found, _rel = _current(Facts(model_folder), activity, keep)
    return current


def _current(facts, activity, keep=None):
    """(the list to go on with, conflict lines, what the model says, register path)."""
    found = read_model(facts.model, facts)

    def load_register(path):
        # one shape for a list from before spec 0069 and one from after it
        register = load_yaml_file(path)
        if not isinstance(register, dict):
            return register
        errors, chunks, interfaces, system = _read_register(register, facts=facts)
        if errors:
            return register
        return to_register(system, chunks, interfaces, _context_none(register))

    def expected(register):
        errors, chunks, interfaces, system = _read_register(register, facts=facts)
        if errors:
            return None
        prose = st.is_generated(facts.model.texts[OUTPUT_FILE])
        text = _architecture_sysml(facts, system, chunks, interfaces,
                                   _context_none(register), prose=prose)
        return read_model(st.Model(facts.folder, {OUTPUT_FILE: text}), facts).register

    relative = _relative_path(activity["register"], "register")
    current, conflicts, legacy = record.resolve(
        facts.folder, relative, load_register, found, expected, keep)
    return current, conflicts, found, legacy


# Every field a list before spec 0113 could have
REGISTER_FIELDS = ("system", "context", "subsystems", "chunks", "components", "elements", "interfaces",
                   "name", "description", "requirements", "from", "to", "item", "kind", "incidental")


def _analyse(model_folder, methodology_id, activity, phase, command, register=None, keep=None):
    facts = Facts(model_folder)
    current, conflicts, found, register_rel = _current(facts, activity, keep)
    if conflicts and keep is None and command == "apply":
        return Result(1, record.Conflict(register_rel.as_posix(), conflicts)
                      .report(activity["name"]), [])
    desired = current if register is None else register
    started = desired is not None
    errors, chunks, interfaces, system = _read_register(desired if started else {}, facts=facts)
    if errors:
        return Result(1, record.refused(activity["name"], errors), [])
    alone = _context_none(desired)
    requirement_ids = list(facts.requirements) if facts.requirements else []
    rules = _exit_rules(
        activity, chunks, interfaces, facts.entities, alone, requirement_ids)
    status = "done" if all(rule["met"] for rule in rules) else "open"
    notes = _notes(phase, chunks, list(facts.requirements or ()))
    outputs = activity["outputs"]
    sysml_rel = _relative_path(outputs["architecture"], "outputs.architecture")
    view_rel = _relative_path(outputs["view"], "outputs.view")
    state_rel = _relative_path(outputs["state"], "outputs.state")
    files, changes = [], []
    removed = [register_rel] if register_rel is not None else []
    seen = list(found.notes) if found else []
    seen += record.unknown_fields(model_folder, register_rel, load_yaml_file, REGISTER_FIELDS)
    wrote_model = bool(chunks or found or alone)
    if wrote_model:
        wanted = to_register(system, chunks, interfaces, alone)
        text, more = _merged(facts, found, system, chunks, interfaces, alone)
        seen += more
        after = read_model(st.Model(model_folder, {OUTPUT_FILE: text}), facts)
        record.check_read_back(wanted, after.register if after else None, "The architecture")
        if text != facts.model.texts.get(OUTPUT_FILE):
            files.append((sysml_rel, text))
        whole = after.whole or f"{system}{ARCHITECTURE_SUFFIX}"
        files.append((view_rel, _view_text(
            model_folder / view_rel, phase, whole, chunks, interfaces)))
        changes = record.change_lines(found.register if found else None, wanted)
    files.append((state_rel, _state_text(_state(
        methodology_id, activity, status, system, chunks, interfaces,
        rules, notes, wrote_model,
    ))))
    seen += record.dangling(model_folder, files, removed)
    report = _report(
        activity, phase, status, chunks, interfaces, rules, notes, files, command,
        about=record.report_lines(
            changes, seen, conflicts if command == "check" else [], removed),
        removed=removed)
    code = 0 if status == "done" else 2
    return Result(code, report, files, removed)


def to_register(system, chunks, interfaces, context_none=False):
    """The validated list as the plain mapping the tools pass around."""
    by_name = {chunk["name"]: chunk for chunk in chunks}

    def row(chunk):
        words = [e for e in chunk["elements"] if e not in chunk["children"]]
        return record.clean({
            "name": chunk["name"], "description": chunk["description"],
            "requirements": list(chunk["requirements"]),
            "components": [row(by_name[name]) for name in chunk["children"]] + words})

    ordered = sorted(interfaces, key=lambda interface: interface["external"])
    register = {
        "system": system,
        "subsystems": [row(chunk) for chunk in chunks if not chunk["parent"]],
        "interfaces": [record.clean({
            "from": interface["from"], "to": interface["to"], "item": interface["item"],
            "kind": interface["kind"], "incidental": interface["incidental"] or None})
            for interface in ordered]}
    if context_none:
        register["context"] = "none"
    return register


# ------------------------------------------------------------ reading the model

class Found:
    """The architecture as the model has it, and how the file spells it."""

    def __init__(self, notes):
        self.register = None
        self.notes = notes      # what was seen and is not on the list
        self.whole = ""         # the name of <System>Architecture
        self.in_context = ""    # the name of <System>InContext
        self.owns_system = False  # the system is defined in this file
        self.imports = set()
        self.roles = {}         # (parent or None, chunk) -> its part
        self.connections = {}   # (from, to, item) -> connection name
        self.satisfies = {}     # (chunk, requirement id) -> the statement as written
        self.docs = {}          # (chunk, word or unknown requirement id) -> doc name


_OLD_DOC = re.compile(r"^(?P<text>.*?)(?:(?:^| )Components not modeled yet: (?P<words>.*?)\.)?"
                      r"(?:(?:^| )Covers: (?P<covers>[^.]*)\.)?$", re.S)
_OLD_ITEM = re.compile(r"^(?P<item>.*?)(?: \((?P<tags>[a-z]+(?:, incidental)?)\))?\.?$", re.S)


def read_model(model, facts):
    """What architecture.sysml says as a Found, or None without its package."""
    document = model.document(OUTPUT_FILE)
    package = document.package(PACKAGE) if document else None
    if package is None:
        return None
    prose = st.is_generated(model.texts[OUTPUT_FILE])
    found = Found([])
    defs = {}
    for statement in package.children or []:
        info = statement.info
        if info.keyword == "import":
            found.imports.add(info.name.split("::")[0])
        elif info.what == "part def":
            defs[info.name] = statement
    whole = _whole(defs, facts)
    system = st.last(whole.info.supers[0]) if whole is not None else facts.system
    found.owns_system = system in defs
    found.whole = whole.info.name if whole is not None else ""
    register = {"system": system, "subsystems": [], "interfaces": []}
    found.register = register
    if NO_ENTITIES in st.docs(package):
        register["context"] = "none"
    placed, children = {}, {}

    def place(owner, parent):
        rows = []
        for part in st.members(owner, "part"):
            types = [st.last(name) for name in part.info.types]
            where = f"{OUTPUT_FILE} line {part.line}: {part.info.said_name or part.info.label}"
            name = types[0] if types else ""
            if name not in defs or name == system:
                found.notes.append(
                    f"{where} is not on the list, because "
                    + (f"{name} is not defined in this file." if name
                       else "it has no definition of its own."))
                continue
            if name in placed:
                found.notes.append(f"{where} is a second {name}. The list holds each part once.")
                continue
            placed[name] = parent
            found.roles[(parent, name)] = part.info.said_name
            children.setdefault(parent, {})[part.info.said_name] = name
            rows.append(_read_chunk(found, defs[name], facts, prose))
            below = place(defs[name], name)
            if below or rows[-1].get("components"):
                rows[-1]["components"] = below + rows[-1].get("components", [])
        return rows

    if whole is not None:
        register["subsystems"] = place(whole, None)
        _read_connections(found, whole, children, {}, prose)
    in_context = next((s for s in defs.values()
                       if _context_tool().CONTEXT_DEF in [st.last(n) for n in s.info.supers]), None)
    if in_context is not None:
        found.in_context = in_context.info.name
        role = facts.system_role or "system"
        outside = {part: name for name, part in facts.roles.items() if part != role}
        _read_connections(found, in_context, children, outside, prose, role)
    skip = {system, found.whole, found.in_context}
    for name, statement in defs.items():
        if name not in placed and name not in skip and "abstract" not in statement.info.prefixes:
            found.notes.append(f"{OUTPUT_FILE} line {statement.line}: {name} is defined and is no "
                               f"part of {system}, so it is not on the list.")
    for file, problem in model.unreadable.items():
        found.notes.append(f"{file} was not read: {problem}")
    return found


def _whole(defs, facts):
    """The statement of <System>Architecture, or None."""
    candidates = [s for s in defs.values() if s.info.supers
                  and _context_tool().CONTEXT_DEF not in [st.last(n) for n in s.info.supers]]
    for statement in candidates:
        if statement.info.name == st.last(statement.info.supers[0]) + ARCHITECTURE_SUFFIX:
            return statement
    return next((s for s in candidates if st.last(s.info.supers[0]) == facts.system), None)


def _read_chunk(found, statement, facts, prose):
    name = statement.info.name
    said = st.docs(statement)
    text, words, requirements = said.get("", ""), [], []
    if prose:
        match = _OLD_DOC.match(text)
        text = "" if match["text"].strip() == "Description: not set." else match["text"]
        words = [word.strip() for word in (match["words"] or "").split(", ") if word.strip()]
        requirements = [r.strip() for r in (match["covers"] or "").split(", ") if r.strip()]
    for label, word in said.items():
        if label.startswith(NOT_MODELED):
            words.append(word)
            found.docs[(name, word)] = label
        elif label.startswith(NOT_FOUND):
            requirements.append(word)
            found.docs[(name, word)] = label
    by_name = {called: rid for rid, called in (facts.requirements or {}).items()}
    for child in statement.children or []:
        if not child.info.keyword.startswith("satisfy"):
            continue
        info = child.info
        target = st.last((info.references or info.types or [info.name])[0] or info.short)
        if target in (facts.requirements or {}):
            rid = target
        elif target in by_name:
            rid = by_name[target]
        elif target in facts.others:
            found.notes.append(f"{OUTPUT_FILE} line {child.line}: {name} satisfies {target}, which "
                               f"is not in {REQUIREMENTS_FILE}, so it is not on the list.")
            continue
        else:
            rid = target
        if rid not in requirements:
            requirements.append(rid)
            found.satisfies[(name, rid)] = " ".join(child.text[child.start:child.end].split())
    return record.clean({"name": name, "description": text, "requirements": requirements,
                         "components": words})


def _read_connections(found, owner, children, outside, prose, system_role=None):
    """The connections of <System>Architecture, or of <System>InContext."""
    def chunk_at(path):
        steps = re.split(r"::|\.", path)
        if system_role is not None:
            if steps[0] != system_role:
                return outside.get(path)
            steps = steps[1:]
        name = None
        for step in steps:
            name = children.get(name, {}).get(step)
            if name is None:
                return None
        return name

    for statement in st.members(owner, "connection"):
        info = statement.info
        ends = [chunk_at(path) for path in info.ends]
        item = st.docs(statement).get("", "")
        kind = st.word_value(st.attribute(statement, "kind"))
        incidental = st.word_value(st.attribute(statement, "incidental")) == "true"
        if prose:
            match = _OLD_ITEM.match(item)
            tags = (match["tags"] or "").split(", ")
            if all(tag in KINDS + ("incidental", "") for tag in tags):
                item = match["item"]
                kind = kind or next((tag for tag in tags if tag in KINDS), None)
                incidental = incidental or "incidental" in tags
            else:
                item = item[:-1] if item.endswith(".") else item
        problem = None
        if len(ends) != 2 or None in ends:
            problem = "does not join two parts of the list"
        elif not item:
            problem = "has no text that says what passes"
        if problem:
            found.notes.append(f"{OUTPUT_FILE} line {statement.line}: {info.label} {problem}, so it "
                               "is not on the list.")
            continue
        found.register["interfaces"].append(record.clean({
            "from": ends[0], "to": ends[1], "item": item, "kind": kind,
            "incidental": incidental or None}))
        found.connections[(ends[0], ends[1], item)] = info.name


def _merged(facts, found, system, chunks, interfaces, alone):
    """(the new text of the file, notes): what differs from the model, in place."""
    text = facts.model.texts.get(OUTPUT_FILE)
    new = _architecture_sysml(facts, system, chunks, interfaces, alone, found)
    if found is None:
        return st.merge(None if st.is_generated(text) else text, new, new, OUTPUT_FILE)
    errors, was, was_interfaces, was_system = _read_register(
        found.register, facts=facts, lenient=True)
    if errors:
        raise _sa().MethodologyError(
            "The architecture in the model has errors:\n  - " + "\n  - ".join(errors))
    base = _architecture_sysml(facts, was_system, was, was_interfaces,
                               _context_none(found.register), found,
                               prose=st.is_generated(text), base=True)
    return st.merge(text, base, new, OUTPUT_FILE)


# ---------------------------------------------------------------- register


def _one_line(value, where, errors, required=False):
    if value is None:
        value = ""
    if not isinstance(value, str):
        errors.append(f"{where} must be a string")
        return ""
    text = " ".join(value.split())
    try:
        _reject_doc(text, where)
    except _sa().MethodologyError as exc:
        errors.append(str(exc))
        return ""
    if required and not text:
        errors.append(f"{where} must not be empty")
    return text


def _read_register(register, model_folder=None, facts=None, lenient=False):
    """(errors, chunks, interfaces, system). `lenient` takes a requirement or a
    name outside the system as it is: the model may say what is gone elsewhere."""
    if not isinstance(register, dict):
        return ["the list must be a mapping"], [], [], None
    facts = facts or Facts(model_folder)
    errors = []
    raw_system = register.get("system", None)
    if raw_system in (None, ""):
        system = facts.system
    elif not isinstance(raw_system, str) or not IDENT.fullmatch(raw_system):
        errors.append(f"system must be an UpperCamelCase name, got {raw_system!r}")
        system = None
    else:
        system = raw_system
    defined = facts.defined
    others = facts.others
    requirement_ids = None if lenient else facts.requirements
    entities = facts.entities or {}
    reserved = {PACKAGE, KIND_DEF}
    if system:
        reserved.update({system, system + ARCHITECTURE_SUFFIX, system + IN_CONTEXT_SUFFIX})
    if "subsystems" in register and "chunks" in register:
        errors.append("the list has both subsystems and chunks: keep subsystems")
    if "subsystems" in register or "chunks" not in register:
        raw_chunks = _flatten(register.get("subsystems", []), errors)
        list_key = "components"
    else:
        # a register written before spec 0069
        raw_chunks = register.get("chunks", [])
        list_key = "elements"
        if raw_chunks is None:
            raw_chunks = []
        if not isinstance(raw_chunks, list):
            errors.append("chunks must be a list")
            raw_chunks = []
    chunks = []
    seen = set()
    for index, raw in enumerate(raw_chunks):
        where = raw.get("_where", f"chunks[{index}]") if isinstance(raw, dict) else f"chunks[{index}]"
        if not isinstance(raw, dict):
            errors.append(f"{where} must be a mapping")
            continue
        name = raw.get("name")
        if not isinstance(name, str) or not IDENT.fullmatch(name):
            errors.append(f"{where}.name must be UpperCamelCase, got {name!r}")
            continue
        if name in seen:
            errors.append(f"'{name}' is listed twice: a subsystem or component is listed once")
            continue
        if name in reserved:
            errors.append(f"the name '{name}' is used by the generated model")
            continue
        if name in defined:
            errors.append(
                f"the name '{name}' is already a part def in package {defined[name] or 'another file'}"
            )
            continue
        if name in others:
            errors.append(
                f"the name '{name}' is already {others[name]}: choose another name, "
                f"such as {name}Module"
            )
            continue
        seen.add(name)
        description = _one_line(raw.get("description"), f"{name}.description", errors)
        elements = []
        raw_elements = raw.get(list_key, [])
        if raw_elements is None:
            raw_elements = []
        if not isinstance(raw_elements, list):
            errors.append(f"{name}.{list_key} must be a list")
            raw_elements = []
        for position, element in enumerate(raw_elements):
            text = _one_line(element, f"{name}.{list_key}[{position}]", errors, required=True)
            if text:
                elements.append(text)
        covered = []
        raw_requirements = raw.get("requirements", [])
        if raw_requirements is None:
            raw_requirements = []
        if not isinstance(raw_requirements, list):
            errors.append(f"{name}.requirements must be a list")
            raw_requirements = []
        for requirement in raw_requirements:
            if not isinstance(requirement, str) or not requirement.strip():
                errors.append(f"{name}.requirements must list requirement ids")
                continue
            requirement = requirement.strip()
            if requirement_ids is not None and requirement not in requirement_ids:
                errors.append(
                    f"{name}.requirements {requirement!r} is not a requirement in {REQUIREMENTS_FILE}"
                )
                continue
            if requirement not in covered:
                covered.append(requirement)
        chunks.append({
            "name": name,
            "description": description,
            "elements": elements,
            "requirements": covered,
        })
    chunk_names = {chunk["name"] for chunk in chunks}
    _nest(chunks, errors)
    raw_interfaces = register.get("interfaces", [])
    if raw_interfaces is None:
        raw_interfaces = []
    if not isinstance(raw_interfaces, list):
        errors.append("interfaces must be a list")
        raw_interfaces = []
    interfaces = []
    for index, raw in enumerate(raw_interfaces):
        where = f"interfaces[{index}]"
        if not isinstance(raw, dict):
            errors.append(f"{where} must be a mapping")
            continue
        ends = []
        bad = False
        for key in ("from", "to"):
            end = raw.get(key)
            if not isinstance(end, str) or not end:
                errors.append(
                    f"{where}.{key} must name a subsystem, a component, or something on the context")
                bad = True
                continue
            if end not in chunk_names and end not in entities and not lenient:
                errors.append(
                    f"{where}.{key} {end!r} is neither a subsystem, a component, nor a name on the context"
                )
                bad = True
                continue
            ends.append(end)
        if bad:
            continue
        source, target = ends
        if source == target:
            errors.append(f"{where} connects {source} to itself")
            continue
        if source not in chunk_names and target not in chunk_names:
            errors.append(
                f"{where} has no part of the system: {source} and {target} are both outside it")
            continue
        outside = source if source not in chunk_names else target
        if outside not in chunk_names and outside not in facts.roles and not lenient:
            errors.append(
                f"{where}: {outside} has no part in the SystemContext of the model yet. Apply "
                "Define the system context first.")
            continue
        item = _one_line(raw.get("item"), f"{where}.item", errors, required=True)
        if item and not re.search(r"[A-Za-z]", item):
            errors.append(f"{where}.item must contain a word")
            item = ""
        kind = raw.get("kind")
        if kind in (None, ""):
            kind = None
        elif not isinstance(kind, str) or kind.strip().lower() not in KINDS:
            errors.append(f"{where}.kind {kind!r} is not one of {', '.join(KINDS)}")
            kind = None
        else:
            kind = kind.strip().lower()
        incidental = raw.get("incidental", None)
        if incidental in (None, ""):
            incidental = False
        elif not isinstance(incidental, bool):
            errors.append(f"{where}.incidental must be true or false, got {incidental!r}")
            incidental = False
        if not item:
            continue
        interfaces.append({
            "from": source,
            "to": target,
            "item": item,
            "kind": kind,
            "incidental": incidental,
            "external": source not in chunk_names or target not in chunk_names,
        })
    if errors:
        return errors, [], [], system
    return [], chunks, interfaces, system


def _flatten(raw_subsystems, errors):
    """The subsystems and their components as one list, in reading order.

    A component written as a mapping becomes an entry of its own, and its
    parent's component list keeps its name, so _nest makes it a part of
    the parent. A component written as a word stays a word in the list.
    """
    if raw_subsystems is None:
        return []
    if not isinstance(raw_subsystems, list):
        errors.append("subsystems must be a list")
        return []
    out = []

    def walk(items, where):
        for index, raw in enumerate(items):
            here = f"{where}[{index}]"
            if not isinstance(raw, dict):
                out.append(raw)  # reported as "must be a mapping"
                continue
            entry = {key: value for key, value in raw.items() if key != "components"}
            entry["_where"] = here
            components = raw.get("components", [])
            names = []
            nested = []
            if components is None:
                components = []
            if isinstance(components, list):
                for item in components:
                    if isinstance(item, dict):
                        names.append(item.get("name"))
                        nested.append(item)
                    else:
                        names.append(item)
                entry["components"] = names
            else:
                entry["components"] = components  # reported as "must be a list"
            out.append(entry)
            if nested:
                walk(nested, f"{here}.components")

    walk(raw_subsystems, "subsystems")
    return out


def _nest(chunks, errors):
    """An element that is itself a chunk is a part of the chunk that lists it.

    Sets each chunk's ``parent`` (a chunk name or None) and ``children``
    (chunk names, in the order the register lists them). An element in
    two chunks, or a chunk inside itself, is an error.
    """
    by_name = {chunk["name"]: chunk for chunk in chunks}
    for chunk in chunks:
        chunk["parent"] = None
        chunk["children"] = []
    for chunk in chunks:
        for element in chunk["elements"]:
            child = by_name.get(element)
            if child is None:
                continue
            if child is chunk:
                errors.append(f"'{chunk['name']}' lists itself as a component")
                continue
            if child["parent"] is not None:
                errors.append(
                    f"'{element}' is a component of both "
                    f"'{child['parent']}' and '{chunk['name']}'"
                )
                continue
            child["parent"] = chunk["name"]
            chunk["children"].append(element)
    for chunk in chunks:
        seen = {chunk["name"]}
        parent = chunk["parent"]
        while parent is not None:
            if parent in seen:
                errors.append(f"'{chunk['name']}' is inside itself through '{parent}'")
                break
            seen.add(parent)
            parent = by_name[parent]["parent"]
    for chunk in chunks:
        depth, parent, hops = 0, chunk["parent"], 0
        while parent is not None and hops < len(chunks):
            depth += 1
            hops += 1
            parent = by_name[parent]["parent"]
        chunk["depth"] = depth
        chunk["kind"] = "subsystem" if depth == 0 else "component"


def _path(chunk_name, chunks, roles):
    """The usage path of a chunk inside the whole: cleaningMechanism.vacuumMotor."""
    by_name = {chunk["name"]: chunk for chunk in chunks}
    names = []
    current = by_name.get(chunk_name)
    while current is not None:
        names.append(_part_name(current["name"], current.get("parent"), roles))
        current = by_name.get(current.get("parent"))
    return ".".join(reversed(names))


def _part_name(name, parent, roles):
    return roles.get((parent, name)) or _role(name)


# ---------------------------------------------------------------- rules and notes


def _context_none(register):
    """True when the register records that the system has no external entities."""
    if not isinstance(register, dict):
        return False
    note = register.get("context")
    return isinstance(note, str) and note.strip().lower() == "none"


def _exit_rules(activity, chunks, interfaces, entities, context_none=False,
                requirement_ids=()):
    by_id = {rule["id"]: rule["text"] for rule in activity["method"]["exit"]}
    subsystems = [chunk for chunk in chunks if not chunk.get("parent")]
    by_name = {chunk["name"]: chunk for chunk in chunks}
    undescribed = [chunk["name"] for chunk in chunks if not chunk["description"]]
    connected = set()
    carried = set()
    for interface in interfaces:
        for end in (interface["from"], interface["to"]):
            if end in by_name:
                # an interface of a component is one of its subsystem too
                current = by_name[end]
                while current is not None:
                    connected.add(current["name"])
                    current = by_name.get(current.get("parent"))
            else:
                carried.add(end)
    alone = [chunk["name"] for chunk in subsystems if chunk["name"] not in connected]
    interacting = [
        name for name, interaction in (entities or {}).items() if interaction
    ]
    unassigned = [name for name in interacting if name not in carried]
    # An empty context used to pass: nothing was unassigned, so the rule
    # was met. A missing context, or one with no entities, is not done
    # unless the team recorded context: none (spec 0097).
    context_empty = not entities
    if context_none and context_empty:
        context_detail = []
    elif context_empty:
        context_detail = [
            "The system context has no external entities. Define the system "
            "context first, or record context: none when the team says the "
            "system has none."
        ]
    else:
        context_detail = [
            f"No subsystem or component carries the interaction with {name}."
            for name in unassigned
        ]
    if len(subsystems) >= MIN_CHUNKS:
        count_detail = []
    elif subsystems:
        count_detail = [
            f"The list has one subsystem. A decomposition has at least {MIN_CHUNKS}."]
    else:
        count_detail = ["The list has no subsystems."]
    nothing = ["There are no subsystems to check."]
    checks = {
        "has-subsystems": (len(subsystems) >= MIN_CHUNKS, count_detail),
        "each-part-described": (
            bool(chunks) and not undescribed,
            [f"{name} has no description." for name in undescribed]
            or ([] if chunks else nothing),
        ),
        "each-subsystem-connected": (
            bool(chunks) and not alone,
            [f"{name} has no interface, and none of its components has one." for name in alone]
            or ([] if chunks else nothing),
        ),
        "each-context-interaction-assigned": (
            bool(chunks) and not unassigned and (not context_empty or context_none),
            context_detail or ([] if chunks else nothing),
        ),
        # Every system requirement is carried by a subsystem or a component.
        # A product-specific part (power, communication) is not a check.
        "each-requirement-satisfied": _requirement_coverage(chunks, requirement_ids, nothing),
    }
    rules = []
    for rule in activity["method"]["exit"]:
        met, detail = checks[rule["id"]]
        item = {"id": rule["id"], "met": met, "text": by_id[rule["id"]]}
        if not met:
            item["detail"] = detail
        rules.append(item)
    return rules


def _requirement_coverage(chunks, requirement_ids, nothing):
    """(met, detail) for each-requirement-satisfied.

    Met when every system requirement is on at least one subsystem or
    component. No requirements means there is nothing left unsatisfied.
    A missing power part or communication part is not part of this check.
    """
    covered = {item for chunk in chunks for item in chunk.get("requirements") or []}
    missing = [item for item in requirement_ids or [] if item not in covered]
    if not chunks:
        return False, list(nothing)
    if not missing:
        return True, []
    return False, [
        f"{item} is satisfied by no subsystem or component." for item in missing
    ]


def _notes(phase, chunks, requirement_ids):
    """Notes for the decomposition. They never keep the activity open.

    Uncovered requirements are an exit rule, not a note. A subsystem that
    covers nothing is only a note. A product-specific part, such as power
    or communication, is never a reason to keep the activity open.
    """
    if phase != "decomposition" or not chunks or not requirement_ids:
        return []
    # a subsystem covers what its components cover
    by_name = {chunk["name"]: chunk for chunk in chunks}

    def covers(chunk):
        return bool(chunk["requirements"]) or any(
            covers(by_name[child]) for child in chunk.get("children", []))

    notes = [
        f"{chunk['name']} covers no system requirement."
        for chunk in chunks if not chunk.get("parent") and not covers(chunk)
    ]
    return notes


# ---------------------------------------------------------------- SysML


def _role(name):
    return name[0].lower() + name[1:]


def _sentence(text):
    body = " ".join(text.split())
    if body and body[-1] not in ".!?":
        body += "."
    return body


def _interface_text(interface):
    text = interface["item"]
    tags = []
    if interface["kind"]:
        tags.append(interface["kind"])
    if interface["incidental"]:
        tags.append("incidental")
    if tags:
        text = f"{text} ({', '.join(tags)})"
    return _sentence(text)


def _connection_name(item, used):
    # the 's of "the carrier's battery" belongs to its word
    words = re.findall(r"[A-Za-z][A-Za-z0-9]*",
                       re.sub("(?<=[A-Za-z])['\u2019](?=[A-Za-z])", "", item))
    if not words:
        base = "interface"
    else:
        base = words[0].lower() + "".join(word[:1].upper() + word[1:] for word in words[1:])
    name = base
    number = 2
    while name in used:
        name = f"{base}{number}"
        number += 1
    used.add(name)
    return name


def _connection_names(interfaces, found, used):
    """A name for each interface: the one the file has, or a new one from the item.

    An interface whose item changed keeps its name when nothing else joins
    the same two parts.
    """
    known = dict(found.connections) if found else {}
    keys = [(i["from"], i["to"], i["item"]) for i in interfaces]
    names = {key: known.pop(key) for key in keys if key in known}
    left = [key for key in keys if key not in names]
    for key in left:
        same = [k for k in known if k[:2] == key[:2]]
        if len(same) == 1 and sum(k[:2] == key[:2] for k in left) == 1:
            names[key] = known.pop(same[0])
    used = used | set(names.values()) | set(known.values())
    for key in keys:
        if not names.get(key):
            names[key] = _connection_name(key[2], used)
    return [names[key] for key in keys]


def _old_doc(chunk, satisfied):
    """The text of a part as it was before spec 0113."""
    bits = [_sentence(chunk["description"]) if chunk["description"] else "Description: not set."]
    others = [e for e in chunk["elements"] if e not in chunk.get("children", [])]
    if others:
        bits.append("Components not modeled yet: " + ", ".join(others) + ".")
    unsatisfied = [r for r in chunk["requirements"] if r not in satisfied]
    if unsatisfied:
        bits.append("Covers: " + ", ".join(unsatisfied) + ".")
    return " ".join(bits)


def _numbered(chunk, words, label, found):
    """The doc lines for words that have no element of their own."""
    known = found.docs if found else {}
    used = {name for (owner, _word), name in known.items() if owner == chunk["name"]}
    lines, number = [], 1
    for word in words:
        name = known.get((chunk["name"], word))
        while name is None or name not in used:
            name = f"{label}{number}"
            number += 1
            if name in used:
                name = None
                continue
            used.add(name)
        lines.append(f"        doc {name} /* {word} */")
    return lines


def _architecture_sysml(facts, system, chunks, interfaces, context_none=False,
                        found=None, prose=False, base=False):
    """The text of architecture.sysml.

    A part that covers a requirement of system_requirements.sysml satisfies
    it, so the Traceability view draws the line from the requirement to the
    part (spec 0088). `found` gives the names the file already uses. `prose`
    gives the form from before spec 0113, and `base` what the file holds now:
    both are only compared with.
    """
    system_name = system or SYSTEM_DEFAULT
    owner = facts.defined.get(system_name)
    if base and found.owns_system:
        owner = None
    known = set(facts.requirements or ()) if facts.requirements_package else set()
    if base:
        known = {rid for _chunk, rid in found.satisfies}

    def satisfied(chunk):
        if base:
            return [r for r in chunk["requirements"] if (chunk["name"], r) in found.satisfies]
        return [r for r in chunk["requirements"] if r in known]

    roles = found.roles if found else {}
    same_system = found is not None and found.register["system"] == system_name
    whole = same_system and found.whole or system_name + ARCHITECTURE_SUFFIX
    in_context = same_system and found.in_context or system_name + IN_CONTEXT_SUFFIX
    internal = [interface for interface in interfaces if not interface["external"]]
    external = [interface for interface in interfaces if interface["external"]]
    if prose:
        external = []
    kinds = not prose and any(i["kind"] for i in interfaces)
    satisfies = any(satisfied(chunk) for chunk in chunks)
    imports = []
    if not prose and any(i["incidental"] for i in interfaces):
        imports.append("ScalarValues")
    if owner:
        imports.append(owner)
    if satisfies:
        imports.append(facts.requirements_package)
    if external:
        imports.append(facts.defined.get(_context_tool().CONTEXT_DEF) or _context_tool().PACKAGE)
    imports = [name for n, name in enumerate(imports) if name and name not in imports[:n]]
    if base:
        imports = [name for name in imports if name in found.imports]
    lines = [(st.GENERATED if prose else HEADER).rstrip("\n"), f"package {PACKAGE} {{"]
    lines += [f"    private import {name}::*;" for name in imports]
    if imports:
        lines.append("")
    if context_none and not prose:
        lines += [f"    doc {NO_ENTITIES} /* The team says the system has no external entities. */",
                  ""]
    if kinds:
        lines += [f"    enum def {KIND_DEF} {{", "        doc /* What passes through an interface. */"]
        lines += [f"        enum {kind};" for kind in KINDS]
        lines += ["    }", ""]
    if not owner:
        said = "System of interest named in the architecture register." if prose \
            else "The system of interest."
        lines += [f"    part def {system_name} {{", f"        doc /* {said} */", "    }", ""]
    for chunk in chunks:
        lines.append(f"    part def {chunk['name']} {{")
        covered = satisfied(chunk)
        if prose:
            lines.append(f"        doc /* {_old_doc(chunk, covered)} */")
        else:
            if chunk["description"]:
                lines.append(f"        doc /* {chunk['description']} */")
            words = [e for e in chunk["elements"] if e not in chunk["children"]]
            lines += _numbered(chunk, words, NOT_MODELED, found)
            lines += _numbered(chunk, [r for r in chunk["requirements"] if r not in covered],
                               NOT_FOUND, found)
        # its components are parts of it
        for child in chunk.get("children", []):
            lines.append(f"        part {st.spell(_part_name(child, chunk['name'], roles))} : {child};")
        for requirement in covered:
            spelled = found.satisfies.get((chunk["name"], requirement)) if found else None
            lines.append("        " + (spelled or f"satisfy '{requirement}';"))
        lines += ["    }", ""]
    lines.append(f"    part def {whole} :> {system_name} {{")
    lines.append(
        f"        doc /* The subsystems of {system_name} and the interfaces between its parts. */"
    )
    top = [chunk for chunk in chunks if not chunk.get("parent")]
    used = {_part_name(chunk["name"], None, roles) for chunk in top}
    for chunk in top:
        lines.append(f"        part {st.spell(_part_name(chunk['name'], None, roles))} : {chunk['name']};")

    def connect(interface, name, start, end):
        lines.append(f"        connection {st.spell(name)} connect {st.spell(start)} to {st.spell(end)} {{")
        if prose:
            lines.append(f"            doc /* {_interface_text(interface)} */")
        else:
            lines.append(f"            doc /* {interface['item']} */")
            if interface["kind"]:
                lines.append(f"            attribute kind : {KIND_DEF} = "
                             f"{KIND_DEF}::{interface['kind']};")
            if interface["incidental"]:
                lines.append("            attribute incidental : Boolean = true;")
        lines.append("        }")

    if internal:
        lines.append("")
    for interface, name in zip(internal, _connection_names(internal, found, used)):
        connect(interface, name, _path(interface["from"], chunks, roles),
                _path(interface["to"], chunks, roles))
    lines.append("    }")
    if external:
        role = facts.system_role or "system"
        names = {chunk["name"] for chunk in chunks}

        def end(name):
            if name in names:
                return f"{role}.{_path(name, chunks, roles)}"
            return facts.roles.get(name) or _role(name)

        lines += [
            "", f"    part def {in_context} :> {_context_tool().CONTEXT_DEF} {{",
            "        doc /* The system in its context: which part takes part in each interaction. */",
            f"        part :>> {st.spell(role)} : {whole};", ""]
        for interface, name in zip(external, _connection_names(
                external, found, facts.taken_in_context())):
            connect(interface, name, end(interface["from"]), end(interface["to"]))
        lines.append("    }")
    return "\n".join(lines + ["}", ""])


# ---------------------------------------------------------------- views


def _top_left(center_x, center_y):
    return {
        "x": int(round(center_x - BOX_W / 2)),
        "y": int(round(center_y - BOX_H / 2)),
    }


def _view_text(path, phase, whole_name, chunks, interfaces=None):
    elements = []
    positions = {}
    count = len(chunks)
    if phase == "decomposition":
        # a tree: the whole on top, its chunks below it, and the parts of
        # a chunk below that chunk
        whole = f"{PACKAGE}::{whole_name}"
        elements.append(whole)
        children = {}
        for chunk in chunks:
            children.setdefault(chunk.get("parent"), []).append(chunk["name"])
        column = [0]

        def place(name, depth):
            kids = children.get(name, [])
            xs = [place(kid, depth + 1) for kid in kids]
            if xs:
                x = (xs[0] + xs[-1]) // 2
            else:
                x = LEFT + column[0] * COLUMN
                column[0] += 1
            positions[f"{PACKAGE}::{name}"] = {"x": x, "y": TOP + (depth + 1) * ROW_Y}
            return x

        xs = [place(name, 0) for name in children.get(None, [])]
        positions[whole] = {"x": (xs[0] + xs[-1]) // 2 if xs else LEFT, "y": TOP}
        for chunk in chunks:
            elements.append(f"{PACKAGE}::{chunk['name']}")
    else:
        # only the chunks a connection touches (spec 0074): a chunk with
        # no connection would stand alone on the circle. With no connection
        # yet, every chunk is listed, so there is something to connect.
        attached = set()
        for interface in interfaces or []:
            if not interface["external"]:
                attached.update((interface["from"], interface["to"]))
        if attached:
            chunks = [chunk for chunk in chunks if chunk["name"] in attached]
            count = len(chunks)
        for index, chunk in enumerate(chunks):
            element_id = f"{PACKAGE}::{chunk['name']}"
            elements.append(element_id)
            angle = -math.pi / 2 + (2 * math.pi * index / max(count, 1))
            positions[element_id] = _top_left(
                CENTER_X + RADIUS * math.cos(angle),
                CENTER_Y + RADIUS * math.sin(angle),
            )
    existing = None
    existed = path.is_file()
    if existed:
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            loaded = None
        if isinstance(loaded, dict):
            existing = loaded
    return _merge_view(existing, existed, elements, positions, phase)


def _merge_view(existing, existed, elements, positions, phase):
    current = existing or {}
    nodes = current.get("nodes") if isinstance(current.get("nodes"), dict) else {}
    merged = {}
    for element_id in elements:
        kept = _point(nodes.get(element_id))
        if kept is not None:
            merged[element_id] = kept
    # a new element does not go on top of one whose position was kept
    for element_id in elements:
        if element_id in merged:
            continue
        spot = dict(positions[element_id])
        while any(abs(spot["x"] - p["x"]) < BOX_W and abs(spot["y"] - p["y"]) < BOX_H
                  for p in merged.values()):
            spot["x"] += COLUMN
        merged[element_id] = spot
    name = current.get("name")
    if not isinstance(name, str) or not name.strip():
        name = VIEW_NAMES[phase]
    description = current.get("description")
    if not isinstance(description, str) or not description.strip():
        description = VIEW_DESCRIPTIONS[phase]
    if existed and isinstance(current.get("options"), dict):
        options = current["options"]
    else:
        options = {}  # follow the explorer's Display defaults
    hidden = current.get("hiddenEdges")
    if not isinstance(hidden, list):
        hidden = []
    view = current.get("view") if isinstance(current.get("view"), dict) else None
    document = {
        "version": 1,
        "name": name,
        "description": description,
        "elements": elements,
        "nodes": merged,
        "hiddenEdges": hidden,
        "view": view,
        "options": options,
    }
    return json.dumps(document, indent=2) + "\n"


def _point(value):
    if not isinstance(value, dict):
        return None
    x, y = value.get("x"), value.get("y")
    if isinstance(x, bool) or isinstance(y, bool):
        return None
    if isinstance(x, (int, float)) and isinstance(y, (int, float)):
        return {"x": x, "y": y}
    return None


# ---------------------------------------------------------------- state and report


def _state(methodology_id, activity, status, system, chunks, interfaces, rules, notes, wrote_model):
    state = {
        "methodology": methodology_id,
        "activity": activity["id"],
        "method": activity["method"]["chosen"],
        "status": status,
    }
    if system:
        state["system"] = system
    if wrote_model:
        state["outputs"] = [
            activity["outputs"]["architecture"],
            activity["outputs"]["view"],
        ]
    if chunks:
        by_parent = {}
        for chunk in chunks:
            by_parent.setdefault(chunk.get("parent"), []).append(chunk)

        def rows(parent):
            out = []
            for chunk in by_parent.get(parent, []):
                row = {
                    "name": chunk["name"],
                    "described": bool(chunk["description"]),
                    "requirements": chunk["requirements"],
                }
                below = rows(chunk["name"])
                if below:
                    row["components"] = below
                out.append(row)
            return out

        state["subsystems"] = rows(None)
    if interfaces:
        rows = []
        for interface in interfaces:
            row = {
                "from": interface["from"],
                "to": interface["to"],
                "item": interface["item"],
            }
            if interface["kind"]:
                row["kind"] = interface["kind"]
            if interface["incidental"]:
                row["incidental"] = True
            if interface["external"]:
                row["external"] = True
            rows.append(row)
        state["interfaces"] = rows
    state["hints"] = list(notes or [])
    state["exit"] = rules
    return state


def _state_text(state):
    return (
        "# Written by system_architecture.py. "
        "The parts and interfaces are in architecture.sysml.\n"
        + dump_yaml(state)
    )


def _report(activity, phase, status, chunks, interfaces, rules, notes, files, command,
            about=(), removed=()):
    lines = [f"{activity['name']} is {status}.", ""]
    summary = activity.get("summary")
    if isinstance(summary, str) and summary:
        lines.append(summary)
        lines.append("")
    lines.extend(_sa().method_lines(activity, command))
    lines.extend(about)
    if chunks:
        subsystems = [chunk for chunk in chunks if not chunk.get("parent")]
        components = len(chunks) - len(subsystems)
        lines.append(f"Subsystems: {len(subsystems)}"
                     + (f", components: {components}" if components else ""))
        for chunk in chunks:
            covers = ", ".join(chunk["requirements"]) or "no requirement"
            described = chunk["description"] or "no description"
            indent = "  " * (chunk.get("depth", 0) + 1)
            lines.append(f"{indent}{chunk['name']} — {described} — {covers}")
        lines.append("")
    if interfaces:
        outside = sum(bool(interface["external"]) for interface in interfaces)
        lines.append(f"Interfaces: {len(interfaces)} "
                     f"({len(interfaces) - outside} inside the system, {outside} to the outside)")
        for interface in interfaces:
            where = "outside" if interface["external"] else "inside"
            lines.append(
                f"  {interface['from']} -> {interface['to']} — {_interface_text(interface)} — {where}"
            )
        lines.append("")
    lines.append("Exit:")
    for rule in rules:
        mark = "met" if rule["met"] else "open"
        lines.append(f"  [{mark}] {rule['text']}")
        for detail in rule.get("detail", []):
            lines.append(f"         {detail}")
    lines.append("")
    if phase == "decomposition" and chunks:
        lines.append("Requirement coverage (does not block done):")
        if notes:
            lines.extend(f"  - {note}" for note in notes)
        else:
            lines.append("  - none")
        lines.append("")
    if files:
        written = ", ".join(relative.as_posix() for relative, _text in files)
        if command == "apply":
            lines.append(f"Wrote {written}.")
        else:
            lines.append(f"apply would write {written}.")
    lines.extend(record.removed_lines(removed, command))
    lines.append(f"Status: {status}")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=(
            "Check or apply Decompose the system, or Define the interfaces "
            "with --activity interfaces."
        )
    )
    parser.add_argument("command", choices=("check", "apply"))
    parser.add_argument("model_folder", type=Path)
    parser.add_argument(
        "--methodology",
        type=Path,
        default=None,
        help="activities file (default: product-development.yaml beside this script)",
    )
    parser.add_argument(
        "--activity",
        choices=PHASES,
        default="decomposition",
        help="decomposition (the chunks, default) or interfaces (what they exchange)",
    )
    parser.add_argument(
        "--method",
        default=None,
        help="the activity's method to use; apply records it (default: the recorded one)",
    )
    parser.add_argument(
        "--keep",
        choices=record.KEEP,
        default=None,
        help="which one is right when process/architecture.yaml and the model disagree",
    )
    args = parser.parse_args(argv)
    activity_id = INTERFACES_ID if args.activity == "interfaces" else DECOMPOSITION_ID
    result = execute(
        args.command, args.model_folder, args.methodology, activity_id, args.method,
        keep=args.keep,
    )
    sys.stdout.write(result.report)
    return result.code


if __name__ == "__main__":
    sys.exit(main())
