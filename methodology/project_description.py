"""Describe the project: say what the project is about (spec 0083).

The first guided activity. The description is the doc of the project's
system part def (spec 0063), or, for an older project that names no
system, the description in overview.json: the same text the Overview
shows. The activity is done when that text is not empty.

    python methodology/project_description.py check  <model folder>
    python methodology/project_description.py apply  <model folder> \
        [--description "A ... for ..."]

`check` reports and writes nothing. `apply` writes the description when
one is given, then records the state in process/description_state.yaml.
"""

import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path

ACTIVITY_ID = "describe-the-project"
DEFAULT_METHODOLOGY = Path(__file__).resolve().parent / "product-development.yaml"
STATE_REL = Path("process/description_state.yaml")
EXIT_IDS = ("has-description",)
MAX_LENGTH = 400

_SA = None


class Result:
    def __init__(self, code, report, files):
        self.code = code
        self.report = report
        self.files = files  # list of (relative Path, text) to write on apply


class DescriptionError(ValueError):
    pass


def _sa():
    """YAML and method helpers live with stakeholder analysis."""
    global _SA
    if _SA is None:
        path = Path(__file__).resolve().parent / "stakeholder_analysis.py"
        spec = importlib.util.spec_from_file_location(
            "stakeholder_analysis_for_description", path
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _SA = module
    return _SA


def _explorer():
    """system_explorer's overview and system_element modules."""
    try:
        from system_explorer import overview, system_element
    except ImportError:  # run from a checkout without installing
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
        from system_explorer import overview, system_element
    return overview, system_element


def load_methodology(path):
    data = _sa().load_yaml_file(path)
    if not isinstance(data, dict):
        raise _sa().MethodologyError(f"{path}: the methodology file must be a mapping")
    methodology_id = data.get("id")
    if not isinstance(methodology_id, str) or not methodology_id:
        raise _sa().MethodologyError(f"{path}: missing methodology id")
    matches = [
        item for item in data.get("activities") or []
        if isinstance(item, dict) and item.get("id") == ACTIVITY_ID
    ]
    if len(matches) != 1:
        raise _sa().MethodologyError(
            f"{path}: expected exactly one activity '{ACTIVITY_ID}'"
        )
    activity = matches[0]
    activity["method"] = _sa().merged_method(activity, path)
    outputs = activity.get("outputs") or {}
    if outputs.get("state") != STATE_REL.as_posix():
        raise _sa().MethodologyError(
            f"{path}: {ACTIVITY_ID} must write its state to {STATE_REL.as_posix()}"
        )
    return methodology_id, activity


def description(model_folder):
    """The project's description, as the Overview shows it, or ""."""
    overview, _system_element = _explorer()
    return overview.project_description(model_folder)


_SYSTEM_LINE = re.compile(r"(?m)^system:\s*([A-Za-z][A-Za-z0-9]*)\s*$")
_PLACEHOLDER_DOC = re.compile(
    r"[ \t]*doc\s*/\*\s*\n?\s*A new project\. Say what the system is,"
    r" in a sentence or two\.\s*\n?\s*\*/\n?"
)


def _named_system(folder, system_element):
    """The system part def: project.json, or a state file that names one."""
    name = system_element.name_of(folder)
    if name:
        return name
    process = folder / "process"
    if not process.is_dir():
        return ""
    for path in sorted(process.glob("*_state.yaml")):
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        found = _SYSTEM_LINE.search(text)
        if found:
            return found.group(1)
    return ""


def _remember_system(folder, name):
    """Record the system in project.json when a state file was the only source."""
    path = folder / "project.json"
    try:
        meta = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(meta, dict) or meta.get("system"):
        return None
    meta["system"] = name
    path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return path


def strip_placeholder(folder):
    """Remove the new-project placeholder doc. Returns the files it changed."""
    written = []
    for path in Path(folder).glob("*.sysml"):
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        new = _PLACEHOLDER_DOC.sub("", text)
        if new != text:
            path.write_text(new, encoding="utf-8")
            written.append(path)
    return written


def write_description(model_folder, text):
    """Set the description where the Overview reads it. Returns the file.

    A project with a system part def gets the doc of that def (spec 0063).
    A project whose state files name the system, and whose project.json
    does not yet, is recorded the same way. Any other project keeps the
    text in overview.json.
    """
    overview, system_element = _explorer()
    folder = Path(model_folder)
    if not isinstance(text, str):
        raise DescriptionError("The description must be text.")
    text = " ".join(text.split())
    if len(text) > MAX_LENGTH:
        raise DescriptionError(
            f"The description is longer than {MAX_LENGTH} characters. "
            "Say it in one or two sentences."
        )
    name = _named_system(folder, system_element)
    if name and system_element.describable(folder, name):
        try:
            written = system_element.write_doc(folder, name, text)
        except system_element.SystemError_ as exc:
            raise DescriptionError(str(exc)) from None
        remembered = _remember_system(folder, name)
        return written or remembered
    try:
        data = overview.apply(overview.load(folder),
                              {"op": "describe", "summary": text})
    except overview.OverviewError as exc:
        raise DescriptionError(str(exc)) from None
    return overview.save(folder, data)


def _state(methodology_id, activity, model_folder, text):
    _overview, system_element = _explorer()
    rules = []
    for rule in activity["method"].get("exit") or []:
        met = bool(text) if rule["id"] == "has-description" else False
        rules.append({"id": rule["id"], "text": rule["text"], "met": met})
    status = "done" if rules and all(r["met"] for r in rules) else "open"
    state = {
        "methodology": methodology_id,
        "activity": ACTIVITY_ID,
        "method": activity["method"].get("chosen") or activity["method"]["id"],
        "status": status,
        "system": system_element.name_of(Path(model_folder)) or "",
        "description": text,
        "exit": rules,
    }
    return state


def _report(activity, state, command, wrote):
    lines = [f"{activity['name']} is {state['status']}.", ""]
    summary = activity.get("summary")
    if isinstance(summary, str) and summary:
        lines += [summary, ""]
    lines.extend(_sa().method_lines(activity, command))
    lines.append("Description: " + (state["description"] or "(none yet)"))
    lines.append("")
    lines.append("Exit:")
    for rule in state["exit"]:
        lines.append(f"  [{'met' if rule['met'] else 'open'}] {rule['text']}")
    lines.append("")
    if state["status"] != "done":
        lines.append("Questions to ask the team:")
        for question in activity["method"].get("questions") or []:
            lines.append(f"  - {question['text']}")
        lines.append("")
    if wrote:
        verb = "Wrote" if command == "apply" else "apply would write"
        lines.append(f"{verb} {', '.join(wrote)}.")
    lines.append(f"Status: {state['status']}")
    return "\n".join(lines) + "\n"


def execute(command, model_folder, methodology_path=None, method=None,
            text=None):
    """Run `check` or `apply`. `text`, on apply, writes the description first."""
    if command not in ("check", "apply"):
        raise _sa().MethodologyError(f"unknown command '{command}'")
    methodology_path = Path(methodology_path or DEFAULT_METHODOLOGY)
    model_folder = Path(model_folder)
    if not model_folder.is_dir():
        return Result(1, f"model folder does not exist: {model_folder}\n", [])
    try:
        methodology_id, activity = load_methodology(methodology_path)
        _sa().choose_method(activity, methodology_path, model_folder, method,
                            EXIT_IDS)
    except (_sa().YamlError, _sa().MethodologyError) as exc:
        return Result(1, f"{exc}\n", [])
    wrote = []
    if command == "apply" and text is not None:
        try:
            target = write_description(model_folder, text)
        except DescriptionError as exc:
            return Result(1, f"{exc}\nThe description was not changed.\n", [])
        if target is not None:
            wrote.append(Path(target).resolve().relative_to(
                model_folder.resolve()).as_posix())
        for path in strip_placeholder(model_folder):
            wrote.append(path.resolve().relative_to(model_folder.resolve()).as_posix())
    state = _state(methodology_id, activity, model_folder,
                   description(model_folder))
    text_out = ("# Written by project_description.py. The description itself "
                "is in the model.\n" + _sa().dump_yaml(state))
    files = [(STATE_REL, text_out)]
    if command == "apply":
        path = model_folder / STATE_REL
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(text_out if text_out.endswith("\n") else text_out + "\n")
    wrote.append(STATE_REL.as_posix())
    report = _report(activity, state, command, wrote)
    return Result(0, report, files)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check or apply Describe the project.")
    parser.add_argument("command", choices=("check", "apply"))
    parser.add_argument("model_folder", type=Path)
    parser.add_argument("--description", default=None,
                        help="the description to write (apply only)")
    parser.add_argument("--methodology", type=Path, default=None,
                        help="activities file (default: product-development.yaml beside this script)")
    parser.add_argument("--method", default=None)
    args = parser.parse_args(argv)
    result = execute(args.command, args.model_folder, args.methodology,
                     args.method, args.description)
    sys.stdout.write(result.report)
    return result.code


if __name__ == "__main__":
    sys.exit(main())
