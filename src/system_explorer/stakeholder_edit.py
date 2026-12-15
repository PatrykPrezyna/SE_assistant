"""Edit the stakeholders and their needs from the Stakeholders view (spec 0037).

The list is in stakeholders.sysml and stakeholder_needs.sysml (spec 0113).
An edit reads it with methodology/stakeholder_analysis.py, changes it, and
applies it with the same tool, the same way the chat does. The tool
changes the files in place, so what a person wrote there stays.

Edits:

    add_stakeholder  {name, description?, category?, relation?}
    add_need         {stakeholder, name, text, id?}
    connect          {a, b}             one stakeholder and one need, by name
    disconnect       {need, stakeholder}

A need has one owner (the stakeholder it is listed under)
and may name others in `also_stated_by`. Connect adds to that list.
Disconnect removes a name from it, or, for the owner, hands the need to
the first other stakeholder. The last connection of a need is refused:
a need is always stated by someone.

The result has the shape of model_edit.apply_edit, so the viewer's undo
can put every written file back.
"""

import re
from pathlib import Path

from . import activity_files as af

SCRIPT = "stakeholder_analysis.py"
PEOPLE_FILE = "stakeholders.sysml"
NEEDS_STATE = "process/needs_state.yaml"
IDENTIFY = "identify-stakeholders"
NEEDS = "define-stakeholder-needs"
_NEED_ID = re.compile(r"^NEED-(\d+)$")


class StakeholderEditError(af.ActivityFileError):
    """The edit cannot be applied. The message is safe to show."""


def _activity(tool, methodology):
    try:
        _mid, activity = tool.load_methodology(methodology)
    except (tool.YamlError, tool.MethodologyError, OSError) as exc:
        raise StakeholderEditError(f"The methodology file cannot be read: {exc}") from exc
    return activity


def has_list(folder):
    """True when the project has a stakeholder list this module can edit."""
    try:
        return _load(Path(folder)) is not None
    except af.ActivityFileError:
        return False


def options(folder):
    """What the view needs to offer the edits: names, categories, relations."""
    folder = Path(folder)
    try:
        activity = _activity(af.module(SCRIPT), af.methodology())
    except af.ActivityFileError as exc:
        return {"editable": False, "reason": str(exc)}
    reason, register = "", None
    try:
        register = _load(folder)
    except af.ActivityFileError as exc:
        reason = str(exc)
    people = _people(register)
    method = activity.get("method") or {}
    return {
        "editable": not reason,
        "reason": reason,
        "stakeholders": [p["name"] for p in people],
        "needs": [
            {"id": n.get("id"), "name": n.get("name"), "stakeholder": p["name"]}
            for p in people for n in p.get("needs") or [] if isinstance(n, dict)
        ],
        "nextNeedId": _next_need_id(people),
        "categories": [
            {"id": c["id"], "label": c.get("label") or c["id"]}
            for c in method.get("categories") or []
        ] + [{"id": "other", "label": "Other"}],
        "relations": [
            {"id": r["id"], "label": r.get("label") or r["id"]}
            for r in method.get("relations") or []
        ],
    }


def apply_edit(folder, body):
    """Run one edit. Returns {ok, message, changed, files, addedIds, showIds}."""
    folder = Path(folder)
    if not isinstance(body, dict):
        return _err("Request body must be a JSON object.")
    try:
        return _apply(folder, body)
    except af.ActivityFileError as exc:
        return _err(str(exc))


def _apply(folder, body):
    tool = af.module(SCRIPT)
    methodology = af.methodology()
    register = _load(folder)
    if register is None:
        from . import system_element
        register = {"system": system_element.name_of(folder) or tool.SYSTEM_DEFAULT,
                    "stakeholders": []}
    people = _people(register)
    register["stakeholders"] = people
    action = (body.get("action") or "").strip()
    touches_needs = action != "add_stakeholder"
    if action == "add_stakeholder":
        message, added, show = _add_stakeholder(tool, people, body)
    elif action == "add_need":
        message, added, show = _add_need(tool, people, body)
    elif action == "connect":
        message, added, show = _connect(people, body)
    elif action == "disconnect":
        message, added, show = _disconnect(people, body)
    else:
        raise StakeholderEditError("Unknown edit.")
    try:
        errors = tool.validate_register(register, methodology)
    except tool.MethodologyError as exc:
        raise StakeholderEditError(str(exc)) from exc
    if errors:
        raise StakeholderEditError(errors[0])
    return _write(folder, register, touches_needs, message, added, show)


# ---------------------------------------------------------------- the edits

def _add_stakeholder(tool, people, body):
    name = _ident(body.get("name"))
    if not name:
        raise StakeholderEditError("Use a name like Nurse or Notified body.")
    if _find(people, name):
        raise StakeholderEditError(f"{name} is already a stakeholder.")
    if _need_named(people, name):
        raise StakeholderEditError(f"{name} is already the name of a need.")
    person = {"name": name}
    category = _text(body.get("category"))
    if category:
        person["category"] = category
    relation = _text(body.get("relation"))
    if relation:
        person["relation"] = relation
    description = _text(body.get("description"))
    if description:
        person["description"] = description
    person["needs"] = []
    people.append(person)
    return (f"Add stakeholder {name}", [f"Stakeholders::{name}"],
            [f"Stakeholders::{name}"])


def _add_need(tool, people, body):
    owner = _find(people, _ident(body.get("stakeholder")))
    if owner is None:
        raise StakeholderEditError("Pick the stakeholder who states the need.")
    text = _text(body.get("text"))
    if not text:
        raise StakeholderEditError("Write the need in a sentence.")
    name = _ident(body.get("name")) or _name_from_text(text)
    if not name:
        raise StakeholderEditError("Give the need a short name, like Stable temperature.")
    if _need_named(people, name) or _find(people, name):
        raise StakeholderEditError(f"{name} is already used. Pick another short name.")
    need_id = _text(body.get("id")) or _next_need_id(people)
    if any(n.get("id") == need_id for p in people for n in p["needs"]):
        raise StakeholderEditError(f"{need_id} is already used.")
    owner["needs"].append({"id": need_id, "name": name, "text": text})
    return (f"Add need {need_id} {name} for {owner['name']}",
            [f"StakeholderNeeds::{name}"],
            [f"StakeholderNeeds::{name}"])


def _ends(people, body, need_key, person_key):
    first, second = _ident(body.get(need_key)), _ident(body.get(person_key))
    for need_name, person_name in ((first, second), (second, first)):
        found = _need_named(people, need_name)
        person = _find(people, person_name)
        if found and person:
            return found[0], found[1], person
    raise StakeholderEditError("Connect a stakeholder to a stakeholder need.")


def _connect(people, body):
    owner, need, person = _ends(people, body, "a", "b")
    shared = need.get("also_stated_by") or []
    if person is owner or person["name"] in shared:
        raise StakeholderEditError(
            f"{person['name']} is already a stakeholder of {need['name']}.")
    need["also_stated_by"] = [*shared, person["name"]]
    return (f"Connect {person['name']} to {need['name']}", [],
            [f"Stakeholders::{person['name']}", f"StakeholderNeeds::{need['name']}"])


def _disconnect(people, body):
    owner, need, person = _ends(people, body, "need", "stakeholder")
    shared = list(need.get("also_stated_by") or [])
    if person is not owner and person["name"] not in shared:
        raise StakeholderEditError(
            f"{person['name']} is not a stakeholder of {need['name']}.")
    if person is owner:
        if not shared:
            raise StakeholderEditError(
                f"{need['name']} has no other stakeholder. Connect another "
                "stakeholder first, or keep this connection.")
        heir = _find(people, shared.pop(0))
        owner["needs"].remove(need)
        heir["needs"].append(need)
    else:
        shared.remove(person["name"])
    if shared:
        need["also_stated_by"] = shared
    else:
        need.pop("also_stated_by", None)
    return (f"Disconnect {person['name']} from {need['name']}", [], [])


# ---------------------------------------------------------------- writing

def _write(folder, register, touches_needs, message, added, show):
    from .model_edit import _ids_for, _warnings
    before = af.Snapshot(folder)
    before_warnings = _warnings(folder)
    # The needs activity keeps its own state. Bring it up to date when the
    # team has started it, or when this edit is about needs.
    wanted = [IDENTIFY]
    if touches_needs or (folder / NEEDS_STATE).is_file():
        wanted.append(NEEDS)
    try:
        for activity in af.activities():
            if activity.id in wanted:
                af.run(folder, activity, register)
        extra = [w for w in _warnings(folder) if w not in before_warnings]
        if extra:
            raise StakeholderEditError(extra[0])
    except Exception:
        before.restore()
        raise
    # The open view is left out: the viewer owns it and saves it after the edit.
    files = [row for row in before.changed() if not row["name"].startswith("views/")]
    if not files:
        return _err("No change.")
    added_ids = _ids_for(folder, added)
    return {
        "ok": True,
        "message": message,
        "changed": [f["name"] for f in files],
        "files": files,
        "addedIds": added_ids,
        "showIds": _ids_for(folder, show) or added_ids,
    }


# ---------------------------------------------------------------- helpers

def _load(folder):
    """The stakeholder list, or None before there is one.

    Refused for a stakeholders.sysml in another form. An edit would add a
    second list next to the one that is there.
    """
    register = af.load(SCRIPT, folder)
    if register is None and (folder / PEOPLE_FILE).is_file():
        raise StakeholderEditError(
            f"{PEOPLE_FILE} has no package Stakeholders, so this view cannot "
            "edit it. Edit the SysML text instead.")
    return register


def _people(register):
    people = []
    for person in (register or {}).get("stakeholders") or []:
        if isinstance(person, dict):
            person = dict(person)
            needs = person.get("needs")
            person["needs"] = [dict(n) for n in needs if isinstance(n, dict)] \
                if isinstance(needs, list) else []
            people.append(person)
    return people


def _find(people, name):
    if not name:
        return None
    return next((p for p in people if p.get("name") == name), None)


def _need_named(people, name):
    if not name:
        return None
    for person in people:
        for need in person["needs"]:
            if need.get("name") == name:
                return person, need
    return None


def _next_need_id(people):
    numbers = [
        int(m.group(1)) for p in people for n in p.get("needs") or []
        if isinstance(n, dict) and isinstance(n.get("id"), str)
        for m in [_NEED_ID.match(n["id"])] if m
    ]
    return f"NEED-{max(numbers, default=0) + 1}"


def _text(value):
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())[:500]


def _ident(raw):
    from .model_edit import upper_camel
    if not isinstance(raw, str):
        return None
    return upper_camel(raw)


def _name_from_text(text):
    """A short UpperCamelCase name from the first words after "needs"."""
    words = re.findall(r"[A-Za-z][A-Za-z0-9]*", text)
    lowered = [w.lower() for w in words]
    if "needs" in lowered:
        words = words[lowered.index("needs") + 1:]
    skip = {"to", "the", "a", "an", "be", "that", "it", "is"}
    picked = [w for w in words if w.lower() not in skip][:4]
    trailing = {"at", "of", "in", "for", "with", "on", "and", "or", "by", "from"}
    while picked and picked[-1].lower() in trailing:
        picked.pop()
    from .model_edit import upper_camel
    return upper_camel(" ".join(picked)) if picked else None


def _err(message):
    return {"ok": False, "error": message}
