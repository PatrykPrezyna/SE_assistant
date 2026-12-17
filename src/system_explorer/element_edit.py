"""Edit an element's name and description from the detail sheet (spec 0072).

The edit goes to the SysML text, where the element is declared
(spec 0113): its ``doc`` and its identifier. The project's system part def
goes through ``system_element.edit``, because it also names the project
(spec 0063). The Activities that read a changed file run again, so their
views and their status follow.

A rename is carried to every ``.sysml`` file, to the scenario steps and the
reviews that name the element, and to the ids in the views and in
``layout.json``, so the element keeps its place. The result has the shape
of ``model_edit.apply_edit``, so the viewer's undo can put the files back.
"""

import json
import re
from pathlib import Path

from . import activity_files as af
from . import system_element as se

NAME_MAX = 80
DOC_MAX = 2000
_IDENT = re.compile(r"^[A-Za-z][A-Za-z0-9]*$")
_MODIFIERS = (r"(?:(?:abstract|ref|individual|variation|private|public|protected"
              r"|in|out|inout|derived|readonly|end|const)[ \t]+)*")


class ElementEditError(af.ActivityFileError):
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
    except af.ActivityFileError as exc:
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
            text = af.read(path)[0]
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
    from .model_edit import new_warnings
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
    before_warnings = list(model.get("warnings") or [])
    before = af.Snapshot(folder)
    try:
        if af.convert(folder):
            model = _load_model(folder)
            target = _target(folder, element_id, model)
        before_ids = {n.get("id") for n in model.get("nodes") or []}
        renamed = {}
        if target["kind"] == "system":
            try:
                se.edit(folder, name=new if rename else None, description=doc)
            except se.SystemError_ as exc:
                raise ElementEditError(str(exc)) from exc
            after_model = _load_model(folder)
            renamed = _id_map(before_ids, after_model, old, new) if rename else {}
            if renamed:
                _remap_views(folder, renamed)
        else:
            changed = _edit_sysml(folder, target, model, new, doc)
            if rename:
                renamed = _id_map(before_ids, _load_model(folder), old, new)
                _remap_views(folder, renamed)
            af.follow(folder, changed)
        extra = new_warnings(folder, before_warnings)
        if extra:
            raise ElementEditError(extra[0])
    except Exception:
        before.restore()
        raise
    files = before.changed(skip=(se.META,))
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
    """Change the declaration where it is. Returns the names of the files changed."""
    old = target["name"]
    changed = []

    def save(path, text, after):
        if after != text:
            af.write(path, after)
            if path.name not in changed:
                changed.append(path.name)

    if doc is not None:
        path, match = target["path"], target["match"]
        text = af.read(path)[0]
        save(path, text, se.set_doc(text, match.start(), match.end(), doc))
    if new != old:
        same = [n for n in model.get("nodes") or [] if n.get("name") == old]
        if len(same) > 1:
            raise ElementEditError(
                f"More than one element is named {old}. Rename it in the SysML text.")
        texts = {path: af.read(path)[0] for path in sorted(folder.glob("*.sysml"))}
        usage = _usage_pair(texts, old, new)
        for path, text in texts.items():
            pairs = {old: new}
            # a file that declares a part of that name itself keeps it
            if usage and (af.is_activity_file(path, text) or not _declares(text, usage[0])):
                pairs[usage[0]] = usage[1]
            save(path, text, _rename_steps(se._rename_code(text, pairs), old, new))
        _rename_reviews(folder, old, new)
    return changed


def _declares(text, name):
    return bool(re.search(rf"\b{re.escape(name)}[ \t]*(?:\[[^\]\n]*\][ \t]*)?:(?!:)", text))


def _usage_pair(texts, old, new):
    """(teacher, tutor) when an Activity named a part after the definition.

    The part is renamed in every file that uses it: the architecture
    connects to the parts of the context by name.
    """
    was, now = se.usage_name(old), se.usage_name(new)
    names, named = set(), False
    for path, text in texts.items():
        se._rename_code(text, {}, names)
        named = named or (af.is_activity_file(path, text) and bool(re.search(
            rf"\b{re.escape(was)}[ \t]*:[ \t]*{re.escape(old)}\b", text)))
    return (was, now) if named and now not in names else None


_STEPS = re.compile(r'(\b(?:scenarioSteps|step)[ \t]*=[ \t]*")((?:[^"\\\n]|\\.)*)(")')


def _rename_steps(text, old, new):
    """Rename the use case in every "UseCase: Step" a requirement covers."""
    def steps(match):
        parts = [f"{new}:{part[len(old) + 1:]}" if part.startswith(f"{old}:") else part
                 for part in match.group(2).split(" | ")]
        return match.group(1) + " | ".join(parts) + match.group(3)
    return _STEPS.sub(steps, text)


def _rename_reviews(folder, old, new):
    """Rename the stakeholder in the reviews an older project has in YAML.

    In the model a review is a statement about the stakeholder, so it is
    renamed with every other one (spec 0122).
    """
    path = folder / af.REVIEW_FILE
    if not path.is_file():
        return
    text = af.read(path)[0]
    after = re.sub(rf"(?m)^([ \t]*(?:-[ \t]+)?stakeholder:[ \t]*){re.escape(old)}[ \t]*$",
                   lambda m: m.group(1) + new, text)
    if after != text:
        af.write(path, after)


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


def _err(message):
    return {"ok": False, "error": message}
