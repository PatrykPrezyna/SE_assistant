"""Add an external entity from the Context view (spec 0038).

SysML has no "context element". The context activity models each thing
outside the boundary as an external entity: a `part def` that
specializes `ExternalEntity` through its kind (`Person`,
`ExternalSystem`, `Environment`), a `part` inside `SystemContext`, and a
`connection` to the system for its interaction.

The context is in context.sysml (spec 0113). An edit reads it with
methodology/context_diagram.py, adds the entity, and applies it with the
same tool, the same way the chat does. The tool changes the file in place,
so what a person wrote there stays.

Edit:

    add_entity  {name, kind?, interaction?, direction?}

The result has the shape of model_edit.apply_edit, so the viewer's undo
can put every written file back.
"""

from pathlib import Path

from . import activity_files as af
from .model_edit import _err

SCRIPT = "context_diagram.py"
ACTIVITY = "define-system-context"
CONTEXT_FILE = "context.sysml"


class ContextEditError(af.ActivityFileError):
    """The edit cannot be applied. The message is safe to show."""


def _kinds(tool, methodology, folder):
    """[{id, label}] of the method in use."""
    sa = tool._sa()
    try:
        _mid, activity = tool.load_methodology(methodology)
        sa.choose_method(activity, methodology, folder, None, tool.EXIT_IDS)
    except (sa.YamlError, sa.MethodologyError, OSError) as exc:
        raise ContextEditError(f"The methodology file cannot be read: {exc}") from exc
    return [
        {"id": kind["id"], "label": kind.get("label") or kind["id"]}
        for kind in activity["method"]["kinds"]
    ]


def options(folder):
    """What the view needs to offer the edit: kinds, directions, names."""
    folder = Path(folder)
    try:
        tool = af.module(SCRIPT)
        kinds = _kinds(tool, af.methodology(), folder)
    except af.ActivityFileError as exc:
        return {"editable": False, "reason": str(exc)}
    reason, entities = "", []
    try:
        entities = [e["name"] for e in _entities(_load(folder))]
    except af.ActivityFileError as exc:
        reason = str(exc)
    return {
        "editable": not reason,
        "reason": reason,
        "kinds": kinds,
        "directions": list(tool.DIRECTIONS),
        "entities": entities,
    }


def apply_edit(folder, body):
    """Run one edit. Returns {ok, message, changed, files, addedIds, showIds}."""
    return af.apply_edit(folder, body, _apply, _err)


def _apply(folder, body):
    action = (body.get("action") or "").strip()
    if action != "add_entity":
        raise ContextEditError("Unknown edit.")
    tool = af.module(SCRIPT)
    methodology = af.methodology()
    register = _load(folder)
    if register is None:
        register = {
            "system": _system(folder) or tool.SYSTEM_DEFAULT,
            "purpose": "",
            "entities": [],
        }
    entities = _entities(register)
    register["entities"] = entities
    entity = _new_entity(tool, methodology, folder, register, entities, body)
    entities.append(entity)
    try:
        errors = tool.validate_register(register, methodology)
    except tool._sa().MethodologyError as exc:
        raise ContextEditError(str(exc)) from exc
    if errors:
        raise ContextEditError(errors[0])
    name = entity["name"]
    return _write(folder, register, f"Add external entity {name}", name)


def _new_entity(tool, methodology, folder, register, entities, body):
    name = _ident(body.get("name"))
    if not name:
        raise ContextEditError("Use a name like Power supply or Operating room.")
    if any(e.get("name") == name for e in entities):
        raise ContextEditError(f"{name} is already on the context.")
    if name == register.get("system"):
        raise ContextEditError(f"{name} is the system of interest.")
    entity = {"name": name}
    kind = af.clipped_text(body.get("kind")).lower()
    if kind:
        ids = [k["id"] for k in _kinds(tool, methodology, folder)]
        if kind not in ids:
            raise ContextEditError(f"Pick a kind: {', '.join(ids)}.")
        entity["kind"] = kind
    entity["interaction"] = af.clipped_text(body.get("interaction"))
    direction = af.clipped_text(body.get("direction")).lower()
    if direction:
        if direction not in tool.DIRECTIONS:
            raise ContextEditError("Direction is in, out, or both.")
        entity["direction"] = direction
    return entity


# ---------------------------------------------------------------- writing

def _write(folder, register, message, name):
    def ids_of(where):
        # The tool reuses a part def another file already has (a stakeholder),
        # so the id is looked up by name, not assumed to be Context::<name>.
        from .model_edit import _ids_for
        added = _ids_for(where, [f"Context::{name}"])
        return added, added

    return af.commit_edit(
        folder, register, activity_ids=[ACTIVITY], error=ContextEditError,
        message=message, ids_of=ids_of, refuse=_err)


# ---------------------------------------------------------------- helpers

def _load(folder):
    """The context, or None before there is one.

    Refused for a context.sysml in another form. An edit would add a
    second context next to the one that is there.
    """
    return af.load_for_edit(
        SCRIPT, folder, CONTEXT_FILE, ContextEditError,
        f"{CONTEXT_FILE} has no SystemContext in a package Context, so this "
        "view cannot edit it. Edit the SysML text instead.")


def _system(folder):
    """The system the project or the stakeholder list names, so all agree."""
    from . import system_element
    own = system_element.name_of(folder)
    if own:
        return own
    try:
        people = af.load("stakeholder_analysis.py", folder)
    except af.ActivityFileError:
        return ""
    return (people or {}).get("system") or ""


def _entities(register):
    raw = (register or {}).get("entities") or []
    return [dict(e) for e in raw if isinstance(e, dict)] if isinstance(raw, list) else []


def _ident(raw):
    from .model_edit import upper_camel
    if not isinstance(raw, str):
        return None
    return upper_camel(raw)
