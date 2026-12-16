"""The text of a use case: its subject and its imports (spec 0118).

A use case is written in three places: the activity editor, the button
Add use case, and the chat tool add_model_element. The system is the
`subject` of the use case and stands before the actors. The pilot parser
refuses an actor with no subject before it.
"""

import re
from pathlib import Path

from . import names, system_element


class ActivityEditError(Exception):
    """The edit cannot be applied. The message is safe to show to the user."""


class SystemUnknown(ActivityEditError):
    """The model does not say which element is the system. Nothing is written."""

    def __init__(self, choices):
        self.choices = choices
        super().__init__(
            "Which element is the system? The model does not say it, and a use "
            "case has the system as its subject."
            + (f" The model has {', '.join(choices)}." if choices else ""))


# ---------------------------------------------------------------- text

def scan_statements(body):
    """The statements of a body. Joined, they are the body."""
    items = []
    i = 0
    start = 0
    depth = 0
    in_line = in_block = in_str = False
    while i < len(body):
        c = body[i]
        nxt = body[i + 1] if i + 1 < len(body) else ""
        if in_line:
            if c == "\n":
                in_line = False
            i += 1
            continue
        if in_block:
            if c == "*" and nxt == "/":
                in_block = False
                i += 2
                # `doc /* ... */` is a statement even without a semicolon.
                if depth == 0 and re.match(r"\s*(?:doc|comment)\b", body[start:i]):
                    items.append(body[start:i])
                    start = i
            else:
                i += 1
            continue
        if in_str:
            if c == "\\" and i + 1 < len(body):
                i += 2
                continue
            if c == "'":
                in_str = False
            i += 1
            continue
        if c == "/" and nxt == "/":
            in_line = True
            i += 2
            continue
        if c == "/" and nxt == "*":
            in_block = True
            i += 2
            continue
        if c == "'":
            in_str = True
            i += 1
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth = max(0, depth - 1)
            if depth == 0:
                items.append(body[start:i + 1])
                i += 1
                start = i
                continue
        elif c == ";" and depth == 0:
            items.append(body[start:i + 1])
            i += 1
            start = i
            continue
        i += 1
    tail = body[start:]
    if tail.strip():
        items.append(tail)
    return items


def header_of(statement):
    head = re.sub(r"/\*.*?\*/", " ", statement, flags=re.S)
    head = re.sub(r"//[^\n]*", " ", head).split("{", 1)[0]
    return re.sub(r"\s+", " ", head).strip().rstrip(";").strip()


def _code(text):
    """``text`` with every comment and quoted text blanked, at equal length.

    The braces that are left are the braces of the model. The quoted names
    are blanked too, so read a name from the text itself.
    """
    blank = lambda match: re.sub(r"[^\n]", " ", match.group(0))
    return re.sub(r"/\*.*?(?:\*/|\Z)|//[^\n]*|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'",
                  blank, text, flags=re.S)


def matching_brace(text, open_index):
    """The index of the brace that closes the one at ``open_index``, or None."""
    code, depth = _code(text), 0
    for i in range(open_index, len(code)):
        if code[i] == "{":
            depth += 1
        elif code[i] == "}":
            depth -= 1
            if depth == 0:
                return i
    return None


def find_definition(text, kind, name):
    """(start, open_brace or None, end) of `kind name`, or None."""
    code = _code(text)
    pattern = re.compile(
        rf"\b{kind}\s+(?:<[^>]*>\s*)?(?:'{re.escape(name)}'|{re.escape(name)}(?![\w']))")
    for match in pattern.finditer(text):
        if not code[match.start()].strip():
            continue  # the words stand in a comment
        tail = re.compile(r"[{;}]").search(code, match.end())
        if not tail or tail.group(0) == "}":
            return None
        if tail.group(0) == ";":
            return match.start(), None, tail.end()
        close = matching_brace(text, tail.start())
        return None if close is None else (match.start(), tail.start(), close + 1)
    return None


_PACKAGE = re.compile(
    r"\bpackage\s+(?:<[^>]*>\s*)?(?:'([^']+)'|(\w+))\s*\{")


def _packages_around(text, index):
    """[(qualified name, index after `{`)] of the packages around ``index``."""
    found, path = [], []
    code = _code(text)
    for match in _PACKAGE.finditer(text):
        if match.start() >= index:
            break
        if not code[match.start()].strip():
            continue
        close = matching_brace(text, match.end() - 1)
        if close is None or close >= index:
            path.append(match.group(1) or match.group(2))
            found.append(("::".join(path), match.end()))
    return found


# ---------------------------------------------------------------- imports

def _spelled(path):
    return "::".join(names.quoted(part) for part in path.split("::"))


def with_imports(text, case, types, model, kind="use case def"):
    """``text`` with the package of each type imported where ``case`` stands.

    ``model`` is the parsed model with this text in it. A type that the
    package of the use case, or one around it, defines or imports already
    needs no import.
    """
    homes = {}
    for node in model.get("nodes") or []:
        if node.get("kind") in ("part def", "actor def", "item def") \
                and not node.get("usageOwner"):
            homes.setdefault(node["name"], []).append(node.get("packagePath") or "")
    for name in dict.fromkeys(t for t in types if t):
        span = find_definition(text, kind, case)
        around = _packages_around(text, span[0]) if span else []
        where = homes.get(name.split("::")[-1]) or []
        if not where or not around or "::" in name:
            continue
        if any(home in [path for path, _at in around] for home in where):
            continue
        home = where[0]
        if not home:
            continue
        code_text = text[around[0][1]:]
        reached = rf"import\s+(?:all\s+)?{re.escape(_spelled(home))}\s*::\s*" \
                  rf"(?:\*|{re.escape(names.quoted(name))}\b)"
        if re.search(reached, code_text):
            continue
        at = around[-1][1]
        indent = "    " * len(around)
        text = (text[:at] + f"\n{indent}private import {_spelled(home)}::*;" + text[at:])
    return text


# ---------------------------------------------------------------- the system

def parsed(folder, changed=None):
    """The parsed model of the folder, with the texts of ``changed`` in it."""
    from .app import parse_models
    texts = {p.name: p.read_text(encoding="utf-8")
             for p in Path(folder).glob("*.sysml") if p.is_file()}
    texts.update(changed or {})
    files = sorted(texts)
    return parse_models([texts[name] for name in files], files)


def same_name(left, right):
    """True when two spellings name one element: scrub nurse, ScrubNurse."""
    def plain(name):
        return (names.upper_camel(name) or str(name or "")).lower()
    return plain(left) == plain(right)


def in_model(name, known):
    """The name in ``known`` that ``name`` spells, or ""."""
    if name in known:
        return name
    return next((k for k in known if same_name(k, name)), "")


def system_choices(model):
    """The part defs that can be the system: no people, no abstract ones."""
    kinds = {}
    for edge in model.get("edges") or []:
        if edge.get("kind") == "specialization":
            kinds.setdefault(edge["from"], []).append(edge["to"].split("::")[-1])
    people = {"Stakeholder", "Customer", "InternalStakeholder", "RegulatoryStakeholder",
              "OtherStakeholder", "Person", "Environment", "ExternalEntity",
              "ExternalSystem", "CompetingProduct"}
    return sorted({
        node["name"] for node in model.get("nodes") or []
        if node.get("kind") == "part def" and not node.get("usageOwner")
        and not node.get("abstract")
        and node["name"] not in system_element.GENERATED_NAMES
        and not people & set(kinds.get(node["id"], []))})


def system_for(folder, answer=None):
    """(the system of the model, True when the model does not define it yet).

    ``answer`` is what the team said. It counts only when the model does not
    say it. Raises SystemUnknown when neither says it.
    """
    model = parsed(folder)
    known = system_element.find_system(folder)
    answer = " ".join(str(answer or "").replace("'", "").split())
    if known:
        if answer and not same_name(answer, known):
            raise ActivityEditError(
                f"The system of this model is {known}, not {answer}. "
                f"Leave the system out, or use {known}.")
        return known, False
    if not answer:
        raise SystemUnknown(system_choices(model))
    defs = [n["name"] for n in model["nodes"]
            if n.get("kind") == "part def" and not n.get("usageOwner")]
    found = in_model(answer, defs)
    if found:
        return found, False
    name = names.upper_camel(answer)
    if not name:
        raise ActivityEditError("Use a name for the system such as HeatPump.")
    if any(n["name"] == name for n in model["nodes"] if not n.get("usageOwner")) \
            or name in system_element.GENERATED_NAMES:
        raise ActivityEditError(
            f"{name} is in the model already and is no part definition. "
            "Use another name for the system.")
    return name, True


# ---------------------------------------------------------------- the subject

_PARAMETER = re.compile(
    r"^(subject|actor|stakeholder|in|out|inout)\s+"
    r"(?:(?:attribute|item|part|ref|action)\s+)*(?:<[^>]*>\s*)?(?:'([^']*)'|(\w+))?"
    r"(?:\s*(?::|defined by|typed by)\s*((?:'[^']*'|\w+)(?:::(?:'[^']*'|\w+))*))?")


def parameters(statements):
    """[(index, keyword, role, simple type name)] of the parameters of a body."""
    found = []
    for index, statement in enumerate(statements):
        match = _PARAMETER.match(header_of(statement))
        if match:
            typed = re.sub(r"'", "", (match.group(4) or "").split("::")[-1])
            found.append((index, match.group(1), match.group(2) or match.group(3) or "",
                          typed))
    return found


def _body(text, case):
    span = find_definition(text, "use case def", case)
    if span is None or span[1] is None:
        return span, []
    return span, scan_statements(text[span[1] + 1:span[2] - 1])


def subject_of(text, case):
    """(role, type) of the subject the use case has, or None."""
    _span, statements = _body(text, case)
    return next(((role, typed) for _i, word, role, typed in parameters(statements)
                 if word == "subject"), None)


def types_in(text, case, kind="use case def"):
    """The types of the subject, the actors and the lanes of a use case."""
    span = find_definition(text, kind, case)
    found = []

    def walk(body):
        for statement in scan_statements(body):
            head = names.Head(header_of(statement))
            if head.kind in ("subject", "actor", "part") and not head.is_def:
                found.extend(head.types)
            brace = _code(statement).find("{")
            if brace >= 0 and head.kind == "action":
                walk(statement[brace + 1:statement.rfind("}")])

    if span and span[1] is not None:
        walk(text[span[1] + 1:span[2] - 1])
    return list(dict.fromkeys(found))


def needs_subject(text, case):
    """True for a use case with parameters and no subject."""
    _span, statements = _body(text, case)
    words = [word for _i, word, _role, _typed in parameters(statements)]
    return bool(words) and "subject" not in words


def subject_role(system, taken=()):
    """The role of the system: heatPump. A reserved or taken word is replaced."""
    role = names.usage_of(names.upper_camel(system)) or "systemOfInterest"
    if role in names.RESERVED or role in taken:
        role = names.role_for("SystemOfInterest", taken)
    return role


def with_subject(text, case, system):
    """``text`` with ``system`` as the first parameter of the use case.

    An actor typed by the system becomes the subject and keeps its role and
    its steps. A subject that stands after another parameter moves before it.
    """
    span, statements = _body(text, case)
    if span is None:
        return text
    start, open_brace, end = span
    if open_brace is None:
        line = f"subject {names.quoted(subject_role(system))} : {names.quoted(system)};"
        head = text[start:end - 1].rstrip()
        return text[:start] + head + " {\n        " + line + "\n    }" + text[end:]
    found = parameters(statements)
    chosen = next((i for i, word, _r, _t in found if word == "subject"), None)
    if chosen is None:
        chosen = next((i for i, word, _r, typed in found
                       if word == "actor" and typed == system), None)
        if chosen is not None:
            statements[chosen] = re.sub(r"\bactor\b", "subject", statements[chosen], count=1)
    first = next((i for i, _w, _r, _t in found), None)
    if chosen is None:
        taken = {role for _i, _w, role, _t in found}
        taken.update(names.Head(header_of(s)).name for s in statements)
        role = subject_role(system, taken)
        new = f"\n        subject {names.quoted(role)} : {names.quoted(system)};"
        if first is None:
            # after the doc, which says what the use case is
            first = 0
            while first < len(statements) and re.match(r"doc\b", header_of(statements[first])):
                first += 1
        statements.insert(first, new)
    elif chosen != first:
        statements.insert(first, statements.pop(chosen))
    body = "".join(statements)
    if text[end - 1] == "}" and not re.search(r"\n[ \t]*\Z", body):
        tail = re.search(r"\s*\Z", text[open_brace + 1:end - 1]).group(0)
        body += tail if "\n" in tail else "\n    "
    return text[:open_brace + 1] + body + text[end - 1:]


def complete(folder, file_name, text, case, answer=None, new=False):
    """The text of ``file_name`` with the subject and the imports of ``case``.

    ``new`` is True for a use case that was just added. It gets a subject
    even with no actor. Raises SystemUnknown before anything is written.
    """
    if new or needs_subject(text, case):
        system, undefined = system_for(folder, answer)
        text = with_subject(text, case, system)
        if undefined:
            around = _packages_around(text, find_definition(text, "use case def", case)[0])
            at = around[-1][1] if around else 0
            indent = "    " * len(around)
            text = text[:at] + f"\n{indent}part def {names.quoted(system)};" + text[at:]
    return with_imports(text, case, types_in(text, case),
                        parsed(folder, {file_name: text}))
