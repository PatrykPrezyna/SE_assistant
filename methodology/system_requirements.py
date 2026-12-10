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
        if rule["id"] not in EXIT_IDS:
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
    errors, _reqs, _deferred, _system = _read_register(activity, register, needs)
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
            activity, methodology_path, model_folder, method, EXIT_IDS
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
    errors, requirements, deferred, system = _read_register(
        activity, register, needs, _system_fallback(model_folder)
    )
    if errors:
        lines = [f"{activity['name']} was not applied.", "", "The register has errors:"]
        lines.extend(f"  - {error}" for error in errors)
        lines.append("")
        lines.append("Model files were not changed.")
        return Result(1, "\n".join(lines) + "\n", [])
    rules = _exit_rules(activity, needs, presence, requirements, deferred)
    hints = _hints(requirements, needs, deferred)
    status = "done" if all(rule["met"] for rule in rules) else "open"
    outputs = activity["outputs"]
    sysml_rel = _relative_path(outputs["requirements"], "outputs.requirements")
    view_rel = _relative_path(outputs["view"], "outputs.view")
    state_rel = _relative_path(outputs["state"], "outputs.state")
    need_names = {need["id"]: need["name"] for need in needs}
    needs_package = needs[0]["package"] if needs else NEEDS_PACKAGE_DEFAULT
    files = [
        (sysml_rel, _requirements_sysml(system, requirements, need_names, needs_package)),
        (view_rel, _view_text(model_folder / view_rel, needs, requirements)),
        (state_rel, _state_text(_state(
            methodology_id, activity, status, system, needs,
            requirements, deferred, rules, hints, True,
        ))),
    ]
    report = _report(
        activity, status, needs, requirements, deferred, rules, hints, files, command
    )
    code = 0 if status == "done" else 2
    return Result(code, report, files)


def _missing_register(model_folder, methodology_id, activity, needs, presence, command):
    rules = _exit_rules(activity, needs, presence, [], {})
    system = _system_fallback(model_folder)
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


def _read_register(activity, register, needs, system_fallback=SYSTEM_DEFAULT):
    del activity
    if not isinstance(register, dict):
        return ["the register must be a mapping"], [], {}, None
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
        register.get("requirements", []), by_id, need_names, system
    )
    errors.extend(req_errors)
    deferred, def_errors = _read_deferred(register.get("deferred", []), by_id)
    errors.extend(def_errors)
    both = sorted(set(deferred) & {item["need"] for item in requirements})
    for need_id in both:
        errors.append(f"{need_id} is both derived and deferred")
    if errors:
        return errors, [], {}, system
    return [], requirements, deferred, system


def _read_requirements(raw, by_id, need_names, system):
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
        requirements.append({
            "id": req_id,
            "name": name,
            "need": need_id,
            "text": " ".join(text.split()),
        })
    return requirements, errors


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


def _exit_rules(activity, needs, presence, requirements, deferred):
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
    rules = []
    for rule in activity["method"]["exit"]:
        met, detail = checks[rule["id"]]
        item = {"id": rule["id"], "met": met, "text": by_id[rule["id"]]}
        if not met:
            item["detail"] = detail
        rules.append(item)
    return rules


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


def _requirements_sysml(system, requirements, need_names, needs_package=NEEDS_PACKAGE_DEFAULT):
    subject = system or SYSTEM_DEFAULT
    lines = [
        f"// {GENERATED_NOTE}",
        f"package {PACKAGE} {{",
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
        lines.append("    }")
        lines.append("")
        lines.append("    #derivation connection {")
        lines.append(f"        end #original ::> {need_names[item['need']]};")
        lines.append(f"        end #derive ::> {item['name']};")
        lines.append("    }")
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


def _state(methodology_id, activity, status, system, needs, requirements, deferred, rules, hints, wrote_model):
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
            for item in requirements
        ]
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


def _report(activity, status, needs, requirements, deferred, rules, hints, files, command, missing=False):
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
