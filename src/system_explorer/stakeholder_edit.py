"""Edit the stakeholder register from the Stakeholders view (spec 0037).

The Stakeholders view, stakeholders.sysml, and stakeholder_needs.sysml are
generated from process/stakeholders.yaml by
methodology/stakeholder_analysis.py. A hand edit of the generated SysML is
overwritten on the next run, so the diagram edits the register and runs
the tool again, the same way the chat does.

Edits:

    add_stakeholder  {name, description?, category?, relation?}
    add_need         {stakeholder, name, text, id?}
    connect          {a, b}             one stakeholder and one need, by name
    disconnect       {need, stakeholder}

A need has one owner in the register (the stakeholder it is listed under)
and may name others in `also_stated_by`. Connect adds to that list.
Disconnect removes a name from it, or, for the owner, hands the need to
the first other stakeholder. The last connection of a need is refused:
a need is always stated by someone.

The result has the shape of model_edit.apply_edit, so the viewer's undo
can put every written file back.
"""

import os
import re
from pathlib import Path

REGISTER = "process/stakeholders.yaml"
REGISTER_HEADER = "# Written by the SE assistant after the team confirmed the list.\n"
NEEDS_STATE = "process/needs_state.yaml"
VIEW = "views/stakeholders.json"
IDENTIFY = "identify-stakeholders"
NEEDS = "define-stakeholder-needs"
_NEED_ID = re.compile(r"^NEED-(\d+)$")


class StakeholderEditError(Exception):
    """The edit cannot be applied. The message is safe to show."""


def _tool():
    """methodology/stakeholder_analysis.py, loaded through the assistant."""
    try:
        from assistant.tools import stakeholder_module
        return stakeholder_module()
    except (ImportError, RuntimeError, OSError) as exc:
        raise StakeholderEditError(
            "The stakeholder tool is not available, so the register cannot be edited."
        ) from exc


def _methodology():
    path = os.environ.get("ASSISTANT_METHODOLOGY")
    if path:
        return Path(path)
    try:
        from assistant.config import default_methodology
    except ImportError as exc:
        raise StakeholderEditError("The methodology file is not available.") from exc
    return Path(default_methodology())


def _activity(tool, methodology):
    try:
        _mid, activity = tool.load_methodology(methodology)
    except (tool.YamlError, tool.MethodologyError, OSError) as exc:
        raise StakeholderEditError(f"The methodology file cannot be read: {exc}") from exc
    return activity


def options(folder):
    """What the view needs to offer the edits: names, categories, relations."""
    folder = Path(folder)
    try:
        tool = _tool()
        activity = _activity(tool, _methodology())
    except StakeholderEditError as exc:
        return {"editable": False, "reason": str(exc)}
    reason = _not_editable(folder)
    register = _load(tool, folder) if not reason else None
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
    except StakeholderEditError as exc:
        return _err(str(exc))


def _apply(folder, body):
    tool = _tool()
    methodology = _methodology()
    reason = _not_editable(folder)
    if reason:
        raise StakeholderEditError(reason)
    register = _load(tool, folder)
    if register is None:
        register = {"system": tool.SYSTEM_DEFAULT, "stakeholders": []}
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
    return _regenerate(tool, methodology, folder, register, touches_needs,
                       message, added, show)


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

def _regenerate(tool, methodology, folder, register, touches_needs,
                message, added, show):
    from .model_edit import _ids_for, _warnings
    before = _snapshot(folder)
    view = folder / VIEW
    view_before = view.read_text(encoding="utf-8") if view.is_file() else None
    before_warnings = _warnings(folder)

    def undo():
        _restore(folder, before)
        if view_before is None:
            if view.is_file():
                view.unlink()
        else:
            with view.open("w", encoding="utf-8", newline="\n") as handle:
                handle.write(view_before)
    path = folder / REGISTER
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(REGISTER_HEADER + tool.dump_yaml(register))
    runs = [IDENTIFY]
    # The needs activity keeps its own state. Bring it up to date when the
    # team has started it, or when this edit is about needs.
    if touches_needs or (folder / NEEDS_STATE).is_file():
        runs.append(NEEDS)
    for activity_id in runs:
        result = tool.execute("apply", folder, methodology, activity_id)
        if result.code == 1:
            undo()
            lines = [line.strip() for line in result.report.splitlines() if line.strip()]
            listed = [line[2:] for line in lines if line.startswith("- ")]
            raise StakeholderEditError(
                (listed or lines or ["The stakeholder tool refused the register."])[0])
    extra = [w for w in _warnings(folder) if w not in before_warnings]
    if extra:
        undo()
        raise StakeholderEditError(extra[0])
    after = _snapshot(folder)
    files = [
        {"name": name, "before": before.get(name, ""), "after": after.get(name, "")}
        for name in sorted(set(before) | set(after))
        if before.get(name, "") != after.get(name, "")
    ]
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


def _snapshot(folder):
    """The files a regeneration can write, by relative name.

    The view file is left out: the viewer owns the open view and saves it
    after the edit.
    """
    texts = {}
    for path in folder.glob("*.sysml"):
        if path.is_file():
            texts[path.name] = path.read_text(encoding="utf-8")
    process = folder / "process"
    if process.is_dir():
        for path in process.glob("*.yaml"):
            if path.is_file():
                texts[f"process/{path.name}"] = path.read_text(encoding="utf-8")
    return texts


def _restore(folder, before):
    after = _snapshot(folder)
    for name in set(before) | set(after):
        path = folder / name
        if name not in before:
            try:
                path.unlink()
            except OSError:
                pass
        elif after.get(name) != before[name]:
            with path.open("w", encoding="utf-8", newline="\n") as handle:
                handle.write(before[name])


# ---------------------------------------------------------------- helpers

def _not_editable(folder):
    """Why the register cannot be edited here, or ''.

    A model written by hand has no register. Generating one would define
    its stakeholders a second time, so the edit is refused.
    """
    if (folder / REGISTER).is_file():
        return ""
    for name in ("stakeholders.sysml", "stakeholder_needs.sysml"):
        path = folder / name
        if path.is_file():
            first = path.read_text(encoding="utf-8").split("\n", 1)[0]
            if "stakeholder_analysis.py" not in first:
                return (f"{name} was written by hand, so this view cannot "
                        "edit it. Edit the SysML text instead.")
    return ""


def _load(tool, folder):
    path = folder / REGISTER
    if not path.is_file():
        return None
    try:
        data = tool.load_yaml_file(path)
    except tool.YamlError as exc:
        raise StakeholderEditError(f"{REGISTER} cannot be read: {exc}") from exc
    if not isinstance(data, dict):
        raise StakeholderEditError(f"{REGISTER} must be a mapping.")
    return data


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
