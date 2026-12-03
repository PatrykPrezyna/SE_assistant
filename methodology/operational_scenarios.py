"""Operational scenarios: check the use-case activity diagrams in a model folder.

The activity is defined in product-development.yaml (steps, exit rules,
output paths). A scenario is a use case with steps: who does what, in
which order, and what is handed over. The team draws it in the explorer
or through the assistant, and both write standard SysML v2 (spec 0002).
This script has no register of its own. It reads the model, checks it
against the exit rules, and on `apply` records the process state. It
never changes a .sysml file. See specs/0026.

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

ACTIVITY_ID = "define-operational-scenarios"
DEFAULT_METHODOLOGY = Path(__file__).resolve().parent / "product-development.yaml"
EXIT_IDS = ("has-scenario", "each-step-has-performer", "steps-are-ordered")
STAKEHOLDER_REGISTER = "process/stakeholders.yaml"
CONTEXT_REGISTER = "process/context.yaml"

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
            "stakeholder_analysis_for_scenarios", path
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _SA = module
    return _SA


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
    outputs = activity.get("outputs")
    if not isinstance(outputs, dict) or not isinstance(outputs.get("state"), str):
        raise _sa().MethodologyError(f"{path}: outputs.state must be a relative path")
    _relative_path(outputs["state"], "outputs.state")


def execute(command, model_folder, methodology_path=None, method=None):
    """Run `check` or `apply`. `apply` writes the process state; `check` does not.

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


def _scenarios(model_folder):
    """Each use case that has an activity, as plain data."""
    paths = sorted(model_folder.glob("*.sysml"), key=lambda item: item.name)
    if not paths:
        return []
    parse_models = _parse_models()
    try:
        model = parse_models(
            [path.read_text(encoding="utf-8") for path in paths],
            [path.name for path in paths],
        )
    except (OSError, ValueError) as exc:
        raise _sa().MethodologyError(f"cannot read the model: {exc}") from exc
    scenarios = []
    for activity in model.get("activities") or []:
        steps = [
            action.get("name") for action in activity.get("actions") or []
            if action.get("name")
        ]
        performer = {}
        for lane in activity.get("lanes") or []:
            who = lane.get("type") or lane.get("role")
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
            "edges": edges,
            "handovers": len(activity.get("flows") or []),
        })
    return scenarios


def _known_names(model_folder):
    """Names on the stakeholder list and on the context, or None when neither exists."""
    names = set()
    found = False
    for relative, key in ((STAKEHOLDER_REGISTER, "stakeholders"), (CONTEXT_REGISTER, "entities")):
        path = model_folder / relative
        if not path.is_file():
            continue
        try:
            data = load_yaml_file(path)
        except _sa().YamlError:
            continue
        if not isinstance(data, dict):
            continue
        found = True
        if isinstance(data.get("system"), str):
            names.add(data["system"])
        for row in data.get(key) or []:
            if isinstance(row, dict) and isinstance(row.get("name"), str):
                names.add(row["name"])
    return names if found else None


def _analyse(model_folder, methodology_id, activity, command):
    scenarios = _scenarios(model_folder)
    rules = _exit_rules(activity, scenarios)
    status = "done" if all(rule["met"] for rule in rules) else "open"
    notes = _performer_notes(model_folder, scenarios)
    state_rel = _relative_path(activity["outputs"]["state"], "outputs.state")
    files = [(state_rel, _state_text(_state(
        methodology_id, activity, status, scenarios, rules, notes,
    )))]
    files.extend(_missing_views(model_folder, scenarios))
    report = _report(activity, status, scenarios, rules, notes, files, command)
    code = 0 if status == "done" else 2
    return Result(code, report, files)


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


def _exit_rules(activity, scenarios):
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

    Returns None when the folder has neither register, so the report does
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


def _state(methodology_id, activity, status, scenarios, rules, notes):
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
                "handovers": item["handovers"],
            })
        state["scenarios"] = rows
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


def _report(activity, status, scenarios, rules, notes, files, command):
    lines = [f"{activity['name']} is {status}.", ""]
    summary = activity.get("summary")
    if isinstance(summary, str) and summary:
        lines.append(summary)
        lines.append("")
    lines.extend(_sa().method_lines(activity, command))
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
    args = parser.parse_args(argv)
    result = execute(args.command, args.model_folder, args.methodology, args.method)
    sys.stdout.write(result.report)
    return result.code


if __name__ == "__main__":
    sys.exit(main())
