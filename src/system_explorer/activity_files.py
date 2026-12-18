"""The files the Activities keep in the model, and the edits that go there.

The ``.sysml`` files are the only place that says what the system is
(spec 0113). The Stakeholders view, the Context view and the detail sheet
change them in place and then run the Activities that read the changed
files, so their views and their status follow.

A project from before spec 0113 can still have a list in a register
(``process/*.yaml``). ``convert`` moves it into the model first. When the
register and the model disagree the edit is refused: the team says which
one is right, in the chat.

The Stakeholders view and the Context view share ``apply_edit``,
``clipped_text``, ``load_for_edit``, and ``commit_edit`` (spec 0133).
"""

import os
import re
from pathlib import Path

# file -> (its package, the Activities that read and change it).
# methodology/model_record.py has the same files.
FILES = {
    "stakeholders.sysml": ("Stakeholders", ("identify-stakeholders",)),
    "stakeholder_needs.sysml": ("StakeholderNeeds", ("define-stakeholder-needs",)),
    "user_needs.sysml": ("UserNeeds", ("define-stakeholder-needs",)),
    "context.sysml": ("Context", ("define-system-context",)),
    "life_cycle.sysml": ("LifeCycle", ("define-operational-scenarios",)),
    "system_requirements.sysml": ("SystemRequirements", ("define-system-requirements",)),
    "architecture.sysml": (
        "Architecture", ("decompose-the-system", "define-the-interfaces")),
    "benchmark.sysml": (
        "CompetitiveBenchmarking", ("benchmark-competitive-products",)),
}
# The use cases and their order are in files with names the team gives.
SCENARIOS = "define-operational-scenarios"
# The open issues of the requirements. An older project has the stakeholders'
# reviews here too, until the next apply moves them into the model (spec 0122).
REVIEW_FILE = "process/system_requirements_review.yaml"
GENERATED = "// Generated"


class ActivityFileError(ValueError):
    """The edit cannot be applied. The message is safe to show."""


def is_generated(text):
    """True for a file an Activity wrote before spec 0113."""
    return (text or "").lstrip().startswith(GENERATED)


def is_activity_file(path, text):
    """True for a file an Activity keeps its list in."""
    if is_generated(text):
        return True
    known = FILES.get(Path(path).name)
    return bool(known and re.search(rf"(?m)^[ \t]*package[ \t]+{known[0]}\b", text or ""))


# ------------------------------------------------------------ text files

def read(path):
    """(the text with plain line ends, the line end the file uses)."""
    with Path(path).open(encoding="utf-8", newline="") as handle:
        text = handle.read()
    return text.replace("\r\n", "\n"), ("\r\n" if "\r\n" in text else "\n")


def write(path, text):
    """Write ``text`` with the line ends the file has."""
    path = Path(path)
    end = read(path)[1] if path.is_file() else "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write(text.replace("\n", end))


class Snapshot:
    """Every file an edit can write, so that it can be undone."""

    PATTERNS = ("*.sysml", "process/*.yaml", "views/*.json", "layout.json", "project.json")

    def __init__(self, folder):
        self.folder = Path(folder)
        self.files = self._now()

    def _now(self):
        return {path.relative_to(self.folder).as_posix(): path.read_bytes()
                for pattern in self.PATTERNS for path in self.folder.glob(pattern)
                if path.is_file()}

    def restore(self):
        now = self._now()
        for name in set(now) - set(self.files):
            try:
                (self.folder / name).unlink()
            except OSError:
                pass
        for name, data in self.files.items():
            if now.get(name) != data:
                (self.folder / name).parent.mkdir(parents=True, exist_ok=True)
                (self.folder / name).write_bytes(data)

    def changed(self, skip=()):
        """[{name, before, after}], an absent file as an empty text."""
        now = self._now()
        rows = []
        for name in sorted(set(now) | set(self.files)):
            before, after = (_text(files.get(name)) for files in (self.files, now))
            if before != after and name not in skip:
                rows.append({"name": name, "before": before, "after": after})
        return rows


def _text(data):
    return (data or b"").decode("utf-8", errors="replace").replace("\r\n", "\n")


# ------------------------------------------------------------ the Activities

def methodology():
    path = os.environ.get("ASSISTANT_METHODOLOGY")
    if path:
        return Path(path)
    try:
        from assistant.config import default_methodology
    except ImportError as exc:
        raise ActivityFileError("The methodology file is not available.") from exc
    return Path(default_methodology())


def module(script):
    try:
        from assistant.tools import methodology_module
        return methodology_module(script)
    except (ImportError, RuntimeError, OSError) as exc:
        raise ActivityFileError(
            f"The tool {script} is not available, so this cannot be edited here.") from exc


def activities():
    try:
        from assistant.activities import ACTIVITIES
    except ImportError as exc:
        raise ActivityFileError(
            "The activity tools are not available, so this cannot be edited here.") from exc
    return list(ACTIVITIES)


def load(script, folder):
    """The list the model has, as the Activity reads it, or None."""
    tool = module(script)
    try:
        return tool.load(Path(folder), methodology())
    except Exception as exc:
        if not _is_tool_error(exc):
            raise
        raise ActivityFileError(str(exc)) from exc


def _is_tool_error(exc):
    return isinstance(exc, (ValueError, OSError)) or type(exc).__name__ in (
        "MethodologyError", "YamlError", "SysmlTextError")


def problem(report):
    """The one thing to say about a refused apply."""
    lines = [line.strip() for line in (report or "").splitlines() if line.strip()]
    listed = [line[2:] for line in lines if line.startswith("- ")]
    if any("keep set to" in line for line in lines):
        return " ".join(lines[1:2] + listed[:1] + [
            "Ask the assistant to apply the activity and say which one is right."])
    return (listed or lines or ["The activity refused the change."])[0]


def run(folder, activity, register=None):
    """Apply one Activity. ``register`` is the list as it should be."""
    tool = module(activity.script)
    where = [activity.script_activity] if activity.script_activity else []
    result = tool.execute("apply", Path(folder), methodology(), *where, register=register)
    if result.code == 1:
        raise ActivityFileError(problem(result.report))


def _was_run(folder, activity):
    return (folder / activity.state_file).is_file() or bool(
        activity.legacy_state_file and (folder / activity.legacy_state_file).is_file())


def convert(folder):
    """Move what an older project has in registers into the model.

    True when something was converted.
    """
    folder = Path(folder)
    old = [p.name for p in folder.glob("*.sysml") if is_generated(read(p)[0])]
    names = {a for name in old if name in FILES for a in FILES[name][1]}
    if not old and not any((folder / "process").glob("*.yaml")):
        return False
    acts = [a for a in activities() if a.register_file]
    done = False
    for activity in acts:
        if (folder / activity.register_file).is_file() or activity.id in names:
            if activity.id in names or _was_run(folder, activity) or not any(
                    _was_run(folder, a) for a in acts
                    if a.register_file == activity.register_file):
                run(folder, activity)
                done = True
    return done


def follow(folder, files):
    """Run, in the handbook's order, the Activities that read the changed files."""
    folder = Path(folder)
    names = set()
    for name in files:
        if name in FILES:
            names.update(FILES[name][1])
        elif name.endswith(".sysml"):
            names.add(SCENARIOS)
    if not names:
        return
    for activity in activities():
        if activity.id in names and _was_run(folder, activity):
            run(folder, activity)


# ------------------------------------------------------------ view edits

def clipped_text(value):
    """One line of at most 500 characters. Anything but a string is empty."""
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())[:500]


def apply_edit(folder, body, edit, refuse):
    """Run ``edit`` on one JSON object. A bad body or an activity error is refused."""
    folder = Path(folder)
    if not isinstance(body, dict):
        return refuse("Request body must be a JSON object.")
    try:
        return edit(folder, body)
    except ActivityFileError as exc:
        return refuse(str(exc))


def load_for_edit(script, folder, marker, error, message):
    """The list the model has, or None before there is one.

    When ``marker`` is already a file and the tool reads no list, raise
    ``error(message)``. An edit would add a second list next to the one
    that is there.
    """
    folder = Path(folder)
    register = load(script, folder)
    if register is None and (folder / marker).is_file():
        raise error(message)
    return register


def commit_edit(folder, register, *, activity_ids, error, message, ids_of, refuse):
    """Snapshot, run the named activities, and collect what they wrote.

    Activities run in the handbook's order, and only when their id is in
    ``activity_ids``. Any error puts the folder back and is raised again.
    A new parser warning is that kind of error: ``error`` is raised with
    the warning text.

    ``ids_of(folder)`` runs only after a change outside ``views/``. It
    returns ``(addedIds, showIds)``. The open view is left out of the
    result: the viewer owns it and saves it after the edit. When nothing
    outside ``views/`` changed, the result is ``refuse("No change.")``.
    """
    from .model_edit import _warnings, new_warnings
    folder = Path(folder)
    before = Snapshot(folder)
    before_warnings = _warnings(folder)
    try:
        for activity in activities():
            if activity.id in activity_ids:
                run(folder, activity, register)
        extra = new_warnings(folder, before_warnings)
        if extra:
            raise error(extra[0])
    except Exception:
        before.restore()
        raise
    # The open view is left out: the viewer owns it and saves it after the edit.
    files = [row for row in before.changed() if not row["name"].startswith("views/")]
    if not files:
        return refuse("No change.")
    added_ids, show_ids = ids_of(folder)
    return {
        "ok": True,
        "message": message,
        "changed": [f["name"] for f in files],
        "files": files,
        "addedIds": added_ids,
        "showIds": show_ids,
    }
