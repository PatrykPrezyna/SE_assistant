"""Context diagram: check a register and write the SysML it implies.

The activity is defined in product-development.yaml (steps, kinds, prompts,
exit rules, output paths). The team fills in process/context.yaml in a
model folder. This script does not invent entities. It checks the register
and, on `apply`, writes a context part plus a view.

A part def that stakeholder analysis (or another file) already wrote is
reused. This file does not define it again. OperationalContext stays the
list of who has a stake. SystemContext is the boundary: the system and
what crosses it.

    python methodology/context_diagram.py check <model-folder>
    python methodology/context_diagram.py apply <model-folder>

Exit codes: 0 when every exit rule is met, 2 when the activity is still
open, 1 when the register or the methodology file is malformed. The
prompts never change that code.
"""

import argparse
import importlib.util
import json
import math
import re
import sys
from pathlib import Path

ACTIVITY_ID = "define-system-context"
STAKEHOLDER_REGISTER = "process/stakeholders.yaml"
DEFAULT_METHODOLOGY = Path(__file__).resolve().parent / "product-development.yaml"
SYSTEM_DEFAULT = "SystemOfInterest"
PACKAGE = "Context"
BASE_DEF = "ExternalEntity"
CONTEXT_DEF = "SystemContext"
SYSTEM_ROLE = "system"

IDENT = re.compile(r"^[A-Z][A-Za-z0-9]*$")
EXIT_IDS = ("has-system", "has-entity", "each-has-kind", "each-has-interaction")
PROMPT_IDS = ("power-data-material", "place")
DIRECTIONS = ("in", "out", "both")

GENERATED_NOTE = (
    "Generated from process/context.yaml by context_diagram.py. "
    "Edit the register and run the tool again. Hand edits to this file are overwritten."
)

VIEW_NAME = "Context"
VIEW_DESCRIPTION = (
    "The system of interest in the middle, and the people, systems, "
    "and places that interact with it."
)
CENTER_X = 640
CENTER_Y = 420
BOX_W = 200
BOX_H = 96
RADIUS = 340

_PART_DEF = re.compile(r"(?m)^[ \t]*part def ([A-Z][A-Za-z0-9]*)\b")
_PACKAGE = re.compile(r"(?m)^[ \t]*package\s+(\w+)\b")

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
            "stakeholder_analysis_for_context", path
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


def load_methodology(path):
    data = load_yaml_file(path)
    if not isinstance(data, dict):
        raise _sa().MethodologyError(f"{path}: the methodology file must be a mapping")
    methodology_id = data.get("id")
    if not isinstance(methodology_id, str) or not methodology_id:
        raise _sa().MethodologyError(f"{path}: missing methodology id")
    activities = data.get("activities")
    if not isinstance(activities, list):
        raise _sa().MethodologyError(f"{path}: activities must be a list")
    matches = [
        item for item in activities
        if isinstance(item, dict) and item.get("id") == ACTIVITY_ID
    ]
    if len(matches) != 1:
        raise _sa().MethodologyError(
            f"{path}: expected exactly one activity '{ACTIVITY_ID}'"
        )
    activity = matches[0]
    activity["method"] = _sa().merged_method(activity, path)
    _require_activity(activity, path)
    return methodology_id, activity


def _require_activity(activity, path):
    method = activity.get("method")
    if not isinstance(method, dict):
        raise _sa().MethodologyError(f"{path}: {ACTIVITY_ID} is missing method")
    steps = method.get("steps")
    if not isinstance(steps, list) or not steps:
        raise _sa().MethodologyError(
            f"{path}: {ACTIVITY_ID} needs at least one method step"
        )
    for step in steps:
        if not isinstance(step, dict) or not isinstance(step.get("text"), str):
            raise _sa().MethodologyError(f"{path}: each method step needs a text")
    kinds = method.get("kinds")
    if not isinstance(kinds, list) or not kinds:
        raise _sa().MethodologyError(f"{path}: {ACTIVITY_ID} needs kinds")
    seen = set()
    sysml_names = {BASE_DEF, CONTEXT_DEF}
    for kind in kinds:
        if not isinstance(kind, dict):
            raise _sa().MethodologyError(f"{path}: a kind must be a mapping")
        kid = kind.get("id")
        label = kind.get("label")
        sysml = kind.get("sysml")
        if not isinstance(kid, str) or not kid:
            raise _sa().MethodologyError(f"{path}: a kind is missing id")
        if kid in seen:
            raise _sa().MethodologyError(f"{path}: duplicate kind '{kid}'")
        seen.add(kid)
        if not isinstance(label, str) or not label:
            raise _sa().MethodologyError(f"{path}: kind '{kid}' is missing label")
        if not isinstance(sysml, str) or not IDENT.fullmatch(sysml):
            raise _sa().MethodologyError(
                f"{path}: kind '{kid}' sysml name must be UpperCamelCase"
            )
        if sysml in sysml_names:
            raise _sa().MethodologyError(
                f"{path}: kind '{kid}' sysml name '{sysml}' is reserved"
            )
        sysml_names.add(sysml)
        doc = kind.get("doc", "")
        if not isinstance(doc, str):
            raise _sa().MethodologyError(f"{path}: kind '{kid}' doc must be a string")
        _reject_doc(doc, f"kind '{kid}' doc")
    prompts = method.get("prompts")
    if not isinstance(prompts, list):
        raise _sa().MethodologyError(f"{path}: {ACTIVITY_ID} method.prompts must be a list")
    found_prompts = []
    for prompt in prompts:
        if not isinstance(prompt, dict) or not isinstance(prompt.get("id"), str):
            raise _sa().MethodologyError(f"{path}: each prompt needs an id")
        if not isinstance(prompt.get("text"), str) or not prompt["text"]:
            raise _sa().MethodologyError(
                f"{path}: prompt '{prompt.get('id')}' needs text"
            )
        if prompt["id"] not in PROMPT_IDS:
            raise _sa().MethodologyError(
                f"{path}: this tool does not print prompt '{prompt['id']}'"
            )
        found_prompts.append(prompt["id"])
    missing_prompts = [pid for pid in PROMPT_IDS if pid not in found_prompts]
    if missing_prompts:
        raise _sa().MethodologyError(
            f"{path}: {ACTIVITY_ID} is missing prompts: {', '.join(missing_prompts)}"
        )
    exit_rules = method.get("exit")
    if not isinstance(exit_rules, list):
        raise _sa().MethodologyError(f"{path}: {ACTIVITY_ID} method.exit must be a list")
    found = []
    for rule in exit_rules:
        if not isinstance(rule, dict) or not isinstance(rule.get("id"), str):
            raise _sa().MethodologyError(f"{path}: each exit rule needs an id")
        if not isinstance(rule.get("text"), str):
            raise _sa().MethodologyError(
                f"{path}: exit rule '{rule.get('id')}' needs text"
            )
        if rule["id"] not in EXIT_IDS:
            raise _sa().MethodologyError(
                f"{path}: this tool does not check exit rule '{rule['id']}'"
            )
        found.append(rule["id"])
    missing = [rule_id for rule_id in EXIT_IDS if rule_id not in found]
    if missing:
        raise _sa().MethodologyError(
            f"{path}: {ACTIVITY_ID} is missing exit rules: {', '.join(missing)}"
        )
    register = activity.get("register")
    outputs = activity.get("outputs")
    if not isinstance(register, str) or not register:
        raise _sa().MethodologyError(f"{path}: {ACTIVITY_ID} is missing register")
    if not isinstance(outputs, dict):
        raise _sa().MethodologyError(f"{path}: {ACTIVITY_ID} outputs must be a mapping")
    for key in ("context", "view", "state"):
        if not isinstance(outputs.get(key), str) or not outputs[key]:
            raise _sa().MethodologyError(f"{path}: outputs.{key} must be a relative path")
    for label, relative in (("register", register), *outputs.items()):
        _relative_path(relative, label)


def validate_register(register, methodology_path=None):
    """Return error strings. Empty means the register can be applied."""
    if not isinstance(register, dict):
        return ["the register must be a mapping"]
    _methodology_id, activity = load_methodology(
        methodology_path or DEFAULT_METHODOLOGY
    )
    errors, _entities, _system, _purpose = _read_register(activity, register)
    return errors


def execute(command, model_folder, methodology_path=None, method=None):
    """Run `check` or `apply`. `apply` writes Result.files; `check` does not.

    `method` picks one of the activity's methods; None keeps the recorded
    one (spec 0027).
    """
    if command not in ("check", "apply"):
        raise _sa().MethodologyError(f"unknown command '{command}'")
    methodology_path = Path(methodology_path or DEFAULT_METHODOLOGY)
    model_folder = Path(model_folder)
    try:
        if not model_folder.is_dir():
            return Result(1, f"model folder does not exist: {model_folder}\n", [])
        methodology_id, activity = load_methodology(methodology_path)
        _sa().choose_method(
            activity, methodology_path, model_folder, method, EXIT_IDS
        )
        result = _analyse(model_folder, methodology_id, activity, command)
    except (_sa().YamlError, _sa().MethodologyError) as exc:
        return Result(1, f"{exc}\n", [])
    if command == "apply":
        for relative, text in result.files:
            _write(model_folder / relative, text)
    return result


def _analyse(model_folder, methodology_id, activity, command):
    register_rel = _relative_path(activity["register"], "register")
    register_path = model_folder / register_rel
    if not register_path.is_file():
        return _missing_register(methodology_id, activity, register_rel, command)
    try:
        register = load_yaml_file(register_path)
    except _sa().YamlError as exc:
        return Result(1, f"{exc}\nModel files were not changed.\n", [])
    errors, entities, system, purpose = _read_register(activity, register)
    if errors:
        lines = [f"{activity['name']} was not applied.", "", "The register has errors:"]
        lines.extend(f"  - {error}" for error in errors)
        lines.append("")
        lines.append("Model files were not changed.")
        return Result(1, "\n".join(lines) + "\n", [])
    defined = _defined_elsewhere(model_folder)
    _mark_owners(entities, system, defined)
    rules = _exit_rules(activity, entities, system, purpose)
    status = "done" if all(rule["met"] for rule in rules) else "open"
    notes = _people_notes(model_folder, entities)
    outputs = activity["outputs"]
    sysml_rel = _relative_path(outputs["context"], "outputs.context")
    view_rel = _relative_path(outputs["view"], "outputs.view")
    state_rel = _relative_path(outputs["state"], "outputs.state")
    files = [
        (sysml_rel, _context_sysml(activity, entities, system, purpose)),
        (view_rel, _view_text(model_folder / view_rel, entities, system)),
        (state_rel, _state_text(_state(
            methodology_id, activity, status, system, purpose,
            entities, rules, True, notes,
        ))),
    ]
    report = _report(activity, status, entities, rules, files, command, notes=notes)
    code = 0 if status == "done" else 2
    return Result(code, report, files)


def _missing_register(methodology_id, activity, register_rel, command):
    rules = []
    for rule in activity["method"]["exit"]:
        if rule["id"] == "has-system":
            detail = ["The register file is missing."]
        elif rule["id"] == "has-entity":
            detail = ["The register file is missing."]
        else:
            detail = ["Waiting for a list of external entities."]
        rules.append({
            "id": rule["id"],
            "met": False,
            "text": rule["text"],
            "detail": detail,
        })
    state = _state(methodology_id, activity, "open", None, "", [], rules, False)
    files = [
        (register_rel, _register_template(activity)),
        (_relative_path(activity["outputs"]["state"], "outputs.state"), _state_text(state)),
    ]
    report = _report(activity, "open", [], rules, files, command, missing=True)
    return Result(2, report, files)


def _people_notes(model_folder, entities):
    """People on the context who are not on the stakeholder list (spec 0025).

    A person who interacts with the system is a stakeholder, so the context
    takes its people from the stakeholder list. A person who is only here
    is reported. The note never keeps the activity open. Returns None when
    the context names no person.
    """
    people = [entity["name"] for entity in entities if entity["kind_id"] == "person"]
    if not people:
        return None
    path = Path(model_folder) / STAKEHOLDER_REGISTER
    listed = None
    if path.is_file():
        try:
            data = load_yaml_file(path)
        except _sa().YamlError:
            data = None
        rows = data.get("stakeholders") if isinstance(data, dict) else None
        if isinstance(rows, list):
            listed = {
                row.get("name") for row in rows
                if isinstance(row, dict) and isinstance(row.get("name"), str)
            }
    if listed is None:
        return ["There is no stakeholder list yet. Identify stakeholders comes first."]
    return [
        f"{name} is on the context and not on the stakeholder list."
        for name in people if name not in listed
    ]


def _defined_elsewhere(model_folder):
    """part def name -> package, from .sysml files other than context.sysml.

    context.sysml is about to be rewritten, so names that exist only there
    are defined again by this apply.
    """
    found = {}
    for path in sorted(model_folder.glob("*.sysml"), key=lambda item: item.name):
        if path.name == "context.sysml":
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


def _mark_owners(entities, system, defined):
    """Record which package already defines a name this file should reuse."""
    if system:
        system["defined_in"] = defined.get(system["name"]) or ""
    for entity in entities:
        entity["defined_in"] = defined.get(entity["name"]) or ""


def _register_template(activity):
    kinds = ", ".join(item["id"] for item in activity["method"]["kinds"])
    directions = ", ".join(DIRECTIONS)
    return (
        "# Context register for Define the system context.\n"
        "# Edit this file, then run:\n"
        "#   python methodology/context_diagram.py apply <model-folder>\n"
        "#\n"
        f"# kind is one of: {kinds}\n"
        f"# direction is optional: {directions}\n"
        "# name is UpperCamelCase (Surgeon, PowerSupply, OperatingRoom).\n"
        "# interaction is one short line about what crosses the boundary.\n"
        "# purpose is one line. A part def already in the model is reused.\n"
        "# People come from the stakeholder list (process/stakeholders.yaml).\n"
        "\n"
        f"system: {SYSTEM_DEFAULT}\n"
        'purpose: ""\n'
        "entities: []\n"
    )


def _read_register(activity, register):
    errors = []
    if not isinstance(register, dict):
        return ["the register must be a mapping"], [], None, ""
    kinds = {item["id"]: item for item in activity["method"]["kinds"]}
    reserved = {BASE_DEF, CONTEXT_DEF, PACKAGE}
    reserved.update(item["sysml"] for item in kinds.values())
    system_name = register.get("system", SYSTEM_DEFAULT)
    system = {"name": system_name, "defined_in": ""}
    if not isinstance(system_name, str) or not IDENT.fullmatch(system_name):
        errors.append(f"system must be an UpperCamelCase name, got {system_name!r}")
        system = None
    elif system_name in reserved:
        errors.append(f"system name '{system_name}' is used by the generated model")
        system = None
    purpose = register.get("purpose", "")
    if purpose is None:
        purpose = ""
    if not isinstance(purpose, str):
        errors.append(f"purpose must be a string, got {purpose!r}")
        purpose = ""
    else:
        purpose = " ".join(purpose.split())
        try:
            _reject_doc(purpose, "purpose")
        except _sa().MethodologyError as exc:
            errors.append(str(exc))
            purpose = ""
    raw_entities = register.get("entities", [])
    if raw_entities is None:
        raw_entities = []
    if not isinstance(raw_entities, list):
        errors.append("entities must be a list")
        return errors, [], system, purpose
    entities = []
    seen = set()
    listed = ", ".join(kinds)
    for index, raw in enumerate(raw_entities):
        where = f"entities[{index}]"
        if not isinstance(raw, dict):
            errors.append(f"{where} must be a mapping")
            continue
        name = raw.get("name")
        if not isinstance(name, str) or not IDENT.fullmatch(name):
            errors.append(f"{where}.name must be UpperCamelCase, got {name!r}")
            continue
        if name in seen:
            errors.append(f"duplicate entity '{name}'")
            continue
        if name in reserved or (system and name == system["name"]):
            errors.append(f"entity name '{name}' is used by the generated model")
            continue
        if _role(name) == SYSTEM_ROLE:
            errors.append(f"entity name '{name}' would clash with the system role")
            continue
        seen.add(name)
        kind_id = raw.get("kind")
        kind = None
        if kind_id in (None, ""):
            kind_id = None
        elif not isinstance(kind_id, str) or kind_id not in kinds:
            errors.append(f"{name}.kind {kind_id!r} is not one of {listed}")
            kind_id = None
        else:
            kind = kinds[kind_id]
        interaction = raw.get("interaction", "")
        if interaction is None:
            interaction = ""
        if not isinstance(interaction, str):
            errors.append(f"{name}.interaction must be a string")
            interaction = ""
        else:
            interaction = " ".join(interaction.split())
            try:
                _reject_doc(interaction, f"{name}.interaction")
            except _sa().MethodologyError as exc:
                errors.append(str(exc))
                interaction = ""
        if interaction and not re.search(r"[A-Za-z]", interaction):
            errors.append(f"{name}.interaction must contain a word")
            interaction = ""
        direction = raw.get("direction", None)
        if direction in (None, ""):
            direction = None
        elif not isinstance(direction, str):
            errors.append(f"{name}.direction must be in, out, or both, got {direction!r}")
            direction = None
        else:
            direction = direction.strip().lower()
            if direction not in DIRECTIONS:
                errors.append(
                    f"{name}.direction {direction!r} is not one of {', '.join(DIRECTIONS)}"
                )
                direction = None
        entities.append({
            "name": name,
            "kind_id": kind_id,
            "kind": kind,
            "interaction": interaction,
            "direction": direction,
            "defined_in": "",
        })
    if errors:
        return errors, [], system, purpose
    return [], entities, system, purpose


def _exit_rules(activity, entities, system, purpose):
    by_id = {rule["id"]: rule["text"] for rule in activity["method"]["exit"]}
    named = bool(system) and bool(purpose)
    unkind = [entity["name"] for entity in entities if entity["kind_id"] is None]
    silent = [entity["name"] for entity in entities if not entity["interaction"]]
    purpose_detail = [] if named else ["The purpose line is empty."]
    if not system:
        purpose_detail = ["The system is not named."]
    checks = {
        "has-system": (named, purpose_detail),
        "has-entity": (
            bool(entities),
            [] if entities else ["The register has no external entities."],
        ),
        "each-has-kind": (
            bool(entities) and not unkind,
            [f"{name} has no kind." for name in unkind]
            or ([] if entities else ["There are no external entities to check."]),
        ),
        "each-has-interaction": (
            bool(entities) and not silent,
            [f"{name} has no interaction line." for name in silent]
            or ([] if entities else ["There are no external entities to check."]),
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


def _role(name):
    return name[0].lower() + name[1:]


def _sentence(text, direction=None):
    body = " ".join(text.split())
    if body and body[-1] not in ".!?":
        body += "."
    if direction:
        if body.endswith("."):
            body = body[:-1].rstrip() + f" ({direction})."
        elif body:
            body = f"{body} ({direction})"
        else:
            body = f"({direction})"
    return body


def _connection_name(interaction, used):
    words = re.findall(r"[A-Za-z][A-Za-z0-9]*", interaction)
    if not words:
        base = "interaction"
    else:
        base = words[0].lower() + "".join(
            word[:1].upper() + word[1:] for word in words[1:]
        )
    if not re.match(r"^[a-z]", base):
        base = "interaction" + base[:1].upper() + base[1:]
    name = base
    number = 2
    while name in used:
        name = f"{base}{number}"
        number += 1
    used.add(name)
    return name


def _context_sysml(activity, entities, system, purpose):
    system_name = system["name"] if system else SYSTEM_DEFAULT
    owns_system = not (system and system.get("defined_in"))
    imports = []
    if system and system.get("defined_in"):
        imports.append(system["defined_in"])
    for entity in entities:
        package = entity.get("defined_in") or ""
        if package and package not in imports:
            imports.append(package)
    lines = [
        f"// {GENERATED_NOTE}",
        "// SystemContext is the boundary. OperationalContext, written by",
        "// stakeholder analysis, lists who has a stake. A part def that",
        "// already exists is reused here and is not defined again.",
        f"package {PACKAGE} {{",
    ]
    for package in imports:
        lines.append(f"    private import {package}::*;")
    if imports:
        lines.append("")
    lines.append(f"    abstract part def {BASE_DEF} {{")
    lines.append("        doc /* Something outside the system of interest that interacts with it. */")
    lines.append("    }")
    lines.append("")
    for kind in activity["method"]["kinds"]:
        doc = kind.get("doc") or kind["label"]
        lines.append(f"    abstract part def {kind['sysml']} :> {BASE_DEF} {{")
        lines.append(f"        doc /* {doc} */")
        lines.append("    }")
        lines.append("")
    for entity in entities:
        if entity.get("defined_in"):
            continue
        if entity["kind"] is None:
            super_name = BASE_DEF
        else:
            super_name = entity["kind"]["sysml"]
        lines.append(f"    part def {entity['name']} :> {super_name} {{")
        lines.append(f"        doc /* {_entity_doc(entity)} */")
        lines.append("    }")
        lines.append("")
    if owns_system:
        lines.append(f"    part def {system_name} {{")
        lines.append(f"        doc /* {_system_doc(purpose)} */")
        lines.append("    }")
        lines.append("")
    lines.append(f"    part def {CONTEXT_DEF} {{")
    lines.append(f"        doc /* {_context_doc(purpose, owns_system)} */")
    lines.append(f"        part {SYSTEM_ROLE} : {system_name};")
    for entity in entities:
        lines.append(f"        part {_role(entity['name'])} : {entity['name']};")
    used = {SYSTEM_ROLE}
    used.update(_role(entity["name"]) for entity in entities)
    connections = []
    for entity in entities:
        if not entity["interaction"]:
            continue
        connections.append((entity, _connection_name(entity["interaction"], used)))
    if connections:
        lines.append("")
    for entity, cname in connections:
        role = _role(entity["name"])
        if entity["direction"] == "out":
            left, right = SYSTEM_ROLE, role
        else:
            left, right = role, SYSTEM_ROLE
        lines.append(f"        connection {cname} connect {left} to {right} {{")
        lines.append(f"            doc /* {_sentence(entity['interaction'], entity['direction'])} */")
        lines.append("        }")
    lines.append("    }")
    lines.append("}")
    lines.append("")
    return "\n".join(lines)


def _entity_doc(entity):
    bits = []
    if entity["kind_id"] is None:
        bits.append("Kind: not set.")
    if entity["interaction"]:
        bits.append(_sentence(entity["interaction"], entity["direction"]))
    else:
        bits.append("Interaction: not set.")
    return " ".join(bits)


def _system_doc(purpose):
    if purpose:
        return _sentence(purpose)
    return "Purpose: not set."


def _context_doc(purpose, owns_system):
    boundary = (
        "The system of interest and the people, systems, and places that interact with it. "
        "OperationalContext lists who has a stake, including roles that do not cross this boundary."
    )
    if purpose and not owns_system:
        return f"{_sentence(purpose)} {boundary}"
    return boundary


def _view_text(path, entities, system):
    system_name = system["name"] if system else SYSTEM_DEFAULT
    system_id = _element_id(system_name, system.get("defined_in") if system else "")
    elements = [system_id]
    positions = {system_id: _top_left(CENTER_X, CENTER_Y)}
    count = len(entities)
    for index, entity in enumerate(entities):
        element_id = _element_id(entity["name"], entity.get("defined_in") or "")
        elements.append(element_id)
        if count == 0:
            continue
        angle = -math.pi / 2 + (2 * math.pi * index / count)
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
    return _merge_view(existing, existed, elements, positions)


def _element_id(name, defined_in):
    package = defined_in or PACKAGE
    return f"{package}::{name}"


def _top_left(center_x, center_y):
    return {
        "x": int(round(center_x - BOX_W / 2)),
        "y": int(round(center_y - BOX_H / 2)),
    }


def _merge_view(existing, existed, elements, positions):
    current = existing or {}
    nodes = current.get("nodes") if isinstance(current.get("nodes"), dict) else {}
    # When the team has moved the system, a new entity goes on the circle
    # around where the system is now, not around the default centre.
    dx = dy = 0
    system_kept = _point(nodes.get(elements[0])) if elements else None
    if system_kept is not None:
        dx = system_kept["x"] - positions[elements[0]]["x"]
        dy = system_kept["y"] - positions[elements[0]]["y"]
    merged = {}
    for element_id in elements:
        kept = _point(nodes.get(element_id))
        if kept is None:
            default = positions[element_id]
            kept = {"x": default["x"] + dx, "y": default["y"] + dy}
        merged[element_id] = kept
    name = current.get("name")
    if not isinstance(name, str) or not name.strip():
        name = VIEW_NAME
    description = current.get("description")
    if not isinstance(description, str) or not description.strip():
        description = VIEW_DESCRIPTION
    if existed and isinstance(current.get("options"), dict):
        options = current["options"]
    else:
        options = {}  # follow the explorer's Display defaults
    hidden = current.get("hiddenEdges")
    if not isinstance(hidden, list):
        hidden = []
    # No saved camera: the explorer fits the circle under the toolbar.
    # A fixed pan put the top entity under the quick-add bar.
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


def _state(methodology_id, activity, status, system, purpose, entities, rules, wrote_model, notes=None):
    state = {
        "methodology": methodology_id,
        "activity": activity["id"],
        "method": activity["method"]["chosen"],
        "status": status,
        "register": activity["register"],
    }
    if system:
        state["system"] = system["name"]
    if purpose:
        state["purpose"] = purpose
    if wrote_model:
        state["outputs"] = [
            activity["outputs"]["context"],
            activity["outputs"]["view"],
        ]
    if entities:
        rows = []
        for entity in entities:
            row = {
                "name": entity["name"],
                "kind": entity["kind_id"] if entity["kind_id"] else "unset",
                "direction": entity["direction"] if entity["direction"] else "unset",
            }
            if entity.get("defined_in"):
                row["definedIn"] = entity["defined_in"]
            rows.append(row)
        state["entities"] = rows
    if notes:
        state["hints"] = list(notes)
    state["exit"] = rules
    return state


def _state_text(state):
    return (
        "# Written by context_diagram.py. "
        "Re-run the tool after editing the register.\n"
        + dump_yaml(state)
    )


def _report(activity, status, entities, rules, files, command, missing=False, notes=None):
    lines = [f"{activity['name']} is {status}.", ""]
    summary = activity.get("summary")
    if isinstance(summary, str) and summary:
        lines.append(summary)
        lines.append("")
    lines.extend(_sa().method_lines(activity, command))
    if entities:
        lines.append(f"Entities: {len(entities)}")
        for entity in entities:
            kind = entity["kind_id"] or "unset"
            direction = entity["direction"] or "unset"
            interaction = entity["interaction"] or "no interaction"
            where = entity.get("defined_in")
            suffix = f" (reuses {where})" if where else ""
            lines.append(f"  {entity['name']} — {kind} — {direction} — {interaction}{suffix}")
        lines.append("")
    elif missing:
        lines.append("Register: missing.")
        lines.append("")
    lines.append("Exit:")
    for rule in rules:
        mark = "met" if rule["met"] else "open"
        lines.append(f"  [{mark}] {rule['text']}")
        for detail in rule.get("detail", []):
            lines.append(f"         {detail}")
    lines.append("")
    lines.append("Prompts (not required to finish):")
    for prompt in activity["method"]["prompts"]:
        lines.append(f"  - {prompt['text']}")
    lines.append("")
    if notes is not None:
        lines.append("People not on the stakeholder list (does not block done):")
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
        description="Check or apply Define the system context."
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
        "--method",
        default=None,
        help="the activity's method to use; apply records it (default: the recorded one)",
    )
    args = parser.parse_args(argv)
    result = execute(args.command, args.model_folder, args.methodology, args.method)
    sys.stdout.write(result.report)
    return result.code


if __name__ == "__main__":
    sys.exit(main())
