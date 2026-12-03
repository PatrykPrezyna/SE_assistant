"""Add an external entity from the Context view (spec 0038).

SysML has no "context element". The context activity models each thing
outside the boundary as an external entity: a `part def` that
specializes `ExternalEntity` through its kind (`Person`,
`ExternalSystem`, `Environment`), a `part` inside `SystemContext`, and a
`connection` to the system for its interaction.

context.sysml and the Context view are generated from process/context.yaml
by methodology/context_diagram.py. A hand edit of context.sysml is
overwritten on the next run, so the diagram adds the entity to the
register and runs the tool again, the same way the chat does.

Edit:

    add_entity  {name, kind?, interaction?, direction?}

The result has the shape of model_edit.apply_edit, so the viewer's undo
can put every written file back.
"""

import os
from pathlib import Path

REGISTER = "process/context.yaml"
REGISTER_HEADER = "# Written by the SE assistant after the team confirmed the list.\n"
STAKEHOLDER_REGISTER = "process/stakeholders.yaml"
CONTEXT_FILE = "context.sysml"


class ContextEditError(Exception):
    """The edit cannot be applied. The message is safe to show."""


def _tool():
    """methodology/context_diagram.py, loaded through the assistant."""
    try:
        from assistant.tools import context_module
        return context_module()
    except (ImportError, RuntimeError, OSError) as exc:
        raise ContextEditError(
            "The context tool is not available, so the register cannot be edited."
        ) from exc


def _methodology():
    path = os.environ.get("ASSISTANT_METHODOLOGY")
    if path:
        return Path(path)
    try:
        from assistant.config import default_methodology
    except ImportError as exc:
        raise ContextEditError("The methodology file is not available.") from exc
    return Path(default_methodology())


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
        tool = _tool()
        kinds = _kinds(tool, _methodology(), folder)
    except ContextEditError as exc:
        return {"editable": False, "reason": str(exc)}
    reason = _not_editable(folder)
    entities = []
    if not reason:
        try:
            entities = [e["name"] for e in _entities(_load(tool, folder))]
        except ContextEditError as exc:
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
    folder = Path(folder)
    if not isinstance(body, dict):
        return _err("Request body must be a JSON object.")
    try:
        return _apply(folder, body)
    except ContextEditError as exc:
        return _err(str(exc))


def _apply(folder, body):
    action = (body.get("action") or "").strip()
    if action != "add_entity":
        raise ContextEditError("Unknown edit.")
    tool = _tool()
    methodology = _methodology()
    reason = _not_editable(folder)
    if reason:
        raise ContextEditError(reason)
    register = _load(tool, folder)
    if register is None:
        register = {
            "system": _stakeholder_system(tool, folder) or tool.SYSTEM_DEFAULT,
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
    return _regenerate(tool, methodology, folder, register,
                       f"Add external entity {name}", name)


def _new_entity(tool, methodology, folder, register, entities, body):
    name = _ident(body.get("name"))
    if not name:
        raise ContextEditError("Use a name like Power supply or Operating room.")
    if any(e.get("name") == name for e in entities):
        raise ContextEditError(f"{name} is already on the context.")
    if name == register.get("system"):
        raise ContextEditError(f"{name} is the system of interest.")
    entity = {"name": name}
    kind = _text(body.get("kind")).lower()
    if kind:
        ids = [k["id"] for k in _kinds(tool, methodology, folder)]
        if kind not in ids:
            raise ContextEditError(f"Pick a kind: {', '.join(ids)}.")
        entity["kind"] = kind
    entity["interaction"] = _text(body.get("interaction"))
    direction = _text(body.get("direction")).lower()
    if direction:
        if direction not in tool.DIRECTIONS:
            raise ContextEditError("Direction is in, out, or both.")
        entity["direction"] = direction
    return entity


# ---------------------------------------------------------------- writing

def _regenerate(tool, methodology, folder, register, message, name):
    from .model_edit import _ids_for, _warnings
    before = _snapshot(folder)
    before_warnings = _warnings(folder)
    path = folder / REGISTER
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(REGISTER_HEADER + tool.dump_yaml(register))
    result = tool.execute("apply", folder, methodology)
    if result.code == 1:
        _restore(folder, before)
        lines = [line.strip() for line in result.report.splitlines() if line.strip()]
        listed = [line[2:] for line in lines if line.startswith("- ")]
        raise ContextEditError(
            (listed or lines or ["The context tool refused the register."])[0])
    extra = [w for w in _warnings(folder) if w not in before_warnings]
    if extra:
        _restore(folder, before)
        raise ContextEditError(extra[0])
    after = _snapshot(folder)
    files = [
        {"name": n, "before": before.get(n, ""), "after": after.get(n, "")}
        for n in sorted(set(before) | set(after))
        if before.get(n, "") != after.get(n, "")
    ]
    if not files:
        return _err("No change.")
    # The tool reuses a part def another file already has (a stakeholder),
    # so the id is looked up by name, not assumed to be Context::<name>.
    added = _ids_for(folder, [f"Context::{name}"])
    return {
        "ok": True,
        "message": message,
        "changed": [f["name"] for f in files],
        "files": files,
        "addedIds": added,
        "showIds": added,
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

    A context written by hand has no register. Generating one would write
    a second context next to it, so the edit is refused.
    """
    if (folder / REGISTER).is_file():
        return ""
    path = folder / CONTEXT_FILE
    if path.is_file():
        first = path.read_text(encoding="utf-8").split("\n", 1)[0]
        if "context_diagram.py" not in first:
            return (f"{CONTEXT_FILE} was written by hand, so this view cannot "
                    "edit it. Edit the SysML text instead.")
    return ""


def _load(tool, folder):
    path = folder / REGISTER
    if not path.is_file():
        return None
    sa = tool._sa()
    try:
        data = tool.load_yaml_file(path)
    except sa.YamlError as exc:
        raise ContextEditError(f"{REGISTER} cannot be read: {exc}") from exc
    if not isinstance(data, dict):
        raise ContextEditError(f"{REGISTER} must be a mapping.")
    return data


def _stakeholder_system(tool, folder):
    """The system the stakeholder register names, so both agree."""
    path = folder / STAKEHOLDER_REGISTER
    if not path.is_file():
        return ""
    try:
        data = tool.load_yaml_file(path)
    except tool._sa().YamlError:
        return ""
    system = data.get("system") if isinstance(data, dict) else None
    return system if isinstance(system, str) else ""


def _entities(register):
    raw = (register or {}).get("entities") or []
    return [dict(e) for e in raw if isinstance(e, dict)] if isinstance(raw, list) else []


def _text(value):
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())[:500]


def _ident(raw):
    from .model_edit import upper_camel
    if not isinstance(raw, str):
        return None
    return upper_camel(raw)


def _err(message):
    return {"ok": False, "error": message}
