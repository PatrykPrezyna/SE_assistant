"""Context diagram: read the context from the model and write it there.

The activity is defined in product-development.yaml (steps, kinds, prompts,
exit rules, output paths). The context is in context.sysml (spec 0113):
this script reads it from there, also after an edit by hand, and checks it
against the exit rules. `apply` with a changed list changes the file in
place, keeps everything else in it, and writes the Context view. It does
not invent entities.

A part def that stakeholder analysis (or another file) already wrote is
reused. This file does not define it again. OperationalContext stays the
list of who has a stake. SystemContext is the boundary: the system and
what crosses it.

    python methodology/context_diagram.py check <model-folder>
    python methodology/context_diagram.py apply <model-folder>

A project from before spec 0113 has the context in process/context.yaml as
well. The first `apply` moves what only that file has into the model and
deletes it. When the two disagree, nothing is written until the team picks
one: `--keep register` or `--keep model`.

Exit codes: 0 when every exit rule is met, 2 when the activity is still
open, 1 when the list, the model or the methodology file cannot be used.
The prompts never change that code.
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

ACTIVITY_ID = "define-system-context"
DEFAULT_METHODOLOGY = Path(__file__).resolve().parent / "product-development.yaml"
SYSTEM_DEFAULT = "SystemOfInterest"
PACKAGE = "Context"
CONTEXT_FILE = "context.sysml"
BASE_DEF = "ExternalEntity"
CONTEXT_DEF = "SystemContext"
SYSTEM_ROLE = "system"

IDENT = re.compile(r"^[A-Z][A-Za-z0-9]*$")
EXIT_IDS = ("has-system", "has-entity", "each-has-kind", "each-has-interaction")
PROMPT_IDS = ("power-data-material", "place")
DIRECTIONS = ("in", "out", "both")
# `in` and `out` are words of the language, so the model spells them out.
FLOW_DEF = "FlowDirection"
FLOWS = {"in": "intoSystem", "out": "outOfSystem", "both": "bothWays"}
BOUNDARY = (
    "The system of interest and the people, systems, and places that interact with it. "
    "OperationalContext lists who has a stake, including roles that do not cross this boundary."
)

HEADER = (
    "// What is outside the system and interacts with it. The activity Define the\n"
    "// system context reads and changes this file in place. Edits by hand are kept.\n"
    "// SystemContext is the boundary. OperationalContext lists who has a stake.\n"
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


_SA = None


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


def execute(command, model_folder, methodology_path=None, method=None,
            register=None, keep=None):
    """Run `check` or `apply`. `apply` writes Result.files; `check` does not.

    `method` picks one of the activity's methods; None keeps the recorded
    one (spec 0027). `register` is the context as it should be; None keeps
    what the model says. `keep` says which one is right when a project
    still has a register that disagrees with the model (spec 0113).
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
        result = _analyse(model_folder, methodology_path, methodology_id, activity,
                          command, register, keep)
    except st.SysmlTextError as exc:
        return Result(1, f"{exc}\nNothing was changed.\n", [])
    except (_sa().YamlError, _sa().MethodologyError, ValueError) as exc:
        return Result(1, f"{exc}\n", [])
    if command == "apply":
        record.write(model_folder, result.files, result.removed)
    return result


def load(model_folder, methodology_path=None, keep=None):
    """The context as a mapping, or None before there is one (spec 0113)."""
    _mid, activity = load_methodology(methodology_path or DEFAULT_METHODOLOGY)
    current, _conflicts, _found, _rel = _current(Path(model_folder), activity, keep)
    return current


def _current(model_folder, activity, keep=None):
    """(the context to go on with, conflict lines, what the model says, register path)."""
    model = st.Model(model_folder)
    found = read_model(model, activity)
    relative = _relative_path(activity["register"], "register")
    if not (model_folder / relative).is_file():
        return (found.register if found else None), [], found, None
    register = load_yaml_file(model_folder / relative)
    if not isinstance(register, dict):
        raise _sa().MethodologyError(f"{relative.as_posix()}: the register must be a mapping")
    if found is None:
        return register, [], found, relative
    errors, entities, system, purpose = _read_register(activity, register)
    if errors:
        return register, [], found, relative
    _mark_owners(entities, system, _defined_elsewhere(model))
    text = _context_sysml(activity, entities, system, purpose,
                          prose=st.is_generated(model.texts[CONTEXT_FILE]))
    expected = read_model(st.Model(model_folder, {CONTEXT_FILE: text}), activity)
    current, conflicts = record.settle(register, expected.register, found.register, keep)
    return current, conflicts, found, relative


# Every field a list before spec 0113 could have
REGISTER_FIELDS = ("system", "purpose", "entities", "name", "kind", "interaction", "direction",
                   "description")


def _analyse(model_folder, methodology_path, methodology_id, activity, command,
             register=None, keep=None):
    current, conflicts, found, register_rel = _current(model_folder, activity, keep)
    if conflicts and keep is None and command == "apply":
        return Result(1, record.Conflict(register_rel.as_posix(), conflicts)
                      .report(activity["name"]), [])
    desired = current if register is None else register
    errors, entities, system, purpose = _read_register(
        activity, desired if desired is not None else {})
    if errors:
        lines = [f"{activity['name']} was not applied.", "", "The list has errors:"]
        lines.extend(f"  - {error}" for error in errors)
        lines.append("")
        lines.append("Nothing was changed.")
        return Result(1, "\n".join(lines) + "\n", [])
    model = st.Model(model_folder)
    _mark_owners(entities, system, _defined_elsewhere(model))
    rules = _exit_rules(activity, entities, system if desired is not None else None, purpose)
    status = "done" if all(rule["met"] for rule in rules) else "open"
    notes = _people_notes(model_folder, methodology_path, entities)
    outputs = activity["outputs"]
    view_rel = _relative_path(outputs["view"], "outputs.view")
    state_rel = _relative_path(outputs["state"], "outputs.state")
    files = []
    seen = list(found.notes) if found else []
    seen += record.unknown_fields(model_folder, register_rel, load_yaml_file, REGISTER_FIELDS)
    if desired is not None:
        text, more = _merged(model, activity, found, entities, system, purpose)
        seen += more
        _check_read_back(activity, model_folder, text, entities, system, purpose)
        if text != model.texts.get(CONTEXT_FILE):
            files.append((_relative_path(outputs["context"], "outputs.context"), text))
        files.append((view_rel, _view_text(model_folder / view_rel, entities, system)))
    files.append((state_rel, _state_text(_state(
        methodology_id, activity, status, system if desired is not None else None, purpose,
        entities, rules, desired is not None, notes,
    ))))
    removed = [register_rel] if register_rel is not None else []
    changes = (record.change_lines(found.register if found else None,
                                   to_register(entities, system, purpose))
               if desired is not None else [])
    seen += record.dangling(model_folder, files, removed)
    report = _report(activity, status, entities, rules, files, command, notes=notes,
                     removed=removed, changes=changes, seen=seen,
                     conflicts=conflicts if command == "check" else [])
    code = 0 if status == "done" else 2
    return Result(code, report, files, removed)


def to_register(entities, system, purpose):
    """The validated context as the plain mapping the tools pass around."""
    rows = []
    for entity in entities:
        row = {"name": entity["name"], "kind": entity["kind_id"],
               "interaction": entity["interaction"]}
        for field in ("direction", "description"):
            if entity.get(field):
                row[field] = entity[field]
        rows.append(row)
    return {"system": system["name"] if system else SYSTEM_DEFAULT,
            "purpose": purpose, "entities": rows}


# ------------------------------------------------------------ reading the model

class Found:
    """The context as the model has it, and how the file spells it."""

    def __init__(self, register, roles, connections, notes):
        self.register = register
        self.roles = roles              # entity or system -> its part in SystemContext
        self.connections = connections  # entity -> (connection name, interaction)
        self.notes = notes              # what was seen and not read


def read_model(model, activity):
    """What context.sysml says as a Found, or None without a package Context."""
    document = model.document(CONTEXT_FILE)
    package = document.package(PACKAGE) if document else None
    if package is None:
        return None
    prose = st.is_generated(model.texts[CONTEXT_FILE])
    kinds = {item["sysml"]: item["id"] for item in activity["method"]["kinds"]}
    defs, supers = {}, {}
    for file, _package, statement in model.definitions("part def"):
        name = statement.info.name
        if name not in defs or file == CONTEXT_FILE and defs[name][0] != CONTEXT_FILE:
            defs[name] = (file, statement)
            supers[name] = [st.last(n) for n in statement.info.supers]
    context = defs.get(CONTEXT_DEF)
    if context is None or context[0] != CONTEXT_FILE:
        return None
    context = context[1]
    notes, roles, entities, system_name = [], {}, [], ""
    by_role = {}

    def kind_of(names):
        for name in names:
            chain = [name] + _ancestors(name, supers)
            kind = next((kinds[n] for n in chain if n in kinds), None)
            if kind:
                return kind
        return None

    for part in st.members(context, "part"):
        types = [st.last(n) for n in part.info.types]
        if not types:
            continue
        if part.info.said_name == SYSTEM_ROLE or (
                not system_name and not kind_of(types) and not entities):
            system_name = types[0]
            roles[system_name] = part.info.said_name
            continue
        if types[0] in kinds or types[0] in [e["name"] for e in entities]:
            notes.append(f"{CONTEXT_FILE} line {part.line}: {part.info.name} is not read, because "
                         "it has no definition of its own.")
            continue
        entity = {"name": types[0], "kind": kind_of(types)}
        roles[types[0]] = part.info.name
        by_role[part.info.name] = entity
        entities.append(entity)
    for name, (file, statement) in defs.items():
        if (file == CONTEXT_FILE and name not in roles and name not in kinds
                and "abstract" not in statement.info.prefixes
                and BASE_DEF in _ancestors(name, supers)):
            entities.append({"name": name, "kind": kind_of([name])})
    connections = {}
    for statement in st.members(context, "connection"):
        ends = statement.info.ends
        where = f"{CONTEXT_FILE} line {statement.line}"
        system_role = roles.get(system_name, SYSTEM_ROLE)
        others = [e for e in ends if e != system_role]
        entity = by_role.get(others[0]) if len(ends) == 2 and len(others) == 1 else None
        if entity is None:
            notes.append(f"{where}: {statement.info.label} does not join the system and one "
                         "entity, so it is not read.")
            continue
        if entity["name"] in connections:
            notes.append(f"{where}: {statement.info.label} is a second interaction of "
                         f"{entity['name']}. The list holds one for each.")
            continue
        words = st.docs(statement).get("", "")
        direction = {v: k for k, v in FLOWS.items()}.get(
            st.word_value(st.attribute(statement, "direction")))
        if prose:
            match = re.match(r"^(.*?)\s*\((in|out|both)\)\.?$", words, re.S)
            if match:
                words, direction = match.group(1), direction or match.group(2)
            words = words[:-1] if words.endswith(".") else words
        if direction is None and ends[0] == system_role:
            direction = "out"
        if words:
            entity["interaction"] = words
        if direction:
            entity["direction"] = direction
        connections[entity["name"]] = (statement.info.name, words)
    for entity in entities:
        file, statement = defs.get(entity["name"], ("", None))
        if file != CONTEXT_FILE:
            continue
        text = st.docs(statement).get("", "")
        if prose:  # the old tool repeated the interaction here
            said = {"kind_id": entity["kind"], "interaction": entity.get("interaction", ""),
                    "direction": entity.get("direction")}
            if text == _entity_doc(said):
                text = ""
        if text:
            entity["description"] = text
    words = st.docs(context)
    purpose = words.get("Purpose", "")
    if prose and not purpose:
        plain = words.get("", "")
        if plain.endswith(BOUNDARY) and plain != BOUNDARY:
            purpose = plain[:-len(BOUNDARY)].strip()
        elif defs.get(system_name, ("",))[0] == CONTEXT_FILE:
            purpose = st.docs(defs[system_name][1]).get("", "")
            purpose = "" if purpose == _system_doc("") else purpose
    for file, problem in model.unreadable.items():
        notes.append(f"{file} was not read: {problem}")
    return Found({"system": system_name or SYSTEM_DEFAULT, "purpose": purpose,
                  "entities": entities}, roles, connections, notes)


def _ancestors(name, supers):
    """The supertypes of a definition, the nearest first."""
    found, queue = [], list(supers.get(name, ()))
    while queue:
        parent = queue.pop(0)
        if parent not in found:
            found.append(parent)
            queue.extend(supers.get(parent, ()))
    return found


def _merged(model, activity, found, entities, system, purpose, before=None):
    """(the new text of context.sysml, notes). ``before`` is the model the list is from."""
    text = model.texts.get(CONTEXT_FILE)
    if found is None:
        new = _context_sysml(activity, entities, system, purpose)
        return st.merge(None if st.is_generated(text) else text, new, new, CONTEXT_FILE)
    errors, was, was_system, was_purpose = _read_register(activity, found.register)
    if errors:
        raise _sa().MethodologyError(
            "The context in the model has errors:\n  - " + "\n  - ".join(errors))
    _mark_owners(was, was_system, _defined_elsewhere(before or model))
    base = _context_sysml(activity, was, was_system, was_purpose, found,
                          prose=st.is_generated(text))
    new = _context_sysml(activity, entities, system, purpose, found)
    return st.merge(text, base, new, CONTEXT_FILE)


def _check_read_back(activity, model_folder, text, entities, system, purpose):
    """Refuse when the changed file does not say the context that was asked for."""
    found = read_model(st.Model(model_folder, {CONTEXT_FILE: text}), activity)
    record.check_read_back(to_register(entities, system, purpose),
                           found.register if found else None, "The context")


def follow(model_folder, methodology_path, texts):
    """({file: text}, {old id: new id}) after the stakeholder list changed.

    A person on the list is defined in stakeholders.sysml, one who is only
    on the context is defined here. When somebody joins or leaves the list,
    the definition moves and the part here names it where it is.
    """
    model = st.Model(model_folder)
    _mid, activity = load_methodology(Path(methodology_path or DEFAULT_METHODOLOGY))
    found = read_model(model, activity)
    if found is None:
        return {}, {}
    after = st.Model(model_folder, texts)
    errors, entities, system, purpose = _read_register(activity, found.register)
    if errors:
        return {}, {}
    old = _defined_elsewhere(model)
    new = _defined_elsewhere(after)
    names = [entity["name"] for entity in entities] + ([system["name"]] if system else [])
    moved = [n for n in names if old.get(n, "") != new.get(n, "")]
    if not moved:
        return {}, {}
    prose = st.is_generated(model.texts[CONTEXT_FILE])
    _mark_owners(entities, system, old)
    base = _context_sysml(activity, entities, system, purpose, found, prose=prose)
    _mark_owners(entities, system, new)
    wanted = _context_sysml(activity, entities, system, purpose, found, prose=prose)
    text, _notes = st.merge(model.texts[CONTEXT_FILE], base, wanted, CONTEXT_FILE,
                            keep_header=True)
    ids = {_element_id(n, old.get(n, "")): _element_id(n, new.get(n, "")) for n in moved}
    return {CONTEXT_FILE: text}, ids


def descriptions(model_folder, methodology_path=None):
    """{name: description} of the entities this file describes."""
    _mid, activity = load_methodology(Path(methodology_path or DEFAULT_METHODOLOGY))
    found = read_model(st.Model(model_folder), activity)
    return {e["name"]: e["description"] for e in (found.register["entities"] if found else [])
            if e.get("description")}


def _people_notes(model_folder, methodology_path, entities):
    """People on the context who are not on the stakeholder list (spec 0025).

    A person who interacts with the system is a stakeholder, so the context
    takes its people from the stakeholder list. A person who is only here
    is reported. The note never keeps the activity open. Returns None when
    the context names no person.
    """
    people = [entity["name"] for entity in entities if entity["kind_id"] == "person"]
    if not people:
        return None
    try:
        data = _sa().load(model_folder, methodology_path)
    except (_sa().YamlError, _sa().MethodologyError, ValueError):
        data = None
    if data is None:
        return ["There is no stakeholder list yet. Identify stakeholders comes first."]
    listed = {row.get("name") for row in data.get("stakeholders") or [] if isinstance(row, dict)}
    return [
        f"{name} is on the context and not on the stakeholder list."
        for name in people if name not in listed
    ]


def _defined_elsewhere(model):
    """part def name -> package, from .sysml files other than context.sysml."""
    found = {}
    for file, package, statement in model.definitions("part def"):
        if file != CONTEXT_FILE:
            found.setdefault(statement.info.name, package)
    return found


def _mark_owners(entities, system, defined):
    """Record which package already defines a name this file should reuse."""
    if system:
        system["defined_in"] = defined.get(system["name"]) or ""
    for entity in entities:
        entity["defined_in"] = defined.get(entity["name"]) or ""
        if entity["defined_in"]:
            entity["description"] = ""  # described where it is defined


def _read_register(activity, register):
    errors = []
    if not isinstance(register, dict):
        return ["the list must be a mapping"], [], None, ""
    kinds = {item["id"]: item for item in activity["method"]["kinds"]}
    reserved = {BASE_DEF, CONTEXT_DEF, PACKAGE, FLOW_DEF}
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
        description = raw.get("description") or ""
        if not isinstance(description, str):
            errors.append(f"{name}.description must be a string")
            description = ""
        else:
            description = " ".join(description.split())
            try:
                _reject_doc(description, f"{name}.description")
            except _sa().MethodologyError as exc:
                errors.append(str(exc))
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
            "description": description,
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
            [] if entities else ["The context has no external entities."],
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


def _context_sysml(activity, entities, system, purpose, found=None, prose=False):
    """The text of context.sysml for a context.

    ``found`` gives the names the file already uses for its parts and
    connections. ``prose`` gives the text the tool wrote before spec 0113,
    with the purpose and the direction inside other sentences. It is what a
    converted file is compared with.
    """
    roles = dict(found.roles) if found else {}
    system_name = system["name"] if system else SYSTEM_DEFAULT
    # named after its definition, as the only usage of it has to be (spec 0121)
    system_role = roles.get(system_name) or (SYSTEM_ROLE if prose else _role(system_name))
    owns_system = not (system and system.get("defined_in"))
    imports = []
    if system and system.get("defined_in"):
        imports.append(system["defined_in"])
    for entity in entities:
        package = entity.get("defined_in") or ""
        if package and package not in imports:
            imports.append(package)
    lines = [(st.GENERATED if prose else HEADER).rstrip("\n"), f"package {PACKAGE} {{"]
    for package in imports:
        lines.append(f"    private import {package}::*;")
    if imports:
        lines.append("")
    if not prose and any(entity["direction"] for entity in entities):
        lines.append(f"    enum def {FLOW_DEF} {{")
        lines.append("        doc /* Which way an interaction crosses the boundary of the system. */")
        lines += [f"        enum {name};" for name in FLOWS.values()]
        lines += ["    }", ""]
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
        super_name = entity["kind"]["sysml"] if entity["kind"] else BASE_DEF
        doc = entity.get("description") or (_entity_doc(entity) if prose else "")
        if doc:
            lines.append(f"    part def {entity['name']} :> {super_name} {{")
            lines.append(f"        doc /* {doc} */")
            lines.append("    }")
        else:
            lines.append(f"    part def {entity['name']} :> {super_name};")
        lines.append("")
    if owns_system:
        lines.append(f"    part def {system_name} {{")
        lines.append(f"        doc /* {_system_doc(purpose)} */")
        lines.append("    }")
        lines.append("")
    lines.append(f"    part def {CONTEXT_DEF} {{")
    if prose:
        lines.append(f"        doc /* {_context_doc(purpose, owns_system)} */")
    else:
        if purpose:
            lines.append(f"        doc Purpose /* {purpose} */")
        lines.append(f"        doc /* {BOUNDARY} */")
    lines.append(f"        part {st.spell(system_role)} : {system_name};")
    for entity in entities:
        types = [entity["name"]]
        if entity.get("defined_in") and entity["kind"] and not prose:
            types.append(entity["kind"]["sysml"])
        role = roles.get(entity["name"]) or _role(entity["name"])
        lines.append(f"        part {st.spell(role)} : {', '.join(types)};")
    used = {SYSTEM_ROLE, system_role}
    used.update(roles.get(e["name"]) or _role(e["name"]) for e in entities)
    known = {}
    for entity in entities:
        name, words = (found.connections if found else {}).get(entity["name"], ("", None))
        if name and words == entity["interaction"]:
            known[entity["name"]] = name
    used.update(known.values())
    connections = []
    for entity in entities:
        if not entity["interaction"] and (prose or not entity["direction"]):
            continue
        connections.append((entity, known.get(entity["name"])
                            or _connection_name(entity["interaction"], used)))
    if connections:
        lines.append("")
    for entity, cname in connections:
        role = roles.get(entity["name"]) or _role(entity["name"])
        if entity["direction"] == "out":
            left, right = system_role, role
        else:
            left, right = role, system_role
        lines.append(f"        connection {st.spell(cname)} connect {st.spell(left)} to {st.spell(right)} {{")
        if prose:
            lines.append(
                f"            doc /* {_sentence(entity['interaction'], entity['direction'])} */")
        else:
            if entity["interaction"]:
                lines.append(f"            doc /* {entity['interaction']} */")
            if entity["direction"]:
                lines.append(f"            attribute direction : {FLOW_DEF} = "
                             f"{FLOW_DEF}::{FLOWS[entity['direction']]};")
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
    """The doc of SystemContext as it was before spec 0113."""
    if purpose and not owns_system:
        return f"{_sentence(purpose)} {BOUNDARY}"
    return BOUNDARY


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
            kept = record.nudge_clear(
                {"x": default["x"] + dx, "y": default["y"] + dy},
                list(merged.values()))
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
        "# Written by context_diagram.py: where the activity stands. "
        "The context itself is in the SysML model.\n"
        + dump_yaml(state)
    )


def _report(activity, status, entities, rules, files, command, notes=None,
            removed=(), changes=(), seen=(), conflicts=()):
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
    lines.extend(record.report_lines(changes, seen, conflicts, removed))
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
    lines.extend(record.removed_lines(removed, command))
    lines.append(f"Status: {status}")
    return "\n".join(lines) + "\n"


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
    parser.add_argument(
        "--keep",
        choices=record.KEEP,
        default=None,
        help="which one is right when process/context.yaml and the model disagree",
    )
    args = parser.parse_args(argv)
    result = execute(args.command, args.model_folder, args.methodology, args.method,
                     keep=args.keep)
    sys.stdout.write(result.report)
    return result.code


if __name__ == "__main__":
    sys.exit(main())
