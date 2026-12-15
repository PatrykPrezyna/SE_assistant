"""System requirements: check a register and write the SysML it implies.

The activity is defined in product-development.yaml (steps, EARS patterns,
exit rules, output paths). The team fills in process/system_requirements.yaml
in a model folder. Need ids come from stakeholder_needs.sysml, written by
Define stakeholder needs. This script does not invent needs. It checks the
register and, on `apply`, writes system requirements plus a view.

    python methodology/system_requirements.py check <model-folder>
    python methodology/system_requirements.py apply <model-folder>

Exit codes: 0 when every exit rule is met, 2 when the activity is still
open, 1 when the register, the needs file, or the methodology file is
malformed. Quality hints never change that code.

Two more methods extend the default one (ears). `specified` (spec 0077)
adds attributes to each requirement in the register: kind, metric with
unit and marginal and ideal value, criticality, verification method and
success criterion, rationale, the scenario steps it covers and the
constraint it carries. `agreed` (spec 0078) adds the analysis of the two
sets, the issues with their resolutions, and a review per stakeholder.
Apply writes those attributes into the requirement, and writes a deferred
need as a comment about that need (spec 0098). The analysis, the issues
and the reviews stay in the register, the state and the report. A
requirement still traces to one need.
"""

import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path

ACTIVITY_ID = "define-system-requirements"
NEEDS_PACKAGE_DEFAULT = "StakeholderNeeds"
# Names used before spec 0025. A project that still has them is read.
LEGACY_NEEDS_FILE = "user_needs.sysml"
LEGACY_NEEDS_PACKAGE = "UserNeeds"
DEFAULT_METHODOLOGY = Path(__file__).resolve().parent / "product-development.yaml"
SYSTEM_DEFAULT = "SystemOfInterest"
REQ_DEF = "SystemRequirement"
PACKAGE = "SystemRequirements"

IDENT = re.compile(r"^[A-Z][A-Za-z0-9]*$")
REQ_ID = re.compile(r"^[A-Za-z][A-Za-z0-9-]*$")
EXIT_IDS = ("needs-present", "each-need-addressed")
# The exit rules of the methods specified (spec 0077) and agreed (spec 0078)
SPECIFIED_EXIT_IDS = (
    "each-system-step-covered", "each-constraint-carried", "each-requirement-has-kind",
    "each-performance-has-target", "each-requirement-has-criticality",
    "each-requirement-has-verification", "each-critical-has-rationale",
)
AGREED_EXIT_IDS = ("sets-analysed", "no-open-issue", "each-stakeholder-agreed")
KNOWN_EXIT = EXIT_IDS + SPECIFIED_EXIT_IDS + AGREED_EXIT_IDS
# Attributes a requirement may carry (spec 0077), and the register's other parts
TEXT_ATTRIBUTES = ("metric", "unit", "criterion", "rationale", "constraint")
VALUE_ATTRIBUTES = ("marginal", "ideal")
LIFE_CYCLE_REGISTER = "process/life_cycle_concepts.yaml"
STAKEHOLDER_REGISTER = "process/stakeholders.yaml"
CONTEXT_REGISTER = "process/context.yaml"

VAGUE_WORDS = (
    "adequate", "appropriate", "approximately", "easy", "efficient",
    "etc", "fast", "flexible", "normal", "quick", "reasonable", "robust",
    "several", "some", "sufficient", "typical", "user-friendly",
    "user friendly", "usual", "various",
)

# Ubiquitous, with an optional Where / When / While / If-then prefix.
_EARS = re.compile(
    r"^(?:Where\s+.+,\s+)?"
    r"(?:When\s+.+,\s+|While\s+.+,\s+|If\s+.+,\s+then\s+)?"
    r"The\s+\S+\s+shall\s+\S.+$",
    re.IGNORECASE,
)

_NEED_STMT = re.compile(
    r"requirement\s+<'([^']+)'>\s+([A-Z][A-Za-z0-9]*)\b"
)
_PACKAGE_STMT = re.compile(r"(?m)^[ \t]*package\s+([A-Za-z_]\w*)\b")

GENERATED_NOTE = (
    "Generated from process/system_requirements.yaml by system_requirements.py. "
    "Edit the register and run the tool again. Hand edits to this file are overwritten."
)

VIEW_NAME = "System requirements"
VIEW_DESCRIPTION = (
    "Each stakeholder need, and the system requirements derived from it."
)
ROW = 180
LEFT = 40
RIGHT = 480
TOP = 40

_STAKEHOLDER = None


class Result:
    def __init__(self, code, report, files):
        self.code = code
        self.report = report
        self.files = files


def _stakeholder():
    """YAML helpers live with the first activity. This tool does not copy them."""
    global _STAKEHOLDER
    if _STAKEHOLDER is None:
        path = Path(__file__).resolve().parent / "stakeholder_analysis.py"
        spec = importlib.util.spec_from_file_location(
            "stakeholder_analysis_for_requirements", path
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _STAKEHOLDER = module
    return _STAKEHOLDER


def load_yaml(text):
    return _stakeholder().load_yaml(text)


def load_yaml_file(path):
    return _stakeholder().load_yaml_file(path)


def dump_yaml(value):
    return _stakeholder().dump_yaml(value)


def _relative_path(relative, label):
    path = Path(relative)
    if path.is_absolute() or ".." in path.parts or path.parts == ():
        raise _stakeholder().MethodologyError(
            f"{label} must stay inside the model folder: {relative}"
        )
    return path


def _reject_doc(text, where):
    if "/*" in text or "*/" in text:
        raise _stakeholder().MethodologyError(
            f"{where} cannot contain a comment delimiter"
        )


def load_methodology(path):
    data = load_yaml_file(path)
    if not isinstance(data, dict):
        raise _stakeholder().MethodologyError(
            f"{path}: the methodology file must be a mapping"
        )
    methodology_id = data.get("id")
    if not isinstance(methodology_id, str) or not methodology_id:
        raise _stakeholder().MethodologyError(f"{path}: missing methodology id")
    activities = data.get("activities")
    if not isinstance(activities, list):
        raise _stakeholder().MethodologyError(f"{path}: activities must be a list")
    matches = [
        item for item in activities
        if isinstance(item, dict) and item.get("id") == ACTIVITY_ID
    ]
    if len(matches) != 1:
        raise _stakeholder().MethodologyError(
            f"{path}: expected exactly one activity '{ACTIVITY_ID}'"
        )
    activity = matches[0]
    activity["method"] = _stakeholder().merged_method(activity, path)
    _require_activity(activity, path)
    return methodology_id, activity


def _require_activity(activity, path):
    method = activity.get("method")
    if not isinstance(method, dict):
        raise _stakeholder().MethodologyError(f"{path}: {ACTIVITY_ID} is missing method")
    steps = method.get("steps")
    if not isinstance(steps, list) or not steps:
        raise _stakeholder().MethodologyError(
            f"{path}: {ACTIVITY_ID} needs at least one method step"
        )
    for step in steps:
        if not isinstance(step, dict) or not isinstance(step.get("text"), str):
            raise _stakeholder().MethodologyError(
                f"{path}: each method step needs a text"
            )
    patterns = method.get("patterns")
    if not isinstance(patterns, list) or not patterns:
        raise _stakeholder().MethodologyError(f"{path}: {ACTIVITY_ID} needs patterns")
    seen = set()
    for pattern in patterns:
        if not isinstance(pattern, dict):
            raise _stakeholder().MethodologyError(f"{path}: a pattern must be a mapping")
        pid = pattern.get("id")
        text = pattern.get("text")
        if not isinstance(pid, str) or not pid:
            raise _stakeholder().MethodologyError(f"{path}: a pattern is missing id")
        if pid in seen:
            raise _stakeholder().MethodologyError(f"{path}: duplicate pattern '{pid}'")
        seen.add(pid)
        if not isinstance(text, str) or not text:
            raise _stakeholder().MethodologyError(
                f"{path}: pattern '{pid}' is missing text"
            )
    exit_rules = method.get("exit")
    if not isinstance(exit_rules, list):
        raise _stakeholder().MethodologyError(
            f"{path}: {ACTIVITY_ID} method.exit must be a list"
        )
    found = []
    for rule in exit_rules:
        if not isinstance(rule, dict) or not isinstance(rule.get("id"), str):
            raise _stakeholder().MethodologyError(f"{path}: each exit rule needs an id")
        if not isinstance(rule.get("text"), str):
            raise _stakeholder().MethodologyError(
                f"{path}: exit rule '{rule.get('id')}' needs text"
            )
        if rule["id"] not in KNOWN_EXIT:
            raise _stakeholder().MethodologyError(
                f"{path}: this tool does not check exit rule '{rule['id']}'"
            )
        found.append(rule["id"])
    missing = [rule_id for rule_id in EXIT_IDS if rule_id not in found]
    if missing:
        raise _stakeholder().MethodologyError(
            f"{path}: {ACTIVITY_ID} is missing exit rules: {', '.join(missing)}"
        )
    register = activity.get("register")
    inputs = activity.get("inputs")
    outputs = activity.get("outputs")
    if not isinstance(register, str) or not register:
        raise _stakeholder().MethodologyError(f"{path}: {ACTIVITY_ID} is missing register")
    if not isinstance(inputs, dict) or not isinstance(inputs.get("needs"), str):
        raise _stakeholder().MethodologyError(f"{path}: inputs.needs must be a relative path")
    if not isinstance(outputs, dict):
        raise _stakeholder().MethodologyError(f"{path}: {ACTIVITY_ID} outputs must be a mapping")
    for key in ("requirements", "view", "state"):
        if not isinstance(outputs.get(key), str) or not outputs[key]:
            raise _stakeholder().MethodologyError(
                f"{path}: outputs.{key} must be a relative path"
            )
    for label, relative in (
        ("register", register),
        ("inputs.needs", inputs["needs"]),
        *outputs.items(),
    ):
        _relative_path(relative, label)


def register_path(methodology_path=None):
    _methodology_id, activity = load_methodology(
        methodology_path or DEFAULT_METHODOLOGY
    )
    return _relative_path(activity["register"], "register")


def validate_register(register, model_folder, methodology_path=None):
    """Return error strings. Empty means the register can be applied."""
    _methodology_id, activity = load_methodology(
        methodology_path or DEFAULT_METHODOLOGY
    )
    needs, _presence = _load_needs(Path(model_folder), activity)
    system = register.get("system") if isinstance(register, dict) else None
    context = _context(Path(model_folder), system or _system_fallback(Path(model_folder)))
    errors, _reqs, _deferred, _system, _extras = _read_register(
        activity, register, needs, context=context)
    return errors


def execute(command, model_folder, methodology_path=None, method=None):
    """Run `check` or `apply`. `apply` writes Result.files; `check` does not.

    `method` picks one of the activity's methods; None keeps the recorded
    one (spec 0027).
    """
    if command not in ("check", "apply"):
        raise _stakeholder().MethodologyError(f"unknown command '{command}'")
    methodology_path = Path(methodology_path or DEFAULT_METHODOLOGY)
    model_folder = Path(model_folder)
    try:
        if not model_folder.is_dir():
            return Result(1, f"model folder does not exist: {model_folder}\n", [])
        methodology_id, activity = load_methodology(methodology_path)
        _stakeholder().choose_method(
            activity, methodology_path, model_folder, method, KNOWN_EXIT
        )
        result = _analyse(model_folder, methodology_id, activity, command)
    except (_stakeholder().YamlError, _stakeholder().MethodologyError) as exc:
        return Result(1, f"{exc}\n", [])
    if command == "apply":
        for relative, text in result.files:
            _write(model_folder / relative, text)
    return result


def _analyse(model_folder, methodology_id, activity, command):
    try:
        needs, presence = _load_needs(model_folder, activity)
    except _stakeholder().MethodologyError as exc:
        return Result(1, f"{exc}\nModel files were not changed.\n", [])
    register_rel = _relative_path(activity["register"], "register")
    register_path = model_folder / register_rel
    if not register_path.is_file():
        return _missing_register(
            model_folder, methodology_id, activity, needs, presence, command
        )
    try:
        register = load_yaml_file(register_path)
    except _stakeholder().YamlError as exc:
        return Result(1, f"{exc}\nModel files were not changed.\n", [])
    fallback = _system_fallback(model_folder)
    raw_system = register.get("system") if isinstance(register, dict) else None
    context = _context(model_folder, raw_system if isinstance(raw_system, str) and raw_system else fallback)
    errors, requirements, deferred, system, extras = _read_register(
        activity, register, needs, fallback, context
    )
    if errors:
        lines = [f"{activity['name']} was not applied.", "", "The register has errors:"]
        lines.extend(f"  - {error}" for error in errors)
        lines.append("")
        lines.append("Model files were not changed.")
        return Result(1, "\n".join(lines) + "\n", [])
    rules = _exit_rules(activity, needs, presence, requirements, deferred, extras, context)
    hints = _hints(requirements, needs, deferred)
    status = "done" if all(rule["met"] for rule in rules) else "open"
    outputs = activity["outputs"]
    sysml_rel = _relative_path(outputs["requirements"], "outputs.requirements")
    view_rel = _relative_path(outputs["view"], "outputs.view")
    state_rel = _relative_path(outputs["state"], "outputs.state")
    need_names = {need["id"]: need["name"] for need in needs}
    needs_package = needs[0]["package"] if needs else NEEDS_PACKAGE_DEFAULT
    files = [
        (sysml_rel, _requirements_sysml(
            system, requirements, need_names, needs_package, deferred,
            _stakeholder().package_defining(
                model_folder, system or SYSTEM_DEFAULT, skip=(sysml_rel.name,)))),
        (view_rel, _view_text(model_folder / view_rel, needs, requirements)),
        (state_rel, _state_text(_state(
            methodology_id, activity, status, system, needs,
            requirements, deferred, rules, hints, True, extras,
        ))),
    ]
    report = _report(
        activity, status, needs, requirements, deferred, rules, hints, files, command,
        extras=extras,
    )
    code = 0 if status == "done" else 2
    return Result(code, report, files)


def _missing_register(model_folder, methodology_id, activity, needs, presence, command):
    system = _system_fallback(model_folder)
    rules = _exit_rules(activity, needs, presence, [], {}, _empty_extras(),
                        _context(Path(model_folder), system))
    state = _state(
        methodology_id, activity, "open", system, needs, [], {}, rules, [], False
    )
    files = [
        (_relative_path(activity["register"], "register"), _register_template(system, needs)),
        (_relative_path(activity["outputs"]["state"], "outputs.state"), _state_text(state)),
    ]
    report = _report(
        activity, "open", needs, [], {}, rules, [], files, command, missing=True
    )
    return Result(2, report, files)


def _system_fallback(model_folder):
    path = Path(model_folder) / "process" / "stakeholders.yaml"
    if not path.is_file():
        return SYSTEM_DEFAULT
    try:
        data = load_yaml_file(path)
    except _stakeholder().YamlError:
        return SYSTEM_DEFAULT
    if isinstance(data, dict) and isinstance(data.get("system"), str):
        if IDENT.fullmatch(data["system"]):
            return data["system"]
    return SYSTEM_DEFAULT


def _load_needs(model_folder, activity):
    """Return (needs, presence). presence is 'missing', 'empty', or 'ok'."""
    rel = _relative_path(activity["inputs"]["needs"], "inputs.needs")
    path = Path(model_folder) / rel
    if not path.is_file():
        legacy = Path(model_folder) / LEGACY_NEEDS_FILE
        if not legacy.is_file():
            return [], "missing"
        # A project from before the rename. The next apply of the needs
        # activity writes the new file and removes this one.
        rel = Path(LEGACY_NEEDS_FILE)
        path = legacy
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise _stakeholder().MethodologyError(f"cannot read {rel.as_posix()}: {exc}") from exc
    stripped = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    stripped = re.sub(r"//[^\n]*", "", stripped)
    package = _PACKAGE_STMT.search(stripped)
    if package is None:
        raise _stakeholder().MethodologyError(f"{rel.as_posix()} has no package")
    package_name = package.group(1)
    needs = []
    seen_ids = set()
    seen_names = set()
    for match in _NEED_STMT.finditer(stripped):
        need_id, name = match.group(1), match.group(2)
        if not REQ_ID.fullmatch(need_id):
            raise _stakeholder().MethodologyError(
                f"{rel.as_posix()} has a need id that is not a short name: {need_id}"
            )
        if need_id in seen_ids:
            raise _stakeholder().MethodologyError(
                f"{rel.as_posix()} repeats need id '{need_id}'"
            )
        if name in seen_names:
            raise _stakeholder().MethodologyError(
                f"{rel.as_posix()} repeats need name '{name}'"
            )
        seen_ids.add(need_id)
        seen_names.add(name)
        needs.append({"id": need_id, "name": name, "package": package_name})
    return needs, ("ok" if needs else "empty")


def _vocabulary(activity, key):
    return {
        item.get("id") for item in activity["method"].get(key) or []
        if isinstance(item, dict)
    }


def _empty_extras():
    return {"deferred_steps": {}, "deferred_constraints": {}, "analysis": "",
            "issues": [], "reviews": {}}


def _text(value):
    return " ".join(value.split()) if isinstance(value, str) else ""


def _read_register(activity, register, needs, system_fallback=SYSTEM_DEFAULT, context=None):
    if not isinstance(register, dict):
        return ["the register must be a mapping"], [], {}, None, _empty_extras()
    errors = []
    by_id = {need["id"]: need for need in needs}
    need_names = {need["name"] for need in needs}
    raw_system = register.get("system", None)
    if raw_system in (None, ""):
        system = system_fallback
    elif not isinstance(raw_system, str) or not IDENT.fullmatch(raw_system):
        errors.append(f"system must be an UpperCamelCase name, got {raw_system!r}")
        system = None
    else:
        system = raw_system
    if system == REQ_DEF:
        errors.append(f"system name '{system}' is used by the generated model")
        system = None
    requirements, req_errors = _read_requirements(
        register.get("requirements", []), by_id, need_names, system, activity, context
    )
    errors.extend(req_errors)
    deferred, def_errors = _read_deferred(register.get("deferred", []), by_id)
    errors.extend(def_errors)
    both = sorted(set(deferred) & {item["need"] for item in requirements})
    for need_id in both:
        errors.append(f"{need_id} is both derived and deferred")
    extras, extra_errors = _read_extras(register, requirements, context)
    errors.extend(extra_errors)
    if errors:
        return errors, [], {}, system, _empty_extras()
    return [], requirements, deferred, system, extras


def _read_extras(register, requirements, context):
    """The parts of the register that the methods specified and agreed add."""
    errors = []
    extras = _empty_extras()
    steps = (context or {}).get("all_steps")
    constraints = (context or {}).get("constraints")
    for key, field, known, label in (
        ("deferred_steps", "step", steps, "a step of a scenario in the model"),
        ("deferred_constraints", "constraint", constraints, "a constraint in " + LIFE_CYCLE_REGISTER),
    ):
        raw = register.get(key) or []
        if not isinstance(raw, list):
            errors.append(f"{key} must be a list")
            continue
        for index, item in enumerate(raw):
            where = f"{key}[{index}]"
            if not isinstance(item, dict):
                errors.append(f"{where} must be a mapping with {field} and reason")
                continue
            value, reason = _text(item.get(field)), _text(item.get("reason"))
            if not value or not reason:
                errors.append(f"{where} needs {field} and reason")
                continue
            if known is not None and value not in known:
                errors.append(f"{where}.{field} '{value}' is not {label}")
                continue
            extras[key][value] = reason
    if register.get("analysis") is not None and not isinstance(register.get("analysis"), str):
        errors.append("analysis must be text")
    extras["analysis"] = _text(register.get("analysis"))
    ids = {item["id"] for item in requirements}
    raw = register.get("issues") or []
    if not isinstance(raw, list):
        errors.append("issues must be a list")
        raw = []
    for index, item in enumerate(raw):
        where = f"issues[{index}]"
        if not isinstance(item, dict) or not _text(item.get("text")):
            errors.append(f"{where} needs a text")
            continue
        refs = item.get("requirements") or []
        if not isinstance(refs, list) or not all(isinstance(ref, str) for ref in refs):
            errors.append(f"{where}.requirements must be a list of requirement ids")
            continue
        for ref in refs:
            if ref not in ids:
                errors.append(f"{where} names {ref}, which is not a requirement of the register")
        extras["issues"].append({
            "text": _text(item.get("text")),
            "requirements": list(refs),
            "resolution": _text(item.get("resolution")),
        })
    owners = set(((context or {}).get("need_owner") or {}).values())
    raw = register.get("reviews") or []
    if not isinstance(raw, list):
        errors.append("reviews must be a list")
        raw = []
    for index, item in enumerate(raw):
        where = f"reviews[{index}]"
        if not isinstance(item, dict) or not _text(item.get("stakeholder")):
            errors.append(f"{where} needs a stakeholder")
            continue
        who = _text(item.get("stakeholder"))
        if context is not None and who not in owners:
            errors.append(f"{where}.stakeholder {who} has no need in the stakeholder register")
            continue
        if who in extras["reviews"]:
            errors.append(f"{who} has two reviews")
            continue
        agreed = item.get("agreed", False)
        if not isinstance(agreed, bool):
            errors.append(f"{where}.agreed must be true or false")
            continue
        extras["reviews"][who] = {
            "agreed": agreed, "date": _text(item.get("date")), "notes": _text(item.get("notes")),
        }
    return extras, errors


def _scenarios_module():
    path = Path(__file__).resolve().parent / "operational_scenarios.py"
    spec = importlib.util.spec_from_file_location("operational_scenarios_for_requirements", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _context(model_folder, system):
    """What the methods specified and agreed check the register against.

    all_steps and system_steps are 'UseCase: Step' for the scenarios in the
    model (the system's own steps are those in its lane); constraints are
    the texts of the life cycle register, or None when it does not exist;
    need_owner maps each need id to its stakeholder.
    """
    model_folder = Path(model_folder)
    context = {"all_steps": set(), "system_steps": [], "constraints": None, "need_owner": {}}
    try:
        scenarios = _scenarios_module()._scenarios(model_folder)
    except Exception:  # a model the explorer cannot read is reported by the scenarios tool
        scenarios = []
    for item in scenarios:
        for step in item["steps"]:
            label = f"{item['name']}: {step}"
            context["all_steps"].add(label)
            if item["performer"].get(step) == system:
                context["system_steps"].append(label)
    for relative, key in ((LIFE_CYCLE_REGISTER, "constraints"), (STAKEHOLDER_REGISTER, "stakeholders")):
        path = model_folder / relative
        if not path.is_file():
            continue
        try:
            data = load_yaml_file(path)
        except _stakeholder().YamlError:
            continue
        if not isinstance(data, dict):
            continue
        if key == "constraints":
            context["constraints"] = [
                _text(row.get("text")) for row in data.get("constraints") or []
                if isinstance(row, dict) and _text(row.get("text"))
            ]
        else:
            for person in data.get("stakeholders") or []:
                if not isinstance(person, dict):
                    continue
                for need in person.get("needs") or []:
                    if isinstance(need, dict) and isinstance(need.get("id"), str):
                        context["need_owner"][need["id"]] = person.get("name")
    return context


def _read_requirements(raw, by_id, need_names, system, activity=None, context=None):
    if raw is None:
        raw = []
    if not isinstance(raw, list):
        return [], ["requirements must be a list"]
    requirements = []
    errors = []
    seen_ids = set()
    seen_names = set()
    reserved = {REQ_DEF, *need_names}
    if system:
        reserved.add(system)
    for index, item in enumerate(raw):
        where = f"requirements[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{where} must be a mapping")
            continue
        req_id = item.get("id")
        name = item.get("name")
        need_id = item.get("need")
        text = item.get("text")
        if not isinstance(req_id, str) or not REQ_ID.fullmatch(req_id):
            errors.append(f"{where}.id must be a short name such as REQ-1, got {req_id!r}")
            continue
        if not isinstance(name, str) or not IDENT.fullmatch(name):
            errors.append(f"{where}.name must be UpperCamelCase, got {name!r}")
            continue
        if not isinstance(need_id, str) or need_id not in by_id:
            errors.append(f"{where}.need {need_id!r} is not a need in stakeholder_needs.sysml")
            continue
        if not isinstance(text, str) or not text.strip():
            errors.append(f"{where}.text must be a non-empty string")
            continue
        try:
            _reject_doc(text, f"{where}.text")
        except _stakeholder().MethodologyError as exc:
            errors.append(str(exc))
            continue
        if req_id in seen_ids:
            errors.append(f"duplicate requirement id '{req_id}'")
            continue
        if name in seen_names:
            errors.append(f"duplicate requirement name '{name}'")
            continue
        if name in reserved:
            errors.append(f"requirement name '{name}' is used by the generated model")
            continue
        seen_ids.add(req_id)
        seen_names.add(name)
        row = {
            "id": req_id,
            "name": name,
            "need": need_id,
            "text": " ".join(text.split()),
        }
        errors.extend(_read_attributes(item, row, req_id, activity, context))
        requirements.append(row)
    return requirements, errors


def _read_attributes(item, row, req_id, activity, context):
    """The attributes of the method specified (spec 0077), into row. Errors."""
    errors = []
    if activity is not None:
        for key, vocabulary in (("kind", "kinds"), ("critical", "criticality"),
                                ("verification", "verification")):
            value = item.get(key)
            if value is None:
                continue
            allowed = _vocabulary(activity, vocabulary)
            if value not in allowed:
                errors.append(f"{req_id}.{key} must be one of {', '.join(sorted(allowed))}, got {value!r}")
                continue
            row[key] = value
    for key in TEXT_ATTRIBUTES:
        value = item.get(key)
        if value is None:
            continue
        if not isinstance(value, str):
            errors.append(f"{req_id}.{key} must be text")
            continue
        if _text(value):
            row[key] = _text(value)
    for key in VALUE_ATTRIBUTES:
        value = item.get(key)
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            errors.append(f"{req_id}.{key} must be a number or text")
            continue
        if str(value).strip():
            row[key] = str(value).strip()
    steps = item.get("scenario_steps")
    if steps is not None:
        if not isinstance(steps, list) or not all(isinstance(step, str) for step in steps):
            errors.append(f"{req_id}.scenario_steps must be a list of 'UseCase: Step'")
        else:
            known = (context or {}).get("all_steps")
            for step in steps:
                if known is not None and _text(step) not in known:
                    errors.append(f"{req_id}.scenario_steps: '{step}' is not a step of a scenario in the model")
            row["scenario_steps"] = [_text(step) for step in steps]
    constraints = (context or {}).get("constraints")
    if "constraint" in row and constraints is not None and row["constraint"] not in constraints:
        errors.append(f"{req_id}.constraint '{row['constraint']}' is not a constraint in {LIFE_CYCLE_REGISTER}")
    return errors


def _read_deferred(raw, by_id):
    if raw is None:
        raw = []
    if not isinstance(raw, list):
        return {}, ["deferred must be a list"]
    deferred = {}
    errors = []
    for index, item in enumerate(raw):
        where = f"deferred[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{where} must be a mapping")
            continue
        need_id = item.get("need")
        reason = item.get("reason")
        if not isinstance(need_id, str) or need_id not in by_id:
            errors.append(f"{where}.need {need_id!r} is not a need in stakeholder_needs.sysml")
            continue
        if need_id in deferred:
            errors.append(f"duplicate deferred need '{need_id}'")
            continue
        if not isinstance(reason, str) or not reason.strip():
            errors.append(f"{where}.reason must be a non-empty string")
            continue
        try:
            _reject_doc(reason, f"{where}.reason")
        except _stakeholder().MethodologyError as exc:
            errors.append(str(exc))
            continue
        deferred[need_id] = " ".join(reason.split())
    return deferred, errors


def _exit_rules(activity, needs, presence, requirements, deferred, extras=None, context=None):
    by_id = {rule["id"]: rule["text"] for rule in activity["method"]["exit"]}
    addressed = set(deferred)
    for item in requirements:
        addressed.add(item["need"])
    untraced = [need for need in needs if need["id"] not in addressed]
    if presence == "missing":
        present_detail = ["stakeholder_needs.sysml is missing. Finish Define stakeholder needs first."]
    elif presence == "empty":
        present_detail = ["stakeholder_needs.sysml lists no stakeholder needs."]
    else:
        present_detail = []
    if not needs:
        coverage_detail = ["There are no stakeholder needs to check."]
    else:
        coverage_detail = [
            f"{need['id']} ({need['name']}) has no system requirement and no deferred reason."
            for need in untraced
        ]
    checks = {
        "needs-present": (presence == "ok", present_detail),
        "each-need-addressed": (bool(needs) and not untraced, coverage_detail),
    }
    used = {rule["id"] for rule in activity["method"]["exit"]}
    if used & set(SPECIFIED_EXIT_IDS + AGREED_EXIT_IDS):
        checks.update(_method_checks(needs, requirements, extras or _empty_extras(), context or {}))
    rules = []
    for rule in activity["method"]["exit"]:
        met, detail = checks[rule["id"]]
        item = {"id": rule["id"], "met": met, "text": by_id[rule["id"]]}
        if not met:
            item["detail"] = detail
        rules.append(item)
    return rules


def _rule(detail, empty=None):
    """(met, detail). `empty` is the detail when there is nothing to check yet."""
    if empty:
        return False, [empty]
    return not detail, detail


def _method_checks(needs, requirements, extras, context):
    """Met and detail of the rules of the methods specified and agreed."""
    none_yet = "There are no system requirements yet." if not requirements else None
    covered = {step for item in requirements for step in item.get("scenario_steps") or []}
    steps = [
        f"{step}: no requirement covers it, and it is not deferred."
        for step in context.get("system_steps") or []
        if step not in covered and step not in extras["deferred_steps"]
    ]
    carried = {item.get("constraint") for item in requirements}
    constraints = [
        f"'{text}': no requirement carries it, and it is not deferred."
        for text in context.get("constraints") or []
        if text not in carried and text not in extras["deferred_constraints"]
    ]
    kind = [f"{item['id']} has no kind." for item in requirements if "kind" not in item]
    target = [
        f"{item['id']} is a performance requirement without "
        + ", ".join(key for key in ("metric", "unit", "marginal", "ideal") if key not in item) + "."
        for item in requirements
        if item.get("kind") == "performance"
        and any(key not in item for key in ("metric", "unit", "marginal", "ideal"))
    ]
    critical = [f"{item['id']} is not marked critical or none." for item in requirements if "critical" not in item]
    verification = [
        f"{item['id']} has no " + " and no ".join(
            label for key, label in (("verification", "verification method"), ("criterion", "success criterion"))
            if key not in item) + "."
        for item in requirements if "verification" not in item or "criterion" not in item
    ]
    rationale = [
        f"{item['id']} is {'a constraint' if item.get('kind') == 'constraint' else 'critical'} and has no rationale."
        for item in requirements
        if (item.get("critical") not in (None, "none") or item.get("kind") == "constraint")
        and "rationale" not in item
    ]
    analysed = []
    if not extras["analysis"]:
        analysed.append("The analysis of the needs and the requirements is not written yet.")
    seen = {}
    for item in requirements:
        key = item["text"].casefold().rstrip(".")
        if key in seen:
            analysed.append(f"{seen[key]} and {item['id']} say the same.")
        seen.setdefault(key, item["id"])
    issues = [f"Open issue: {issue['text']}" for issue in extras["issues"] if not issue["resolution"]]
    owners = []
    for need in needs:
        owner = (context.get("need_owner") or {}).get(need["id"])
        if owner and owner not in owners:
            owners.append(owner)
    agreed = [
        f"{who} has not reviewed the requirements yet." if who not in extras["reviews"]
        else f"{who} has reviewed and not agreed yet."
        for who in owners if not extras["reviews"].get(who, {}).get("agreed")
    ]
    return {
        "each-system-step-covered": _rule(steps),
        "each-constraint-carried": _rule(constraints),
        "each-requirement-has-kind": _rule(kind, none_yet),
        "each-performance-has-target": _rule(target, none_yet),
        "each-requirement-has-criticality": _rule(critical, none_yet),
        "each-requirement-has-verification": _rule(verification, none_yet),
        "each-critical-has-rationale": _rule(rationale, none_yet),
        "sets-analysed": _rule(analysed, none_yet),
        "no-open-issue": _rule(issues),
        "each-stakeholder-agreed": _rule(agreed, None if owners else "No stakeholder has a need yet."),
    }


def _hints(requirements, needs, deferred):
    addressed = set(deferred)
    for item in requirements:
        addressed.add(item["need"])
    hints = []
    for item in requirements:
        text = item["text"]
        if re.search(r"\bshall\b", text, re.IGNORECASE) is None:
            hints.append(f"{item['id']}: the text does not say 'shall'.")
        if re.search(r"\band\s*/\s*or\b", text, re.IGNORECASE):
            hints.append(f"{item['id']}: 'and/or' makes this requirement a compound.")
        folded = text.casefold()
        for word in VAGUE_WORDS:
            if re.search(rf"\b{re.escape(word)}\b", folded):
                hints.append(f"{item['id']}: vague word '{word}'.")
        if _EARS.match(text) is None:
            hints.append(f"{item['id']}: the text does not match an EARS pattern.")
    for need in needs:
        if need["id"] not in addressed:
            hints.append(
                f"{need['id']} ({need['name']}): no system requirement and no deferred reason."
            )
    return hints


# Register field → attribute name written into the requirement (spec 0098).
_MODEL_ATTRS = (
    ("kind", "kind"),
    ("metric", "metric"),
    ("unit", "unit"),
    ("marginal", "marginal"),
    ("ideal", "ideal"),
    ("critical", "criticality"),
    ("verification", "verificationMethod"),
    ("criterion", "successCriterion"),
    ("rationale", "rationale"),
    ("constraint", "constraint"),
)


def _escape_sysml(value):
    """A double-quoted SysML string. The parser keeps `;`, `{` and `}` inside it."""
    return str(value).replace("\\", "\\\\").replace('"', '\\"')


def _deferred_comment_name(need_id):
    """NEED-5 → DeferredNeed5, the comment that carries the reason."""
    body = re.sub(r"[^A-Za-z0-9]", "", need_id or "")
    if body.upper().startswith("NEED"):
        body = "Need" + body[4:]
    if not body or not body[0].isalpha():
        body = "Need" + body
    return "Deferred" + body


def _attribute_lines(item):
    lines = []
    for key, attr in _MODEL_ATTRS:
        if key not in item:
            continue
        value = item[key]
        if value is None or not str(value).strip():
            continue
        lines.append(f'        attribute {attr} = "{_escape_sysml(value)}";')
    steps = item.get("scenario_steps") or []
    if steps:
        lines.append(
            '        attribute scenarioSteps = "%s";'
            % _escape_sysml(" | ".join(steps))
        )
    return lines


def _requirements_sysml(system, requirements, need_names, needs_package=NEEDS_PACKAGE_DEFAULT,
                        deferred=None, system_package=""):
    """The text of system_requirements.sysml.

    `#derivation` and the subject's type resolve in the official parser
    only through their own imports: an import in the Stakeholders file is
    private to it (spec 0105).
    """
    subject = system or SYSTEM_DEFAULT
    lines = [
        f"// {GENERATED_NOTE}",
        f"package {PACKAGE} {{",
    ]
    if requirements:
        lines.append("    private import RequirementDerivation::*;")
    if system_package not in ("", PACKAGE, "Stakeholders", needs_package):
        lines.append(f"    private import {system_package}::*;")
    lines += [
        "    private import Stakeholders::*;",
        f"    private import {needs_package}::*;",
        "",
        f"    requirement def {REQ_DEF} {{",
        "        doc /* An observable property of the system of interest, derived from a stakeholder need. */",
        f"        subject system : {subject};",
        "    }",
        "",
    ]
    for item in requirements:
        lines.append(
            f"    requirement <'{item['id']}'> {item['name']} : {REQ_DEF} {{"
        )
        lines.append(f"        subject system : {subject};")
        lines.append(f"        doc /* {item['text']} */")
        lines.extend(_attribute_lines(item))
        lines.append("    }")
        lines.append("")
        lines.append("    #derivation connection {")
        lines.append(f"        end #original ::> {need_names[item['need']]};")
        lines.append(f"        end #derive ::> {item['name']};")
        lines.append("    }")
        lines.append("")
    for need_id in sorted(deferred or {}):
        target = need_names.get(need_id)
        if not target:
            continue
        lines.append(
            f"    comment {_deferred_comment_name(need_id)} about {target} "
            f"/* Deferred: {deferred[need_id]} */"
        )
        lines.append("")
    if lines[-1] == "":
        lines.pop()
    lines.append("}")
    lines.append("")
    return "\n".join(lines)


def _view_text(path, needs, requirements):
    by_need = {}
    for item in requirements:
        by_need.setdefault(item["need"], []).append(item)
    elements = []
    positions = {}
    y = TOP
    for need in needs:
        need_id = f"{need['package']}::{need['name']}"
        elements.append(need_id)
        positions[need_id] = {"x": LEFT, "y": y}
        owned = by_need.get(need["id"], [])
        for index, item in enumerate(owned):
            req_id = f"{PACKAGE}::{item['name']}"
            elements.append(req_id)
            positions[req_id] = {"x": RIGHT, "y": y + index * ROW}
        y += max(len(owned), 1) * ROW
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


def _merge_view(existing, existed, elements, positions):
    current = existing or {}
    nodes = current.get("nodes") if isinstance(current.get("nodes"), dict) else {}
    merged = {}
    for element_id in elements:
        kept = _point(nodes.get(element_id))
        if kept is None and element_id.startswith(NEEDS_PACKAGE_DEFAULT + "::"):
            legacy_id = LEGACY_NEEDS_PACKAGE + element_id[len(NEEDS_PACKAGE_DEFAULT):]
            kept = _point(nodes.get(legacy_id))
        merged[element_id] = kept if kept is not None else positions[element_id]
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


def _state(methodology_id, activity, status, system, needs, requirements, deferred, rules, hints, wrote_model,
           extras=None):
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
            activity["outputs"]["requirements"],
            activity["outputs"]["view"],
        ]
    by_need = {}
    for item in requirements:
        by_need.setdefault(item["need"], []).append(item["id"])
    if needs:
        rows = []
        for need in needs:
            row = {
                "id": need["id"],
                "name": need["name"],
                "requirements": by_need.get(need["id"], []),
            }
            if need["id"] in deferred:
                row["deferred"] = deferred[need["id"]]
            rows.append(row)
        state["needs"] = rows
    if requirements:
        state["requirements"] = [
            {"id": item["id"], "name": item["name"], "need": item["need"]}
            | {key: item[key] for key in ("kind", "critical", "verification") if key in item}
            for item in requirements
        ]
    extras = extras or _empty_extras()
    if extras["issues"]:
        state["issues"] = {
            "open": sum(1 for issue in extras["issues"] if not issue["resolution"]),
            "resolved": sum(1 for issue in extras["issues"] if issue["resolution"]),
        }
    if extras["reviews"]:
        state["agreed_by"] = [who for who, review in extras["reviews"].items() if review["agreed"]]
    state["hints"] = hints
    state["exit"] = rules
    return state


def _state_text(state):
    return (
        "# Written by system_requirements.py. "
        "Re-run the tool after editing the register.\n"
        + dump_yaml(state)
    )


def _register_template(system, needs):
    lines = [
        "# System requirements register.",
        "# Edit this file, then run:",
        "#   python methodology/system_requirements.py apply <model-folder>",
        "#",
        "# Each requirement has an id (REQ-1), an UpperCamelCase name, a need id",
        "# from stakeholder_needs.sysml, and a text. Guide for the text:",
        "#   The <system> shall <response>.",
        "#   When <trigger>, the <system> shall <response>.",
        "#   While <state>, the <system> shall <response>.",
        "#   If <unwanted>, then the <system> shall <response>.",
        "#   Where <feature>, the <system> shall <response>.",
        "# A need that is not a system requirement yet is listed under deferred",
        "# with a reason.",
        "#",
    ]
    if needs:
        lines.append("# Needs in stakeholder_needs.sysml:")
        for need in needs:
            lines.append(f"#   {need['id']} {need['name']}")
    else:
        lines.append("# No stakeholder needs were found. Finish Define stakeholder needs first.")
    lines.append("")
    lines.append(f"system: {system}")
    lines.append("requirements: []")
    lines.append("deferred: []")
    lines.append("")
    return "\n".join(lines)


def _specification_lines(requirements, extras):
    """The attributes, the analysis, the issues and the reviews (specs 0077, 0078)."""
    lines = []
    keys = ("kind", "metric", "unit", "marginal", "ideal", "critical", "verification", "criterion",
            "rationale", "scenario_steps", "constraint")
    rows = [item for item in requirements if any(key in item for key in keys)]
    if rows:
        lines.append("Specification:")
        for item in rows:
            parts = []
            if "kind" in item:
                parts.append(item["kind"])
            if "metric" in item:
                target = f"{item['metric']}"
                if "unit" in item:
                    target += f" [{item['unit']}]"
                if "marginal" in item or "ideal" in item:
                    target += f" marginal {item.get('marginal', '?')}, ideal {item.get('ideal', '?')}"
                parts.append(target)
            if "critical" in item:
                parts.append(f"critical: {item['critical']}")
            if "verification" in item:
                parts.append(f"verified by {item['verification']}"
                             + (f" ({item['criterion']})" if "criterion" in item else ""))
            lines.append(f"  {item['id']} — " + "; ".join(parts))
            if "rationale" in item:
                lines.append(f"         Rationale: {item['rationale']}")
            for step in item.get("scenario_steps") or []:
                lines.append(f"         Covers {step}")
            if "constraint" in item:
                lines.append(f"         Carries the constraint '{item['constraint']}'")
        lines.append("")
    deferred = [f"  {value}: {reason}" for key in ("deferred_steps", "deferred_constraints")
                for value, reason in extras[key].items()]
    if deferred:
        lines.append("Deferred steps and constraints:")
        lines.extend(deferred)
        lines.append("")
    if extras["analysis"]:
        lines.append(f"Analysis: {extras['analysis']}")
        lines.append("")
    if extras["issues"]:
        lines.append("Issues:")
        for issue in extras["issues"]:
            refs = f" ({', '.join(issue['requirements'])})" if issue["requirements"] else ""
            end = f" Resolved: {issue['resolution']}" if issue["resolution"] else " Open."
            lines.append(f"  - {issue['text']}{refs}{end}")
        lines.append("")
    if extras["reviews"]:
        lines.append("Reviews:")
        for who, review in extras["reviews"].items():
            when = f" on {review['date']}" if review["date"] else ""
            word = "agreed" if review["agreed"] else "reviewed, not agreed"
            notes = f" {review['notes']}" if review["notes"] else ""
            lines.append(f"  {who}{when}: {word}.{notes}")
        lines.append("")
    return lines


def _report(activity, status, needs, requirements, deferred, rules, hints, files, command, missing=False,
            extras=None):
    lines = [f"{activity['name']} is {status}.", ""]
    summary = activity.get("summary")
    if isinstance(summary, str) and summary:
        lines.append(summary)
        lines.append("")
    lines.extend(_stakeholder().method_lines(activity, command))
    lines.append("Patterns:")
    for pattern in activity["method"]["patterns"]:
        lines.append(f"  {pattern['id']} — {pattern['text']}")
    lines.append("")
    if needs:
        lines.append(f"Needs: {len(needs)}")
        by_need = {}
        for item in requirements:
            by_need.setdefault(item["need"], []).append(item["id"])
        for need in needs:
            owned = by_need.get(need["id"], [])
            if need["id"] in deferred:
                extra = "deferred"
            elif owned:
                extra = ", ".join(owned)
            else:
                extra = "untraced"
            lines.append(f"  {need['id']} {need['name']} — {extra}")
        lines.append("")
    elif missing:
        lines.append("Register: missing.")
        lines.append("")
    if requirements:
        lines.append(f"Requirements: {len(requirements)}")
        for item in requirements:
            lines.append(f"  {item['id']} {item['name']} — {item['need']}")
        lines.append("")
    lines.extend(_specification_lines(requirements, extras or _empty_extras()))
    lines.append("Exit:")
    for rule in rules:
        mark = "met" if rule["met"] else "open"
        lines.append(f"  [{mark}] {rule['text']}")
        for detail in rule.get("detail", []):
            lines.append(f"         {detail}")
    lines.append("")
    lines.append("Hints:")
    if hints:
        for hint in hints:
            lines.append(f"  - {hint}")
    else:
        lines.append("  none")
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
        description="Check or apply Define system requirements."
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
