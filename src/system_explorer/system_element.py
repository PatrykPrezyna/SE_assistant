"""The project's system of interest (spec 0063).

A project made from the Projects menu is about one system. Its name is a
SysML part def, written into the project's own package file when the
project is created: "Vaccum Cleaner" becomes ``part def VaccumCleaner``.
``project.json`` records that name under ``system``. The overview's
description is the doc of that part def, and renaming the project renames
the part def everywhere in the project.

The activities' generated files reuse the part def (they import its
package) instead of defining a second one.
"""

import json
import re
from pathlib import Path

DEFAULT = "SystemOfInterest"
NAME_MAX = 80
DOC_MAX = 400
IDENT = re.compile(r"^[A-Za-z][A-Za-z0-9]*$")
GENERATED = "// Generated"

# Names the activities write into a project (packages and the defs every
# generated file has). The system cannot take one of them.
GENERATED_NAMES = frozenset({
    "Project", "ProjectContext", "NewProject", "NewProjectContext",
    "Context", "Stakeholders",
    "StakeholderNeeds", "UserNeeds", "SystemRequirements", "Architecture",
    "CompetitiveBenchmarking", "SystemContext", "OperationalContext",
    "ExternalEntity", "Person", "ExternalSystem", "Environment",
    "Stakeholder", "StakeholderNeed", "SystemRequirement", "CompetingProduct",
    "Customer", "InternalStakeholder", "RegulatoryStakeholder",
})
META = "project.json"

_PART_DEF = r"(?m)^[ \t]*(?:abstract[ \t]+)?part[ \t]+def[ \t]+{name}\b"
_PACKAGE = re.compile(r"(?m)^[ \t]*package[ \t]+([A-Za-z_][A-Za-z0-9_]*)")


class SystemError_(ValueError):
    """A refused change. The message is shown to the person."""


def identifier(display, taken=()):
    """The part def name for a display name: its words, each capitalized.

    A name in ``taken`` (a package of the project, another element) gets
    ``System`` after it: "Project" is ProjectSystem, and the old package
    name "New Project" is NewProjectSystem.
    """
    words = re.findall(r"[A-Za-z0-9]+", str(display or ""))
    name = "".join(w[:1].upper() + w[1:] for w in words)
    if name[:1].isdigit():
        name = "System" + name
    name = name[:NAME_MAX - len("System")]
    if not IDENT.match(name):
        name = DEFAULT
    if name in GENERATED_NAMES or name in taken or usage_name(name) in taken:
        name += "System"
    return name


def identifiers(folder):
    """Every identifier in the code of the project's .sysml files."""
    found = set()
    for path in Path(folder).glob("*.sysml"):
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        _rename_code(text, {}, found)
    return found


def _derived(name):
    """The names the generators derive from a system def name."""
    return {name, usage_name(name), name + "Architecture",
            usage_name(name) + "Architecture"}


def usage_name(name):
    """The usage the generators derive from a def: VaccumCleaner -> vaccumCleaner."""
    return name[:1].lower() + name[1:] if name else name


def name_of(folder):
    """The system named in project.json, or None."""
    try:
        meta = json.loads((Path(folder) / META).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    name = meta.get("system") if isinstance(meta, dict) else None
    return name if isinstance(name, str) and IDENT.match(name) else None


def is_generated(text):
    return text.lstrip().startswith(GENERATED)


def _skip_comment(text, i):
    """The index after a comment starting at i, or i when there is none."""
    if text.startswith("/*", i):
        end = text.find("*/", i + 2)
        return len(text) if end < 0 else end + 2
    if text.startswith("//", i):
        end = text.find("\n", i)
        return len(text) if end < 0 else end
    return i


def _block(text, start):
    """(open, close) of the braces of the declaration at ``start``.

    ``close`` is the index just after the closing brace. A declaration
    without a body (``part def X;``) gives (None, index after the ``;``).
    Comments are skipped, so a brace in a doc does not count.
    """
    i = start
    while i < len(text):
        j = _skip_comment(text, i)
        if j != i:
            i = j
            continue
        ch = text[i]
        if ch == ";":
            return None, i + 1
        if ch == "{":
            depth, k = 1, i + 1
            while k < len(text) and depth:
                j = _skip_comment(text, k)
                if j != k:
                    k = j
                    continue
                if text[k] == "{":
                    depth += 1
                elif text[k] == "}":
                    depth -= 1
                k += 1
            return i, k
        i += 1
    return None, len(text)


def find_def(folder, name):
    """(path, package, generated) of the first file that defines ``name``.

    Files a person writes come before generated ones. None when no
    .sysml file in the folder defines it.
    """
    pattern = re.compile(_PART_DEF.format(name=re.escape(name)))
    found = []
    for path in sorted(Path(folder).glob("*.sysml"), key=lambda p: p.name):
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        if pattern.search(text):
            package = _PACKAGE.search(text)
            found.append((is_generated(text), path.name,
                          (path, package.group(1) if package else "", is_generated(text))))
    if not found:
        return None
    found.sort(key=lambda item: (item[0], item[1]))
    return found[0][2]


def defined_by_hand(folder, name):
    """The package of a hand-written file that defines ``name``, or ""."""
    hit = find_def(folder, name)
    return hit[1] if hit and not hit[2] else ""


def clean_doc(text):
    if not isinstance(text, str):
        raise SystemError_("The description must be text.")
    text = " ".join(text.split())
    if len(text) > DOC_MAX:
        raise SystemError_(f"The description is longer than {DOC_MAX} characters.")
    if "*/" in text or "/*" in text:
        raise SystemError_("The description cannot contain /* or */.")
    return text


def read_doc(model, name):
    """The doc of the part def ``name`` in a parsed model, or None."""
    for node in (model or {}).get("nodes") or []:
        if (node.get("name") == name and node.get("kind") == "part def"
                and not node.get("usageOwner")):
            return " ".join(str(node.get("doc") or "").split())
    return None


def write_doc(folder, name, text):
    """Set the doc of the system part def. Returns the file written, or None.

    Only a file a person writes is changed: a generated file would lose
    the edit the next time its activity runs.
    """
    doc = clean_doc(text)
    hit = find_def(folder, name)
    if hit is None:
        raise SystemError_(f"The model has no part def {name}.")
    path, _package, generated = hit
    if generated:
        raise SystemError_(
            f"{name} is defined in {path.name}, which an activity writes. "
            "Ask the assistant to change its description.")
    text_in = path.read_text(encoding="utf-8")
    match = re.compile(_PART_DEF.format(name=re.escape(name))).search(text_in)
    new = set_doc(text_in, match.start(), match.end(), doc)
    if new == text_in:
        return None
    path.write_text(new, encoding="utf-8")
    return path


def set_doc(text_in, decl_start, head_end, doc):
    """``text_in`` with the declaration at ``decl_start`` given ``doc``.

    ``head_end`` is where the declaration's name ends; its body (or its
    ``;``) follows. An empty ``doc`` removes the declaration's own doc.
    """
    open_at, close_at = _block(text_in, head_end)
    indent = re.match(r"[ \t]*", text_in[decl_start:]).group(0)
    inner = indent + "    "
    doc_line = f"{inner}doc /* {doc} */"
    if open_at is None:
        # part def X;  ->  part def X { doc }
        if not doc:
            return text_in
        semi = close_at - 1
        new = (text_in[:semi].rstrip() + " {\n" + doc_line + "\n" + indent + "}"
               + text_in[close_at:])
    else:
        body = text_in[open_at + 1:close_at - 1]
        own = _own_doc(body)
        if own:
            # the old doc goes, with its line when it is alone on it
            start, end = own
            line_start = body.rfind("\n", 0, start) + 1
            line_end = body.find("\n", end)
            line_end = len(body) if line_end < 0 else line_end + 1
            if not body[line_start:start].strip() and not body[end:line_end].strip():
                body = body[:line_start] + body[line_end:]
            else:
                body = body[:start] + body[end:]
        rest = body.strip("\n").rstrip()
        parts = ([doc_line] if doc else []) + ([rest] if rest.strip() else [])
        body = ("\n" + "\n".join(parts) + "\n" + indent) if parts else ""
        new = text_in[:open_at + 1] + body + text_in[close_at - 1:]
    return new


def _own_doc(body):
    """(start, end) of a ``doc /* ... */`` at the first level of a body."""
    depth, i = 0, 0
    while i < len(body):
        if body.startswith("//", i):
            j = body.find("\n", i)
            i = len(body) if j < 0 else j
            continue
        if body.startswith("/*", i):
            j = body.find("*/", i + 2)
            i = len(body) if j < 0 else j + 2
            continue
        ch = body[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        elif depth == 0 and re.match(r"doc\b", body[i:]) and (
                i == 0 or not (body[i - 1].isalnum() or body[i - 1] == "_")):
            m = re.match(r"doc\s*/\*", body[i:])
            if m:
                j = body.find("*/", i + m.end())
                return i, (len(body) if j < 0 else j + 2)
        i += 1
    return None


# ---- rename ----

def _rename_code(text, pairs, seen=None):
    """Replace whole identifiers outside comments and strings.

    ``seen``, when given, collects every identifier read.
    """
    out, i, n = [], 0, len(text)
    while i < n:
        j = _skip_comment(text, i)
        if j != i:
            out.append(text[i:j])
            i = j
            continue
        ch = text[i]
        if ch in "\"'":
            k = i + 1
            while k < n and text[k] != ch:
                k += 2 if text[k] == "\\" else 1
            out.append(text[i:k + 1])
            i = k + 1
            continue
        if ch.isalpha() or ch == "_":
            k = i
            while k < n and (text[k].isalnum() or text[k] == "_"):
                k += 1
            word = text[i:k]
            if seen is not None:
                seen.add(word)
            out.append(pairs.get(word, word))
            i = k
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _rename_json(value, pairs):
    """Rename ids in a JSON value: each ``::`` segment that is a name."""
    if isinstance(value, str):
        parts = value.split("::")
        return "::".join(pairs.get(p, p) for p in parts)
    if isinstance(value, list):
        return [_rename_json(v, pairs) for v in value]
    if isinstance(value, dict):
        return {_rename_json(k, pairs): _rename_json(v, pairs) for k, v in value.items()}
    return value


_SYSTEM_KEY = re.compile(r"(?m)^([ \t]*(?:-[ \t]+)?system:[ \t]*)([\"']?)([A-Za-z][A-Za-z0-9]*)\2([ \t]*(?:#.*)?)$")


def _rename_register(text, old, new):
    return _SYSTEM_KEY.sub(
        lambda m: m.group(1) + m.group(2) + (new if m.group(3) == old else m.group(3))
        + m.group(2) + m.group(4), text)


def rename(folder, old, new):
    """Rename the system part def ``old`` to ``new`` in every project file.

    The .sysml files change their identifiers (the def and the usages the
    generators derive from it); the text of docs and comments is left
    alone. The registers change their ``system:`` line, and the views and
    the layout the ids that name it. Returns the files written.
    """
    folder = Path(folder)
    if old == new:
        return []
    if not IDENT.match(new or ""):
        raise SystemError_(f"{new!r} is not a SysML name.")
    # the new name and what derives from it must not be in use already:
    # a package, another element, a usage
    clash = (_derived(new) - _derived(old)) & (
        (identifiers(folder) | GENERATED_NAMES) - _derived(old))
    if clash:
        raise SystemError_(
            f"The model already uses the name {sorted(clash)[0]}. Choose another name.")
    # the def, the usage the generators derive from it, and the
    # architecture def named after it (system_architecture.py)
    pairs = {old: new, usage_name(old): usage_name(new),
             old + "Architecture": new + "Architecture",
             usage_name(old) + "Architecture": usage_name(new) + "Architecture"}
    written = []
    for path in sorted(folder.glob("*.sysml")):
        text = path.read_text(encoding="utf-8")
        changed = _rename_code(text, pairs)
        if changed != text:
            path.write_text(changed, encoding="utf-8")
            written.append(path)
    process = folder / "process"
    for path in sorted(process.glob("*.yaml")) if process.is_dir() else []:
        text = path.read_text(encoding="utf-8")
        changed = _rename_register(text, old, new)
        if changed != text:
            path.write_text(changed, encoding="utf-8")
            written.append(path)
    views = folder / "views"
    json_files = sorted(views.glob("*.json")) if views.is_dir() else []
    json_files.append(folder / "layout.json")
    for path in json_files:
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        changed = _rename_json(data, pairs)
        if changed != data:
            path.write_text(json.dumps(changed, indent=2) + "\n", encoding="utf-8")
            written.append(path)
    return written


def display_name(name):
    """A part def name as words: RoboVac -> Robo Vac."""
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", name)


def edit(folder, name=None, description=None):
    """Rename the system and/or set its doc, as the chat asks (spec 0063).

    A rename also renames the project, so the project's name and its
    system stay the same name. Returns (message, files written). Raises
    SystemError_ when the project names no system or a value is refused.
    """
    folder = Path(folder)
    old = name_of(folder)
    if not old:
        raise SystemError_(
            "This project has no system part def to edit. Add or change "
            "elements with the other tools.")
    if name is None and description is None:
        raise SystemError_("Give a new name, a description, or both.")
    if description is not None:
        clean_doc(description)
    current = old
    written = []
    said = []
    if name is not None:
        new = str(name).strip()
        if not IDENT.match(new) or len(new) > NAME_MAX:
            raise SystemError_(
                f"{new!r} is not a SysML name: use UpperCamelCase letters and digits.")
        if new != old:
            written += rename(folder, old, new)
            meta_path = folder / META
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            meta["system"] = new
            meta["name"] = display_name(new)
            meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
            written.append(meta_path)
            current = new
            said.append(f"Renamed the system {old} to {new}; the project is now "
                        f"called {meta['name']}.")
    if description is not None:
        path = write_doc(folder, current, description)
        if path is not None:
            written.append(path)
        said.append(f"Set the description of {current}.")
    return " ".join(said), written
