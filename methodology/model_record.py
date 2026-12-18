"""What the activity scripts share to keep their list in the model (spec 0113).

An activity works on a list as a plain mapping (a system, its stakeholders,
their needs). This module compares two such mappings, says in words what
changed, and converts a project that still has the list in a register
(``process/*.yaml``).

The conversion does not choose a side. ``settle`` gets three mappings: the
register, what the old tool would have written from it, and what the model
says. When the last two are equal, nobody edited the SysML by hand, and
what only the register holds is written to the model. When they differ, the
differences are listed and the team picks one with ``keep``.

The helpers at the end of this module are the ones every activity script
had copied (spec 0127): the result of check and apply, a path that stays
inside the model folder, a doc without a comment delimiter, a saved view
position, and the top-left of a view box. The supertypes of a definition
are in ``sysml_text``.
"""

import json
from pathlib import Path

import sysml_text as st

KEEP = ("register", "model")

# Every file an activity writes. A use case or the system of the project
# belongs in a file of the team, never in one of these.
ACTIVITY_FILES = (
    "stakeholders.sysml", "stakeholder_needs.sysml", "user_needs.sysml",
    "context.sysml", "life_cycle.sysml", "system_requirements.sysml",
    "architecture.sysml", "benchmark.sysml",
)

_KEYS = ("id", "name", "stage", "performer", "stakeholder", "need", "step",
         "constraint", "text")


def entry_key(entry):
    """What identifies an entry of a list."""
    if not isinstance(entry, dict):
        return str(entry)
    if "from" in entry and "to" in entry:
        return f"{entry.get('from')} to {entry.get('to')}: {entry.get('item') or ''}"
    for name in _KEYS:
        if entry.get(name) not in (None, ""):
            return str(entry[name])
    return json.dumps(entry, sort_keys=True, default=str)


def _label(entry):
    if isinstance(entry, dict) and entry.get("stakeholder"):
        return f"review of {entry['stakeholder']}"
    if isinstance(entry, dict) and entry.get("id") and entry.get("name"):
        return f"{entry['id']} {entry['name']}"
    return entry_key(entry)


def _empty(value):
    return value is None or value == "" or value == [] or value == {}


def clean(value):
    """A mapping without empty fields, its texts on one line."""
    if isinstance(value, dict):
        cleaned = {key: clean(child) for key, child in value.items()}
        return {key: child for key, child in cleaned.items() if not _empty(child)}
    if isinstance(value, list):
        return [clean(child) for child in value if not _empty(child)]
    if isinstance(value, str):
        return " ".join(value.split())
    return value


def _is_list_of_entries(value):
    return isinstance(value, list) and any(isinstance(v, dict) for v in value)


def differences(one, other, where=""):
    """[(where, value in one, value in other)], None for a value that is absent."""
    if where == "":
        one, other = clean(one or {}), clean(other or {})
    if isinstance(one, dict) and isinstance(other, dict):
        found = []
        for name in list(one) + [k for k in other if k not in one]:
            place = f"{where}, {name}" if where else name
            found += differences(one.get(name), other.get(name), place)
        return found
    if _is_list_of_entries(one) or _is_list_of_entries(other):
        found = []
        first = {entry_key(e): e for e in one or []}
        second = {entry_key(e): e for e in other or []}
        for name, entry in first.items():
            if name in second:
                found += differences(entry, second[name], _label(entry))
            else:
                found.append((where, entry, None))
        found += [(where, None, entry) for name, entry in second.items() if name not in first]
        common = [k for k in first if k in second]
        if common != [k for k in second if k in first]:
            found.append((f"the order of {where}", [_label(first[k]) for k in common],
                          [_label(second[k]) for k in second if k in first]))
        return found
    return [] if one == other else [(where, one, other)]


def _show(value):
    if isinstance(value, dict):
        return _label(value)
    if isinstance(value, list):
        return ", ".join(_show(v) for v in value)
    if isinstance(value, bool):
        return "true" if value else "false"
    text = str(value)
    return f"'{text}'"


def conflict_lines(found):
    """The differences between the register and the model, one line each."""
    lines = []
    for where, register, model in found:
        if isinstance(register, dict) or isinstance(model, dict):
            entry = register if model is None else model
            side = "register" if model is None else "model"
            lines.append(f"{_label(entry)} ({where}) is only in the {side}.")
        elif register is None:
            lines.append(f"{where}: only the model says {_show(model)}.")
        elif model is None:
            lines.append(f"{where}: only the register says {_show(register)}.")
        else:
            lines.append(f"{where}: the register says {_show(register)}, "
                         f"the model says {_show(model)}.")
    return lines


def change_lines(before, after):
    """What a change adds, changes and removes, one line each."""
    added, changed, removed = [], {}, []
    for where, old, new in differences(before, after):
        if where.startswith("the order of "):
            changed.setdefault(where, [])
        elif old is None and isinstance(new, dict):
            added.append(_label(new))
        elif new is None and isinstance(old, dict):
            needs = [need["id"] for need in old.get("needs") or [] if need.get("id")]
            removed.append(_label(old) + (f" (with {', '.join(needs)})" if needs else ""))
        elif ", " in where:
            entry, _, field = where.rpartition(", ")
            changed.setdefault(entry, []).append(field.replace("_", " "))
        else:
            changed.setdefault(where.replace("_", " "), [])
    lines = []
    if added:
        lines.append("Added: " + ", ".join(added) + ".")
    if changed:
        lines.append("Changed: " + "; ".join(
            f"{entry} ({', '.join(fields)})" if fields else entry
            for entry, fields in changed.items()) + ".")
    if removed:
        lines.append("Removed: " + ", ".join(removed) + ".")
    return lines


def carry(base, theirs, ours):
    """``ours`` with every change from ``base`` to ``theirs`` made in it."""
    if clean(base) == clean(theirs):
        return ours
    if isinstance(theirs, dict) and isinstance(ours, dict):
        base = base if isinstance(base, dict) else {}
        result = dict(ours)
        for name in list(base) + [k for k in theirs if k not in base]:
            if name not in theirs:
                result.pop(name, None)
            elif name in ours or name not in base:
                result[name] = carry(base.get(name), theirs[name], ours.get(name))
            else:
                result[name] = theirs[name]
        return result
    if _is_list_of_entries(theirs) and isinstance(ours, list):
        was = {entry_key(e): e for e in base or []}
        mine = {entry_key(e): e for e in ours}
        result = [carry(was.get(entry_key(e)), e, mine[entry_key(e)])
                  if entry_key(e) in mine else e for e in theirs]
        # what only the register has and the old tool never wrote
        there = {entry_key(e) for e in theirs}
        return result + [e for k, e in mine.items() if k not in there and k not in was]
    return theirs


class Conflict(Exception):
    """The register and the model disagree. ``lines`` lists where."""

    def __init__(self, relative, lines):
        super().__init__(relative)
        self.relative = relative
        self.lines = lines

    def report(self, name):
        return "\n".join([
            f"{name} was not written.", "",
            f"This project still has {self.relative}, and it does not say the same as the "
            "SysML model:",
            *(f"  - {line}" for line in self.lines), "",
            "Ask the team which one is right, then apply again with keep set to register "
            "or to model. The other one is dropped.",
            "Nothing was changed.",
        ]) + "\n"


def settle(register, expected, model, keep=None):
    """(the list to go on with, the conflict lines).

    ``expected`` is what the model says when the old tool writes it from
    the register, ``model`` what it says now, or None without a model.
    """
    if keep is not None and keep not in KEEP:
        raise ValueError(f"keep must be register or model, not {keep!r}")
    found = differences(expected, model) if model is not None else []
    if not found or keep == "register":
        return register, conflict_lines(found)
    if keep == "model":
        return carry(clean(expected), clean(model), clean(register)), conflict_lines(found)
    return register, conflict_lines(found)


def report_lines(changes=(), seen=(), conflicts=(), removed=()):
    """The parts of a report about the model itself."""
    lines = []
    if conflicts:
        register = removed[0].as_posix() if removed else "The register"
        lines.append(f"{register} and the model do not say the same:")
        lines += [f"  - {line}" for line in conflicts]
        lines += ["apply needs keep (register or model) to say which one is right.", ""]
    if changes:
        lines.append("Changes in the model:")
        lines += [f"  {line}" for line in changes] + [""]
    if seen:
        lines.append("Notes:")
        lines += [f"  - {line}" for line in seen] + [""]
    return lines


def removed_lines(removed, command):
    if not removed:
        return []
    gone = ", ".join(relative.as_posix() for relative in removed)
    if command == "apply":
        return [f"Removed {gone}. The SysML model holds what it said."]
    return [f"apply would remove {gone}."]


def check_read_back(wanted, got, what, hint=""):
    """Raise SysmlTextError when the changed files do not say what was asked for."""
    lines = []
    for where, want, have in differences(wanted, got or {}):
        lines.append(f"  - {where}: should say {'nothing' if want is None else _show(want)}, "
                     f"and would say {'nothing' if have is None else _show(have)}")
    if lines:
        raise st.SysmlTextError(
            f"{what} cannot be written without changing text somebody wrote by hand:\n"
            + "\n".join(lines[:12]) + hint)


def resolve(folder, relative, load_register, found, expected, keep=None):
    """(the list to go on with or None, conflict lines, the register path or None).

    ``found`` has the list the model holds in ``register``, or is None.
    ``expected`` gives what the model says when the old tool writes a
    register, or None for a register with errors.
    """
    path = Path(folder) / relative
    if not path.is_file():
        return (found.register if found else None), [], None
    register = load_register(path)
    if not isinstance(register, dict):
        raise ValueError(f"{relative.as_posix()}: the register must be a mapping")
    if found is None:
        return register, [], relative
    written = expected(register)
    if written is None:
        return register, [], relative
    current, conflicts = settle(register, written, found.register, keep)
    return current, conflicts, relative


def unknown_fields(folder, relative, load_register, fields):
    """One line on what a register has and no activity reads, or no line.

    It is not moved to the model, so the team hears about it before the
    register goes.
    """
    if relative is None:
        return []
    found = []

    def walk(value, where):
        if isinstance(value, list):
            for child in value:
                walk(child, f"{_label(child)}, " if isinstance(child, dict) else where)
        elif isinstance(value, dict):
            for name, child in value.items():
                if name not in fields and not _empty(child):
                    found.append(f"{where}{name}")
                elif name in fields:
                    walk(child, where)

    walk(load_register(Path(folder) / relative), "")
    if not found:
        return []
    return [f"{Path(relative).as_posix()} also has {'; '.join(found)}. No activity reads that, "
            "so it does not go to the model."]


def dangling(folder, files, removed=()):
    """Lines on statements in other files that use a name this change takes away.

    A connection in the architecture names a part of the context, for one.
    Nothing is changed there: the team decides what it should say.
    """
    pending = {Path(name).as_posix(): text for name, text in files
               if Path(name).suffix == ".sysml"}
    pending.update({Path(name).as_posix(): None for name in removed
                    if Path(name).suffix == ".sysml"})
    if not pending:
        return []
    before, after = st.Model(folder), st.Model(folder, pending)

    def names(model):
        return {statement.info.name for _file, document in model.documents()
                for statement in document.walk() if statement.tokens}

    gone = names(before) - names(after) - {None, ""}
    if not gone:
        return []
    lines = []
    for file, document in after.documents():
        if file in pending:
            continue
        for statement in document.walk():
            used = next((t.plain for t in statement.tokens if t.is_word and t.plain in gone), None)
            if used:
                lines.append(f"{file} line {statement.line}: {statement.info.label} still names "
                             f"{used}, which is no longer in the model.")
    return lines


def refused(name, errors):
    """The report when a list has errors."""
    return "\n".join([f"{name} was not applied.", "", "The list has errors:",
                      *(f"  - {error}" for error in errors), "", "Nothing was changed."]) + "\n"


# -------------------------------------------------------------- the files

def package_defining(model, name, skip=()):
    """The package that has `part def <name>` in a file not in ``skip``, or ''."""
    for file, package, statement in model.definitions("part def"):
        if statement.info.name == name and file not in skip:
            return package
    return ""


def renamed_ids(folder, ids):
    """[(relative path, text)] of the views and the layout with element ids renamed."""
    files = []
    if not ids:
        return files
    folder = Path(folder)
    paths = sorted((folder / "views").glob("*.json")) + [folder / "layout.json"]
    for path in paths:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        changed = _renamed(data, ids)
        if changed != data:
            files.append((path.relative_to(folder), json.dumps(changed, indent=2) + "\n"))
    return files


def _renamed(value, ids):
    if isinstance(value, str):
        if "|" in value:  # a hidden edge: kind|from|to|label
            return "|".join(ids.get(part, part) for part in value.split("|"))
        return ids.get(value, value)
    if isinstance(value, list):
        return [_renamed(child, ids) for child in value]
    if isinstance(value, dict):
        return {_renamed(key, ids): _renamed(child, ids) for key, child in value.items()}
    return value


def nudge_clear(spot, taken, step=180, span=120):
    """A point near ``spot`` that does not sit on one already taken.

    ``taken`` is the positions already placed, each ``{"x", "y"}``. A new
    element moves down its column until it is clear. A position the team
    saved is not passed in as the spot: the caller only asks for a spot
    that was not saved. ``span`` is smaller than a column's row step, so
    a layout that already spaces boxes a row apart is left as it is.
    """
    if not isinstance(spot, dict):
        return spot
    x, y = spot.get("x"), spot.get("y")
    if isinstance(x, bool) or isinstance(y, bool):
        return spot
    if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
        return spot

    def hits(py):
        for other in taken or []:
            if not isinstance(other, dict):
                continue
            ox, oy = other.get("x"), other.get("y")
            if isinstance(ox, bool) or isinstance(oy, bool):
                continue
            if not isinstance(ox, (int, float)) or not isinstance(oy, (int, float)):
                continue
            if abs(ox - x) < span and abs(oy - py) < span:
                return True
        return False

    guard = 0
    while hits(y) and guard < 30:
        y += step
        guard += 1
    return {"x": x, "y": y}


def write(folder, files, removed=()):
    """Write the files of a result and delete the ones it replaces."""
    folder = Path(folder)
    for relative, text in files:
        st.write_text(folder / relative, text)
    for relative in removed:
        try:
            (folder / relative).unlink()
        except OSError:
            pass


# ------------------------------------------------------- shared by the scripts


class Result:
    """What check and apply return."""

    def __init__(self, code, report, files, removed=None):
        self.code = code
        self.report = report
        self.files = files  # list of (relative Path, text) to write on apply
        self.removed = removed or []  # relative Paths to delete on apply


def relative_path(relative, label, error):
    """A path that stays inside the model folder.

    ``error`` is the methodology error of the script that asked. Each script
    loads stakeholder analysis under its own module name, so that error is
    the class from the copy it loaded.
    """
    path = Path(relative)
    if path.is_absolute() or ".." in path.parts or path.parts == ():
        raise error(f"{label} must stay inside the model folder: {relative}")
    return path


def reject_doc(text, where, error):
    """Refuse a doc that would break the comment it is written into.

    ``error`` is the methodology error of the script that asked, as for
    ``relative_path``.
    """
    if "/*" in text or "*/" in text:
        raise error(f"{where} cannot contain a comment delimiter")


def point(value):
    """A saved view position, or None when the value is not a point."""
    if not isinstance(value, dict):
        return None
    x, y = value.get("x"), value.get("y")
    if isinstance(x, bool) or isinstance(y, bool):
        return None
    if isinstance(x, (int, float)) and isinstance(y, (int, float)):
        return {"x": x, "y": y}
    return None


def top_left(center_x, center_y, box_w=200, box_h=96):
    """The top-left corner of a box whose centre is the point given."""
    return {
        "x": int(round(center_x - box_w / 2)),
        "y": int(round(center_y - box_h / 2)),
    }
