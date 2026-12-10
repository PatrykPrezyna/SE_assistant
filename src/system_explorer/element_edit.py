"""Edit an element's name and description from the detail sheet (spec 0072).

An element is written in one of three places, and the edit goes there:

- the project's system part def (spec 0063): ``system_element.edit``;
- a generated file (``// Generated from process/<register>.yaml by
  <tool>.py``): the register entry, then the activities that read the
  register run again, the way the chat and the Stakeholders view do it;
- a file a person writes: the declaration's ``doc`` and its identifier.

A rename also renames the ids in the views and in ``layout.json``, so the
element keeps its place. The result has the shape of
``model_edit.apply_edit``, so the viewer's undo can put the files back.
"""

import json
import os
import re
from pathlib import Path

from . import system_element as se

NAME_MAX = 80
DOC_MAX = 2000
REGISTER_HEADER = "# Written by the SE assistant after the team confirmed the list.\n"
_IDENT = re.compile(r"^[A-Za-z][A-Za-z0-9]*$")
_GENERATED = re.compile(
    r"^//\s*Generated from (process/[A-Za-z0-9_.-]+\.yaml) by ([A-Za-z0-9_]+\.py)\b")
_MODIFIERS = (r"(?:(?:abstract|ref|individual|variation|private|public|protected"
              r"|in|out|inout|derived|readonly|end|const)[ \t]+)*")
# the register field that holds an entry's description, by the list it is in
_DOC_KEY_BY_LIST = {"needs": "text", "requirements": "text", "entities": "interaction"}


class ElementEditError(ValueError):
    """The edit cannot be applied. The message is safe to show."""


# ---------------------------------------------------------------- entry points

def info(folder, element_id):
    """What the Edit dialog starts from: {editable, reason?, name, doc}."""
    try:
        target = _target(Path(folder), element_id)
    except ElementEditError as exc:
        return {"ok": True, "editable": False, "reason": str(exc)}
    return {
        "ok": True,
        "editable": True,
        "id": element_id,
        "name": target["name"],
        "doc": target["doc"],
        "source": target["where"],
        "system": target["kind"] == "system",
    }


def apply_edit(folder, body):
    """Run one edit: {id, name?, doc?}. Returns {ok, message, files, ...}."""
    if not isinstance(body, dict):
        return _err("Request body must be a JSON object.")
    try:
        return _apply(Path(folder), body)
    except ElementEditError as exc:
        return _err(str(exc))


# ---------------------------------------------------------------- finding it

def _load_model(folder):
    from .app import load_folder
    model, _paths = load_folder(folder)
    if not isinstance(model, dict):
        raise ElementEditError("The model cannot be read.")
    return model


def _target(folder, element_id, model=None):
    if not isinstance(element_id, str) or not element_id:
        raise ElementEditError("No element was given.")
    model = model or _load_model(folder)
    node = next((n for n in model.get("nodes") or [] if n.get("id") == element_id), None)
    if node is None:
        raise ElementEditError(f"The model has no element {element_id}.")
    name = node.get("name") or ""
    if (node.get("kind") == "part def" and not node.get("usageOwner")
            and name and name == se.name_of(folder)):
        return {"kind": "system", "node": node, "name": name,
                "doc": se.read_doc(model, name) or "", "where": "the project"}
    path, text, match = _declaration(folder, node)
    first = text.lstrip().split("\n", 1)[0]
    if se.is_generated(text):
        hit = _GENERATED.match(first)
        if not hit:
            raise ElementEditError(
                f"{name} is in {path.name}, which a tool writes. Ask the assistant to change it.")
        register_rel, script = hit.group(1), hit.group(2)
        module = _module(script)
        register_path = folder / register_rel
        if not register_path.is_file():
            raise ElementEditError(
                f"{name} is generated from {register_rel}, which is missing.")
        try:
            data = module.load_yaml_file(register_path)
        except Exception as exc:  # the tool's YamlError, an OSError
            raise ElementEditError(f"{register_rel} cannot be read: {exc}") from exc
        entry, doc_key = _entry(data, node, register_rel)
        return {"kind": "register", "node": node, "name": name,
                "doc": " ".join(str(entry.get(doc_key) or "").split()),
                "where": register_rel, "path": path, "register": register_rel,
                "script": script, "module": module}
    return {"kind": "sysml", "node": node, "name": name,
            "doc": " ".join(str(node.get("doc") or "").split()),
            "where": path.name, "path": path, "match": match}


def _comment_spans(text):
    spans, i = [], 0
    while i < len(text):
        j = se._skip_comment(text, i)
        if j != i:
            spans.append((i, j))
            i = j
        else:
            i += 1
    return spans


def _declaration(folder, node):
    """(path, text, match) of the one declaration of ``node``."""
    name = node.get("name") or ""
    kind = r"[ \t]+".join(re.escape(w) for w in (node.get("kind") or "").split())
    if not name or not kind:
        raise ElementEditError("This element cannot be edited here.")
    pattern = re.compile(
        rf"(?m)^[ \t]*{_MODIFIERS}{kind}[ \t]+(?:<[^>\n]*>[ \t]+)?{re.escape(name)}(?![A-Za-z0-9_])")
    packages = [p for p in (node.get("packagePath") or "").split("::") if p]
    found = []
    for path in sorted(folder.glob("*.sysml")):
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        if not all(re.search(rf"(?m)^[ \t]*package[ \t]+{re.escape(p)}\b", text)
                   for p in packages):
            continue
        spans = _comment_spans(text)
        for match in pattern.finditer(text):
            if not any(a <= match.start() < b for a, b in spans):
                found.append((path, text, match))
    if not found:
        raise ElementEditError(f"Cannot find where {name} is declared.")
    if len(found) > 1:
        raise ElementEditError(
            f"{name} is declared more than once. Edit the SysML text instead.")
    return found[0]


def _entries(value, parent_key=None):
    """Every mapping in a register with the list key it is in."""
    if isinstance(value, dict):
        yield value, parent_key
        for key, child in value.items():
            yield from _entries(child, key)
    elif isinstance(value, list):
        for child in value:
            yield from _entries(child, parent_key)


def _entry(data, node, register_rel):
    name = node.get("name")
    hits = [(e, k) for e, k in _entries(data) if e.get("name") == name]
    short = node.get("shortName")
    if short:
        hits = [(e, k) for e, k in hits if e.get("id") in (None, short)] or hits
    if not hits:
        raise ElementEditError(f"{name} is not in {register_rel}.")
    if len(hits) > 1:
        raise ElementEditError(
            f"{register_rel} names {name} more than once. Ask the assistant to change it.")
    entry, key = hits[0]
    for doc_key in ("text", "description", "interaction"):
        if doc_key in entry:
            return entry, doc_key
    return entry, _DOC_KEY_BY_LIST.get(key, "description")


# ---------------------------------------------------------------- the edit

def _clean_name(value, old):
    if value is None:
        return old
    if not isinstance(value, str):
        raise ElementEditError("The name must be text.")
    name = value.strip()
    if not name:
        raise ElementEditError("Enter a name.")
    if len(name) > NAME_MAX or not _IDENT.match(name):
        raise ElementEditError(
            f"{name!r} is not a SysML name: use letters and digits, starting with a letter.")
    return name


def _clean_doc(value):
    if value is None:
        return None
    if not isinstance(value, str):
        raise ElementEditError("The description must be text.")
    text = " ".join(value.split())
    if len(text) > DOC_MAX:
        raise ElementEditError(f"The description is longer than {DOC_MAX} characters.")
    if "*/" in text or "/*" in text:
        raise ElementEditError("The description cannot contain /* or */.")
    return text


def _apply(folder, body):
    from .model_edit import _warnings
    element_id = body.get("id")
    model = _load_model(folder)
    target = _target(folder, element_id, model)
    old = target["name"]
    new = _clean_name(body.get("name"), old)
    doc = _clean_doc(body.get("doc"))
    rename = new != old
    if doc is not None and doc == target["doc"]:
        doc = None
    if not rename and doc is None:
        return _err("No change.")
    if rename:
        for n in model.get("nodes") or []:
            if n.get("id") != element_id and n.get("name") == new:
                raise ElementEditError(
                    f"The model already has an element named {new}. Choose another name.")
    before_ids = {n.get("id") for n in model.get("nodes") or []}
    before_warnings = list(model.get("warnings") or [])
    before = _snapshot(folder)
    try:
        if target["kind"] == "system":
            try:
                se.edit(folder, name=new if rename else None, description=doc)
            except se.SystemError_ as exc:
                raise ElementEditError(str(exc)) from exc
        elif target["kind"] == "register":
            _edit_register(folder, target, new, doc)
        else:
            _edit_sysml(folder, target, model, new, doc)
        after_model = _load_model(folder)
        renamed = _id_map(before_ids, after_model, old, new) if rename else {}
        if renamed:
            _remap_views(folder, renamed)
        extra = [w for w in _warnings(folder) if w not in before_warnings]
        if extra:
            raise ElementEditError(extra[0])
    except Exception:
        _restore(folder, before)
        raise
    after = _snapshot(folder)
    files = [
        {"name": name, "before": before.get(name, ""), "after": after.get(name, "")}
        for name in sorted(set(before) | set(after))
        if before.get(name, "") != after.get(name, "") and name != se.META
    ]
    if not files and not (rename and target["kind"] == "system"):
        return _err("No change.")
    new_id = renamed.get(element_id) or element_id
    said = []
    if rename:
        said.append(f"Renamed {old} to {new}.")
    if doc is not None:
        said.append(f"Updated the description of {new}.")
    return {
        "ok": True,
        "message": " ".join(said),
        "changed": [f["name"] for f in files],
        "files": files,
        "addedIds": [],
        "showIds": [],
        "id": new_id,
        "renamed": renamed,
        # the system is the project: its name changed, so the page loads again
        "reload": bool(rename and target["kind"] == "system"),
    }


def _edit_sysml(folder, target, model, new, doc):
    old = target["name"]
    path, match = target["path"], target["match"]
    if doc is not None:
        text = path.read_text(encoding="utf-8")
        changed = se.set_doc(text, match.start(), match.end(), doc)
        if changed != text:
            path.write_text(changed, encoding="utf-8")
    if new != old:
        same = [n for n in model.get("nodes") or [] if n.get("name") == old]
        if len(same) > 1:
            raise ElementEditError(
                f"More than one element is named {old}. Rename it in the SysML text.")
        for sysml in sorted(folder.glob("*.sysml")):
            text = sysml.read_text(encoding="utf-8")
            changed = se._rename_code(text, {old: new})
            if changed != text:
                sysml.write_text(changed, encoding="utf-8")


def _replace_refs(value, old, new):
    """Replace string values equal to ``old`` (not ids, not the system)."""
    if isinstance(value, dict):
        for key, child in value.items():
            if key in ("id", "system"):
                continue
            if child == old:
                value[key] = new
            else:
                _replace_refs(child, old, new)
    elif isinstance(value, list):
        for i, child in enumerate(value):
            if child == old:
                value[i] = new
            else:
                _replace_refs(child, old, new)


def _write_register(path, module, data, text):
    # the comments at the top of the register stay
    header = ""
    for line in text.splitlines(keepends=True):
        if not (line.startswith("#") or not line.strip()):
            break
        header += line
    header = header.replace("\r\n", "\n") or REGISTER_HEADER
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(header + module.dump_yaml(data))


def _edit_register(folder, target, new, doc):
    """Change the entry, carry a rename into the other registers and the
    hand-written files that name the element, and run the tools again."""
    module = target["module"]
    rel = target["register"]
    old = target["name"]
    path = folder / rel
    text = path.read_text(encoding="utf-8")
    data = module.load_yaml_file(path)
    entry, doc_key = _entry(data, target["node"], rel)
    if doc is not None:
        if doc or doc_key in ("text", "interaction"):
            entry[doc_key] = doc
        else:
            entry.pop(doc_key, None)
    if new != old:
        entry["name"] = new
        _replace_refs(data, old, new)
    _write_register(path, module, data, text)
    changed = [rel]
    acts = _activities()
    if new != old:
        # a context entity reuses the stakeholder def of the same name
        for other_rel, script in _registers(acts).items():
            other = folder / other_rel
            if other_rel == rel or not other.is_file():
                continue
            other_module = _module(script)
            other_text = other.read_text(encoding="utf-8")
            try:
                other_data = other_module.load_yaml_file(other)
            except Exception:  # an unreadable register is the tool's to report
                continue
            before = json.dumps(other_data, sort_keys=True)
            _replace_refs(other_data, old, new)
            if json.dumps(other_data, sort_keys=True) != before:
                _write_register(other, other_module, other_data, other_text)
                changed.append(other_rel)
        for sysml in sorted(folder.glob("*.sysml")):
            sysml_text = sysml.read_text(encoding="utf-8")
            if se.is_generated(sysml_text):
                continue
            renamed = se._rename_code(sysml_text, {old: new})
            if renamed != sysml_text:
                sysml.write_text(renamed, encoding="utf-8")
    _regenerate(folder, acts, changed)


def _activities():
    try:
        from assistant.activities import ACTIVITIES
    except ImportError as exc:
        raise ElementEditError(
            "The activity tools are not available, so a generated element cannot be edited."
        ) from exc
    return list(ACTIVITIES)


def _registers(acts):
    """register file -> the tool that reads it."""
    out = {}
    for a in acts:
        if a.register_file and a.register_file not in out:
            out[a.register_file] = a.script
    return out


def _regenerate(folder, acts, registers):
    """Run, in the handbook's order, the activities that read a changed
    register and have been run (their state file exists); for a register
    none has run yet, the first that reads it."""
    methodology = _methodology()
    run = []
    for rel in registers:
        reading = [a for a in acts if a.register_file == rel]
        done = [a for a in reading
                if (folder / a.state_file).is_file()
                or (a.legacy_state_file and (folder / a.legacy_state_file).is_file())]
        run += done or reading[:1]
    if not run:
        raise ElementEditError(f"No activity reads {registers[0]}, so it cannot be regenerated.")
    for activity in [a for a in acts if a in run]:
        module = _module(activity.script)
        if activity.script_activity:
            result = module.execute("apply", folder, methodology, activity.script_activity, None)
        else:
            result = module.execute("apply", folder, methodology, method=None)
        if result.code == 1:
            lines = [line.strip() for line in (result.report or "").splitlines() if line.strip()]
            listed = [line[2:] for line in lines if line.startswith("- ")]
            raise ElementEditError(
                (listed or lines or [f"The tool refused {activity.register_file}."])[0])


def _module(script):
    try:
        from assistant.tools import methodology_module
        return methodology_module(script)
    except (ImportError, RuntimeError, OSError) as exc:
        raise ElementEditError(
            f"The tool {script} is not available, so this generated element cannot be edited."
        ) from exc


def _methodology():
    path = os.environ.get("ASSISTANT_METHODOLOGY")
    if path:
        return Path(path)
    try:
        from assistant.config import default_methodology
    except ImportError as exc:
        raise ElementEditError("The methodology file is not available.") from exc
    return Path(default_methodology())


# ---------------------------------------------------------------- ids in the views

def _id_map(before_ids, after_model, old, new):
    """Old id -> new id for every element the rename moved.

    The usage a generator derives from a def (Teacher -> teacher) moves
    with it.
    """
    after_ids = {n.get("id") for n in after_model.get("nodes") or []}
    appeared = after_ids - before_ids
    pairs = {old: new, se.usage_name(old): se.usage_name(new)}
    out = {}
    for old_id in before_ids - after_ids:
        if not old_id:
            continue
        candidate = "::".join(pairs.get(p, p) for p in old_id.split("::"))
        if candidate in appeared:
            out[old_id] = candidate
    return out


def _remap(value, ids):
    if isinstance(value, str):
        if value in ids:
            return ids[value]
        if "|" in value:  # a hidden edge: kind|from|to|label
            return "|".join(ids.get(p, p) for p in value.split("|"))
        return value
    if isinstance(value, list):
        return [_remap(v, ids) for v in value]
    if isinstance(value, dict):
        return {_remap(k, ids): _remap(v, ids) for k, v in value.items()}
    return value


def _remap_views(folder, ids):
    views = folder / "views"
    paths = sorted(views.glob("*.json")) if views.is_dir() else []
    paths.append(folder / "layout.json")
    for path in paths:
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        changed = _remap(data, ids)
        if changed != data:
            with path.open("w", encoding="utf-8", newline="\n") as handle:
                handle.write(json.dumps(changed, indent=2) + "\n")


# ---------------------------------------------------------------- undo

def _snapshot(folder):
    """Every file an edit can write, by relative name."""
    texts = {}
    patterns = ("*.sysml", "process/*.yaml", "views/*.json")
    for pattern in patterns:
        for path in folder.glob(pattern):
            if path.is_file():
                texts[path.relative_to(folder).as_posix()] = path.read_text(encoding="utf-8")
    for name in ("layout.json", se.META):
        path = folder / name
        if path.is_file():
            texts[name] = path.read_text(encoding="utf-8")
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


def _err(message):
    return {"ok": False, "error": message}
