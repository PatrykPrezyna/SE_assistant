"""Spellings the explorer reads and the official SysML v2 parser rejects.

The parser in ``app.py`` is lenient, so a model draws even when its text is
not standard. Each such spelling gives a validation warning here, with the
line and the standard spelling. The statements were compared with the pilot
parser one by one; see specs/0120-warn-on-every-non-standard-spelling.md.
"""

import re

from . import app, names

_REQUIREMENTS = ("requirement def", "requirement")
_CASES = ("use case def", "use case", "verification def")
_FLOWS = ("use case def", "use case", "action def", "action", "perform action")
_PARAMETER = re.compile(r"^(subject|actor|stakeholder|in|out|inout)\b")
_BARE_IMPORT = re.compile(r"^import\s+(.+)$", re.S)
_SHORTHAND = re.compile(r"^connection\s+(\w+)\s*:\s*([\w.]+)\s+to\s+([\w.]+)$")
_LATE_SHORT_ID = re.compile(r"^(\w+)\s+(:>>|redefines\b)\s*(<[^>]*>)\s*(.+)$", re.S)
_CONTROLS = ("fork", "join", "decide", "merge")
# What a port may own without `ref`: ports, attributes, and what has a direction.
_IN_A_PORT = re.compile(
    r"^(?:(?:private|protected|public)\s+)?(?:ref|in|out|inout|end|port|attribute|enum|doc"
    r"|comment|import|package|alias|perform\s+action|[#@]|[\w ]+ def)(?!\w)")


def check(trees, model):
    """Warn about the statements of ``[(label, blocks, warn)]``."""
    for _label, blocks, warn in trees:
        _walk(blocks, ("", ""), warn, model)


def _flat(text):
    return re.sub(r"\s+", " ", text or "").strip()


def _say(block, warn, said, advice, why=""):
    line = f"line {block['line']}: " if block.get("line") else ""
    if why:
        advice += f" ({why})."
    elif advice[-1] != ".":
        advice += "."
    warn(f"{line}'{said}' {app.DIALECT_MARK}. {advice}")


def _walk(blocks, owner, warn, model):
    _order(blocks, owner[-1], warn)
    for block in blocks or []:
        header, said = _flat(block["header"]), _flat(block.get("said"))
        if block.get("stray"):
            _say(block, warn, ";", "Remove it: a statement ends with one semicolon, "
                                   "and nothing ends with one after a '}' or a doc.")
            continue
        bare = _BARE_IMPORT.match(said)
        if bare:
            _say(block, warn, said, f"Write 'private {said};'.")
        # an item flow is read and not drawn, so it is in both
        unread = id(block) in warn.unread and not app.RE_FLOW.match(header)
        if unread or bare or re.search(r"§\d+§$", header):
            continue
        if block.get("open"):
            _say(block, warn, said, f"Write \"{said};\"", "a statement ends with a semicolon")
        kind = _kind(header)
        _forms(block, header, said, kind, owner, warn, model)
        _spelled_names(block, header, said, warn)
        _walk(block.get("children"), (*owner, kind), warn, model)


def _kind(header):
    match = app.RE_PART_DEF.match(header)
    if match:
        return _flat(match.group(2)) + " def"
    if app.RE_USE_CASE_USAGE.match(header):
        return "use case"
    if app.RE_PERFORM_ACTION.match(header):
        return "perform action"
    if app.RE_ACTION_USAGE.match(header):
        return "action"
    match = app.RE_USAGE.match(header) or app.RE_REFERENCE_USAGE.match(header)
    if match:
        return _flat(match.group(1))
    if app.RE_PACKAGE.match(header):
        return "package"
    return (header.split(None, 1) or [""])[0]


# ---------------------------------------------------------------- order

def _order(blocks, owner, warn):
    """The places the standard fixes: the subject first, a guard after its decide."""
    statements = [(b, _flat(b["header"])) for b in blocks or [] if not b.get("stray")]
    if owner in _REQUIREMENTS + _CASES:
        parameters = [(b, _PARAMETER.match(h).group(1)) for b, h in statements
                      if _PARAMETER.match(h)]
        subjects = [b for b, word in parameters if word == "subject"]
        for block in subjects[1:]:
            _say(block, warn, _flat(block.get("said")), "Remove it",
                 "a use case or a requirement has one subject")
        if parameters and parameters[0][1] != "subject":
            first = parameters[0][0]
            said = _flat(first.get("said"))
            if any(word == "subject" for _b, word in parameters):
                _say(first, warn, said, "Write the subject before it",
                     "the subject is the first parameter")
            else:
                line = f"line {first['line']}: " if first.get("line") else ""
                warn(f"{line}'{said}' with no subject {app.DIALECT_MARK}. Write the "
                     "system before it, as 'subject system : <System>;' "
                     "(the subject is the first parameter).")
    if owner not in _FLOWS:
        return
    after_node = False
    for block, header in statements:
        guard = app.RE_IF_THEN.match(header) or app.RE_ELSE.match(header)
        if guard and not after_node:
            _say(block, warn, _flat(block.get("said")),
                 "Write it right after the 'decide' it belongs to")
        after_node = bool(guard or any(pattern.match(header) for pattern in (
            app.RE_ACTION_USAGE, app.RE_CONTROL, app.RE_THEN_CONTROL, app.RE_THEN,
            app.RE_FIRST, app.RE_PERFORM_ACTION)))


# ---------------------------------------------------------------- forms

def _forms(block, header, said, kind, owner, warn, model):
    inside = owner[-1]
    if kind == "actor def":
        name = app.RE_PART_DEF.match(header).group(4)
        role = name[:1].lower() + name[1:]
        _say(block, warn, f"actor def {name}",
             f"Write 'part def {name}' and use it in a use case as "
             f"'actor {role} : {name};' (or 'subject {role} : {name};').")
    if kind in ("actor", "subject") and inside not in _REQUIREMENTS + _CASES:
        _say(block, warn, said, "Write '" + re.sub(r"^(actor|subject)\b", "ref part", said)
             + ";'", f"only a use case or a requirement has an {kind}" if kind == "actor"
             else "only a use case or a requirement has a subject")
    if kind == "stakeholder" and inside not in _REQUIREMENTS:
        _say(block, warn, said, "Write it in the requirement the stakeholder states")
    satisfied, verified = app.RE_SATISFY.match(header), app.RE_VERIFY.match(header)
    if verified:
        plain = re.sub(r"\s+by\s+.+$", "", said)
        if not (inside == "objective" and owner[-2:-1] == ("verification def",)):
            _say(block, warn, said, f"Write \"objective {{ {_quoted_ref(plain)}; }}\" "
                                    "in a verification def")
        elif plain != said:
            _say(block, warn, said, f"Write \"{_quoted_ref(plain)};\"")
    match = satisfied or verified or app.RE_CONNECTION_END.match(header)
    if match:
        node = _node(model, app._plain(match.group(match.lastindex)))
        named = re.match(r"^\w+\s+requirement\b", header)
        if node and node.get("kind") == "requirement def" and not named:
            if satisfied or verified:
                verb = "satisfy" if satisfied else "verify"
                _say(block, warn, said, f"Write '{verb} requirement : {node['name']};'",
                     "it is a requirement definition")
            else:
                _say(block, warn, said, "Write '#derivation dependency from <derived> to "
                     "<original>;'", f"{node['name']} is a requirement definition")
    if inside in ("port def", "port") and not _IN_A_PORT.match(header):
        _say(block, warn, said, f"Write \"ref {said};\"" if kind in (
            "part", "item", "action", "state", "requirement", "use case", "connection")
            else "Write it outside the port",
            "a port owns ports and attributes, and refers to everything else")
    if re.search(r",\s*$", said):
        _say(block, warn, said, f"Write \"{said.rstrip(', ')}\"", "a list ends without a comma")
    shorthand = _SHORTHAND.match(header)
    if shorthand:
        _say(block, warn, said, "Write 'connection {} connect {} to {};'".format(
            *shorthand.groups()))
    flow = app.RE_FLOW.match(header)
    if flow and not all(app._step_tail(end) != app._step_head(end) and (
            end[len(app._step_head(end)):].strip("'")) for end in flow.groups()):
        _say(block, warn, said, "Write what flows at both ends, such as "
             "'flow {0}.item to {1}.item;'".format(
                 *(app._step_head(end) for end in flow.groups())))
    late = _LATE_SHORT_ID.match(said)
    if late:
        _say(block, warn, said, f"Write \"{late.group(1)} {late.group(3)} {late.group(2)} "
                                f"{late.group(4)};\"")
    attribute = app.RE_ATTR.match(header)
    if attribute:
        value = (attribute.group(4) or attribute.group(5) or "").strip().lstrip("=").strip()
        if value and not is_expression(value):
            _say(block, warn, said, f"Write the value as {_as_value(value)}")
    guard = app.RE_IF_THEN.match(header)
    if guard and not is_expression(guard.group(1)):
        name = names.lower_camel(guard.group(1)) or "condition"
        _say(block, warn, said, f"Write the condition as one name, 'if {name} then ...', "
                                f"and declare it: 'attribute {name} : Boolean;'")


def _node(model, name):
    found = model.resolve(name)
    return next((n for n in model.nodes if n["id"] == found), None) if found else None


def _as_value(value):
    unit = re.fullmatch(r"([-+]?\d+(?:\.\d+)?)\s*([A-Za-z]+)", value)
    if unit:
        return f"'{unit.group(1)} [{unit.group(2)}]' (a unit stands in brackets)"
    return "a text in quotes: \"" + value.replace('"', "") + '"'


_EXPRESSION = re.compile(
    r"(?P<operand>\"(?:\\.|[^\"\\])*\"|'[^']*'|\d+(?:\.\d+)?(?:[eE][-+]?\d+)?(?!\w)"
    r"|[A-Za-z_]\w*)"
    r"|(?P<operator>\*\*|===|!==|==|!=|<=|>=|->|\.\.|::|\?\?|[-+*/%^<>~&|!?:.,#@=])"
    r"|(?P<open>[(\[{])|(?P<close>[)\]}])|(?P<space>\s+)|(?P<other>.)", re.S)
_BETWEEN = frozenset("and or xor implies else hastype istype as meta".split())
_BEFORE = frozenset("not all new if".split())


def is_expression(text):
    """False for a value no SysML v2 expression spells: `battery low`, `120 mm`.

    It reads the order of values and operators only, not what a name means.
    """
    value = False  # whether a value stands just before this place
    for match in _EXPRESSION.finditer(text):
        kind, word = match.lastgroup, match.group(0)
        if kind == "other":
            return False
        if kind == "operand" and word in _BEFORE:
            if value:
                return False
        elif kind == "operand" and word in _BETWEEN:
            if not value:
                return False
            value = False
        elif kind == "operand":
            if value:
                return False
            value = True
        elif kind == "operator":
            value = False
        elif kind == "open":
            value = False
        elif kind == "close":
            value = True
    return value


# ---------------------------------------------------------------- names

def _references(header):
    """``(references split at ::, names split at :: and .)`` in a statement."""
    for pattern in (app.RE_SATISFY, app.RE_VERIFY, app.RE_DERIVE):
        match = pattern.match(header)
        if match:
            return list(match.groups()), []
    for pattern in (app.RE_BOOK_DEPENDENCY, app.RE_CONNECTION_END):
        match = pattern.match(header)
        if match:
            return list(match.groups()[1:]), []
    match = app.RE_PART_DEF.match(header)
    if match:
        return [s.strip() for s in (match.group(5) or "").split(",")], [match.group(4)]
    match = app.RE_USAGE.match(header)
    if match:
        return [], [match.group(4), match.group(5), *app._more_types(header)]
    connection = app._match_connection(header)
    if connection:
        return [], list(connection)
    for pattern, groups in (
            (app.RE_PACKAGE, (2,)), (app.RE_USE_CASE_USAGE, (1,)),
            (app.RE_REFERENCE_USAGE, (3, 4)), (app.RE_ATTR, (2, 3)),
            (app.RE_DIRECTED_ATTR, (2, 3)), (app.RE_STAKEHOLDER, (1, 2)),
            (app.RE_PERFORM_ACTION, (1,)), (app.RE_PERFORM_LANE, (1, 2)),
            (app.RE_PERFORM_LOCAL, (2,)), (app.RE_ACTION_USAGE, (2, 3)),
            (app.RE_FIRST_THEN, (2, 4)), (app.RE_CONTROL, (3,)),
            (app.RE_THEN_CONTROL, (3,)), (app.RE_FIRST, (2,)), (app.RE_THEN, (2,)),
            (app.RE_IF_THEN, (3,)), (app.RE_ELSE, (2,)), (app.RE_FLOW, (1, 2)),
            (app.RE_STATE, (1,)), (app.RE_ENTRY_ACTION, (1,)),
            (app.RE_TRANSITION, (1, 2, 3))):
        match = pattern.match(header)
        if match:
            return [], [match.group(n) for n in groups]
    return [], []


def _why_quoted(segment):
    if "-" in segment:
        return "a name with a hyphen must be quoted"
    if segment in names.RESERVED:
        return f"{segment} is a reserved word, so the name must be quoted"
    if segment[:1].isdigit():
        return "a name that starts with a digit must be quoted"
    if not segment.isascii():
        return "a name with a letter outside A to Z must be quoted"
    return ""


def _quoted_ref(ref):
    """The reference with quotes around each segment that needs them."""
    return re.sub(r"'[^']*'|[^\s:']*-[^\s:']*", lambda m: m.group(0)
                  if m.group(0)[0] == "'" else f"'{m.group(0)}'", ref)


def _spelled_names(block, header, said, warn):
    references, plain = _references(header)
    segments = [part for ref in references
                for part in re.findall(r"'[^']*'|[^:']+", ref or "")]
    segments += [part for name in plain
                 for part in re.findall(r"'[^']*'|[^:.']+", name or "")]
    wrong = {}
    for segment in segments:
        why = "" if segment[0] == "'" or f"'{segment}'" in said else _why_quoted(segment)
        if why:
            wrong[segment] = why
    if not wrong:
        return
    unnamed = next((s for s in wrong if s in _CONTROLS), None)
    if unnamed and re.match(r"(?:first|then|if|else)\b", header):
        _say(block, warn, said, f"Give the {unnamed} a name, such as "
             f"'{unnamed} {unnamed}1;', and write that name here")
        return
    # the dialect warning of spec 0102 leaves out `by ...`
    short = re.sub(r"\s+by\s+.+$", "", said) if app.RE_SATISFY.match(header) else said
    keyword, rest = re.match(r"(\S+\s*)(.*)", short, re.S).groups()
    for segment in wrong:
        rest = re.sub(rf"(?<![\w'\-]){re.escape(segment)}(?![\w'\-])",
                      lambda m, s=segment: f"'{s}'", rest)
    _say(block, warn, short, f"Write \"{keyword}{rest};\"",
         "; ".join(dict.fromkeys(wrong.values())))
