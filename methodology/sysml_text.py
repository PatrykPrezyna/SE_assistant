"""Read SysML v2 text as statements with positions, and change it in place.

The guided activities keep what the team confirms in the .sysml files
(spec 0113). This module is the layer under them. It does not know what a
stakeholder is. It knows three things:

- ``parse`` splits a file into a tree of statements. Every statement is
  kept with its position, also one this module does not understand. Text
  that cannot be split raises ``SysmlTextError`` with the line.
- ``Info`` reads the head of a statement: its keyword, name, types,
  supertypes, value, and so on, in either spelling (``:>`` and
  ``specializes``).
- ``merge`` carries the difference between two generated texts into a file
  that people may have edited. It changes only what differs between the two
  and refuses, naming the line, when it cannot do that safely.

``ancestors`` lists the supertypes of a definition, the nearest first
(spec 0128).

It uses the standard library only and does not depend on the explorer.
"""

import re
from pathlib import Path


class SysmlTextError(ValueError):
    """The text cannot be read or changed safely. The message names the line."""


# ------------------------------------------------------------------ tokens

_TOKEN = re.compile(
    r"(?P<ws>\s+)"
    r"|(?P<mlnote>//\*.*?\*/)"
    r"|(?P<note>//[^\n]*)"
    r"|(?P<comment>/\*.*?\*/)"
    r'|(?P<str>"(?:\\.|[^"\\])*")'
    r"|(?P<name>'(?:\\.|[^'\\\n])*')"
    r"|(?P<id>[^\W\d]\w*)"
    r"|(?P<num>\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)"
    r"|(?P<op>:>>|::>|:>|::|:=|->|=>|\.\.|==|!=|<=|>=|\*\*|.)",
    re.S,
)
_OPENERS = {"(": ")", "[": "]"}


class Token:
    __slots__ = ("kind", "text", "start", "end")

    def __init__(self, kind, text, start):
        self.kind, self.text, self.start, self.end = kind, text, start, start + len(text)

    @property
    def is_word(self):
        return self.kind in ("id", "name")

    @property
    def plain(self):
        """A name without its quotes."""
        if self.kind == "name":
            return re.sub(r"\\(.)", r"\1", self.text[1:-1])
        return self.text


def line_of(text, offset):
    return text.count("\n", 0, offset) + 1


def _tokens(text, where):
    out = []
    pos = 0
    while pos < len(text):
        match = _TOKEN.match(text, pos)
        kind = match.lastgroup
        value = match.group()
        problem = None
        if kind == "op" and value == '"':
            problem = "a string"
        elif kind == "op" and value == "'":
            problem = "a quoted name"
        elif kind == "op" and value == "/" and text.startswith("/*", pos):
            problem = "a comment"
        if problem:
            raise SysmlTextError(f"{where} line {line_of(text, pos)}: {problem} is not closed.")
        if kind not in ("ws", "note", "mlnote"):
            out.append(Token(kind, value, pos))
        pos = match.end()
    return out


# -------------------------------------------------------------- statements

class Statement:
    """One statement: ``tokens`` is its head, ``children`` its body or None."""

    def __init__(self, text, tokens, parent=None):
        self.text = text
        self.tokens = tokens
        self.parent = parent
        self.children = None
        self.start = tokens[0].start if tokens else 0
        self.end = self.start
        self.body_start = self.body_end = None  # inside the braces
        self._info = None

    @property
    def info(self):
        if self._info is None:
            self._info = Info(self)
        return self._info

    @property
    def line(self):
        return line_of(self.text, self.start)

    @property
    def head_end(self):
        """Where the head stops: before the brace or the semicolon."""
        if self.children is not None:
            return self.body_start - 1
        return self.tokens[-1].end

    def walk(self):
        yield self
        for child in self.children or []:
            yield from child.walk()


class Document(Statement):
    """The file itself: a statement with a body and no head."""

    def __init__(self, text, where):
        super().__init__(text, [])
        self.where = where
        self.children = []
        self.body_start, self.body_end = 0, len(text)
        self.end = len(text)

    def packages(self):
        return [c for c in self.children if c.info.keyword == "package"]

    def package(self, name):
        return next((p for p in self.packages() if p.info.name == name), None)


def parse(text, where="the SysML text"):
    """The text as a Document. Raises SysmlTextError when it does not split."""
    tokens = _tokens(text, where)
    document = Document(text, where)
    end = _statements(text, tokens, 0, document, where)
    if end != len(tokens):
        raise SysmlTextError(
            f"{where} line {line_of(text, tokens[end].start)}: "
            "a closing brace has no opening one.")
    return document


def _ends_with_comment(head):
    """True when the statement is a doc, comment or rep: its text ends it."""
    words = [t for t in head if t.kind != "comment"]
    while words and words[0].text in ("private", "public", "protected"):
        words = words[1:]
    return not words or words[0].text in ("doc", "comment", "rep", "locale", "language")


def _statements(text, tokens, index, owner, where):
    """Read statements into ``owner`` until its closing brace. The next index."""
    head = []
    closing = []

    def finish(end):
        statement = Statement(text, list(head), owner)
        statement.end = end
        owner.children.append(statement)
        head.clear()
        closing.clear()
        return statement

    while index < len(tokens):
        token = tokens[index]
        index += 1
        sign = token.text if token.kind == "op" else ""
        if sign == "}":
            if head:  # the last expression of a body has no semicolon
                finish(head[-1].end)
            return index - 1
        if sign == ";":
            if head:
                finish(token.end)
            continue
        if sign == "{":
            if not head:
                raise SysmlTextError(
                    f"{where} line {line_of(text, token.start)}: "
                    "a brace has no declaration before it.")
            statement = finish(token.end)
            statement.children = []
            statement.body_start = token.end
            index = _statements(text, tokens, index, statement, where)
            if index >= len(tokens):
                raise SysmlTextError(
                    f"{where} line {statement.line}: the brace of "
                    f"'{_short(text, statement.tokens)}' is not closed.")
            statement.body_end = tokens[index].start
            statement.end = tokens[index].end
            index += 1
            if index < len(tokens) and tokens[index].text == ";":
                statement.end = tokens[index].end
                index += 1
            continue
        if sign in _OPENERS:
            closing.append(_OPENERS[sign])
        elif closing and sign == closing[-1]:
            closing.pop()
        head.append(token)
        if token.kind == "comment" and _ends_with_comment(head):
            end = token.end
            if index < len(tokens) and tokens[index].text == ";":
                end = tokens[index].end
                index += 1
            finish(end)
    if head:
        raise SysmlTextError(
            f"{where} line {line_of(text, head[0].start)}: "
            f"'{_short(text, head)}' is not finished with a semicolon or a body.")
    return index


def _short(text, tokens):
    value = " ".join(text[tokens[0].start:tokens[-1].end].split())
    return value if len(value) <= 60 else value[:57] + "..."


# ------------------------------------------------------------ the head

_PREFIXES = {
    "abstract", "ref", "individual", "variation", "variant", "private", "public",
    "protected", "in", "out", "inout", "derived", "readonly", "end", "const",
    "constant", "snapshot", "timeslice", "standard", "library", "composite", "portion",
}
_CLAUSES = {
    ":": "types", "defined": "types", "typed": "types",
    ":>": "supers", "specializes": "supers", "subsets": "supers",
    ":>>": "redefines", "redefines": "redefines",
    "::>": "references", "references": "references",
}
_STOPS = {"connect", "from", "to", "about", "then", "by", "of", "via", "default", "for",
          "ordered", "nonunique", "locale", "language"}
_WITH_KIND = {"assert", "assume", "require", "satisfy", "verify", "perform", "exhibit",
              "include", "not"}
_KINDS = {"use", "constraint", "requirement", "action", "state", "case", "satisfy"}


class Info:
    """What the head of a statement says. Lists hold plain qualified names."""

    def __init__(self, statement):
        self.statement = statement
        self.prefixes = []
        self.keyword = ""
        self.is_def = False
        self.short = ""
        self.name = ""
        self.types, self.supers, self.redefines, self.references = [], [], [], []
        self.value = None       # the tokens after =
        self.about = []
        self.ends = []          # connect a to b, from a to b
        self.comment = None     # the text of a doc or comment
        self.spans = {}         # field -> (start, end) in the file
        self.after_name = None  # where a missing clause goes
        self.rest = []          # tokens no field above explains
        self._read(statement.tokens)

    def _read(self, tokens):
        if tokens and _ends_with_comment(tokens):
            comment = next((t for t in reversed(tokens) if t.kind == "comment"), None)
            if comment is not None:
                self.comment = comment_text(comment.text)
                self.spans["comment"] = (comment.start, comment.end)
        tokens = [t for t in tokens if t.kind != "comment"]
        n = len(tokens)
        i = 0
        while i < n:
            if tokens[i].text == "#" and i + 1 < n:
                self.prefixes.append("#" + tokens[i + 1].plain)
                i += 2
            elif tokens[i].kind == "id" and tokens[i].text in _PREFIXES and i + 1 < n:
                self.prefixes.append(tokens[i].text)
                i += 1
            else:
                break
        if i >= n:
            self.keyword = "comment" if self.comment is not None else ""
            self.after_name = tokens[-1].end if tokens else None
            return
        token = tokens[i]
        if token.text == "@":  # @Type or @name : Type
            self.keyword = "metadata"
            path, j = _path(tokens, i + 1)
            if j < n and tokens[j].text == ":":
                self.name = path
                path, j = _path(tokens, j + 1)
            self.types = [path]
            self.after_name = tokens[j - 1].end
            self._clauses(tokens, j)
            return
        if token.kind == "id" and not self._is_bare_name(token):
            self.keyword = token.text
            i += 1
            while (i < n and self.keyword.split()[-1] in _WITH_KIND | {"use"}
                   and tokens[i].text in _KINDS):
                self.keyword += " " + tokens[i].text
                i += 1
            if i < n and tokens[i].kind == "id" and tokens[i].text == "def":
                self.is_def = True
                i += 1
        self.after_name = tokens[i - 1].end if i else tokens[0].start
        if self.keyword == "import":
            while i < n and tokens[i].text == "all":
                i += 1
            self.name = "".join(t.plain for t in tokens[i:])
            return
        if self.keyword == "connect":
            i -= 1
        if i < n and tokens[i].text == "<":
            j = i + 1
            while j < n and tokens[j].text != ">":
                j += 1
            self.short = "".join(t.plain for t in tokens[i + 1:j])
            if i + 1 < j < n:
                self.spans["short"] = (tokens[i + 1].start, tokens[j - 1].end)
                self.after_name = tokens[j].end
            i = j + 1
        if i < n and tokens[i].is_word and not (
                tokens[i].kind == "id" and (tokens[i].text in _CLAUSES or tokens[i].text in _STOPS)):
            self.name, j = _path(tokens, i)
            self.spans["name"] = (tokens[i].start, tokens[j - 1].end)
            self.after_name = tokens[j - 1].end
            i = j
        self._clauses(tokens, i)

    def _is_bare_name(self, token):
        """`affected;` in an enumeration and `stage = "use";` in metadata have no keyword."""
        owner = self.statement.parent
        if owner is not None and owner.tokens and owner.info.keyword == "metadata" \
                and not owner.info.is_def:
            following = self.statement.tokens[self.statement.tokens.index(token) + 1:]
            return bool(following) and following[0].text in ("=", ":=")
        return bool(owner is not None and owner.tokens and owner.info.what == "enum def"
                    and token.text not in ("enum", "doc", "comment", "attribute"))

    def _clauses(self, tokens, i):
        n = len(tokens)
        while i < n:
            token = tokens[i]
            word = token.text if token.kind in ("op", "id") else None
            if word in _CLAUSES:
                field = _CLAUSES[word]
                i += 1
                if word in ("defined", "typed") and i < n and tokens[i].text == "by":
                    i += 1
                found, j = _paths(tokens, i)
                if found:
                    getattr(self, field).extend(found)
                    self.spans[field] = (tokens[i].start, tokens[j - 1].end)
                    self.after_name = tokens[j - 1].end
                    i = j
            elif word in ("=", ":="):
                if i + 1 < n:
                    self.value = tokens[i + 1:]
                    self.spans["value"] = (self.value[0].start, self.value[-1].end)
                i = n
            elif word in ("connect", "to", "from"):
                path, j = _path(tokens, i + 1)
                if path:
                    self.ends.append(path)
                    i = j
                else:
                    self.rest.append(token)
                    i += 1
            elif word == "about":
                found, j = _paths(tokens, i + 1)
                self.about.extend(found)
                i = j
            else:
                self.rest.append(token)
                i += 1

    # -- what it says

    @property
    def what(self):
        return (self.keyword + " def" if self.is_def else self.keyword).strip()

    @property
    def said_name(self):
        """The name, or the name of the feature a `:>> x` redefines."""
        return last(self.name or (self.redefines[0] if self.redefines else ""))

    @property
    def label(self):
        """How a message names the statement."""
        name = self.name or self.said_name or self.short
        if not name or self.keyword in ("doc", "comment", "import", "metadata"):
            return _short(self.statement.text, self.statement.tokens)
        return f"{self.what} {name}".strip()

    def meaning(self):
        """The head in one spelling, to compare two heads."""
        return (
            tuple(sorted(self.prefixes)), self.keyword, self.is_def, self.short, self.name,
            tuple(self.types), tuple(self.supers), tuple(self.redefines),
            tuple(self.references), _words(self.value), tuple(self.about), tuple(self.ends),
            self.comment, _words(self.rest),
        )


def _words(tokens):
    return None if tokens is None else tuple(t.plain for t in tokens)


def _path(tokens, i):
    """(the qualified name a::b.c that starts at i, the next index)."""
    parts = []
    n = len(tokens)
    if i < n and tokens[i].text == "~":
        i += 1
    while i < n and (tokens[i].is_word or tokens[i].text == "$"):
        parts.append(tokens[i].plain)
        i += 1
        if i + 1 < n and tokens[i].text in ("::", ".") and tokens[i + 1].is_word:
            parts.append(tokens[i].text)
            i += 1
            continue
        break
    return "".join(parts), i


def _paths(tokens, i):
    """(the names of a comma list that starts at i, the next index)."""
    found = []
    while True:
        path, j = _path(tokens, i)
        if not path:
            return found, (i if not found else i - 1)
        found.append(path)
        if j < len(tokens) and tokens[j].text == ",":
            i = j + 1
            continue
        return found, j


def last(path):
    """The last name of a path: A::B.c -> c."""
    return re.split(r"::|\.", path)[-1] if path else ""


def ancestors(name, supers):
    """The supertypes of a definition, the nearest first.

    ``supers`` maps a name to the names it specializes. A name already
    listed is not listed again.
    """
    found, queue = [], list(supers.get(name, ()))
    while queue:
        parent = queue.pop(0)
        if parent not in found:
            found.append(parent)
            queue.extend(supers.get(parent, ()))
    return found


def comment_text(source):
    """The text of /* ... */ on one line, without the stars of the margin."""
    lines = source[2:-2].split("\n")
    lines = lines[:1] + [re.sub(r"^\s*\*(?!\*)", "", line) for line in lines[1:]]
    return " ".join(" ".join(lines).split())


def unquote(source):
    escapes = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f"}
    return re.sub(r"\\(.)", lambda m: escapes.get(m.group(1), m.group(1)),
                  source[1:-1], flags=re.S)


def quote(value):
    """A text as a SysML string."""
    text = str(value).replace("\\", "\\\\").replace('"', '\\"')
    return '"' + text.replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t") + '"'


# Words that are a name only in quotes: the list of system_explorer/names.py,
# which this module does not import.
RESERVED = frozenset("""
    about abstract accept action actor after alias all allocate allocation
    analysis and as assert assign assume at attribute bind binding by calc
    case comment concern connect connection constant constraint crosses
    decide def default defined dependency derived do doc else end entry
    enum event exhibit exit expose false filter first flow for fork frame
    from hastype if implies import in include individual inout interface
    istype item join language library locale loop merge message meta
    metadata new not null objective occurrence of or out package parallel
    part perform port private protected public redefines ref references
    render rendering rep require requirement return satisfy send snapshot
    specializes stakeholder standard state subject subsets succession
    terminate then timeslice to transition true until use variant variation
    verification verify via view viewpoint when while xor
""".split())


def text_value(info):
    """The text of a string value, or None when there is none."""
    if info is None or not info.value or len(info.value) != 1 or info.value[0].kind != "str":
        return None
    return unquote(info.value[0].text)


def word_value(info):
    """The last word of a value such as StakeRelation::affected, true, or 4."""
    if info is None or not info.value or any(t.kind == "str" for t in info.value):
        return None
    words = [t for t in info.value if t.kind in ("id", "name", "num")]
    return words[-1].plain if words else None


# ---------------------------------------------------------- reading a body

def docs(statement):
    """{name: text} of the doc statements of a body. '' is the plain doc."""
    found = {}
    for child in statement.children or []:
        info = child.info
        if info.keyword == "doc" and info.comment is not None:
            before = found.get(info.name)
            found[info.name] = f"{before} {info.comment}".strip() if before else info.comment
    return found


def attribute(statement, name):
    """The Info of the attribute that is called or redefines ``name``, or None."""
    for child in statement.children or []:
        info = child.info
        if info.keyword in ("attribute", "") and not info.is_def and info.said_name == name:
            return info
    return None


def members(statement, what):
    """The children of one kind, such as 'part' or 'requirement def'."""
    return [c for c in (statement.children or []) if c.info.what == what]


class Model:
    """The .sysml files of a folder, with texts about to be written on top."""

    def __init__(self, folder, pending=None):
        self.folder = Path(folder)
        self.texts = {}
        self.unreadable = {}  # file -> why; only files no activity writes
        if self.folder.is_dir():
            for path in sorted(self.folder.glob("*.sysml"), key=lambda p: p.name):
                self.texts[path.name] = read_text(path)
        for name, text in (pending or {}).items():
            if text is None:
                self.texts.pop(str(name), None)
            else:
                self.texts[str(name)] = text
        self._documents = {}

    def __contains__(self, name):
        return name in self.texts

    def document(self, name):
        """The file as a Document, or None when there is none. May raise."""
        if name not in self.texts:
            return None
        if name not in self._documents:
            self._documents[name] = parse(self.texts[name].replace("\r\n", "\n"), name)
        return self._documents[name]

    def documents(self):
        """[(file, Document)]. A file that cannot be split is in ``unreadable``."""
        found = []
        for name in sorted(self.texts):
            try:
                found.append((name, self.document(name)))
            except SysmlTextError as exc:
                self.unreadable[name] = str(exc)
        return found

    def definitions(self, what="part def"):
        """[(file, package, Statement)] of every definition of one kind."""
        found = []
        for name, document in self.documents():
            for package in document.packages():
                for child in nested(package):
                    if child.info.what == what and child.info.name:
                        found.append((name, child.parent.info.name, child))
        return found


def nested(package):
    """The members of a package and of the packages in it."""
    for child in package.children or []:
        yield child
        if child.info.keyword == "package":
            yield from nested(child)


# ----------------------------------------------------------------- merging

_BY_CONTENT = {"satisfy", "satisfy requirement", "dependency", "metadata", "connect"}
# Metadata an element has once, so the element it is about identifies it. A
# change goes into it in place, and what somebody added by hand stays.
_ONE_PER_ELEMENT = {"StakeholderReview"}


def key(statement):
    """What identifies a statement among its siblings."""
    info = statement.info
    if info.keyword in ("import", "doc"):
        return (info.keyword, info.name)
    if info.keyword == "requirement" and not info.is_def and info.short:
        return ("requirement", "<" + info.short + ">")
    if info.keyword == "comment" and info.name:
        return ("comment", info.name)
    if info.what == "metadata" and len(info.about) == 1 and info.types \
            and last(info.types[0]) in _ONE_PER_ELEMENT:
        return ("metadata", last(info.types[0]), last(info.about[0]))
    name = info.said_name
    if not info.keyword and name:
        owner = statement.parent
        in_enum = owner is not None and owner.tokens and owner.info.what == "enum def"
        return ("enum" if in_enum else "attribute", name)
    if name and info.keyword not in _BY_CONTENT:
        return (info.what, name)
    return (info.what or "text", content(statement))


def content(statement):
    """A statement and its body in one spelling, to compare two of them."""
    body = None
    if statement.children:
        body = tuple(content(child) for child in statement.children)
    return (statement.info.meaning() if statement.tokens else None, body)


class _Item:
    """A statement with the text around it.

    ``gap`` is the white space above it, with any comment set apart by an
    empty line. It stays in place when statements move. ``notes`` are the
    comment lines directly above the statement and go with it, like
    ``tail``, the rest of its last line.
    """

    def __init__(self, gap, notes, statement, source, tail, item_key):
        self.gap, self.notes, self.statement = gap, notes, statement
        self.source, self.tail, self.key = source, tail, item_key

    def block(self):
        return self.notes + self.source + self.tail


def _items(owner):
    """(the statements of a body as items, the text after the last one)."""
    if not owner.children:
        if owner.children is None:
            return [], ""
        return [], owner.text[owner.body_start:owner.body_end]
    text = owner.text
    items = []
    seen = {}
    position = owner.body_start
    for index, child in enumerate(owner.children):
        is_last = index + 1 == len(owner.children)
        limit = owner.body_end if is_last else owner.children[index + 1].start
        gap, notes = _split_lead(text[position:child.start])
        after = text[child.end:limit]
        if "\n" in after:
            tail = after[:after.find("\n")].rstrip()
        else:
            tail = after.rstrip() if is_last else ""
        item_key = key(child)
        count = seen.get(item_key, 0)
        seen[item_key] = count + 1
        items.append(_Item(gap, notes, child, text[child.start:child.end], tail,
                           item_key + (count,)))
        position = child.end + len(tail)
    return items, text[position:owner.body_end]


def _split_lead(before):
    """(gap, notes) of the text above a statement."""
    lines = before.split("\n")
    cut = len(lines) - 1
    while cut > 0 and lines[cut - 1].strip():
        cut -= 1
    cut = max(cut, 1)  # the first piece is the rest of the line above
    if "//" not in before or cut >= len(lines) - 1:
        return before, ""
    notes = "\n".join(lines[cut:])
    margin = re.match(r"[ \t]*", notes).group()
    return "\n".join(lines[:cut]) + "\n" + margin, notes[len(margin):]


class _Merge:
    """Carry the difference between two generated texts into a file."""

    def __init__(self, text, base, new, where):
        self.where = where
        self.text = text
        self.file = parse(text, where)
        self.base = parse(base, "the generated text")
        self.new = parse(new, "the generated text")
        self.notes = []
        self.removed = []

    def run(self):
        """The new text, or None when nothing changes."""
        if content(self.base) == content(self.new):
            return None
        for package in self.new.packages():
            if self.file.package(package.info.name) is None:
                raise SysmlTextError(
                    f"{self.where} has no package {package.info.name}, so this tool "
                    "cannot change it. Add the package or move the file away.")
        text, changed = self._body(self.file, self.base, self.new, "")
        if not changed:
            return None
        self._check_dangling(text)
        return text

    def _fail(self, statement, problem):
        raise SysmlTextError(f"{self.where} line {statement.line}: {problem}")

    # -- one body

    def _body(self, owner, base, new, indent):
        """(the new text between the braces, whether it changed)."""
        items, end = _items(owner)
        base_items, new_items = _items(base)[0], _items(new)[0]
        here = {item.key: item for item in items}
        was = {item.key: item for item in base_items}
        wanted = {item.key for item in new_items}
        changed = False

        for item in base_items:
            if item.key in wanted:
                continue
            info = item.statement.info
            if info.name and info.keyword not in ("import", "doc", "comment", "dependency"):
                self.removed.append(info.name)
            found = here.get(item.key)
            if found is not None:
                self._check_removable(found.statement, item.statement)
                self._remove(items, found)
                changed = True

        inserts = []
        for position, item in enumerate(new_items):
            found = here.get(item.key)
            if item.key in was:
                old = was[item.key].statement
                if found is None:
                    if content(old) != content(item.statement):
                        inserts.append(position)
                    continue
                source = self._change(found.statement, old, item.statement)
                if source is not None:
                    found.source = source
                    changed = True
            elif found is None:
                inserts.append(position)
            elif (item.statement.info.keyword != "import"
                  and content(found.statement) != content(item.statement)):
                self._fail(found.statement,
                           f"'{found.statement.info.label}' is already there in a form this "
                           "tool did not write. Rename or remove it, then try again.")

        changed = self._reorder(items, base_items, new_items) or changed
        for position in inserts:
            self._insert(items, new_items, position, owner, indent)
            changed = True
        if changed and owner.tokens and owner.info.keyword == "package":
            self._complete(items, new_items, owner, indent)
        text = "".join(item.gap + item.block() for item in items)
        if items and "\n" not in end and owner.tokens and any("\n" in i.gap for i in items):
            end = "\n" + indent
        return text + end, changed

    # -- removing

    def _check_removable(self, found, base):
        info, other = found.info, base.info
        known = {last(n) for n in other.supers + other.types}
        extra = [n for n in info.supers + info.types if last(n) not in known]
        if extra:
            self._fail(found, f"'{info.label}' also names {', '.join(extra)}, which was "
                              "written by hand. Take that out first, or remove the element "
                              "by hand.")
        was = {item.key: item.statement for item in _items(base)[0]}
        for item in _items(found)[0]:
            if item.key not in was:
                self._fail(item.statement,
                           f"'{info.label}' holds '{item.statement.info.label}', which was "
                           "written by hand and would be lost. Take it out first, or remove "
                           "the element by hand.")
            self._check_removable(item.statement, was[item.key])

    def _remove(self, items, item):
        for comment in re.findall(r"//[^\n]*", item.notes + item.tail):
            self.notes.append(f"The comment '{comment.strip()}' went with "
                              f"{item.statement.info.label} ({self.where}).")
        index = items.index(item)
        items.pop(index)
        if index < len(items):
            follower = items[index]
            if "//" in item.gap:
                follower.gap = item.gap.rstrip() + follower.gap
            elif index == 0 and "//" not in follower.gap:
                follower.gap = item.gap
        elif items and "//" in item.gap:
            items[-1].tail += item.gap.rstrip()

    # -- changing

    def _change(self, found, old, new):
        """The new text of one statement, or None when it stays as it is."""
        if content(old) == content(new):
            return None
        head = inner = None
        if old.info.meaning() != new.info.meaning():
            head = self._head(found, old.info, new.info)
        if content(old)[1] != content(new)[1] or (old.children and new.children):
            margin = _margin(self.text, found.start)
            if found.children is None:
                inner = self._first_body(found, old, new, margin)
            else:
                body, changed = self._body(found, old, new, margin)
                if changed:
                    inner = "{" + body + self.text[found.body_end:found.end]
        if head is None and inner is None:
            return None
        if head is None:
            head = self.text[found.start:found.head_end]
        if inner is None:
            inner = self.text[found.head_end:found.end]
        elif found.children is None:
            head = head.rstrip() + " "
        return head + inner

    def _first_body(self, found, old, new, margin):
        """A body for a declaration that ended with a semicolon, or None."""
        was = {item.key for item in _items(old)[0]}
        added = [item for item in _items(new)[0] if item.key not in was]
        if not added:
            return None
        inner = margin + self._step()
        lines = "".join("\n" + inner + _indented(item.statement, inner) for item in added)
        return "{" + lines + "\n" + margin + "}"

    def _step(self):
        """One level of indentation as the file writes it."""
        for owner in self.file.walk():
            if owner.tokens and owner.children:
                inner = _margin(self.text, owner.children[0].start)
                outer = _margin(self.text, owner.start)
                if len(inner) > len(outer) and inner.startswith(outer):
                    return inner[len(outer):]
        return "    "

    def _head(self, found, old, new):
        """The head of the file's statement with the change old -> new in it."""
        info = found.info
        source = self.text[found.start:found.head_end]
        edits = []

        def refuse():
            self._fail(found, f"'{info.label}' was written in a form this tool cannot change. "
                              "Change it by hand.")

        def put(field, text):
            if field not in info.spans:
                refuse()
            start, end = info.spans[field]
            edits.append((start - found.start, end - found.start, text))

        def new_source(field):
            return new.statement.text[slice(*new.spans[field])]

        fixed = ("prefixes", "keyword", "is_def", "redefines", "references", "about", "ends")
        if (any(getattr(old, name) != getattr(new, name) for name in fixed)
                or _words(old.rest) != _words(new.rest)
                or (old.value is None) != (new.value is None)):
            if info.meaning() != old.meaning():
                refuse()
            return new.statement.text[new.statement.start:new.statement.head_end]
        # A text or a value somebody changed by hand, and the list does not
        # know, stays. Reading the result back tells when that matters.
        if old.comment != new.comment and info.comment == old.comment:
            put("comment", f"/* {new.comment} */")
        for field in ("short", "name"):
            if getattr(old, field) != getattr(new, field):
                if getattr(info, field) != getattr(old, field):
                    refuse()
                put(field, new_source(field))
        if _words(old.value) != _words(new.value) and _words(info.value) == _words(old.value):
            put("value", new_source("value"))
        for field, sign in (("supers", ":>"), ("types", ":")):
            before = [last(n) for n in getattr(old, field)]
            after = [last(n) for n in getattr(new, field)]
            if before == after:
                continue
            names = [n for n in getattr(info, field)
                     if last(n) not in before or last(n) in after]
            names += [n for n in getattr(new, field) if last(n) not in [last(m) for m in names]]
            if not names:
                refuse()
            text = ", ".join(spell(n) for n in names)
            if field in info.spans:
                put(field, text)
            else:
                at = info.after_name - found.start
                edits.append((at, at, f" {sign} {text}"))
        for start, end, text in sorted(edits, reverse=True):
            source = source[:start] + text + source[end:]
        return source

    # -- order and new statements

    @staticmethod
    def _reorder(items, base_items, new_items):
        """Give the statements both texts have the new order, in their own places."""
        old_order = [item.key for item in base_items]
        new_order = [item.key for item in new_items]
        present = {item.key: item for item in items}
        both = set(old_order) & set(new_order) & set(present)
        if [k for k in old_order if k in both] == [k for k in new_order if k in both]:
            return False
        places = [n for n, item in enumerate(items) if item.key in both]
        gaps = [items[n].gap for n in places]
        moved = [present[k] for k in new_order if k in both]
        if [items[n] for n in places] == moved:
            return False
        for n, gap, item in zip(places, gaps, moved):
            items[n] = item
            item.gap = gap
        return True

    def _insert(self, items, new_items, position, owner, indent):
        item = new_items[position]
        margin = next((i.gap.rsplit("\n", 1)[1] for i in items if "\n" in i.gap), None)
        if margin is None:
            margin = indent + self._step() if owner.tokens else ""
        lines = min(item.gap.count("\n"), 2) or 1
        fresh = _Item("\n" * lines + margin, "", item.statement,
                      _indented(item.statement, margin), "", item.key)
        keys = [i.key for i in items]
        index = next((keys.index(b.key) + 1 for b in reversed(new_items[:position])
                      if b.key in keys), None)
        if index is None:
            index = next((keys.index(a.key) for a in new_items[position + 1:]
                          if a.key in keys), len(items))
        if index == 0 and items and "//" not in items[0].gap:
            # the first statement has no empty line above it; the next may
            fresh.gap, items[0].gap = items[0].gap or fresh.gap, "\n" + margin
        items.insert(index, fresh)
        if index + 1 < len(items):
            follower = items[index + 1]
            apart = next((n.gap.count("\n") > 1 for n in new_items[position + 1:position + 2]),
                         False)
            if apart and follower.gap.count("\n") == 1 and "//" not in follower.gap:
                follower.gap = "\n" + follower.gap

    def _complete(self, items, new_items, owner, indent):
        """Add an import or a definition the changed text uses and does not have."""
        again = True
        while again:
            again = False
            keys = {item.key for item in items}
            declared = {item.statement.info.name for item in items}
            used = {token.plain for item in items
                    for token in _tokens(item.source, self.where) if token.is_word}
            for position, item in enumerate(new_items):
                info = item.statement.info
                if item.key in keys or not (
                        info.keyword == "import"
                        or info.is_def and info.name in used and info.name not in declared):
                    continue
                self._insert(items, new_items, position, owner, indent)
                again = True
                break

    def _check_dangling(self, text):
        """Refuse when a name that goes is still used in this file."""
        if not self.removed:
            return
        document = parse(text, self.where)
        declared = {s.info.name for s in document.walk() if s.tokens}
        gone = {name for name in self.removed if name not in declared}
        for statement in document.walk():
            for token in statement.tokens:
                if token.is_word and token.plain in gone:
                    raise SysmlTextError(
                        f"{self.where}: '{_short(text, statement.tokens)}' was written by "
                        f"hand and uses {token.plain}, which this change removes. Change "
                        "that statement first.")


def spell(path):
    """A qualified name or a path with quotes where a part needs them.

    A subsystem Filter has the usage `filter`, which is a reserved word:
    ``part 'filter' : Filter;``.
    """
    return "".join(
        part if part in ("::", ".", "") or (
            re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", part) and part not in RESERVED)
        else "'" + part.replace("\\", "\\\\").replace("'", "\\'") + "'"
        for part in re.split(r"(::|\.)", path))


def _margin(text, offset):
    start = text.rfind("\n", 0, offset) + 1
    return re.match(r"[ \t]*", text[start:offset]).group()


def _indented(statement, margin):
    """The text of a generated statement at another indentation."""
    own = _margin(statement.text, statement.start)
    first, *lines = statement.text[statement.start:statement.end].split("\n")
    moved = [margin + (line[len(own):] if line.startswith(own) else line.lstrip())
             if line.strip() else "" for line in lines]
    return "\n".join([first, *moved])


GENERATED = "// Generated from process/"


def is_generated(text):
    """True for a file written from a register, before spec 0113."""
    return (text or "").lstrip("\ufeff \t\r\n").startswith(GENERATED)


def header(text):
    """The comment lines a file starts with."""
    return re.match(r"(?:[ \t]*//[^\n]*\n)*", text).group()


def merge(text, base, new, where, keep_header=False):
    """(text, notes): ``text`` with the difference between ``base`` and ``new``.

    ``text`` is None or empty when there is no file yet: the result is
    ``new``. A header that says the file is generated is replaced by the one
    of ``new``, unless ``keep_header``. Without a difference the same text comes back.
    """
    if text is None or not text.strip():
        return new, []
    plain = text.replace("\r\n", "\n")
    work = _Merge(plain, base, new, where)
    result = work.run()
    if result is None:
        result = plain
    if is_generated(result) and not keep_header:
        result = header(new) + result[len(header(result)):]
    if result == plain:
        return text, work.notes
    return (result.replace("\n", "\r\n") if "\r\n" in text else result), work.notes


# ------------------------------------------------------------------- files

def read_text(path):
    """A file with its line ends as they are."""
    with Path(path).open("r", encoding="utf-8", newline="") as handle:
        return handle.read()


def write_text(path, text):
    """Write a file. The line ends of the file stay, and equal text is not written.

    Returns whether the file changed.
    """
    path = Path(path)
    if not text.endswith("\n"):
        text += "\n"
    text = text.replace("\r\n", "\n")
    if path.is_file():
        try:
            current = read_text(path)
        except (OSError, UnicodeDecodeError):
            current = ""
        if current.replace("\r\n", "\n") == text:
            return False
        if "\r\n" in current:
            text = text.replace("\n", "\r\n")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write(text)
    return True
