"""Operational scenarios: check the use-case activity diagrams in a model folder.

The activity is defined in product-development.yaml (steps, exit rules,
output paths). A scenario is a use case with steps: who does what, and
in which order. The team draws it in the explorer
or through the assistant, and both write standard SysML v2 (spec 0002).
This script reads them, checks them against the exit rules, and on `apply`
records the process state. It never changes a use case. See specs/0026.

The second method, life-cycle-concepts (spec 0076), adds life_cycle.sysml:
the life cycle stages and the scenarios of each, a usability note for each
person who does a step, the constraints on the solution, and the operational
concept. The script reads them from the model, also after an edit by hand
(spec 0113). `apply` with a changed list changes the file in place and
keeps everything else in it.

A project from before spec 0113 has that list in
process/life_cycle_concepts.yaml. The first `apply` moves it into the model
and deletes the file. When both say something and disagree, nothing is
written until the team picks one: `--keep register` or `--keep model`.

`apply` also writes the views the team looks at: one activity view per use
case (spec 0029), and views/use-cases.json, every use case with who takes
part in it (spec 0111). A project that has life_cycle.sysml also gets
views/life-cycle.json, the page that shows it (spec 0122).

    python methodology/operational_scenarios.py check <model-folder>
    python methodology/operational_scenarios.py apply <model-folder>

Exit codes: 0 when every exit rule is met, 2 when the activity is still
open, 1 when the model or the methodology file cannot be read.
"""

import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.append(_HERE)
import model_record as record  # noqa: E402
import sysml_text as st  # noqa: E402

ACTIVITY_ID = "define-operational-scenarios"
DEFAULT_METHODOLOGY = Path(__file__).resolve().parent / "product-development.yaml"
EXIT_IDS = ("has-scenario", "each-step-has-performer", "steps-are-ordered")
# The exit rules of the method life-cycle-concepts (spec 0076)
LIFE_CYCLE_EXIT_IDS = (
    "each-stage-considered", "each-person-has-usability",
    "constraints-listed", "has-operational-concept",
)
KNOWN_EXIT = EXIT_IDS + LIFE_CYCLE_EXIT_IDS
REGISTER_KEYS = ("stages", "usability", "constraints", "no_constraints", "operational_concept")
LIFE_CYCLE_FILE = "life_cycle.sysml"
PACKAGE = "LifeCycle"
CONCEPT_DOC = "OperationalConcept"
NO_CONSTRAINTS_DOC = "NoConstraints"
# The stage is a text: `transition` is a word of the language, so the
# stages cannot be the names of an enumeration.
STAGE_DEF = "StageScenario"
NOT_RELEVANT_DEF = "StageNotRelevant"
USABILITY_DEF = "Usability"
CONSTRAINT_DEF = "SolutionConstraint"
HEADER = (
    "// The life cycle of the system: its stages and their scenarios, what each\n"
    "// person must know, the constraints on the solution, and the operational\n"
    "// concept. The activity Define operational scenarios reads and changes this\n"
    "// file in place. Edits by hand are kept.\n"
)
# The overview of the use cases and who takes part (spec 0111)
USE_CASES_VIEW = "use-cases"
USE_CASES_NAME = "Use cases"
USE_CASES_DESCRIPTION = (
    "Each use of the product and who takes part in it. A stakeholder with no "
    "line is in no use case yet."
)
# The page that shows life_cycle.sysml (spec 0122). The explorer knows it by
# its kind, so the team can have a diagram of the same name.
LIFE_CYCLE_KIND = "life-cycle"
LIFE_CYCLE_NAME = "Life cycle"
LIFE_CYCLE_DESCRIPTION = (
    "How the product is used across its life: the operational concept, the "
    "stages and their scenarios, what each person must know, and the "
    "constraints on the solution."
)
# Two columns: who takes part, and the use cases
PEOPLE_X, CASES_X, VIEW_TOP, VIEW_ROW = 40, 480, 40, 160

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
            "stakeholder_analysis_for_scenarios", path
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
        spec = importlib.util.spec_from_file_location("context_for_scenarios", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _CONTEXT = module
    return _CONTEXT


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
    method = activity["method"]
    steps = method.get("steps")
    if not isinstance(steps, list) or not steps:
        raise _sa().MethodologyError(
            f"{path}: {ACTIVITY_ID} needs at least one method step"
        )
    for step in steps:
        if not isinstance(step, dict) or not isinstance(step.get("text"), str):
            raise _sa().MethodologyError(f"{path}: each method step needs a text")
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
        if rule["id"] not in KNOWN_EXIT:
            raise _sa().MethodologyError(
                f"{path}: this tool does not check exit rule '{rule['id']}'"
            )
        found.append(rule["id"])
    missing = [rule_id for rule_id in EXIT_IDS if rule_id not in found]
    if missing:
        raise _sa().MethodologyError(
            f"{path}: {ACTIVITY_ID} is missing exit rules: {', '.join(missing)}"
        )
    outputs = activity.get("outputs")
    if not isinstance(outputs, dict) or not isinstance(outputs.get("state"), str):
        raise _sa().MethodologyError(f"{path}: outputs.state must be a relative path")
    _relative_path(outputs["state"], "outputs.state")
    register = activity.get("register")
    if register is not None:
        if not isinstance(register, str):
            raise _sa().MethodologyError(f"{path}: register must be a relative path")
        _relative_path(register, "register")


def execute(command, model_folder, methodology_path=None, method=None,
            register=None, keep=None):
    """Run `check` or `apply`. `apply` writes Result.files; `check` does not.

    `method` picks one of the activity's methods; None keeps the recorded
    one (spec 0027). `register` is the life cycle list as it should be;
    None keeps what the model says. `keep` says which one is right when a
    project still has a register that disagrees with the model (spec 0113).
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
            activity, methodology_path, model_folder, method, KNOWN_EXIT
        )
        result = _analyse(model_folder, methodology_id, activity, command, register, keep)
    except st.SysmlTextError as exc:
        return Result(1, f"{exc}\nNothing was changed.\n", [])
    except (_sa().YamlError, _sa().MethodologyError, ValueError) as exc:
        return Result(1, f"{exc}\n", [])
    if command == "apply":
        record.write(model_folder, result.files, result.removed)
    return result


def load(model_folder, methodology_path=None, keep=None):
    """The life cycle concepts as a mapping, or None before there are any (spec 0113)."""
    model_folder = Path(model_folder)
    _mid, activity = load_methodology(Path(methodology_path or DEFAULT_METHODOLOGY))
    current, _conflicts, _found, _rel = _current(
        model_folder, activity, _scenarios(model_folder), keep)
    return current


def _parse_models():
    """The explorer's parser. It ships in the same checkout or the same install."""
    try:
        from system_explorer.app import parse_models
    except ImportError:
        source = Path(__file__).resolve().parent.parent / "src"
        if not (source / "system_explorer").is_dir():
            raise _sa().MethodologyError(
                "cannot read the model: the system_explorer package is not installed"
            ) from None
        sys.path.insert(0, str(source))
        from system_explorer.app import parse_models
    return parse_models


def _read_model(model_folder):
    """The parsed .sysml files of the folder, {} when there are none."""
    paths = sorted(model_folder.glob("*.sysml"), key=lambda item: item.name)
    if not paths:
        return {}
    parse_models = _parse_models()
    try:
        return parse_models(
            [path.read_text(encoding="utf-8") for path in paths],
            [path.name for path in paths],
        )
    except (OSError, ValueError) as exc:
        raise _sa().MethodologyError(f"cannot read the model: {exc}") from exc


def _scenarios(model_folder):
    """The scenarios of a folder. system_requirements.py calls this too."""
    return _scenarios_in(_read_model(Path(model_folder)))


def _scenarios_in(model):
    """Each use case that has an activity, as plain data."""
    scenarios = []
    for activity in model.get("activities") or []:
        steps = [
            action.get("name") for action in activity.get("actions") or []
            if action.get("name")
        ]
        performer = {}
        lanes = []
        subject = ""
        for lane in activity.get("lanes") or []:
            who = lane.get("type") or lane.get("role")
            if lane.get("subject"):
                subject = who
            if who and who not in lanes:
                lanes.append(who)
            if lane.get("action") and who:
                performer.setdefault(lane["action"], who)
        edges = [
            (edge.get("from"), edge.get("to"))
            for edge in activity.get("edges") or []
        ]
        scenarios.append({
            "name": activity.get("name") or (activity.get("owner") or "").split("::")[-1],
            "owner": activity.get("owner") or "",
            "steps": steps,
            "performer": performer,
            "lanes": lanes,
            "subject": subject,
            "edges": edges,
        })
    return scenarios


def _use_cases(model):
    """Each use case in the model, and the ids of everyone connected to it."""
    cases = [
        node for node in model.get("nodes") or []
        if node.get("kind") in ("use case def", "use case")
    ]
    connected = {}
    for edge in model.get("edges") or []:
        if edge.get("kind") == "association" and edge.get("to"):
            people = connected.setdefault(edge.get("from"), [])
            if edge["to"] not in people:
                people.append(edge["to"])
    return [
        {"id": node["id"], "name": node["name"], "people": connected.get(node["id"], [])}
        for node in cases
    ]


def _stakeholder_register(model_folder):
    """The stakeholder list, or {} when there is none to read."""
    try:
        data = _sa().load(model_folder)
    except (_sa().YamlError, _sa().MethodologyError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _context_register(model_folder):
    """The context, or {} when there is none to read."""
    tool = _context_tool()
    try:
        data = tool.load(model_folder)
    except (tool._sa().YamlError, tool._sa().MethodologyError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _system_name(model_folder):
    return _stakeholder_register(model_folder).get("system")


def _interacting(model_folder):
    """Names of the stakeholders who interact with the product. The team
    itself (category internal) is left out."""
    return [
        row["name"] for row in _stakeholder_register(model_folder).get("stakeholders") or []
        if isinstance(row, dict) and isinstance(row.get("name"), str)
        and row.get("interacts") is True and row.get("category") != "internal"
    ]


def _participation_notes(model_folder, model, scenarios):
    """Who is connected and does nothing, and who is in no use case (spec 0111)."""
    notes = []
    for item in scenarios:
        owner = item["owner"]
        if "::sub::" in owner or not item["steps"]:
            continue
        busy = set(item["performer"].values())
        for sub in scenarios:
            if sub["owner"].startswith(owner + "::sub::"):
                busy.update(sub["performer"].values())
        notes.extend(
            f"{item['name']}: {who} is connected to this use case and does no step. "
            "Add a step for them, or remove them from the use case."
            # the system is the subject of every use case, with or without a step
            for who in item["lanes"] if who not in busy and who != item["subject"]
        )
    taking_part = {
        person.split("::")[-1] for case in _use_cases(model) for person in case["people"]
    }
    for item in scenarios:
        taking_part.update(item["lanes"])
    notes.extend(
        f"{who} interacts with the product and takes part in no use case."
        for who in _interacting(model_folder) if who not in taking_part
    )
    return notes


def _known_names(model_folder):
    """Names on the stakeholder list and on the context, or None when neither exists."""
    names = set()
    found = False
    for data, key in ((_stakeholder_register(model_folder), "stakeholders"),
                      (_context_register(model_folder), "entities")):
        if not data:
            continue
        found = True
        if isinstance(data.get("system"), str):
            names.add(data["system"])
        for row in data.get(key) or []:
            if isinstance(row, dict) and isinstance(row.get("name"), str):
                names.add(row["name"])
    return names if found else None


def register_path(methodology_path=None):
    """The life cycle register, relative to the model folder (spec 0076)."""
    _methodology_id, activity = load_methodology(
        Path(methodology_path or DEFAULT_METHODOLOGY))
    return _relative_path(
        activity.get("register") or "process/life_cycle_concepts.yaml", "register")


def _stage_ids(activity):
    stages = activity["method"].get("stages") or []
    return [
        (item.get("id"), item.get("label") or item.get("id"))
        for item in stages if isinstance(item, dict) and isinstance(item.get("id"), str)
    ]


def _text(value):
    return value.strip() if isinstance(value, str) else ""


def validate_register(register, model_folder, methodology_path=None):
    """Errors in a life cycle register, as a list of sentences (spec 0076).

    A register names only stages of the methodology file, use cases that
    are in the model, and people who do a step in one of them. It is
    refused rather than corrected, so nothing the team did not say is
    written.
    """
    methodology_path = Path(methodology_path or DEFAULT_METHODOLOGY)
    _methodology_id, activity = load_methodology(methodology_path)
    _sa().choose_method(activity, methodology_path, Path(model_folder),
                        "life-cycle-concepts", KNOWN_EXIT)
    return _register_errors(register, activity, _scenarios(model_folder))


def _register_errors(register, activity, scenarios):
    if not isinstance(register, dict):
        return ["The life cycle list must be a mapping."]
    errors = []
    for key in register:
        if key not in REGISTER_KEYS:
            errors.append(f"Unknown entry '{key}'. The list holds {', '.join(REGISTER_KEYS)}.")
    stage_ids = [stage_id for stage_id, _label in _stage_ids(activity)]
    names = {item["name"] for item in scenarios}
    people = {who for item in scenarios for who in item["performer"].values()}
    stages = register.get("stages")
    if stages is not None:
        if not isinstance(stages, list):
            errors.append("stages must be a list.")
            stages = []
        seen = set()
        for row in stages:
            if not isinstance(row, dict):
                errors.append("Each stage must be a mapping with stage and scenarios or not_relevant.")
                continue
            stage = row.get("stage")
            if stage not in stage_ids:
                errors.append(f"Unknown stage '{stage}'. The stages are {', '.join(stage_ids)}.")
                continue
            if stage in seen:
                errors.append(f"The stage {stage} is listed twice.")
            seen.add(stage)
            for key in row:
                if key not in ("stage", "scenarios", "not_relevant"):
                    errors.append(f"Unknown entry '{key}' in the stage {stage}.")
            listed = row.get("scenarios")
            reason = _text(row.get("not_relevant"))
            if listed and reason:
                errors.append(
                    f"The stage {stage} has scenarios and a reason why it does not "
                    "concern the product. Give one of them.")
            elif not listed and not reason:
                errors.append(f"The stage {stage} needs scenarios, or a reason in not_relevant.")
            if listed:
                if not isinstance(listed, list) or not all(isinstance(x, str) for x in listed):
                    errors.append(f"The scenarios of {stage} must be a list of use case names.")
                    continue
                for name in listed:
                    if name not in names:
                        errors.append(
                            f"{name} (stage {stage}) is not a use case in the model. "
                            "Add it with edit_activity first.")
    usability = register.get("usability")
    if usability is not None:
        if not isinstance(usability, list):
            errors.append("usability must be a list.")
            usability = []
        seen = set()
        for row in usability:
            if not isinstance(row, dict):
                errors.append("Each usability note must be a mapping with performer and skills.")
                continue
            who = row.get("performer")
            if not isinstance(who, str) or who not in people:
                errors.append(f"{who} does no step in a scenario of the model.")
                continue
            if who in seen:
                errors.append(f"{who} has two usability notes.")
            seen.add(who)
            if not _text(row.get("skills")):
                errors.append(
                    f"The usability note of {who} needs skills: what they must "
                    "know or be able to do.")
            for key in row:
                if key not in ("performer", "skills", "pitfalls"):
                    errors.append(f"Unknown entry '{key}' in the usability note of {who}.")
    constraints = register.get("constraints")
    if constraints is not None:
        if not isinstance(constraints, list):
            errors.append("constraints must be a list.")
            constraints = []
        for row in constraints:
            if not isinstance(row, dict) or not _text(row.get("text")):
                errors.append("Each constraint needs a text.")
                continue
            for key in row:
                if key not in ("text", "source"):
                    errors.append(f"Unknown entry '{key}' in the constraint '{row['text']}'.")
        if constraints and _text(register.get("no_constraints")):
            errors.append("The list has constraints and says there are none. Give one of them.")
    for key in ("no_constraints", "operational_concept"):
        if register.get(key) is not None and not isinstance(register.get(key), str):
            errors.append(f"{key} must be text.")
        elif "/*" in _text(register.get(key)) or "*/" in _text(register.get(key)):
            errors.append(f"{key} cannot contain a comment delimiter.")
    return errors


def _current(model_folder, activity, scenarios, keep=None):
    """(the list to go on with, conflict lines, what the model says, register path)."""
    model = st.Model(model_folder)
    found = read_model(model)
    relative = _relative_path(
        activity.get("register") or "process/life_cycle_concepts.yaml", "register")

    def load_register(path):
        data = load_yaml_file(path)
        return {} if data is None else data

    def expected(register):
        # The old tool wrote none of it, so the model holds the whole list
        # or something else.
        if _register_errors(register, activity, scenarios):
            return None
        text = _life_cycle_sysml(model, register, scenarios)
        return read_model(st.Model(model_folder, {LIFE_CYCLE_FILE: text})).register

    current, conflicts, legacy = record.resolve(
        model_folder, relative, load_register, found, expected, keep)
    return current, conflicts, found, legacy


class Found:
    """The life cycle concepts as the model has them."""

    def __init__(self, register, notes):
        self.register = register
        self.notes = notes


def read_model(model):
    """What life_cycle.sysml says as a Found, or None without the package."""
    document = model.document(LIFE_CYCLE_FILE)
    package = document.package(PACKAGE) if document else None
    if package is None:
        return None
    stages, usability, constraints, notes = [], [], [], []
    by_stage = {}
    for statement in package.children or []:
        info = statement.info
        if info.keyword != "metadata" or not info.types:
            continue
        kind = st.last(info.types[0])
        if kind not in (STAGE_DEF, NOT_RELEVANT_DEF, USABILITY_DEF, CONSTRAINT_DEF):
            continue
        said = {child.info.said_name: st.text_value(child.info) or ""
                for child in statement.children or []}
        about = [st.last(name) for name in info.about]
        if kind in (STAGE_DEF, NOT_RELEVANT_DEF):
            row = by_stage.get(said.get("stage"))
            if row is None:
                row = by_stage[said.get("stage")] = {"stage": said.get("stage")}
                stages.append(row)
            if kind == STAGE_DEF:
                names = about + [name for name in [said.get("scenario")] if name]
                row["scenarios"] = row.get("scenarios", []) + names
            else:
                row["not_relevant"] = said.get("reason")
        elif kind == USABILITY_DEF:
            for who in about + [name for name in [said.get("performer")] if name]:
                usability.append({"performer": who, "skills": said.get("skills"),
                                  "pitfalls": said.get("pitfalls")})
        else:
            constraints.append({"text": said.get("text"), "source": said.get("source")})
    texts = st.docs(package)
    register = {"stages": stages, "usability": usability, "constraints": constraints,
                "no_constraints": texts.get(NO_CONSTRAINTS_DOC, ""),
                "operational_concept": texts.get(CONCEPT_DOC, "")}
    for file, problem in model.unreadable.items():
        notes.append(f"{file} was not read: {problem}")
    return Found(record.clean(register), notes)


def _life_cycle_sysml(model, register, scenarios):
    """The text of life_cycle.sysml."""
    cases = {item["name"]: item["owner"] for item in scenarios
             if item["owner"] and "::sub::" not in item["owner"]}
    people = {}
    for what in ("part def", "item def"):
        for _file, package, statement in model.definitions(what):
            people.setdefault(statement.info.name, package)
    imports, body = [], []

    def need(package):
        line = f"    private import {st.spell(package)}::*;"
        if package and package != PACKAGE and line not in imports:
            imports.append(line)

    def note(kind, about, values):
        target = " about " + ", ".join(st.spell(name) for name in about) if about else ""
        said = " ".join(f"{name} = {st.quote(text)};" for name, text in values if text)
        body.append(f"    @{kind}{target} {{ {said} }}")

    def define(kind, doc, names):
        attributes = "".join(f"        attribute {name} : String;\n" for name in names)
        return [f"    metadata def {kind} {{\n        doc /* {doc} */\n{attributes}    }}", ""]

    register = record.clean(register)
    stages, defs = register.get("stages") or [], []
    extra = set()  # what the model has no element for is named in words
    for row in stages:
        if row.get("not_relevant"):
            note(NOT_RELEVANT_DEF, [], [("stage", row["stage"]), ("reason", row["not_relevant"])])
            continue
        named = []
        for name in row.get("scenarios") or []:
            owner = cases.get(name)
            if owner:
                need(owner.rpartition("::")[0])
                named.append(owner.rpartition("::")[2])
            else:
                extra.add("scenario")
        if named:
            note(STAGE_DEF, named, [("stage", row["stage"])])
        for name in row.get("scenarios") or []:
            if name not in cases:
                note(STAGE_DEF, [], [("stage", row["stage"]), ("scenario", name)])
    for row in register.get("usability") or []:
        known = people.get(row["performer"])
        if known is not None:
            need(known)
        else:
            extra.add("performer")
        note(USABILITY_DEF, [row["performer"]] if known is not None else [],
             [("performer", row["performer"] if known is None else ""),
              ("skills", row.get("skills")), ("pitfalls", row.get("pitfalls"))])
    for row in register.get("constraints") or []:
        note(CONSTRAINT_DEF, [], [("text", row.get("text")), ("source", row.get("source"))])
    if any(not row.get("not_relevant") for row in stages):
        defs += define(STAGE_DEF, "The scenarios of one stage of the life cycle.",
                       ["stage"] + (["scenario"] if "scenario" in extra else []))
    if any(row.get("not_relevant") for row in stages):
        defs += define(NOT_RELEVANT_DEF, "A stage that does not concern the system, and why.",
                       ["stage", "reason"])
    if register.get("usability"):
        defs += define(USABILITY_DEF, "What a person must know or be able to do to use the "
                       "system, and what is easy to get wrong.",
                       (["performer"] if "performer" in extra else []) + ["skills", "pitfalls"])
    if register.get("constraints"):
        defs += define(CONSTRAINT_DEF, "A limit on the solution that somebody outside the team "
                       "sets.", ["text", "source"])
    if defs:
        imports.insert(0, "    private import ScalarValues::*;")
    docs = [f"    doc {name} /* {register[key]} */"
            for name, key in ((CONCEPT_DOC, "operational_concept"),
                              (NO_CONSTRAINTS_DOC, "no_constraints")) if register.get(key)]
    lines = [HEADER.rstrip("\n"), f"package {PACKAGE} {{"]
    for block in (imports, docs):
        if block:
            lines += block + [""]
    lines += defs + body
    if lines[-1] == "":
        lines.pop()
    return "\n".join(lines + ["}", ""])


def _merged(model, found, register, scenarios):
    """(the new text of life_cycle.sysml, notes): what differs from the model, in place."""
    text = model.texts.get(LIFE_CYCLE_FILE)
    new = _life_cycle_sysml(model, register, scenarios)
    base = new if found is None else _life_cycle_sysml(model, found.register, scenarios)
    return st.merge(text, base, new, LIFE_CYCLE_FILE)


def _not_people(model_folder):
    """The names on the context that are the system, an external system or a place."""
    data = _context_register(model_folder)
    names = {row.get("name") for row in data.get("entities") or []
             if isinstance(row, dict) and row.get("kind") != "person"}
    return names | {data.get("system")}


def _life_cycle_rules(activity, scenarios, register, model_folder):
    """Met and detail of the four rules of life-cycle-concepts (spec 0076)."""
    if register is None:
        missing = ["The life cycle concepts are not in the model yet."]
        return {rule_id: (False, missing) for rule_id in LIFE_CYCLE_EXIT_IDS}
    with_steps = {item["name"] for item in scenarios if item["steps"]}
    by_stage = {
        row.get("stage"): row for row in register.get("stages") or []
        if isinstance(row, dict)
    }
    stage_detail = []
    for stage_id, label in _stage_ids(activity):
        row = by_stage.get(stage_id)
        if row is None:
            stage_detail.append(f"{label}: no scenario and no reason yet.")
        elif _text(row.get("not_relevant")):
            continue
        elif not any(name in with_steps for name in row.get("scenarios") or []):
            stage_detail.append(f"{label}: none of its scenarios has steps yet.")
    noted = {
        row.get("performer") for row in register.get("usability") or []
        if isinstance(row, dict) and _text(row.get("skills"))
    }
    usability_detail = []
    people = 0
    others = _not_people(model_folder)
    for item in scenarios:
        for who in item["performer"].values():
            if who in others:
                continue
            people += 1
            line = f"{who} has no note on what they must know or be able to do."
            if who not in noted and line not in usability_detail:
                usability_detail.append(line)
    if not people:
        usability_detail = ["No person does a step in a scenario yet."]
    constraints = [
        row for row in register.get("constraints") or []
        if isinstance(row, dict) and _text(row.get("text"))
    ]
    listed = bool(constraints) or bool(_text(register.get("no_constraints")))
    has_concept = bool(_text(register.get("operational_concept")))
    return {
        "each-stage-considered": (not stage_detail, stage_detail),
        "each-person-has-usability": (not usability_detail, usability_detail),
        "constraints-listed": (listed, [] if listed else [
            "No constraint is listed, and the list does not say there are none."]),
        "has-operational-concept": (has_concept, [] if has_concept else [
            "The operational concept is not written yet."]),
    }


# Every field a list before spec 0113 could have
REGISTER_FIELDS = REGISTER_KEYS + (
    "stage", "scenarios", "not_relevant", "performer", "skills", "pitfalls", "text", "source")


def _analyse(model_folder, methodology_id, activity, command, register=None, keep=None):
    model = _read_model(model_folder)
    scenarios = _scenarios_in(model)
    current, conflicts, found, register_rel = _current(model_folder, activity, scenarios, keep)
    if conflicts and keep is None and command == "apply":
        return Result(1, record.Conflict(register_rel.as_posix(), conflicts)
                      .report(activity["name"]), [])
    desired = current if register is None else register
    if desired is not None:
        errors = _register_errors(desired, activity, scenarios)
        if errors:
            return Result(1, "\n".join(
                ["The life cycle concepts are not valid:", *(f"- {error}" for error in errors),
                 "Nothing was changed."]) + "\n", [])
    files, changes = [], []
    has_file = (model_folder / LIFE_CYCLE_FILE).is_file()
    changed = False
    removed = [register_rel] if register_rel is not None else []
    seen = list(found.notes) if found else []
    seen += record.unknown_fields(model_folder, register_rel, load_yaml_file, REGISTER_FIELDS)
    if desired is not None and (found is not None or record.clean(desired)):
        text_model = st.Model(model_folder)
        text, more = _merged(text_model, found, desired, scenarios)
        seen += more
        after = read_model(st.Model(model_folder, {LIFE_CYCLE_FILE: text}))
        record.check_read_back(desired, after.register if after else None,
                               "The life cycle concepts")
        if text != text_model.texts.get(LIFE_CYCLE_FILE):
            files.append((Path(LIFE_CYCLE_FILE), text))
            has_file = changed = True
        changes = record.change_lines(found.register if found else None, desired)
    rules = _exit_rules(activity, scenarios, desired, model_folder)
    status = "done" if all(rule["met"] for rule in rules) else "open"
    notes = _performer_notes(model_folder, scenarios)
    part_notes = _participation_notes(model_folder, model, scenarios)
    state_rel = _relative_path(activity["outputs"]["state"], "outputs.state")
    files.append((state_rel, _state_text(_state(
        methodology_id, activity, status, scenarios, rules,
        (notes or []) + part_notes, desired,
    ))))
    new_views = _missing_views(model_folder, scenarios)
    overview = _use_cases_view(model_folder, model)
    page, is_new = _life_cycle_view(model_folder, new_views) if has_file else (None, False)
    # The chat opens the first view named here: the life cycle when this
    # apply changed it. While the team lists the uses that is the list; once
    # a new one has steps, its activity.
    if changed:
        files.append(page)
    drawn = {item["owner"] for item in scenarios if item["steps"]}
    if any(json.loads(text)["activityOwner"] in drawn for _path, text in new_views):
        files.extend(new_views + overview)
    else:
        files.extend(overview + new_views)
    if is_new and not changed:
        files.append(page)
    seen += record.dangling(model_folder, files, removed)
    report = _report(activity, status, scenarios, rules, notes, files, command,
                     desired, part_notes, about=record.report_lines(
                         changes, seen, conflicts if command == "check" else [], removed),
                     removed=removed)
    code = 0 if status == "done" else 2
    return Result(code, report, files, removed)


def _view_slug(name, existing):
    """The view id the explorer gives a view of that name (app._slugify)."""
    base = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-") or "view"
    slug = base
    number = 2
    while slug in existing:
        slug = f"{base}-{number}"
        number += 1
    return slug


def _missing_views(model_folder, scenarios):
    """An activity view for each scenario that has none yet.

    The explorer draws a use case's activity diagram in a view of kind
    activity. Without one, the team does not see the scenario it just
    described. The file is the one the viewer writes when it opens an
    activity (ensureActivityView in viewer.html). A view that already
    shows the use case is left alone, so positions and renames stay.
    """
    views_dir = model_folder / "views"
    owners = set()
    existing = set()
    if views_dir.is_dir():
        for path in views_dir.glob("*.json"):
            existing.add(path.stem)
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(data, dict) and data.get("activityOwner"):
                owners.add(data["activityOwner"])
    files = []
    for scenario in scenarios:
        owner = scenario.get("owner") or ""
        if not owner or "::sub::" in owner or owner in owners:
            continue
        name = "Activity — " + owner.split("::")[-1]
        slug = _view_slug(name, existing)
        existing.add(slug)
        owners.add(owner)
        document = {
            "version": 1,
            "name": name,
            "kind": "activity",
            "activityOwner": owner,
            "description": "Swimlane activity diagram.",
            "elements": [],
            "nodes": {},
            "hiddenEdges": [],
            "view": None,
            "options": {},
        }
        text = json.dumps(document, indent=2) + "\n"
        files.append((Path("views") / f"{slug}.json", text))
    return files


def _life_cycle_view(model_folder, new_views):
    """((path, text) of the life cycle page, whether it is new) (spec 0122).

    A page that is there keeps its name and everything else. A view of the
    team with the same file name is not touched.
    """
    existing = {path.stem for path, _text in new_views}
    views_dir = model_folder / "views"
    for path in sorted(views_dir.glob("*.json")) if views_dir.is_dir() else []:
        existing.add(path.stem)
        try:
            text = path.read_text(encoding="utf-8")
            data = json.loads(text)
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and data.get("kind") == LIFE_CYCLE_KIND:
            return (Path("views") / path.name, text), False
    document = {
        "version": 1,
        "name": LIFE_CYCLE_NAME,
        "kind": LIFE_CYCLE_KIND,
        "description": LIFE_CYCLE_DESCRIPTION,
        "elements": [],
        "nodes": {},
        "hiddenEdges": [],
        "view": None,
        "options": {},
    }
    name = f"{_view_slug(LIFE_CYCLE_NAME, existing)}.json"
    return (Path("views") / name, json.dumps(document, indent=2) + "\n"), True


def _use_cases_view(model_folder, model):
    """views/use-cases.json, when it is missing or out of date (spec 0111).

    It shows every use case, everyone connected to one, and every
    stakeholder who interacts with the product and is in none. The system
    is left out: every use case is about it, and the lines of the context
    would join everyone to it, so a person in no use case would not stand
    out. What the
    team did to the view stays: positions, name, options, and elements it
    added. An element that is no longer in the model is taken out.
    """
    nodes = {node["id"]: node for node in model.get("nodes") or []}
    by_name = {}
    for node in nodes.values():
        if node.get("kind") in ("part def", "actor def"):
            by_name.setdefault(node["name"], node["id"])
    cases = _use_cases(model)
    system = _system_name(model_folder)
    people = [
        person for case in cases for person in case["people"]
        if person in nodes and person.split("::")[-1] != system
    ]
    people.extend(
        by_name[who] for who in _interacting(model_folder) if who in by_name)
    people = list(dict.fromkeys(people))
    wanted = people + [case["id"] for case in cases]
    path = model_folder / "views" / f"{USE_CASES_VIEW}.json"
    current = None
    if path.is_file():
        try:
            current = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            current = None
    if not isinstance(current, dict):
        if not wanted:
            return []
        current = {
            "version": 1,
            "name": USE_CASES_NAME,
            "description": USE_CASES_DESCRIPTION,
            "elements": [],
            "nodes": {},
            "hiddenEdges": [],
            "view": None,
            "options": {},
        }
        old = None
    else:
        old = current.get("elements")
    listed = old if isinstance(old, list) else []
    elements = [item for item in listed if item in nodes]
    added = [item for item in wanted if item not in elements]
    if old is not None and elements == old and not added:
        return []
    placed = current.get("nodes") if isinstance(current.get("nodes"), dict) else {}
    placed = {key: value for key, value in placed.items() if key in nodes}
    for item in added:
        if item not in placed:
            placed[item] = _free_spot(placed, PEOPLE_X if item in people else CASES_X)
    document = dict(current, elements=elements + added, nodes=placed)
    text = json.dumps(document, indent=2) + "\n"
    return [(Path("views") / f"{USE_CASES_VIEW}.json", text)]


def _free_spot(placed, x):
    """Under whatever stands in this column."""
    below = [
        spot["y"] + VIEW_ROW for spot in placed.values()
        if isinstance(spot, dict)
        and isinstance(spot.get("x"), (int, float)) and isinstance(spot.get("y"), (int, float))
        and abs(spot["x"] - x) < (CASES_X - PEOPLE_X) / 2
    ]
    return {"x": x, "y": max(below, default=VIEW_TOP)}


def _exit_rules(activity, scenarios, register=None, model_folder=None):
    by_id = {rule["id"]: rule["text"] for rule in activity["method"]["exit"]}
    with_steps = [item for item in scenarios if item["steps"]]
    unperformed = []
    unordered = []
    for item in with_steps:
        arrives = {target for _source, target in item["edges"]}
        leaves = {source for source, _target in item["edges"]}
        for step in item["steps"]:
            if step not in item["performer"]:
                unperformed.append(f"{item['name']}: '{step}' has nobody who does it.")
            if step not in arrives or step not in leaves:
                unordered.append(
                    f"{item['name']}: '{step}' is not connected to the steps before and after it."
                )
    if with_steps:
        empty_detail = []
    elif scenarios:
        empty_detail = [f"{item['name']} has no steps yet." for item in scenarios]
    else:
        empty_detail = ["The model has no use case with steps."]
    nothing = ["There are no steps to check."]
    checks = {
        "has-scenario": (bool(with_steps), empty_detail),
        "each-step-has-performer": (
            bool(with_steps) and not unperformed,
            unperformed or ([] if with_steps else nothing),
        ),
        "steps-are-ordered": (
            bool(with_steps) and not unordered,
            unordered or ([] if with_steps else nothing),
        ),
    }
    if any(rule["id"] in LIFE_CYCLE_EXIT_IDS for rule in activity["method"]["exit"]):
        checks.update(_life_cycle_rules(activity, scenarios, register, model_folder))
    rules = []
    for rule in activity["method"]["exit"]:
        met, detail = checks[rule["id"]]
        item = {"id": rule["id"], "met": met, "text": by_id[rule["id"]]}
        if not met:
            item["detail"] = detail
        rules.append(item)
    return rules


def _performer_notes(model_folder, scenarios):
    """Performers that are neither on the stakeholder list nor on the context.

    Returns None when the folder has neither list, so the report does
    not suggest a list that does not exist.
    """
    known = _known_names(model_folder)
    if known is None:
        return None
    notes = []
    seen = set()
    for item in scenarios:
        for who in item["performer"].values():
            if who not in known and who not in seen:
                seen.add(who)
                notes.append(
                    f"{who} does a step and is neither on the stakeholder list nor on the context."
                )
    return notes


def _life_cycle_summary(activity, register):
    """The concepts in a few lines of the state file (spec 0076)."""
    stages = {}
    for row in register.get("stages") or []:
        if not isinstance(row, dict):
            continue
        if _text(row.get("not_relevant")):
            stages[row.get("stage")] = "not relevant: " + _text(row.get("not_relevant"))
        else:
            stages[row.get("stage")] = list(row.get("scenarios") or [])
    summary = {"stages": stages} if stages else {}
    usability = [
        row.get("performer") for row in register.get("usability") or []
        if isinstance(row, dict)
    ]
    if usability:
        summary["usability"] = usability
    constraints = [
        _text(row.get("text")) for row in register.get("constraints") or []
        if isinstance(row, dict) and _text(row.get("text"))
    ]
    if constraints:
        summary["constraints"] = constraints
    elif _text(register.get("no_constraints")):
        summary["constraints"] = "none: " + _text(register.get("no_constraints"))
    summary["operational_concept"] = bool(_text(register.get("operational_concept")))
    return summary


def _state(methodology_id, activity, status, scenarios, rules, notes, register=None):
    state = {
        "methodology": methodology_id,
        "activity": activity["id"],
        "method": activity["method"]["chosen"],
        "status": status,
    }
    if scenarios:
        rows = []
        for item in scenarios:
            performers = []
            for who in item["performer"].values():
                if who not in performers:
                    performers.append(who)
            rows.append({
                "name": item["name"],
                "steps": len(item["steps"]),
                "performers": performers,
            })
        state["scenarios"] = rows
    if register is not None:
        state["life_cycle"] = _life_cycle_summary(activity, register)
    if notes:
        state["hints"] = list(notes)
    state["exit"] = rules
    return state


def _state_text(state):
    return (
        "# Written by operational_scenarios.py from the use cases in the model. "
        "Re-run the tool after editing a scenario.\n"
        + dump_yaml(state)
    )


def _life_cycle_lines(activity, register):
    """The concepts as the report shows them (spec 0076)."""
    lines = ["Life cycle concepts:"]
    by_stage = {
        row.get("stage"): row for row in register.get("stages") or []
        if isinstance(row, dict)
    }
    for stage_id, label in _stage_ids(activity):
        row = by_stage.get(stage_id)
        if row is None:
            lines.append(f"  {label}: not yet considered")
        elif _text(row.get("not_relevant")):
            lines.append(f"  {label}: does not concern the product ({_text(row['not_relevant'])})")
        else:
            lines.append(f"  {label}: {', '.join(row.get('scenarios') or [])}")
    for row in register.get("usability") or []:
        if isinstance(row, dict):
            line = f"  Usability, {row.get('performer')}: {_text(row.get('skills'))}"
            if _text(row.get("pitfalls")):
                line += f" Easy to get wrong: {_text(row.get('pitfalls'))}"
            lines.append(line)
    constraints = [row for row in register.get("constraints") or [] if isinstance(row, dict)]
    for row in constraints:
        source = f" (from {_text(row.get('source'))})" if _text(row.get("source")) else ""
        lines.append(f"  Constraint: {_text(row.get('text'))}{source}")
    if not constraints and _text(register.get("no_constraints")):
        lines.append(f"  Constraints: none ({_text(register['no_constraints'])})")
    concept = _text(register.get("operational_concept"))
    lines.append(f"  Operational concept: {concept}" if concept
                 else "  Operational concept: not written yet")
    lines.append("")
    return lines


def _report(activity, status, scenarios, rules, notes, files, command,
            register=None, part_notes=(), about=(), removed=()):
    lines = [f"{activity['name']} is {status}.", ""]
    summary = activity.get("summary")
    if isinstance(summary, str) and summary:
        lines.append(summary)
        lines.append("")
    lines.extend(_sa().method_lines(activity, command))
    lines.extend(about)
    if scenarios:
        lines.append(f"Scenarios: {len(scenarios)}")
        for item in scenarios:
            performers = []
            for who in item["performer"].values():
                if who not in performers:
                    performers.append(who)
            count = len(item["steps"])
            noun = "step" if count == 1 else "steps"
            who = ", ".join(performers) or "nobody yet"
            lines.append(f"  {item['name']} — {count} {noun} — {who}")
        lines.append("")
    else:
        lines.append("Scenarios: none.")
        lines.append("")
    if register is not None:
        lines.extend(_life_cycle_lines(activity, register))
    lines.append("Exit:")
    for rule in rules:
        mark = "met" if rule["met"] else "open"
        lines.append(f"  [{mark}] {rule['text']}")
        for detail in rule.get("detail", []):
            lines.append(f"         {detail}")
    lines.append("")
    if notes is not None:
        lines.append("Performers not on a list (does not block done):")
        if notes:
            lines.extend(f"  - {note}" for note in notes)
        else:
            lines.append("  - none")
        lines.append("")
    if part_notes:
        lines.append("Who takes part (does not block done):")
        lines.extend(f"  - {note}" for note in part_notes)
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
        description="Check or record Define operational scenarios."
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
        help="which one is right when process/life_cycle_concepts.yaml and the model disagree",
    )
    args = parser.parse_args(argv)
    result = execute(args.command, args.model_folder, args.methodology, args.method,
                     keep=args.keep)
    sys.stdout.write(result.report)
    return result.code


if __name__ == "__main__":
    sys.exit(main())
