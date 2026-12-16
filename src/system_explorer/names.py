"""Names in the model text: the naming rules and the reserved words.

The check reads the head of every statement, not the parsed nodes, so a
name the explorer cannot draw is checked too. It reports and never renames.
See specs/0121-check-all-names.md.
"""

import re
import unicodedata

# Words the SysML v2 pilot parser does not accept as a name without quotes.
# Each one was sent to it as `part <word> : A;` (2026-12-16, spec 0120).
RESERVED = frozenset("""
    about abstract accept action actor after alias all allocate allocation
    analysis and as assert assign assume at attribute bind binding by calc
    case comment concern connect connection constant constraint crosses decide
    def default defined dependency derived do doc else end entry enum event
    exhibit exit expose false filter first flow for fork frame from hastype
    if implies import in include individual inout interface istype item join
    language library locale loop merge message meta metadata new not null
    objective occurrence of or out package parallel part perform port private
    protected public redefines ref references render rendering rep require
    requirement return satisfy send snapshot specializes stakeholder standard
    state subject subsets succession terminate then timeslice to transition
    true until use variant variation verification verify via view viewpoint
    when while xor
""".split())

# `assistant.tools` and the page edits find these warnings by this text.
NAME_MARK = "breaks a naming rule"

_PLAIN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_UPPER = re.compile(r"[A-Z][A-Za-z0-9]*")
_LOWER = re.compile(r"[a-z][A-Za-z0-9]*")


def is_plain(name):
    """True for a name that needs no quotes in standard SysML v2."""
    return bool(_PLAIN.fullmatch(name or "")) and name not in RESERVED


def quoted(name):
    """``name`` as the text has to spell it: in quotes when it must be."""
    return name if is_plain(name) else "'" + (name or "").replace("'", "") + "'"


def _words(name):
    """The words of a name, with letters outside A to Z written without accents."""
    text = str(name or "").replace("ß", "ss").replace("ø", "o").replace("Ø", "O")
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"(?<=[A-Za-z])['’](?=[A-Za-z])", "", text)
    words = re.findall(r"[A-Za-z0-9]+", text)
    if len(words) > 1 and all(w.upper() == w for w in words):
        words = [w.lower() for w in words]  # MOTOR_HUB
    # a name cannot start with a digit: 3D Printer -> Printer 3D
    lead = []
    while words and words[0].isdigit():
        lead.append(words.pop(0))
    match = re.match(r"(\d+)(\D.*)", words[0]) if words else None
    if match and len(words) > 1:
        lead.append(words.pop(0))
    elif match:
        words[0] = match.group(2)
        lead.append(match.group(1))
    return words + lead


def upper_camel(name):
    """``name`` as UpperCamelCase, or "" when it has no letter."""
    out = "".join(w[:1].upper() + w[1:] for w in _words(name))
    return out if _UPPER.fullmatch(out) else ""


def lower_camel(name):
    """``name`` as lowerCamelCase: USBPort -> usbPort. "" when it has no letter."""
    out = upper_camel(name)
    run = re.match(r"[A-Z]+(?![a-z])", out)
    lead = len(run.group(0)) if run else 1
    return out[:lead].lower() + out[lead:]


def usage_of(definition):
    """The name of the only usage of ``definition``: Battery -> battery."""
    return definition[:1].lower() + definition[1:] if definition else ""


def role_for(definition, taken=(), other="Role"):
    """A lower camel role for a type that needs no quotes and is not taken.

    ``other`` is what a reserved word gets after it: Message -> messageRole.
    """
    base = usage_of(upper_camel(definition)) or "actor"
    if base in RESERVED:
        base += other
    role, n = base, 2
    while role in taken:
        role, n = f"{base}{n}", n + 1
    return role


# ---------------------------------------------------------------- heads

_TOKEN = re.compile(
    r"'[^']*'|\"[^\"]*\"|[^\W\d]\w*|\d[\w.]*|::>|:>>|:>|::|[^\s\w]")
_PREFIXES = frozenset("""
    abstract public private protected ref variation variant individual end
    derived readonly constant composite portion in out inout then snapshot
    timeslice library standard
""".split())
# What comes after these names something declared elsewhere.
_REFERS = frozenset("satisfy verify include assert assume require not".split())
_KINDS = frozenset("""
    package part item attribute port action state requirement concern
    constraint calc case analysis verification connection interface
    allocation enum occurrence metadata view viewpoint rendering actor
    subject stakeholder objective alias
""".split())
_CLAUSES = frozenset("""
    redefines subsets specializes references defined typed by default connect
    to from about first then ordered nonunique for via of accept do
""".split())


class Head:
    """What the head of a declaration says. ``kind`` is "" for another statement.

    ``name`` is the name the statement gives. `part :>> x` takes the name of
    what it redefines and gives none.
    """

    def __init__(self, header):
        self.kind = ""
        self.is_def = False
        self.name = ""
        self.types = []
        self.redefines = False
        tokens = _TOKEN.findall(header or "")
        i = 0
        while i < len(tokens):
            if tokens[i] == "#" and i + 1 < len(tokens):
                i += 2
                while i + 1 < len(tokens) and tokens[i] == "::":
                    i += 2
            elif tokens[i] in _PREFIXES:
                i += 1
            else:
                break
        if i >= len(tokens):
            return
        word = tokens[i]
        if word in _REFERS:
            return
        if word in ("perform", "exhibit"):
            i += 1
            if i >= len(tokens) or tokens[i] not in ("action", "state"):
                return
            word = tokens[i]
        elif word == "use" and tokens[i + 1:i + 2] == ["case"]:
            i += 1
            word = "use case"
        elif word not in _KINDS:
            return
        self.kind = word
        i += 1
        if tokens[i:i + 1] == ["def"]:
            self.is_def = True
            i += 1
        if tokens[i:i + 1] == ["<"]:
            while i < len(tokens) and tokens[i] != ">":
                i += 1
            i += 1
        rest = tokens[i:]
        self.redefines = ":>>" in rest or "redefines" in rest
        if rest and rest[0] not in _CLAUSES and (
                rest[0][0] == "'" or rest[0][0].isalpha() or rest[0][0] in "_"
                or rest[0][0].isdigit()):
            self.name = rest[0].strip("'")
        self.types = _types(rest)


def _types(tokens):
    """The simple names after `:`, `defined by` or `typed by`."""
    for i, token in enumerate(tokens):
        if token == ":" or (token == "by" and i and tokens[i - 1] in ("defined", "typed")):
            break
    else:
        return []
    found, path = [], ""
    for token in tokens[i + 1:]:
        if token == ",":
            found.append(path)
            path = ""
        elif token == "::":
            path = ""
        elif token == "~":
            continue
        elif token[0] == "'" or ((token[0].isalpha() or token[0] == "_")
                                 and token not in _CLAUSES):
            if path:
                break
            path = token.strip("'")
        else:
            break
    return [name for name in found + [path] if name]


# ---------------------------------------------------------------- the rules

_ONLY = ("the only usage of a part definition is named after that definition "
         "(part battery : Battery)")
_SPACES = "a name contains no spaces"


def _style(head):
    """(the rule, the pattern, the function that follows it) for a name."""
    if head.is_def:
        return "a definition is UpperCamelCase", _UPPER, upper_camel
    if head.kind == "use case":
        return "a use case is UpperCamelCase", _UPPER, upper_camel
    if head.kind == "requirement":
        return "a requirement is UpperCamelCase", _UPPER, upper_camel
    if head.kind == "part":
        return "a part usage is lowerCamelCase", _LOWER, lower_camel
    return "", None, upper_camel if head.kind == "package" else lower_camel


def _as_written(name):
    """``name`` as a person has to type it in the model."""
    return quoted(name) if name else ""


def check(files):
    """Every name that breaks a rule: ``[(file, line, name, rule, suggestion)]``.

    ``files`` is ``[(label, blocks)]``, the statement trees of the parser. A
    block has ``said``, its head as it was written.
    """
    found, part_defs, usages = [], {}, {}

    def walk(label, blocks):
        for block in blocks or []:
            head = Head(block.get("said") or block.get("header"))
            if head.kind == "part" and head.is_def and head.name:
                part_defs[head.name] = part_defs.get(head.name, 0) + 1
            elif head.kind and not head.is_def:
                for name in dict.fromkeys(head.types):
                    usages.setdefault(name, []).append((label, block, head))
            named = head.kind and head.name and not (
                # a step is the label on the diagram, typed as words
                head.kind == "action" and not head.is_def)
            if named:
                rule, pattern, follow = _style(head)
                if re.search(r"\s", head.name):
                    rule = _SPACES if not rule else f"{_SPACES}, and {rule}"
                elif not pattern or pattern.fullmatch(head.name):
                    rule = ""
                if rule:
                    found.append((label, block.get("line") or 0, head.name, rule,
                                  _as_written(follow(head.name))))
            walk(label, block.get("children"))

    for label, blocks in files:
        walk(label, blocks)
    reported = {(label, line, name) for label, line, name, _rule, _new in found}
    for name, count in part_defs.items():
        uses = usages.get(name) or []
        if count != 1 or len(uses) != 1:
            continue
        label, block, head = uses[0]
        if (head.kind != "part" or not head.name or head.redefines
                or (label, block.get("line") or 0, head.name) in reported
                or any(head.name.lower() == kind.lower() for kind in head.types)):
            continue
        found.append((label, block.get("line") or 0, head.name, _ONLY,
                      _as_written(lower_camel(name))))
    order = {label: n for n, (label, _blocks) in enumerate(files)}
    found.sort(key=lambda item: (order[item[0]], item[1]))
    return found


def message(line, name, rule, suggestion):
    """The warning for one finding, without the file name."""
    where = f"line {line}: " if line else ""
    follow = f" A name that follows it: {suggestion}." if suggestion else ""
    return f"{where}the name '{name}' {NAME_MARK}: {rule}.{follow}"
