"""System requirements: read them from the model and write them to it.

The activity is in product-development.yaml (steps, patterns, exit rules,
and output paths). The requirements are in system_requirements.sysml
(spec 0113): this script reads them from there, also after an edit by
hand, and checks them against the exit rules and the needs in
stakeholder_needs.sysml. `apply` with a changed list changes the file in
place and keeps everything else in it. It does not invent a requirement.

    python methodology/system_requirements.py check <model-folder>
    python methodology/system_requirements.py apply <model-folder>

The analysis of the needs and the requirements, the resolved issues and the
stakeholders' reviews are in the model too (spec 0122). Only the open issues
are in process/system_requirements_review.yaml: they are work in progress.
The first `apply` in an older project moves the analysis and the reviews
from that file into the model.

A project from before spec 0113 has the requirements in
process/system_requirements.yaml as well. The first `apply` moves what only
that file has into the model and deletes it. When the two disagree, nothing
is written until the team picks one: `--keep register` or `--keep model`.
The same goes for the review file.

Exit codes: 0 when every exit rule is met, 2 when the activity is still
open, 1 when the list, the model or the methodology file cannot be used.
Hints about the wording never change that code.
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

ACTIVITY_ID = "define-system-requirements"
NEEDS_PACKAGE_DEFAULT = "StakeholderNeeds"
# Names used before spec 0025. A project that still has them is read.
LEGACY_NEEDS_FILE = "user_needs.sysml"
LEGACY_NEEDS_PACKAGE = "UserNeeds"
DEFAULT_METHODOLOGY = Path(__file__).resolve().parent / "product-development.yaml"
SYSTEM_DEFAULT = "SystemOfInterest"
REQ_DEF = "SystemRequirement"
PACKAGE = "SystemRequirements"
REQUIREMENTS_FILE = "system_requirements.sysml"
REVIEW_FILE = "process/system_requirements_review.yaml"
# What the team decided about steps, constraints and issues (specs 0077, 0078)
STEP_DEF = "DeferredStep"
CONSTRAINT_DEF = "DeferredConstraint"
ISSUE_DEF = "ResolvedIssue"
# What the team found, and who agreed (spec 0122)
ANALYSIS_DOC = "RequirementsAnalysis"
REVIEW_DEF = "StakeholderReview"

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

HEADER = (
    "// What the system shall do, each traced to a stakeholder need. The activity\n"
    "// Define system requirements reads and changes this file in place. Edits by\n"
    "// hand are kept.\n"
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
    def __init__(self, code, report, files, removed=None):
        self.code = code
        self.report = report
        self.files = files  # list of (relative Path, text) to write on apply
        self.removed = removed or []  # relative Paths to delete on apply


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


def execute(command, model_folder, methodology_path=None, method=None,
            register=None, keep=None):
    """Run `check` or `apply`. `apply` writes Result.files; `check` does not.

    `method` picks one of the activity's methods; None keeps the recorded
    one (spec 0027). `register` is the list as it should be; None keeps
    what the model says. `keep` says which one is right when a project
    still has a register that disagrees with the model (spec 0113).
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
        result = _analyse(model_folder, methodology_path, methodology_id, activity,
                          command, register, keep)
    except st.SysmlTextError as exc:
        return Result(1, f"{exc}\nNothing was changed.\n", [])
    except (_stakeholder().YamlError, _stakeholder().MethodologyError, ValueError) as exc:
        return Result(1, f"{exc}\n", [])
    if command == "apply":
        record.write(model_folder, result.files, result.removed)
    return result


def load(model_folder, methodology_path=None, keep=None):
    """The requirements and what goes with them as a mapping, or None (spec 0113)."""
    model_folder = Path(model_folder)
    _mid, activity = load_methodology(methodology_path or DEFAULT_METHODOLOGY)
    needs, _presence = _load_needs(model_folder, activity)
    current, _conflicts, _found, _rel = _current(model_folder, activity, needs, keep)
    return current


# The parts that were only in the review file before spec 0122
_REVIEW_PARTS = ("analysis", "reviews")
_MODEL_PARTS = ("system", "requirements", "deferred", "deferred_steps",
                "deferred_constraints", "issues") + _REVIEW_PARTS


def _model_part(register):
    """The part of a list that is in the model: everything but the open issues."""
    part = {key: register[key] for key in _MODEL_PARTS if register.get(key)}
    resolved = [issue for issue in part.get("issues") or []
                if isinstance(issue, dict) and _text(issue.get("resolution"))]
    part["issues"] = resolved
    return part


def _review_part(register):
    """The part that is work in progress: the open issues stay in process/."""
    open_issues = [issue for issue in register.get("issues") or []
                   if not (isinstance(issue, dict) and _text(issue.get("resolution")))]
    return {"issues": open_issues} if open_issues else {}


def _load_review(model_folder):
    path = Path(model_folder) / REVIEW_FILE
    if not path.is_file():
        return {}
    data = load_yaml_file(path)
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValueError(f"{REVIEW_FILE}: the file must be a mapping")
    return data


def _current(model_folder, activity, needs, keep=None):
    """(the list to go on with, conflicts, what the model says, register path).

    The conflicts are {file: lines}, with a file for each one that does not
    say the same as the model.
    """
    model = st.Model(model_folder)
    found = read_model(model, needs)
    fallback = _system_fallback(model_folder)

    def expected(register):
        errors, requirements, deferred, system, extras = _read_register(
            activity, register, needs, fallback)
        if errors:
            return None
        text = _text_of(model, system, requirements, needs, deferred, extras,
                        prose=st.is_generated(model.texts[REQUIREMENTS_FILE]))
        written = read_model(st.Model(model_folder, {REQUIREMENTS_FILE: text}), needs).register
        for key in _REVIEW_PARTS:  # not in the model before spec 0122: no conflict
            if not found.register.get(key):
                written.pop(key, None)
        return written

    relative = _relative_path(activity["register"], "register")
    path = model_folder / relative
    tracked = _load_review(model_folder)
    register = load_yaml_file(path) if path.is_file() else None
    if isinstance(register, dict):
        tracked = {**_review_part(register), **tracked}
    current, lines, legacy = record.resolve(
        model_folder, relative, lambda _path: _model_part(register)
        if isinstance(register, dict) else register, found, expected, keep)
    conflicts = {legacy.as_posix(): lines} if lines else {}
    if current is None and not tracked:
        return None, conflicts, found, legacy
    current = dict(current or {})
    current["issues"] = (current.get("issues") or []) + (tracked.get("issues") or [])
    # An older project has the analysis and the reviews in the review file
    # (spec 0122). What the model does not say yet moves there. Where both
    # say something, they have to say the same.
    filed = {key: tracked[key] for key in _REVIEW_PARTS if tracked.get(key)}
    model_says = {key: found.register[key] for key in filed
                  if found is not None and found.register.get(key)}
    settled, lines = record.settle(
        filed, {key: filed[key] for key in model_says}, model_says, keep)
    if lines:
        conflicts[REVIEW_FILE] = lines
    current.update(settled)
    return current, conflicts, found, legacy


# Every field a list before spec 0113 could have
REGISTER_FIELDS = _MODEL_PARTS + TEXT_ATTRIBUTES + VALUE_ATTRIBUTES + (
    "id", "name", "need", "text", "kind", "critical", "verification",
    "scenario_steps", "reason", "step", "stakeholder", "agreed", "date", "notes", "resolution")


def _analyse(model_folder, methodology_path, methodology_id, activity, command,
             register=None, keep=None):
    try:
        needs, presence = _load_needs(model_folder, activity)
    except _stakeholder().MethodologyError as exc:
        return Result(1, f"{exc}\nNothing was changed.\n", [])
    current, conflicts, found, register_rel = _current(model_folder, activity, needs, keep)
    if conflicts and keep is None and command == "apply":
        return Result(1, record.Conflict(" and ".join(conflicts), sum(conflicts.values(), []))
                      .report(activity["name"]), [])
    desired = current if register is None else register
    started = desired is not None
    fallback = _system_fallback(model_folder)
    raw_system = desired.get("system") if isinstance(desired, dict) else None
    context = _context(model_folder, raw_system if isinstance(raw_system, str) and raw_system else fallback)
    errors, requirements, deferred, system, extras = _read_register(
        activity, desired if started else {}, needs, fallback, context
    )
    if errors:
        return Result(1, record.refused(activity["name"], errors), [])
    rules = _exit_rules(activity, needs, presence, requirements, deferred, extras, context)
    hints = _hints(requirements, needs, deferred) if started else []
    status = "done" if all(rule["met"] for rule in rules) else "open"
    outputs = activity["outputs"]
    view_rel = _relative_path(outputs["view"], "outputs.view")
    state_rel = _relative_path(outputs["state"], "outputs.state")
    files, changes = [], []
    removed = [register_rel] if register_rel is not None else []
    seen = list(found.notes) if found else []
    review_rel = Path(REVIEW_FILE) if (model_folder / REVIEW_FILE).is_file() else None
    for relative in (register_rel, review_rel):
        seen += record.unknown_fields(model_folder, relative, load_yaml_file, REGISTER_FIELDS)
    if started:
        model = st.Model(model_folder)
        wanted = to_register(requirements, deferred, system, extras)
        text, more = _merged(model, activity, needs, found, requirements, deferred, system, extras)
        seen += more
        after = read_model(st.Model(model_folder, {REQUIREMENTS_FILE: text}), needs)
        record.check_read_back(_model_part(wanted), after.register if after else None,
                               "The requirements")
        _check_one_review_each(after.register)
        if text != model.texts.get(REQUIREMENTS_FILE):
            files.append((_relative_path(outputs["requirements"], "outputs.requirements"), text))
        files.append((view_rel, _view_text(model_folder / view_rel, needs, requirements)))
        review = _review_part(wanted)
        if review:
            files.append((Path(REVIEW_FILE), _REVIEW_HEADER + dump_yaml(review)))
        elif review_rel is not None:
            removed.append(review_rel)
        changes = record.change_lines(found.register if found else None, _model_part(wanted))
    files.append((state_rel, _state_text(_state(
        methodology_id, activity, status, system, needs,
        requirements, deferred, rules, hints, started, extras,
    ))))
    seen += record.dangling(model_folder, files, removed)
    report = _report(
        activity, status, needs, requirements, deferred, rules, hints, files, command,
        extras=extras, about=record.report_lines(
            changes, seen, sum(conflicts.values(), []) if command == "check" else [],
            [Path(name) for name in conflicts]),
        removed=removed,
    )
    code = 0 if status == "done" else 2
    return Result(code, report, files, removed)


_REVIEW_HEADER = (
    "# What the team still works on in Define system requirements: the open issues.\n"
    "# Everything else, the reviews included, is in the SysML model.\n"
)


def _check_one_review_each(register):
    """Refuse a file with two reviews of one stakeholder."""
    names = [review["stakeholder"] for review in register.get("reviews") or []]
    for name in names:
        if names.count(name) > 1:
            raise st.SysmlTextError(
                f"{REQUIREMENTS_FILE} would have two reviews of {name}. One of them was "
                "written by hand in a form this tool cannot change. Change that one by hand.")


def to_register(requirements, deferred, system, extras):
    """The validated list as the plain mapping the tools pass around."""
    register = {"system": system, "requirements": [dict(item) for item in requirements],
                "deferred": [{"need": need, "reason": deferred[need]}
                             for need in sorted(deferred)]}
    for key, field in (("deferred_steps", "step"), ("deferred_constraints", "constraint")):
        register[key] = [{field: value, "reason": reason} for value, reason in extras[key].items()]
    issues = sorted(extras["issues"], key=lambda issue: not issue["resolution"])
    register["issues"] = [record.clean(issue) for issue in issues]
    if extras["analysis"]:
        register["analysis"] = extras["analysis"]
    if extras["reviews"]:
        register["reviews"] = [record.clean({"stakeholder": who, **review})
                               for who, review in extras["reviews"].items()]
    return register


# ------------------------------------------------------------ reading the model

class Found:
    """The requirements as the model has them."""

    def __init__(self, register, notes):
        self.register = register
        self.notes = notes


def read_model(model, needs):
    """What system_requirements.sysml says as a Found, or None without the package."""
    document = model.document(REQUIREMENTS_FILE)
    package = document.package(PACKAGE) if document else None
    if package is None:
        return None
    by_name = {}
    for need in needs:
        by_name[need["name"]] = by_name[need["id"]] = need["id"]
    notes, rows, system = [], [], ""
    origins = {}
    for statement in package.children or []:
        if statement.info.keyword != "connection":
            continue
        original, derived = [], []
        for end in statement.children or []:
            target = st.last((end.info.references or end.info.supers or [""])[0])
            if "#original" in end.info.prefixes:
                original.append(target)
            elif "#derive" in end.info.prefixes:
                derived.append(target)
        for name in derived:
            origins.setdefault(name, []).extend(original)
    for statement in package.children or []:
        info = statement.info
        for subject in st.members(statement, "subject"):
            if subject.info.types and not system:
                system = st.last(subject.info.types[0])
        if info.what != "requirement":
            continue
        where = f"{REQUIREMENTS_FILE} line {statement.line}: {info.short or info.name}"
        if not info.short:
            notes.append(f"{where} has no id, so it is not on the list.")
            continue
        named = origins.get(info.name, []) + origins.get(info.short, [])
        traced = [by_name[name] for name in named if name in by_name]
        if not traced:
            notes.append(f"{where} traces to no stakeholder need, so it is not on the list.")
            continue
        if len(traced) > 1:
            notes.append(f"{where} traces to {', '.join(traced)}. The list holds the first.")
        row = {"id": info.short, "name": info.name, "need": traced[0],
               "text": st.docs(statement).get("", "")}
        for key, name in _MODEL_ATTRS:
            value = st.attribute(statement, name)
            if value is None and key == "constraint":
                value = st.attribute(statement, "constraint")  # before spec 0113
            value = _value(value)
            if value:
                row[key] = value
        steps = _value(st.attribute(statement, "scenarioSteps"))
        if steps:
            row["scenario_steps"] = [step.strip() for step in steps.split("|") if step.strip()]
        rows.append(row)
    register = {"system": system or SYSTEM_DEFAULT, "requirements": rows}
    ids = {row["name"]: row["id"] for row in rows}
    ids.update({row["id"]: row["id"] for row in rows})
    for statement in package.children or []:
        info = statement.info
        if info.keyword == "comment" and info.name.startswith("Deferred"):
            for target in info.about:
                if st.last(target) in by_name:
                    register.setdefault("deferred", []).append({
                        "need": by_name[st.last(target)],
                        "reason": re.sub(r"^Deferred:\s*", "", info.comment or "")})
        if info.keyword != "metadata" or not info.types:
            continue
        kind = st.last(info.types[0])
        said = {child.info.said_name: _value(child.info) for child in statement.children or []}
        if kind == STEP_DEF:
            register.setdefault("deferred_steps", []).append(
                {"step": said.get("step"), "reason": said.get("reason")})
        elif kind == CONSTRAINT_DEF:
            register.setdefault("deferred_constraints", []).append(
                {"constraint": said.get("solutionConstraint"), "reason": said.get("reason")})
        elif kind == ISSUE_DEF:
            register.setdefault("issues", []).append({
                "text": said.get("issue"), "resolution": said.get("resolution"),
                "requirements": [ids[st.last(t)] for t in info.about if st.last(t) in ids]})
        elif kind == REVIEW_DEF:
            if not info.about:
                notes.append(f"{REQUIREMENTS_FILE} line {statement.line}: the review names no "
                             "stakeholder, so it is not on the list.")
            for who in info.about:
                register.setdefault("reviews", []).append({
                    "stakeholder": st.last(who), "agreed": said.get("agreed") == "true",
                    "date": said.get("date"), "notes": said.get("notes")})
    analysis = st.docs(package).get(ANALYSIS_DOC)
    if analysis:
        register["analysis"] = analysis
    register["deferred"] = sorted(register.get("deferred") or [], key=lambda row: row["need"])
    for file, problem in model.unreadable.items():
        notes.append(f"{file} was not read: {problem}")
    return Found(register, notes)


def _value(info):
    """The value of an attribute as text, quoted or not."""
    text = st.text_value(info)
    if text is None and info is not None and info.value:
        text = " ".join(token.plain for token in info.value) if len(info.value) == 1 \
            else st.word_value(info)
    return _text(text) if text else ""


def _text_of(model, system, requirements, needs, deferred, extras, prose=False):
    names = {need["id"]: need["name"] for need in needs}
    package = needs[0]["package"] if needs else NEEDS_PACKAGE_DEFAULT
    owner = record.package_defining(model, system or SYSTEM_DEFAULT, skip=(REQUIREMENTS_FILE,))
    people = [record.package_defining(model, who) for who in (extras or {}).get("reviews") or ()]
    return _requirements_sysml(system, requirements, names, package, deferred, owner,
                               extras, prose, people)


def _merged(model, activity, needs, found, requirements, deferred, system, extras):
    """(the new text of the file, notes): what differs from the model, in place."""
    text = model.texts.get(REQUIREMENTS_FILE)
    new = _text_of(model, system, requirements, needs, deferred, extras)
    if found is None:
        return st.merge(None if st.is_generated(text) else text, new, new, REQUIREMENTS_FILE)
    errors, was, was_deferred, was_system, was_extras = _read_register(
        activity, found.register, needs)
    if errors:
        raise _stakeholder().MethodologyError(
            "The requirements in the model have errors:\n  - " + "\n  - ".join(errors))
    base = _text_of(model, was_system, was, needs, was_deferred, was_extras,
                    prose=st.is_generated(text))
    return st.merge(text, base, new, REQUIREMENTS_FILE)


def _system_fallback(model_folder):
    """The system the stakeholder list names."""
    try:
        data = _stakeholder().load(model_folder)
    except (_stakeholder().YamlError, _stakeholder().MethodologyError, ValueError):
        data = None
    name = (data or {}).get("system")
    return name if isinstance(name, str) and IDENT.fullmatch(name) else SYSTEM_DEFAULT


def _load_needs(model_folder, activity):
    """Return (needs, presence). presence is 'missing', 'empty', or 'ok'."""
    name = _relative_path(activity["inputs"]["needs"], "inputs.needs").name
    model = st.Model(model_folder)
    if name not in model:
        # A project from before the rename. The next apply of the needs
        # activity writes the new file and removes this one.
        name = LEGACY_NEEDS_FILE
        if name not in model:
            return [], "missing"
    packages = model.document(name).packages()
    if not packages:
        raise _stakeholder().MethodologyError(f"{name} has no package")
    needs = []
    for statement in packages[0].children or []:
        info = statement.info
        if info.what != "requirement" or not info.short:
            continue
        if not REQ_ID.fullmatch(info.short):
            raise _stakeholder().MethodologyError(
                f"{name} has a need id that is not a short name: {info.short}")
        for field, value in (("id", info.short), ("name", info.name)):
            if value in [need[field] for need in needs]:
                raise _stakeholder().MethodologyError(f"{name} repeats need {field} '{value}'")
        needs.append({"id": info.short, "name": info.name, "package": packages[0].info.name})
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
        return ["the list must be a mapping"], [], {}, None, _empty_extras()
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
        ("deferred_constraints", "constraint", constraints, "a constraint of the life cycle concepts"),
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
    try:
        _reject_doc(extras["analysis"], "analysis")
    except _stakeholder().MethodologyError as exc:
        errors.append(str(exc))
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
                errors.append(f"{where} names {ref}, which is not a requirement on the list")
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
            errors.append(f"{where}.stakeholder {who} has no stakeholder need")
            continue
        if who in extras["reviews"]:
            errors.append(f"{who} has two reviews")
            continue
        agreed = item.get("agreed", False)
        if not isinstance(agreed, bool):
            errors.append(f"{where}.agreed must be true or false")
            continue
        review = {"agreed": agreed}
        for key in ("date", "notes"):
            value = item.get(key)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                value = str(value)  # `date: 2026` in a YAML file
            if value is not None and not isinstance(value, str):
                errors.append(f"{where}.{key} must be text")
            review[key] = _text(value)
        extras["reviews"][who] = review
    return extras, errors


_SCENARIOS = None


def _scenarios_module():
    global _SCENARIOS
    if _SCENARIOS is None:
        path = Path(__file__).resolve().parent / "operational_scenarios.py"
        spec = importlib.util.spec_from_file_location(
            "operational_scenarios_for_requirements", path)
        _SCENARIOS = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_SCENARIOS)
    return _SCENARIOS


def _context(model_folder, system):
    """What the methods specified and agreed check the list against.

    all_steps and system_steps are 'UseCase: Step' for the scenarios in the
    model (the system's own steps are those in its lane); constraints are
    the texts of the life cycle concepts, or None when there are none yet;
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
    problems = (_stakeholder().YamlError, _stakeholder().MethodologyError, ValueError)
    try:
        concepts = _scenarios_module().load(model_folder)
    except Exception:  # the scenarios tool reports it
        concepts = None
    if concepts is not None:
        context["constraints"] = [
            _text(row.get("text")) for row in concepts.get("constraints") or []
            if isinstance(row, dict) and _text(row.get("text"))
        ]
    try:
        people = _stakeholder().load(model_folder) or {}
    except problems:
        people = {}
    for person in people.get("stakeholders") or []:
        for need in person.get("needs") or [] if isinstance(person, dict) else []:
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
    reserved = {REQ_DEF, STEP_DEF, CONSTRAINT_DEF, ISSUE_DEF, REVIEW_DEF, ANALYSIS_DOC,
                *need_names}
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
        errors.append(f"{req_id}.constraint '{row['constraint']}' is not a constraint of the life cycle concepts")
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


# Field of the list → attribute of the requirement (spec 0098). `constraint`
# is a word of the language, so the attribute has another name (spec 0113).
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
    ("constraint", "solutionConstraint"),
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


def _attribute_lines(item, prose=False):
    lines = []
    for key, attr in _MODEL_ATTRS:
        if prose and key == "constraint":
            attr = key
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
                        deferred=None, system_package="", extras=None, prose=False,
                        people_packages=()):
    """The text of system_requirements.sysml.

    `#derivation` and the subject's type resolve in the official parser
    only through their own imports: an import in the Stakeholders file is
    private to it (spec 0105). ``prose`` gives the text the tool wrote
    before spec 0113, without the deferred steps and constraints, the
    resolved issues, the analysis and the reviews. It is what a converted
    file is compared with. ``people_packages`` have the stakeholders a review
    is about.
    """
    extras = _empty_extras() if prose or extras is None else extras
    resolved = [issue for issue in extras["issues"] if issue["resolution"]]
    subject = system or SYSTEM_DEFAULT
    lines = [
        (st.GENERATED if prose else HEADER).rstrip("\n"),
        f"package {PACKAGE} {{",
    ]
    reviews = extras["reviews"]
    if extras["deferred_steps"] or extras["deferred_constraints"] or resolved or reviews:
        lines.append("    private import ScalarValues::*;")
    if requirements:
        lines.append("    private import RequirementDerivation::*;")
    for used in dict.fromkeys([system_package, *(people_packages if reviews else ())]):
        if used not in ("", PACKAGE, "Stakeholders", needs_package):
            lines.append(f"    private import {used}::*;")
    lines += [
        "    private import Stakeholders::*;",
        f"    private import {needs_package}::*;",
        "",
    ]
    if extras["analysis"]:
        lines += [f"    doc {ANALYSIS_DOC} /* {extras['analysis']} */", ""]
    lines += [
        f"    requirement def {REQ_DEF} {{",
        "        doc /* An observable property of the system of interest, derived from a stakeholder need. */",
        f"        subject system : {subject};",
        "    }",
        "",
    ]
    for used, name, doc, fields in (
        (extras["deferred_steps"], STEP_DEF,
         "A step of the system that no requirement covers yet, and why.", ("step", "reason")),
        (extras["deferred_constraints"], CONSTRAINT_DEF,
         "A constraint on the solution that no requirement carries yet, and why.",
         ("solutionConstraint", "reason")),
        (resolved, ISSUE_DEF, "An issue the team found in the requirements, and how it was settled.",
         ("issue", "resolution")),
        (reviews, REVIEW_DEF, "A stakeholder's review of the requirements, and whether they "
         "agree to them.", ("agreed", "date", "notes")),
    ):
        if used:
            lines.append(f"    metadata def {name} {{")
            lines.append(f"        doc /* {doc} */")
            lines += [f"        attribute {field} : {'Boolean' if field == 'agreed' else 'String'};"
                      for field in fields]
            lines += ["    }", ""]
    for item in requirements:
        lines.append(
            f"    requirement <'{item['id']}'> {item['name']} : {REQ_DEF} {{"
        )
        lines.append(f"        subject system : {subject};")
        lines.append(f"        doc /* {item['text']} */")
        lines.extend(_attribute_lines(item, prose))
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
    names = {item["id"]: item["name"] for item in requirements}
    for kind, about, fields in (
        [(STEP_DEF, [], (("step", step), ("reason", reason)))
         for step, reason in extras["deferred_steps"].items()]
        + [(CONSTRAINT_DEF, [], (("solutionConstraint", text), ("reason", reason)))
           for text, reason in extras["deferred_constraints"].items()]
        + [(ISSUE_DEF, [names[ref] for ref in issue["requirements"] if ref in names],
            (("issue", issue["text"]), ("resolution", issue["resolution"])))
           for issue in resolved]
    ):
        target = f" about {', '.join(about)}" if about else ""
        lines.append(f"    @{kind}{target} {{")
        lines += [f"        {field} = {st.quote(value)};" for field, value in fields]
        lines += ["    }", ""]
    for who, review in reviews.items():
        lines.append(f"    @{REVIEW_DEF} about {st.spell(who)} {{")
        lines.append(f"        agreed = {'true' if review['agreed'] else 'false'};")
        lines += [f"        {field} = {st.quote(review[field])};"
                  for field in ("date", "notes") if review[field]]
        lines += ["    }", ""]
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
        "# Written by system_requirements.py: where the activity stands. "
        "The requirements themselves are in the SysML model.\n"
        + dump_yaml(state)
    )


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


def _report(activity, status, needs, requirements, deferred, rules, hints, files, command,
            extras=None, about=(), removed=()):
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
    if requirements:
        lines.append(f"Requirements: {len(requirements)}")
        for item in requirements:
            lines.append(f"  {item['id']} {item['name']} — {item['need']}")
        lines.append("")
    lines.extend(_specification_lines(requirements, extras or _empty_extras()))
    lines.extend(about)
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
    lines.extend(record.removed_lines(removed, command))
    lines.append(f"Status: {status}")
    return "\n".join(lines) + "\n"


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
    parser.add_argument(
        "--keep",
        choices=record.KEEP,
        default=None,
        help="which one is right when the old register and the model disagree",
    )
    args = parser.parse_args(argv)
    result = execute(args.command, args.model_folder, args.methodology, args.method,
                     keep=args.keep)
    sys.stdout.write(result.report)
    return result.code


if __name__ == "__main__":
    sys.exit(main())
