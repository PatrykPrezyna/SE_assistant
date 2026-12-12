"""Decomposition and interfaces: check a register and write the SysML it implies.

Two activities share this script and one register, process/architecture.yaml
(spec 0026). Both are defined in product-development.yaml:

    decompose-the-system     subsystems and components   (--activity decomposition)
    define-the-interfaces    what they exchange          (--activity interfaces)

The register lists the system's subsystems; each subsystem lists its
components, which may list components of their own (spec 0069). A
subsystem is a "chunk" in Ulrich and Eppinger's method; in this file a
"chunk" is any subsystem or component, flattened into one list with a
parent. Registers written before spec 0069 (`chunks:` with `elements:`)
are still read.

The team fills in the register in a model folder. This script does not
invent a subsystem, a component, or an interface. It checks the register against the exit
rules of the chosen activity and, on `apply`, writes architecture.sysml,
that activity's view, and its process state.

    python methodology/system_architecture.py check <model-folder>
    python methodology/system_architecture.py apply <model-folder>
    python methodology/system_architecture.py apply <model-folder> --activity interfaces

Exit codes: 0 when every exit rule is met, 2 when the activity is still
open, 1 when the register or the methodology file is malformed.

An interface between two parts of the system is written as a SysML
connection. An interface between a part and something outside the system
is kept in the part's text and in the process state, and is not drawn as a connection:
the outside thing is part of the context, not of the system.
"""

import argparse
import importlib.util
import json
import math
import re
import sys
from pathlib import Path

DECOMPOSITION_ID = "decompose-the-system"
INTERFACES_ID = "define-the-interfaces"
PHASES = ("decomposition", "interfaces")
DEFAULT_METHODOLOGY = Path(__file__).resolve().parent / "product-development.yaml"
SYSTEM_DEFAULT = "SystemOfInterest"
PACKAGE = "Architecture"
OUTPUT_FILE = "architecture.sysml"
ARCHITECTURE_SUFFIX = "Architecture"
CONTEXT_REGISTER = "process/context.yaml"
REQUIREMENTS_FILE = "system_requirements.sysml"

IDENT = re.compile(r"^[A-Z][A-Za-z0-9]*$")
DECOMPOSITION_EXIT_IDS = ("has-subsystems", "each-part-described")
INTERFACES_EXIT_IDS = ("each-subsystem-connected", "each-context-interaction-assigned")
KINDS = ("material", "energy", "signal", "mechanical")
MIN_CHUNKS = 2

GENERATED_NOTE = (
    "Generated from process/architecture.yaml by system_architecture.py. "
    "Edit the register and run the tool again. Hand edits to this file are overwritten."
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

_PART_DEF = re.compile(r"(?m)^[ \t]*part def ([A-Z][A-Za-z0-9]*)\b")
_PACKAGE = re.compile(r"(?m)^[ \t]*package\s+(\w+)\b")
# Any other named definition, and a requirement usage such as a need:
# `requirement def X`, `use case def X`, `requirement <'NEED-6'> X : ...`.
_OTHER_NAME = re.compile(
    r"(?m)^[ \t]*(?:abstract[ \t]+)?((?:[a-z]+[ \t]+)*?[a-z]+[ \t]+def|requirement)"
    r"[ \t]+(?:<'[^']*'>[ \t]+)?([A-Za-z_][A-Za-z0-9_]*)\b")
_REQUIREMENT = re.compile(r"requirement\s+<'([^']+)'>\s+([A-Z][A-Za-z0-9]*)\b")

_SA = None


class Result:
    def __init__(self, code, report, files):
        self.code = code
        self.report = report
        self.files = files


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


def _defined_elsewhere(model_folder, own_file):
    """part def name -> package, from the .sysml files this script does not write."""
    found = {}
    for path in sorted(model_folder.glob("*.sysml"), key=lambda item: item.name):
        if path.name == own_file:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        package = _PACKAGE.search(text)
        package_name = package.group(1) if package else ""
        for name in _PART_DEF.findall(text):
            found.setdefault(name, package_name)
    return found


def _names_elsewhere(model_folder, own_file):
    """Every other named element -> "kind in package", from files this script does not write.

    A chunk must not take one of these names: the explorer would find two
    elements with one name, and a reference (a need a requirement is
    derived from) could resolve to the chunk.
    """
    found = {}
    for path in sorted(model_folder.glob("*.sysml"), key=lambda item: item.name):
        if path.name == own_file:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        package = _PACKAGE.search(text)
        package_name = package.group(1) if package else ""
        for kind, name in _OTHER_NAME.findall(text):
            kind = " ".join(kind.split())
            found.setdefault(name, f"a {kind} in package {package_name or 'another file'}")
    return found


def _context(model_folder):
    """(system, {entity name: interaction}) from the context register, or (None, None)."""
    path = model_folder / CONTEXT_REGISTER
    if not path.is_file():
        return None, None
    try:
        data = load_yaml_file(path)
    except _sa().YamlError:
        return None, None
    if not isinstance(data, dict):
        return None, None
    entities = {}
    for row in data.get("entities") or []:
        if isinstance(row, dict) and isinstance(row.get("name"), str):
            interaction = row.get("interaction")
            entities[row["name"]] = interaction if isinstance(interaction, str) else ""
    system = data.get("system") if isinstance(data.get("system"), str) else None
    return system, entities


def _requirement_ids(model_folder):
    """Requirement ids in system_requirements.sysml, or None when it does not exist."""
    path = model_folder / REQUIREMENTS_FILE
    if not path.is_file():
        return None
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None
    stripped = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    stripped = re.sub(r"//[^\n]*", "", stripped)
    return [match.group(1) for match in _REQUIREMENT.finditer(stripped)]


def _requirements_package(model_folder):
    """The package system_requirements.sysml declares, or None."""
    path = model_folder / REQUIREMENTS_FILE
    if not path.is_file():
        return None
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None
    stripped = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    stripped = re.sub(r"//[^\n]*", "", stripped)
    match = _PACKAGE.search(stripped)
    return match.group(1) if match else None


def _system_fallback(model_folder):
    system, _entities = _context(model_folder)
    if system and IDENT.fullmatch(system):
        return system
    path = model_folder / "process" / "stakeholders.yaml"
    if path.is_file():
        try:
            data = load_yaml_file(path)
        except _sa().YamlError:
            data = None
        if isinstance(data, dict) and isinstance(data.get("system"), str):
            if IDENT.fullmatch(data["system"]):
                return data["system"]
    return SYSTEM_DEFAULT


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
            method=None):
    """Run `check` or `apply`. `apply` writes Result.files; `check` does not.

    `activity_id` is decompose-the-system (the default) or
    define-the-interfaces. Both read the same register. `method` picks one
    of the activity's methods; None keeps the recorded one (spec 0027).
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
        result = _analyse(model_folder, methodology_id, activity, phase, command)
    except (_sa().YamlError, _sa().MethodologyError) as exc:
        return Result(1, f"{exc}\n", [])
    if command == "apply":
        for relative, text in result.files:
            _write(model_folder / relative, text)
    return result


def _analyse(model_folder, methodology_id, activity, phase, command):
    register_rel = _relative_path(activity["register"], "register")
    register_file = model_folder / register_rel
    if not register_file.is_file():
        return _missing_register(model_folder, methodology_id, activity, phase, register_rel, command)
    try:
        register = load_yaml_file(register_file)
    except _sa().YamlError as exc:
        return Result(1, f"{exc}\nModel files were not changed.\n", [])
    errors, chunks, interfaces, system = _read_register(register, model_folder)
    if errors:
        lines = [f"{activity['name']} was not applied.", "", "The register has errors:"]
        lines.extend(f"  - {error}" for error in errors)
        lines.append("")
        lines.append("Model files were not changed.")
        return Result(1, "\n".join(lines) + "\n", [])
    _context_system, entities = _context(model_folder)
    rules = _exit_rules(
        activity, chunks, interfaces, entities, _context_none(register))
    status = "done" if all(rule["met"] for rule in rules) else "open"
    notes = _notes(phase, chunks, _requirement_ids(model_folder))
    outputs = activity["outputs"]
    sysml_rel = _relative_path(outputs["architecture"], "outputs.architecture")
    view_rel = _relative_path(outputs["view"], "outputs.view")
    state_rel = _relative_path(outputs["state"], "outputs.state")
    defined = _defined_elsewhere(model_folder, sysml_rel.name)
    files = []
    wrote_model = False
    if chunks:
        files.append((sysml_rel, _architecture_sysml(
            system, chunks, interfaces, defined,
            _requirement_ids(model_folder), _requirements_package(model_folder),
        )))
        files.append((
            view_rel,
            _view_text(model_folder / view_rel, phase, system, chunks, defined, interfaces),
        ))
        wrote_model = True
    files.append((state_rel, _state_text(_state(
        methodology_id, activity, status, system, chunks, interfaces,
        rules, notes, wrote_model,
    ))))
    report = _report(activity, phase, status, chunks, interfaces, rules, notes, files, command)
    code = 0 if status == "done" else 2
    return Result(code, report, files)


def _missing_register(model_folder, methodology_id, activity, phase, register_rel, command):
    rules = []
    for rule in activity["method"]["exit"]:
        rules.append({
            "id": rule["id"],
            "met": False,
            "text": rule["text"],
            "detail": ["The register file is missing."],
        })
    system = _system_fallback(model_folder)
    state = _state(methodology_id, activity, "open", system, [], [], rules, [], False)
    files = [
        (register_rel, _register_template(model_folder, system)),
        (_relative_path(activity["outputs"]["state"], "outputs.state"), _state_text(state)),
    ]
    report = _report(activity, phase, "open", [], [], rules, [], files, command, missing=True)
    return Result(2, report, files)


def _register_template(model_folder, system):
    lines = [
        "# Architecture register. Two activities read it: Decompose the system",
        "# and Define the interfaces.",
        "# Edit this file, then run:",
        "#   python methodology/system_architecture.py apply <model-folder>",
        "#   python methodology/system_architecture.py apply <model-folder> --activity interfaces",
        "#",
        "# A subsystem has an UpperCamelCase name and a one-line description.",
        "# requirements (the ids it covers) and components are optional. A component",
        "# is written like a subsystem and becomes a part of it; a component that is",
        "# only a word (a thermostat) is noted in the subsystem's text.",
        "#",
        "# subsystems:",
        "#   - name: Heating",
        "#     description: Keeps the box warm",
        "#     requirements: [REQ-1]",
        "#     components:",
        "#       - name: Heater",
        "#         description: Turns power into heat",
        "#       - a thermostat",
        "#",
        "# An interface has from, to, and item. from and to are subsystem or",
        "# component names; one of",
        "# them may be a name from the context. kind is optional: material, energy,",
        "# signal, or mechanical (mounting, support, or a force). incidental is",
        "# optional: true for an interaction nobody intended. A carrier such as a",
        "# frame is not linked to every part it holds.",
        "# context: none — only when the team says the system has no external",
        "# entities. Without a context, Define the interfaces stays open.",
        "#",
    ]
    ids = _requirement_ids(model_folder)
    if ids:
        lines.append("# Requirements in system_requirements.sysml: " + ", ".join(ids))
    _context_system, entities = _context(model_folder)
    if entities:
        lines.append("# Names on the context: " + ", ".join(entities))
    lines.append("")
    lines.append(f"system: {system}")
    lines.append("subsystems: []")
    lines.append("interfaces: []")
    lines.append("")
    return "\n".join(lines)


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


def _read_register(register, model_folder):
    if not isinstance(register, dict):
        return ["the register must be a mapping"], [], [], None
    errors = []
    raw_system = register.get("system", None)
    if raw_system in (None, ""):
        system = _system_fallback(model_folder)
    elif not isinstance(raw_system, str) or not IDENT.fullmatch(raw_system):
        errors.append(f"system must be an UpperCamelCase name, got {raw_system!r}")
        system = None
    else:
        system = raw_system
    defined = _defined_elsewhere(model_folder, OUTPUT_FILE)
    others = _names_elsewhere(model_folder, OUTPUT_FILE)
    requirement_ids = _requirement_ids(model_folder)
    _context_system, entities = _context(model_folder)
    entities = entities or {}
    reserved = {PACKAGE}
    if system:
        reserved.update({system, system + ARCHITECTURE_SUFFIX})
    if "subsystems" in register and "chunks" in register:
        errors.append("the register has both subsystems and chunks: keep subsystems")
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
            if end not in chunk_names and end not in entities:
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


def _path(chunk_name, chunks):
    """The usage path of a chunk inside the whole: cleaningMechanism.vacuumMotor."""
    by_name = {chunk["name"]: chunk for chunk in chunks}
    names = []
    current = by_name.get(chunk_name)
    while current is not None:
        names.append(_role(current["name"]))
        current = by_name.get(current.get("parent"))
    return ".".join(reversed(names))


# ---------------------------------------------------------------- rules and notes


def _context_none(register):
    """True when the register records that the system has no external entities."""
    if not isinstance(register, dict):
        return False
    note = register.get("context")
    return isinstance(note, str) and note.strip().lower() == "none"


def _exit_rules(activity, chunks, interfaces, entities, context_none=False):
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
            f"The register has one subsystem. A decomposition has at least {MIN_CHUNKS}."]
    else:
        count_detail = ["The register has no subsystems."]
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
    }
    rules = []
    for rule in activity["method"]["exit"]:
        met, detail = checks[rule["id"]]
        item = {"id": rule["id"], "met": met, "text": by_id[rule["id"]]}
        if not met:
            item["detail"] = detail
        rules.append(item)
    return rules


def _notes(phase, chunks, requirement_ids):
    """Requirement coverage, for the decomposition. It never keeps the activity open."""
    if phase != "decomposition" or not chunks or not requirement_ids:
        return []
    covered = {item for chunk in chunks for item in chunk["requirements"]}
    notes = [
        f"{requirement} is covered by no subsystem or component."
        for requirement in requirement_ids if requirement not in covered
    ]
    # a subsystem covers what its components cover
    by_name = {chunk["name"]: chunk for chunk in chunks}

    def covers(chunk):
        return bool(chunk["requirements"]) or any(
            covers(by_name[child]) for child in chunk.get("children", []))

    notes.extend(
        f"{chunk['name']} covers no system requirement."
        for chunk in chunks if not chunk.get("parent") and not covers(chunk)
    )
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
    words = re.findall(r"[A-Za-z][A-Za-z0-9]*", item)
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


def _chunk_doc(chunk, satisfied):
    """The part's text is its description (spec 0092). What the model
    already holds is not repeated: a covered requirement that is written
    as a satisfy, and the interfaces, which the register and the views
    hold. Only what the model cannot hold yet stays in the text."""
    bits = [_sentence(chunk["description"]) if chunk["description"] else "Description: not set."]
    # components with a name are parts of this one; the others are words
    others = [e for e in chunk["elements"] if e not in chunk.get("children", [])]
    if others:
        bits.append("Components not modeled yet: " + ", ".join(others) + ".")
    # a requirement no satisfy can name (no system_requirements.sysml, or an unknown id)
    unsatisfied = [r for r in chunk["requirements"] if r not in satisfied]
    if unsatisfied:
        bits.append("Covers: " + ", ".join(unsatisfied) + ".")
    return " ".join(bits)


def _architecture_sysml(system, chunks, interfaces, defined,
                        requirement_ids=None, requirements_package=None):
    """The text of architecture.sysml. A part that covers a requirement of
    system_requirements.sysml satisfies it, so the Traceability view draws
    the line from the requirement to the part (spec 0088)."""
    system_name = system or SYSTEM_DEFAULT
    owner = defined.get(system_name)
    known = set(requirement_ids or ()) if requirements_package else set()

    def satisfied(chunk):
        return [r for r in chunk["requirements"] if r in known]
    lines = [
        f"// {GENERATED_NOTE}",
        f"// {system_name}{ARCHITECTURE_SUFFIX} is {system_name} with its subsystems; a subsystem holds its",
        "// components. An interface inside the system is a connection. An interface to something",
        "// outside the system is kept in the register (process/architecture.yaml).",
        f"package {PACKAGE} {{",
    ]
    satisfies = any(satisfied(chunk) for chunk in chunks)
    if owner:
        lines.append(f"    private import {owner}::*;")
    if satisfies and requirements_package != owner:
        lines.append(f"    private import {requirements_package}::*;")
    if owner or satisfies:
        lines.append("")
    if not owner:
        lines.append(f"    part def {system_name} {{")
        lines.append("        doc /* System of interest named in the architecture register. */")
        lines.append("    }")
        lines.append("")
    for chunk in chunks:
        lines.append(f"    part def {chunk['name']} {{")
        lines.append(f"        doc /* {_chunk_doc(chunk, satisfied(chunk))} */")
        # its components are parts of it
        for child in chunk.get("children", []):
            lines.append(f"        part {_role(child)} : {child};")
        for requirement in satisfied(chunk):
            lines.append(f"        satisfy '{requirement}';")
        lines.append("    }")
        lines.append("")
    lines.append(f"    part def {system_name}{ARCHITECTURE_SUFFIX} :> {system_name} {{")
    lines.append(
        f"        doc /* The subsystems of {system_name} and the interfaces between its parts. */"
    )
    top = [chunk for chunk in chunks if not chunk.get("parent")]
    for chunk in top:
        lines.append(f"        part {_role(chunk['name'])} : {chunk['name']};")
    used = {_role(chunk["name"]) for chunk in top}
    internal = [interface for interface in interfaces if not interface["external"]]
    if internal:
        lines.append("")
    for interface in internal:
        cname = _connection_name(interface["item"], used)
        lines.append(
            f"        connection {cname} connect {_path(interface['from'], chunks)} "
            f"to {_path(interface['to'], chunks)} {{"
        )
        lines.append(f"            doc /* {_interface_text(interface)} */")
        lines.append("        }")
    lines.append("    }")
    lines.append("}")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------- views


def _top_left(center_x, center_y):
    return {
        "x": int(round(center_x - BOX_W / 2)),
        "y": int(round(center_y - BOX_H / 2)),
    }


def _view_text(path, phase, system, chunks, defined, interfaces=None):
    system_name = system or SYSTEM_DEFAULT
    elements = []
    positions = {}
    count = len(chunks)
    if phase == "decomposition":
        # a tree: the whole on top, its chunks below it, and the parts of
        # a chunk below that chunk
        whole = f"{PACKAGE}::{system_name}{ARCHITECTURE_SUFFIX}"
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
        "register": activity["register"],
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
        "Re-run the tool after editing the register.\n"
        + dump_yaml(state)
    )


def _report(activity, phase, status, chunks, interfaces, rules, notes, files, command, missing=False):
    lines = [f"{activity['name']} is {status}.", ""]
    summary = activity.get("summary")
    if isinstance(summary, str) and summary:
        lines.append(summary)
        lines.append("")
    lines.extend(_sa().method_lines(activity, command))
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
    elif missing:
        lines.append("Register: missing.")
        lines.append("")
    if interfaces:
        lines.append(f"Interfaces: {len(interfaces)}")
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
    lines.append(f"Status: {status}")
    return "\n".join(lines) + "\n"


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
        if not text.endswith("\n"):
            handle.write("\n")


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
    args = parser.parse_args(argv)
    activity_id = INTERFACES_ID if args.activity == "interfaces" else DECOMPOSITION_ID
    result = execute(
        args.command, args.model_folder, args.methodology, activity_id, args.method
    )
    sys.stdout.write(result.report)
    return result.code


if __name__ == "__main__":
    sys.exit(main())
