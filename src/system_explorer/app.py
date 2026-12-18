"""System Explorer — interactive SysML v2 model viewer with manual placement.

Takes a folder as input: every .sysml file directly inside it (not
recursive) is parsed and merged into one model, so cross-file references
(e.g. satisfy) resolve. Serves the model in the browser as one or more
user-created Views (SysML v2's term for a curated presentation of model
content) — each View is its own file in <folder>/views/, holding the
element positions, pan/zoom, and filters for that View. Global state
(documentation links, the element tree panel, the active View) lives in
a single layout.json in that same folder.

Usage (after `pip install -e .` in this repo, or the git URL in README.md):
    system-explorer <folder> [--port 8199] [--no-open]
    system-explorer <folder> --check   # validate only, nonzero on warnings
    system-explorer <folder> --print   # dump parsed JSON
    system-explorer --version          # print the version

Without installing, from a checkout of this repo:
    python -m system_explorer <folder>   # run from src/
"""

import argparse
import base64
import binascii
import copy
import hashlib
import hmac
import json
import mimetypes
import os
import re
import sys
import threading
import time
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from .background_check import BackgroundChecker
from .edit_lease import leases as edit_leases, model_revision
from .projects import (
    EXAMPLE_ID,
    ProjectLibrary,
    ProjectNameError,
    bundled_examples,
    example_binding,
    example_by_id,
    project_cookie_header,
    read_project_cookie,
)
from .request_guard import BadRequestBody, local_refusal, read_json_body
from . import local_git, overview, review, system_element, traceability
from . import names as naming
from . import team_records
from .version import __version__

# Assistant imports are done on-demand to avoid circular dependencies

# ----------------------------------------------------------------------
# Parsing
# ----------------------------------------------------------------------


def _extract_docs(text, docs):
    """Replace `doc /* ... */` blocks with `doc §N§;` markers.

    A doc may have a name, `doc Purpose /* ... */` (spec 0113). The marker
    keeps it: `doc Purpose §N§;`.
    """

    def repl(m):
        body = re.sub(r"\s+", " ", m.group(2)).strip()
        docs.append(body)
        name = f" {m.group(1)}" if m.group(1) else ""
        # trailing newlines keep line numbers stable for brace warnings
        return f"doc{name} §{len(docs) - 1}§;" + "\n" * m.group(0).count("\n")

    return re.sub(r"\bdoc(?:\s+(?!locale\b)(\w+|'[^'\n]+'))?(?:\s+locale\s+\"[^\"]*\")?"
                  r"\s*/\*(.*?)\*/", repl, text, flags=re.S)


# `comment Name about Target /* body */` — the body would otherwise be
# stripped with every other block comment. Spec 0098 keeps a deferred
# need's reason this way. The name and `about` are optional, and `about`
# may name several elements.
_TARGET = r"(?:'[^']+'|[A-Za-z_][\w:.]*)"
_ABOUT_COMMENT = re.compile(
    r"\bcomment(?:\s+(?!about\b|locale\b)(\w+|'[^'\n]+'))?"
    rf"(?:\s+about\s+({_TARGET}(?:\s*,\s*{_TARGET})*))?"
    r"(?:\s+locale\s+\"[^\"]*\")?\s*/\*(.*?)\*/",
    re.S,
)
# A double-quoted string, with backslash escapes. Hidden from the block
# scanner so a `;`, `{`, or `}` inside an attribute value stays part of
# the value (the quoted case of BUG-002).
_QUOTED_STRING = re.compile(r'"((?:\\.|[^"\\])*)"', re.S)


def _extract_about_comments(text, bodies):
    """Replace `comment Name about Target /* body */` with a statement.

    The body is kept in `bodies` and the statement points at it with
    `§N§`, the same trick `_extract_docs` uses, so `_strip_comments`
    does not drop the reason. A comment about nothing is about the element
    around it and leaves no statement.
    """

    def repl(match):
        # trailing newlines keep later line numbers right (spec 0102)
        newlines = "\n" * match.group(0).count("\n")
        if not match.group(2):
            return newlines
        bodies.append(re.sub(r"\s+", " ", match.group(3)).strip())
        return "".join(
            f"comment {(match.group(1) or 'note')} about {target} §{len(bodies) - 1}§;"
            for target in re.findall(_TARGET, match.group(2))
        ) + newlines

    return _ABOUT_COMMENT.sub(repl, text)


def _protect_strings(text, strings):
    """Replace each double-quoted string with a placeholder of the same role."""

    def repl(match):
        strings.append(match.group(1))
        # The string's newlines stay inside the placeholder, so the block
        # scanner still counts them (spec 0102). Restoring drops them.
        newlines = "\n" * match.group(1).count("\n")
        return f'"§{len(strings) - 1}§{newlines}"'

    return _QUOTED_STRING.sub(repl, text)


def _restore_strings(text, strings):
    def repl(match):
        index = int(match.group(1))
        if index >= len(strings):
            return match.group(0)
        return '"' + strings[index] + '"'

    return re.sub(r'"§(\d+)§\n*"', repl, text)


def _restore_tree(blocks, strings):
    if not strings:
        return
    for block in blocks or []:
        block["header"] = _restore_strings(block.get("header") or "", strings)
        if block.get("children"):
            _restore_tree(block["children"], strings)


_COMMENT = re.compile(
    r"\"(?:\\.|[^\"\\])*\"|(language\s+\"[^\"]*\"\s*)?/\*.*?\*/|//[^\n]*", re.S)


def _strip_comments(text):
    """``text`` without comments. A `//` inside a string is not one.

    Newlines inside block comments are kept, so a warning names the line of
    the original source. The body of a `language "x" /* ... */` text ends
    that statement (spec 0119), or the next one would be read as part of it.
    """

    def repl(match):
        found = match.group(0)
        if found.startswith('"'):
            return found
        newlines = "\n" * found.count("\n")
        return match.group(1) + ";" + newlines if match.group(1) else newlines

    return _COMMENT.sub(repl, text)


def _deferred_reason(body):
    """The reason from a comment body `Deferred: …`, or None."""
    text = (body or "").strip()
    if not text.lower().startswith("deferred:"):
        return None
    reason = text.split(":", 1)[1].strip()
    return reason or None


def _parse_blocks(text, warn=None):
    """Split source into a tree of {header, children, line} blocks.

    `line` is the source line the statement starts on (spec 0102), so a
    warning about one statement can name it. `open` marks a statement that a
    `}` ended instead of a `;`. A `;` that ends nothing is a block of its own,
    `stray`, and so is text that nothing ends, `unfinished` (spec 0120).
    """
    root = []
    stack = [root]
    buf = []
    line = 1
    start = None

    def add(children=None, **more):
        nonlocal buf, start
        header = "".join(buf).strip()
        if header or children is not None or more.get("stray"):
            stack[-1].append({"header": header, "children": children,
                              "line": start or line, **more})
        buf = []
        start = None

    for ch in text:
        if ch == "\n":
            line += 1
        if ch == "{":
            add(children=[])
            stack.append(stack[-1][-1]["children"])
        elif ch == "}":
            if "".join(buf).strip():
                add(open=True)
            if len(stack) > 1:
                stack.pop()
            elif warn:
                warn(f"unbalanced braces: unexpected '}}' at line {line}")
            buf = []
            start = None
        elif ch == ";":
            if "".join(buf).strip():
                add()
            else:
                add(stray=True)
        else:
            if start is None and not ch.isspace():
                start = line
            buf.append(ch)
    if "".join(buf).strip():
        add(unfinished=True)
    if len(stack) > 1 and warn:
        warn(f"unbalanced braces: {len(stack) - 1} unclosed '{{' at end of file")
    return root


# A name in quotes that is one word is the same name without them, so it is
# read that way (spec 0120). The words that give a statement its form stay
# quoted.
_QUOTED_WORD = re.compile(r"'(\w+)'")
_FORM_WORDS = frozenset("""
    about accept by connect def else first from if specializes
    redefines subsets then to
""".split())


def _read_names(blocks):
    """Keep each head as written in `said`, and take the quotes off in `header`."""
    for block in blocks or []:
        header = block.get("header") or ""
        block["said"] = header
        if "'" in header:
            block["header"] = _QUOTED_WORD.sub(
                lambda m: m.group(0) if m.group(1) in _FORM_WORDS else m.group(1), header)
        _read_names(block.get("children"))


class _Report:
    """Where the parser says what it found in one file.

    Called with a text, it adds a validation warning. `skip` adds a statement
    that no view shows to the model's `skipped` list (spec 0119). That list is
    apart from the warnings: such a statement can be correct.
    """

    def __init__(self, model, label):
        self._model = model
        self._label = label
        self.unread = set()  # id() of the blocks the parser did not read

    def __call__(self, message):
        self._model.warnings.append(
            f"{self._label}: {message}" if self._label else message)

    def skip(self, block):
        if id(block) in self.unread:
            return
        self.unread.add(id(block))
        said = block.get("said") or block.get("header") or ""
        self._model.skipped.append({
            "file": self._label or "",
            "line": block.get("line") or 0,
            "word": (said.split(None, 1) or [""])[0],
            "text": _snippet(said),
        })


# Valid SysML v2 / KerML statement keywords, including ones the parser does
# not render (constraints, states, calcs, ...). A skipped statement starting
# with one of these is legitimate model content and stays silent; anything
# else is reported as an unrecognized statement — in a pragmatic regex
# parser that's the closest thing to a syntax check, and it catches keyword
# typos like `atribute`.
KNOWN_KEYWORDS = frozenset("""
    abstract about accept action actor after alias all allocate allocation
    analysis and as assert assign assume at attribute bind binding by calc
    comment concern connect connection constraint decide def default
    dependency derived do doc else end entry enum event exhibit exit expose
    filter first flow for fork frame from if implies import in include
    individual inout interface istype item join language locale loop merge
    message metadata nonunique not objective occurrence of or ordered out
    package parallel part perform port private protected public readonly
    redefines ref references render rendering rep require requirement return
    satisfy send snapshot specializes stakeholder standard state subject
    subsets succession terminate then timeslice to transition until use
    variant variation verification verify via view viewpoint when while xor
""".split())


def _snippet(header, n=60):
    header = re.sub(r"\s+", " ", header)
    return header if len(header) <= n else header[:n] + "…"


# The enumerations and the metadata the Activity tools define (spec 0113).
# The values in use are on the labels, and the metadata in use is on the Life
# cycle view and under the requirements table (team_records.py, spec 0122),
# so the definitions do not count as left out (spec 0119). One a team writes
# does.
_TOOL_DEFS = frozenset({
    "StakeRelation", "FlowDirection", "InterfaceKind", "DeferredStep", "DeferredConstraint",
    *team_records.FIELDS})
# In use and on no view: the assistant reports them.
_TOOL_RECORDS = frozenset({"DeferredStep", "DeferredConstraint"})
_RE_NO_CONTENT = re.compile(
    r"^(?:(?:(?:private|public|protected)\s+)?import\b.*"
    r"|(?:doc|comment)\b.*§\d+§)$", re.S)
_RE_TOOL_DEF = re.compile(r"^(?:enum|metadata)\s+def\s+(\w+)\b")
_RE_TOOL_RECORD = re.compile(r"^@\s*(\w+)\b")


def _leave_out(block, warn):
    """Report a statement the parser does not read.

    Nothing disappears without a message: it goes on the `skipped` list
    unless it is no model content. One whose first word is no SysML keyword
    is likely a typo or malformed syntax, so that is a warning too.
    """
    if block.get("stray"):
        return
    header = block["header"]
    defined, record = _RE_TOOL_DEF.match(header), _RE_TOOL_RECORD.match(header)
    if (_RE_NO_CONTENT.match(header) or (defined and defined.group(1) in _TOOL_DEFS)
            or (record and record.group(1) in _TOOL_RECORDS)):
        warn.unread.add(id(block))
        return
    warn.skip(block)
    token = (header.split(None, 1) or [""])[0]
    if not token.startswith(("@", "#")) and token.lower() not in KNOWN_KEYWORDS:
        warn(f"unrecognized statement skipped: '{_snippet(header)}'")


def _leave_out_rest(block, warn, *patterns):
    """Report the statements in a body that match none of ``patterns``."""
    for child in block.get("children") or []:
        if not any(pattern.match(child["header"]) for pattern in patterns):
            _leave_out(child, warn)


# Spellings the explorer still reads but the official pilot parser rejects
# (spec 0102). Each one warns with the standard spelling to use instead.
# The older `perform action` swimlane block is not here: the pilot parser
# accepts it. `assistant.tools` finds these warnings by DIALECT_MARK.
DIALECT_MARK = "is not standard SysML v2"


# The checks are in spelling.py (spec 0120).

RE_PACKAGE = re.compile(
    r"^(?:(?:standard\s+)?library\s+)?package\s+(?:<'?([^'>]*)'?>\s*)?('[^']+'|\w+)$")
RE_PART_DEF = re.compile(
    r"^(abstract\s+)?(part|requirement|verification|item|action|port|actor|use\s+case)\s+def\s+"
    r"(?:<'?([^'>]*)'?>\s*)?(\w+)"
    r"(?:\s*(?::>|\bspecializes\b)\s*(.+))?$"
)
# A usage may have more than one type, `part surgeon : Surgeon, Person;`.
# The first one is what it is; _more_types reads the others (spec 0113).
RE_USAGE = re.compile(
    r"^(part|requirement|item|action|port)\s+(:>>\s*|redefines\s+)?(?:<'?([^'>]*)'?>\s*)?(\w+)"
    r"(?:\s*:\s*([\w][\w:]*)(?:\s*,\s*[\w][\w:]*)*)?"
    r"(?:\s*(\[[^\]]+\]))?$"
)
RE_ATTR = re.compile(
    r"^attribute\s+(:>>\s*|redefines\s+)?(\w+)"
    r"(?:\s*:\s*([\w][\w:]*))?"
    r"(?:\s+default\s+(.+?)|\s*=\s*(.+?))?$"
)
RE_DOC = re.compile(r"^doc\s+§(\d+)§$")
RE_NAMED_DOC = re.compile(r"^doc\s+(\w+|'[^']+')\s+§(\d+)§$")
# The statement `_extract_about_comments` leaves behind.
RE_ABOUT_COMMENT = re.compile(
    r"^comment\s+(\w+|'[^']+')\s+about\s+(?:'([^']+)'|([A-Za-z_][\w:.]*))\s+§(\d+)§$"
)
# A reference may be plain (REQ-123), quoted ('REQ-123') or qualified
# (Reqs::'REQ-123'). The quoted form is the standard spelling for a name with
# a hyphen, and the only one the official SysML v2 parser accepts. A plain one
# is still read, and warns (specs 0102 and 0116).
_SEGMENT = r"(?:'[^']+'|[\w.\-]+)"
_REF = rf"({_SEGMENT}(?:::{_SEGMENT})*)"
# `satisfy requirement : X` satisfies a requirement definition.
RE_SATISFY = re.compile(
    rf"^satisfy\s+(?:requirement\s*(?::\s*|\s))?{_REF}(?:\s+by\s+.+)?$"
)
# same reference spelling as satisfy; lives in an `objective { }` on a
# verification def (SysML v2), and is also accepted as a direct statement
RE_VERIFY = re.compile(
    rf"^verify\s+(?:requirement\s*(?::\s*|\s))?{_REF}(?:\s+by\s+.+)?$"
)
# stakeholder feature on a requirement (standard SysML v2): who stated it.
# One edge per (owner, type); a second role of the same type is the same link.
RE_STAKEHOLDER = re.compile(
    r"^stakeholder\s+(\w+)\s*:\s*([\w][\w:]*)\s*$"
)
# derivation dependency (standard SysML v2), one statement:
#   #derivation dependency deriveHeat from 'REQ-1' to 'NEED-1';
# `from` is the derived element, `to` is the source it is derived from.
RE_DERIVE = re.compile(
    r"^#derivation\s+dependency\s+(?:\w+\s+)?"
    rf"from\s+{_REF}\s+to\s+{_REF}$"
)
# Book form (SysML v2): a connection with two metadata ends.
#   #derivation connection {
#       end #original ::> need;
#       end #derive ::> req;
#   }
# `#original` is the source. `#derive` is the derived element.
RE_DERIVATION_CONNECTION = re.compile(r"^#derivation\s+connection(?:\s+\w+)?$")
RE_CONNECTION_END = re.compile(
    rf"^end\s+#?(original|derive)\s+::>\s+{_REF}$"
)
# `#refinement dependency` and `#trace dependency`, same from/to direction
# as a derivation dependency: `from` is the client, `to` is the supplier.
RE_BOOK_DEPENDENCY = re.compile(
    r"^#(refinement|trace)\s+dependency\s+(?:\w+\s+)?"
    rf"from\s+{_REF}\s+to\s+{_REF}$"
)
# connection statement forms (endpoints may be dotted part paths):
#   connect a.b to c.d                              (standard SysML v2)
#   connection name : a.b to c.d                    (shorthand, see examples)
#   connection name [: Type] connect a.b to c.d     (standard SysML v2)
RE_CONNECT = re.compile(r"^connect\s+([\w.]+)\s+to\s+([\w.]+)$")
RE_CONNECTION = re.compile(
    r"^connection\s+(\w+)"
    r"(?:\s*:\s*([\w.]+)\s+to\s+([\w.]+)"
    r"|(?:\s*:\s*[\w:]+)?\s+connect\s+([\w.]+)\s+to\s+([\w.]+))$"
)

# Activity diagrams. Two spellings are read.
#
# Standard SysML v2 (what the editor writes): actions, `first`/`then`
# successions, `decide`/`merge`/`fork`/`join`, and `flow <pin> to <pin>`
# live in a use case def or an action def. A lane is an actor (or part)
# whose body says `perform <action>;`. There is no `activity` keyword and
# `perform <action> by <part>` is not valid SysML v2.
#
# Older models use `perform action <name> { ... }` plus
# `perform <activity>.<action>;` on a part, actor, or subject. Still read
# so those diagrams keep working, with no warning: the official pilot
# parser accepts both (spec 0102). The editor writes the form above. See
# specs/0002-activity-diagram.md.
_NAME = r"(?:'([^']*)'|([A-Za-z_]\w*))"
_STEP = r"(?:'[^']+'|[A-Za-z_]\w*)"
RE_PERFORM_ACTION = re.compile(r"^perform\s+action\s+(\w+)$")
RE_PERFORM_LANE = re.compile(r"^perform\s+(\w+)\.(\w+)$")
RE_PERFORM_LOCAL = re.compile(rf"^perform\s+{_NAME}$")
RE_ACTION_USAGE = re.compile(
    rf"^action\s+(?!def\b){_NAME}(?:\s*:\s*([\w][\w:]*))?$"
)
RE_FIRST_THEN = re.compile(rf"^first\s+{_NAME}\s+then\s+{_NAME}$")
RE_CONTROL = re.compile(rf"^(fork|join|decide|merge)(?:\s+{_NAME})?$")
RE_THEN_CONTROL = re.compile(
    rf"^then\s+(fork|join|decide|merge)(?:\s+{_NAME})?$"
)
RE_FLOW = re.compile(
    rf"^flow\s+(?:from\s+)?({_STEP}(?:\.{_STEP})*)\s+to\s+({_STEP}(?:\.{_STEP})*)$"
)
# actor / subject / `ref part` usages — swimlane roles only; not treated as
# nested parts / composition. `ref part` (SysML v2 reference usage) names an
# instance that some other element composes, so it must not add a second node
# for the same thing.
RE_REFERENCE_USAGE = re.compile(
    r"^(actor|subject|ref\s+part)\s+(?:<'?([^'>]*)'?>\s*)?(\w+)"
    r"(?:\s*:\s*([\w][\w:]*))?"
    r"(?:\s*(\[[^\]]+\]))?$"
)
RE_FIRST = re.compile(rf"^first\s+{_NAME}$")
RE_THEN = re.compile(rf"^then\s+{_NAME}$")
# conditional successions after a decide node (SysML v2):
#   if <guard> then <target>;
#   else <target>;
RE_IF_THEN = re.compile(rf"^if\s+(.+?)\s+then\s+{_NAME}$")
RE_ELSE = re.compile(rf"^else\s+{_NAME}$")
# Package-level `use case Name { ... }` (no `def`), as in the Masterclass
# infusion pump. A typed usage (`use case role : Type`) is left unread.
RE_USE_CASE_USAGE = re.compile(r"^use\s+case\s+(?!def\b)(\w+)$")
# `in orderedDose : Real;` on a use case. Not an attribute redefinition.
RE_DIRECTED_ATTR = re.compile(
    r"^(in|out|inout)\s+(?:attribute\s+)?(\w+)\s*:\s*([\w][\w:]*)$"
)
RE_STATE = re.compile(r"^state\s+(\w+)$")
RE_ENTRY_ACTION = re.compile(r"^entry\s+action\s+(\w+)$")
# `transition Infusing accept evLowPower then LowPowerHandling;`
# `transition Actions::Action::start then Infusing;`
RE_TRANSITION = re.compile(
    r"^transition\s+(?:([\w:]+)\s+)?(?:accept\s+(\w+)\s+)?then\s+([\w:]+)$"
)

# Hosted locks. A project is locked when PROJECT_PASSWORD_<ID> is set.
# <ID> is the project id in uppercase with "-" replaced by "_".
# Example: project id "ward-cooling" reads PROJECT_PASSWORD_WARD_COOLING.
# Unset or blank means that project is not locked. The value is never logged.


def password_env_name(project_id):
    """Environment variable that locks ``project_id``, or None."""
    if not isinstance(project_id, str) or not project_id:
        return None
    if not RE_PROJECT_ID.match(project_id):
        return None
    return "PROJECT_PASSWORD_" + project_id.upper().replace("-", "_")


def project_password(project_id):
    """Password for one hosted project, or '' when that lock is off."""
    env = password_env_name(project_id)
    if not env:
        return ""
    return (os.environ.get(env) or "").strip()


def passwords_match(got, expected):
    """True when ``got`` is ``expected``.

    Both sides are hashed first, so the compare is always 32 bytes and
    does not depend on the length of either password.
    """
    if not isinstance(got, str):
        got = ""
    if not isinstance(expected, str):
        expected = ""
    actual = hashlib.sha256(got.encode("utf-8")).digest()
    wanted = hashlib.sha256(expected.encode("utf-8")).digest()
    return hmac.compare_digest(actual, wanted)


def _name_at(groups, index):
    """A name written as `'Prepare OR'` or `prepareOR` occupies two groups."""
    quoted, bare = groups[index], groups[index + 1]
    return quoted if quoted is not None else bare


def _step_head(path):
    """First segment of `action.pin` or `'Prepare OR'.payload`."""
    if path.startswith("'"):
        return path[1:path.index("'", 1)]
    return path.split(".", 1)[0]


def _step_tail(path):
    if path.startswith("'"):
        rest = path[path.index("'", 1) + 1:]
        return rest[1:] if rest.startswith(".") else rest
    return path.split(".", 1)[1] if "." in path else path


def _is_behavior_header(header):
    """A statement that belongs to an action flow, not to the block structure."""
    return bool(
        RE_ACTION_USAGE.match(header)
        or RE_FIRST_THEN.match(header)
        or RE_FIRST.match(header)
        or RE_THEN_CONTROL.match(header)
        or RE_THEN.match(header)
        or RE_CONTROL.match(header)
        or RE_IF_THEN.match(header)
        or RE_ELSE.match(header)
        or RE_FLOW.match(header)
    )


def _plain(ref):
    """A reference without its quotes: Reqs::'REQ-1' -> Reqs::REQ-1."""
    return re.sub(r"'([^']*)'", r"\1", ref)


def _match_connection(header):
    """Return (name, from, to) for any supported connection syntax, or None."""
    m = RE_CONNECT.match(header)
    if m:
        return "", m.group(1), m.group(2)
    m = RE_CONNECTION.match(header)
    if m:
        name, a1, b1, a2, b2 = m.groups()
        return name, a1 or a2, b1 or b2
    return None


class Model:
    def __init__(self):
        self.packages = []  # top-level package names, in file order
        self.nodes = []  # {id, name, kind, ...}
        self.edges = []  # {kind, from, to, label}
        self.connections = []  # {owner_id, name, from, to}
        self.activities = []  # {owner, name, actions, decisions, flow, edges, lanes}
        self.docs = []
        self.records = team_records.Records()  # results of two methods (spec 0122)
        self.about_bodies = []  # bodies of `comment Name about Target`
        self.about_comments = []  # (target name, index into about_bodies)
        self.warnings = []  # human-readable validation messages
        self.skipped = []  # {file, line, word, text}: statements no view shows
        self._by_name = {}  # simple name -> [ids], in parse order
        self._by_short = {}  # short name -> [ids], in parse order
        self._ids = set()

    def add_node(self, node, warn=None, index=True):
        """`index=False` registers the node (so its full id resolves and it
        renders) without putting its simple name in the lookup registries —
        used for usage nodes, whose role names are local to their owner and
        would otherwise collide across defs (`controller`, `pump`, …)."""
        if node["id"] in self._ids and warn:
            warn(f"duplicate element '{node['id']}'")
        self._ids.add(node["id"])
        self.nodes.append(node)
        if not index:
            return
        ids = self._by_name.setdefault(node["name"], [])
        if node["id"] not in ids:
            ids.append(node["id"])
        if node.get("shortName"):
            ids = self._by_short.setdefault(node["shortName"], [])
            if node["id"] not in ids:
                ids.append(node["id"])

    def resolve(self, name):
        """Map a (possibly qualified) type or short name to a node id. A
        fully qualified name must match an id exactly; otherwise the last
        segment is looked up and the first definition wins (ambiguous names
        get a model-level warning, see parse_models)."""
        if name in self._ids:
            return name
        simple = name.split("::")[-1]
        ids = self._by_name.get(simple) or self._by_short.get(simple)
        return ids[0] if ids else None


def _same_sentence(left, right):
    """True when two texts are the same sentence, ignoring space and a final stop."""
    def norm(text):
        return " ".join(str(text or "").split()).strip("\"'").rstrip(".").lower()
    return bool(norm(left)) and norm(left) == norm(right)


def _drop_repeated_doc(node):
    """Hide an attribute that only repeats the element's doc.

    A need written with both a doc and `statement` of the same text would
    otherwise be drawn twice. A statement that differs (the stakeholder's
    own words) stays.
    """
    doc = node.get("doc") or ""
    if not str(doc).strip():
        return
    kept = []
    for line in node.get("attributes") or []:
        value = ""
        match = re.search(r'=\s*"(.*)"\s*$', line) or re.search(r"=\s*'(.*)'\s*$", line)
        if match:
            value = match.group(1)
        if value and _same_sentence(value, doc):
            continue
        kept.append(line)
    node["attributes"] = kept


def _attr_line(m):
    redef, name, typ, default, value = m.groups()
    line = name
    if typ:
        line += f" : {typ}"
    if default:
        line += f" = {default.strip()}"
    if value:
        line += f" = {value.strip()}"
    return line


def _add_stakeholder_edge(model, owner_id, role, type_name):
    for edge in model.edges:
        if (edge.get("kind") == "stakeholder" and edge.get("from") == owner_id
                and edge.get("to_name") == type_name):
            return
    model.edges.append({
        "kind": "stakeholder",
        "from": owner_id,
        "to_name": type_name,
        "label": role,
    })


def _collect_doc(children, model):
    for child in children or []:
        m = RE_DOC.match(child["header"])
        if m:
            return model.docs[int(m.group(1))]
    return None


def _add_named_docs(node, children, model):
    """`doc Purpose /* ... */` as node["namedDocs"], when there is one."""
    found = []
    for child in children or []:
        m = RE_NAMED_DOC.match(child["header"])
        if m:
            found.append({"name": m.group(1).strip("'"), "text": model.docs[int(m.group(2))]})
    if found:
        node["namedDocs"] = found


def _more_types(header):
    """The types of `part surgeon : Surgeon, Person` after the first."""
    _, _, types = header.partition(":" if ":>>" not in header else " :")
    return [name.strip() for name in re.sub(r"\[[^\]]*\]", "", types).split(",")[1:]
            if name.strip()]


# How the diagram shows what an attribute of a connection says (spec 0113)
_FLOW_WORDS = {"intoSystem": "in", "outOfSystem": "out", "bothWays": "both"}


def _connection_tags(children):
    """What passes and which way: the attributes direction, kind and incidental."""
    said = {}
    for child in children or []:
        m = RE_ATTR.match(child["header"])
        if m:
            value = (m.group(4) or m.group(5) or "").strip()
            said[m.group(2)] = value.split("::")[-1]
    tags = [_FLOW_WORDS.get(said.get("direction"), ""), said.get("kind", ""),
            "incidental" if said.get("incidental") == "true" else ""]
    return [tag for tag in tags if re.fullmatch(r"\w+", tag)]


def _lane_of(header):
    """(role, type) of a usage that can be a lane, or None."""
    asu = RE_REFERENCE_USAGE.match(header)
    if asu:
        return asu.group(3), asu.group(4) or ""
    um = RE_USAGE.match(header)
    if um and um.group(1) == "part":
        return um.group(4), um.group(5) or ""
    return None


def _lanes_in(children):
    """The lanes in an action body, and the steps each performs."""
    lanes = []
    for sub in children or []:
        lane = _lane_of(sub["header"])
        if not lane:
            continue
        role, typ = lane
        found = False
        for inner in sub["children"] or []:
            pm = RE_PERFORM_LOCAL.match(inner["header"])
            if not pm:
                continue
            lanes.append({
                "role": role, "type": typ,
                "action": pm.group(1) or pm.group(2),
            })
            found = True
        if not found and role:
            lanes.append({"role": role, "type": typ, "action": ""})
    return lanes


def _read_behavior(name, children, model, warn, lanes=False):
    """Read an action body: actions, successions, control nodes, item flows.

    Item flows are still read so an edit keeps them, but the viewer does not
    draw them (spec 0031), so they and their pins are reported as left out.
    ``lanes`` says that the caller reads the parts in this body as lanes.

    `then` right after an action declaration leaves that action (standard
    shorthand). Consecutive `then`s after a fork all leave the fork, which
    is how the language writes a parallel split. `if` / `else` leave the
    most recent `decide`: one just declared (the standard place for its
    guards, spec 0105) or one a succession just led to. A bare `else` is
    the "no" branch."""
    actions = []
    decisions, forks, joins, merges = [], [], [], []
    flow = []
    edges = []
    flows = []
    subs = []
    seen = set()
    control_kind = {}
    attributes = []
    guards = " "

    def add_node(n):
        if n not in seen:
            seen.add(n)
            flow.append(n)

    def add_edge(frm, to, label=""):
        add_node(frm)
        add_node(to)
        edges.append({"from": frm, "to": to, "label": label})

    def declare(kind, explicit):
        if explicit:
            cname = explicit
        elif kind not in control_kind:
            cname = kind
        else:
            n = 2
            while f"{kind}{n}" in control_kind:
                n += 1
            cname = f"{kind}{n}"
        control_kind[cname] = kind
        add_node(cname)
        bucket = {"fork": forks, "join": joins,
                  "decide": decisions, "merge": merges}[kind]
        if cname not in bucket:
            bucket.append(cname)
        return cname

    last_chain = None
    last_action = None
    current_decide = None
    prev_kind = None
    fork_fanout = None

    def note_target(target):
        nonlocal current_decide, fork_fanout
        kind = control_kind.get(target)
        if kind == "decide" or target == "decide":
            current_decide = target
            if target not in decisions:
                decisions.append(target)
        if kind == "fork":
            fork_fanout = target
        else:
            fork_fanout = None

    def link_then(target):
        nonlocal last_chain, last_action, prev_kind, current_decide
        if fork_fanout and prev_kind == "chain":
            # Every `then` written under a fork leaves the fork, until the
            # next action or `first`. The source does not advance.
            add_edge(fork_fanout, target)
            last_action = None
            prev_kind = "chain"
            if control_kind.get(target) == "decide" or target == "decide":
                current_decide = target
            return
        if prev_kind == "action" and last_action:
            add_edge(last_action, target)
        elif last_chain is not None:
            add_edge(last_chain, target)
        else:
            add_node(target)
        last_chain = target
        last_action = None
        prev_kind = "chain"
        note_target(target)

    for child in children or []:
        header = child["header"]
        ft = RE_FIRST_THEN.match(header)
        if ft:
            src = _name_at(ft.groups(), 0)
            dst = _name_at(ft.groups(), 2)
            add_edge(src, dst)
            last_chain = dst
            last_action = None
            prev_kind = "chain"
            fork_fanout = None
            note_target(dst)
            continue
        fm = RE_FIRST.match(header)
        if fm:
            last_chain = _name_at(fm.groups(), 0)
            add_node(last_chain)
            last_action = None
            prev_kind = "chain"
            fork_fanout = None
            continue
        im = RE_IF_THEN.match(header)
        if im:
            guard = im.group(1).strip()
            guards += guard + " "
            target = _name_at(im.groups(), 1)
            if not current_decide:
                warn(f"activity '{name}': 'if … then' without a preceding decide")
                warn.skip(child)
            else:
                add_edge(current_decide, target, guard)
            last_chain = target
            last_action = None
            prev_kind = "branch"
            fork_fanout = None
            continue
        em = RE_ELSE.match(header)
        if em:
            target = _name_at(em.groups(), 0)
            if not current_decide:
                warn(f"activity '{name}': 'else' without a preceding decide")
                warn.skip(child)
            else:
                add_edge(current_decide, target, "no")
            last_chain = target
            last_action = None
            prev_kind = "branch"
            fork_fanout = None
            continue
        tc = RE_THEN_CONTROL.match(header)
        if tc:
            explicit = tc.group(2) or tc.group(3)
            target = declare(tc.group(1), explicit)
            link_then(target)
            continue
        tm = RE_THEN.match(header)
        if tm:
            link_then(_name_at(tm.groups(), 0))
            continue
        cm = RE_CONTROL.match(header)
        if cm:
            declared = declare(cm.group(1), cm.group(2) or cm.group(3))
            if cm.group(1) == "decide":
                current_decide = declared
            last_action = None
            prev_kind = "decl"
            fork_fanout = None
            continue
        fl = RE_FLOW.match(header)
        if fl:
            src, dst = fl.group(1), fl.group(2)
            flows.append({
                "from": _step_head(src),
                "to": _step_head(dst),
                "item": _step_tail(src) or _step_tail(dst),
                "label": f"{_step_tail(src)} → {_step_tail(dst)}",
            })
            warn.skip(child)
            continue
        am = RE_ACTION_USAGE.match(header)
        if am:
            aname = am.group(1) or am.group(2)
            nested = child["children"] or []
            sub_name = None
            if any(_is_behavior_header(sub["header"]) for sub in nested):
                sub = _read_behavior(aname, nested, model, warn, lanes=True)
                sub["lanes"] = _lanes_in(nested)
                sub_name = aname
                subs.append(sub)
            else:
                _leave_out_rest(child, warn)
            actions.append({
                "name": aname,
                "doc": _collect_doc(nested, model),
                "sub": sub_name,
            })
            last_action = aname
            prev_kind = "action"
            fork_fanout = None
            continue
        if lanes and _lane_of(header):
            _leave_out_rest(child, warn, RE_PERFORM_LOCAL)
            continue
        if re.match(r"attribute\b", header):
            attributes.append(child)
            continue
        _leave_out(child, warn)

    # The attribute that declares a guard is on the arrow. Another is nowhere.
    for child in attributes:
        declared = re.match(r"attribute\s+(?:'([^']*)'|(\w+))", child["header"])
        word = declared and (declared.group(1) or declared.group(2))
        if not word or not re.search(rf"(?<!\w){re.escape(word)}(?!\w)", guards):
            _leave_out(child, warn)

    if not edges and len(flow) >= 2:
        for a, b in zip(flow, flow[1:]):
            edges.append({"from": a, "to": b, "label": ""})
    # A step with no arrow is drawn too, or nobody could connect it
    # (spec 0123).
    flow.extend(a["name"] for a in actions if a["name"] not in flow)

    return {
        "name": name,
        "actions": actions,
        "decisions": decisions,
        "forks": forks,
        "joins": joins,
        "merges": merges,
        "flow": flow,
        "edges": edges,
        "flows": flows,
        "subs": subs,
    }


def _interpret_activity(name, children, model, warn):
    """A `perform action <name> { ... }` body. Same graph as a use-case flow."""
    behavior = _read_behavior(name, children, model, warn)
    behavior.pop("subs", None)
    return behavior


def _read_state_machine(block, model, owner, warn):
    """Nested states and accept-transitions inside one ``state`` block.

    States become nodes. ``entry action`` lines are shown as attributes.
    An accept-transition is an edge labeled with the event. The initial
    ``transition Actions::Action::start then …`` has no source state, so
    it is not drawn. Returns False when ``block`` is not a state.
    """
    machine = RE_STATE.match(block["header"])
    if not machine or block.get("children") is None:
        return False
    states = {}
    pending = []
    rest = []
    for child in block["children"] or []:
        nested = RE_STATE.match(child["header"])
        if nested and child.get("children") is not None:
            name = nested.group(1)
            attrs = []
            for inner in child["children"] or []:
                entry = RE_ENTRY_ACTION.match(inner["header"])
                if entry:
                    attrs.append("entry " + entry.group(1))
                    _leave_out_rest(inner, warn)
                    continue
                _leave_out(inner, warn)
            node_id = f"{owner['id']}::{name}"
            model.add_node(
                {
                    "id": node_id,
                    "name": name,
                    "kind": "state",
                    "shortName": None,
                    "abstract": False,
                    "package": owner["package"],
                    "packagePath": owner["packagePath"],
                    "attributes": attrs,
                    "parts": [],
                    "doc": _collect_doc(child["children"], model),
                },
                warn,
            )
            states[name] = node_id
            continue
        transition = RE_TRANSITION.match(child["header"])
        if transition:
            pending.append((child, transition.groups()))
            continue
        rest.append(child)
    if not states:
        # nothing of it is drawn, so it counts once
        _leave_out(block, warn)
        return True
    for child in rest:
        _leave_out(child, warn)
    for child, (source, event, target) in pending:
        src_id = states.get(source) if source and "::" not in source else None
        target_name = target.split("::")[-1]
        if target_name not in states or not src_id:
            # Initial transition, or a target this machine does not own.
            _leave_out(child, warn)
            continue
        model.edges.append({
            "kind": "transition",
            "from": src_id,
            "to_name": target_name,
            "label": event or "",
        })
    return True


def _interpret_def(block, model, pkg_path, warn):
    m = RE_PART_DEF.match(block["header"])
    abstract, keyword, short, name, supers = m.groups()
    keyword = re.sub(r"\s+", " ", keyword)
    node = {
        "id": "::".join(pkg_path + [name]),
        "name": name,
        "kind": f"{keyword} def",
        "shortName": short,
        "abstract": bool(abstract),
        "package": "::".join(pkg_path[1:]),
        "packagePath": "::".join(pkg_path),
        "attributes": [],
        "parts": [],
        "doc": _collect_doc(block["children"], model),
    }
    _add_named_docs(node, block["children"], model)
    super_names = [s.strip() for s in (supers or "").split(",") if s.strip()]
    model.add_node(node, warn)

    # swimlane assignments (`perform <activity>.<action>;`) collected from
    # part / actor / subject usage bodies as they're seen, keyed by activity
    # name — attached to the activity once its `perform action <name> { ... }`
    # block is reached. Assumes the role usages appear before the activity
    # block in source order, as in the ClinicalCoolingInteraction pattern.
    lanes_by_activity = {}
    local_lanes = []
    actor_roles = []
    behavior_children = []
    quoted_attributes = []  # names RE_ATTR does not read; one can be a guard
    owns_flow = keyword in ("use case", "action")
    has_flow = owns_flow and any(
        _is_behavior_header(child["header"]) for child in block["children"] or [])
    roles = []  # (block, whether something else shows it, [(perform block, activity)])
    drawn_activities = {}  # name -> how many roles stood before it

    def _collect_lane_performs(uname, utype, child, shown):
        performs = []
        for sub in child["children"] or []:
            lm = RE_PERFORM_LANE.match(sub["header"])
            if lm:
                act_name, action_name = lm.groups()
                lanes_by_activity.setdefault(act_name, []).append(
                    {"role": uname, "type": utype or "", "action": action_name}
                )
                performs.append((sub, act_name))
                continue
            pm = RE_PERFORM_LOCAL.match(sub["header"])
            if pm:
                local_lanes.append({
                    "role": uname, "type": utype or "",
                    "action": pm.group(1) or pm.group(2),
                })
                performs.append((sub, None))
        roles.append((child, shown, performs))

    for child in block["children"] or []:
        if owns_flow and _is_behavior_header(child["header"]):
            behavior_children.append(child)
            continue
        header = child["header"]
        am = RE_ATTR.match(header)
        if am:
            node["attributes"].append(_attr_line(am))
            _leave_out_rest(child, warn)
            continue
        directed = RE_DIRECTED_ATTR.match(header)
        if directed:
            direction, pname, ptype = directed.groups()
            node["attributes"].append(f"{direction} {pname} : {ptype}")
            _leave_out_rest(child, warn)
            continue
        if _read_state_machine(child, model, node, warn):
            continue
        pa = RE_PERFORM_ACTION.match(header)
        if pa:
            activity = _interpret_activity(
                pa.group(1), child["children"] or [], model, warn
            )
            activity["lanes"] = list(lanes_by_activity.get(activity["name"], []))
            drawn_activities.setdefault(activity["name"], len(roles))
            model.activities.append({"owner": node["id"], **activity})
            continue
        sf = RE_SATISFY.match(header)
        if sf:
            model.edges.append(
                {
                    "kind": "satisfy",
                    "from": node["id"],
                    "to_name": _plain(sf.group(1)),
                    "label": "«satisfy»",
                }
            )
            _leave_out_rest(child, warn)
            continue
        vf = RE_VERIFY.match(header)
        if vf:
            model.edges.append(
                {
                    "kind": "verify",
                    "from": node["id"],
                    "to_name": _plain(vf.group(1)),
                    "label": "«verify»",
                }
            )
            _leave_out_rest(child, warn)
            continue
        sh = RE_STAKEHOLDER.match(header)
        if sh:
            _add_stakeholder_edge(model, node["id"], sh.group(1), sh.group(2))
            _leave_out_rest(child, warn)
            continue
        if header == "objective" or header.startswith("objective "):
            verified = [RE_VERIFY.match(sub["header"]) for sub in child["children"] or []]
            if not any(verified):
                _leave_out(child, warn)
                continue
            for sub, nested in zip(child["children"], verified):
                if not nested:
                    _leave_out(sub, warn)
                    continue
                model.edges.append(
                    {
                        "kind": "verify",
                        "from": node["id"],
                        "to_name": _plain(nested.group(1)),
                        "label": "«verify»",
                    }
                )
                _leave_out_rest(sub, warn)
            continue
        conn = _match_connection(header)
        if conn:
            cname, cfrom, cto = conn
            doc = _collect_doc(child["children"], model) or ""
            for sub in child["children"] or []:
                said = RE_ATTR.match(sub["header"])
                if not said or said.group(2) not in ("direction", "kind", "incidental"):
                    _leave_out(sub, warn)
            model.connections.append(
                {"owner_id": node["id"], "name": cname, "from": cfrom, "to": cto,
                 "doc": doc, "tags": _connection_tags(child["children"])}
            )
            continue
        asu = RE_REFERENCE_USAGE.match(header)
        if asu:
            role_kw, _short, uname, utype, _mult = asu.groups()
            association = bool(utype and node["kind"] == "use case def"
                               and role_kw in ("actor", "subject"))
            # The subject of a requirement is the system (spec 0119).
            _collect_lane_performs(uname, utype, child, association or (
                role_kw == "subject" and keyword in ("requirement", "verification"))
                or (role_kw == "actor" and owns_flow)
                # the lanes of an action def (spec 0118)
                or (role_kw.startswith("ref") and keyword == "action" and has_flow))
            _leave_out_rest(child, warn, RE_PERFORM_LANE, RE_PERFORM_LOCAL)
            if owns_flow and (role_kw in ("actor", "subject") or keyword == "action"):
                actor_roles.append((uname, utype or "", role_kw == "subject"))
            # actor/subject nested in a use case def is the SysML v2 way of
            # saying who participates — surface that as an association to
            # the role's type so the BDD can show use case ↔ actor/subject.
            # `ref part` stays a swimlane-only reference (owned elsewhere).
            if association:
                model.edges.append(
                    {"kind": "association", "from": node["id"],
                     "to_name": utype, "label": uname}
                )
            continue
        um = RE_USAGE.match(header)
        if um:
            kind, redef, _short, uname, utype, mult = um.groups()
            text = uname + (f" : {utype}" if utype else "") + (f" {mult}" if mult else "")
            entry = {"text": text, "attrs": [],
                     "isPort": kind == "port"}
            node["parts"].append(entry)
            # attribute redefinitions inside the nested usage, e.g.
            # part :>> mechanics : MechanicalAssembly { attribute :>> length = 120; }
            for sub in child["children"] or []:
                sm = RE_ATTR.match(sub["header"])
                if sm:
                    entry["attrs"].append(_attr_line(sm))
            _collect_lane_performs(uname, utype, child, True)
            _leave_out_rest(child, warn, RE_ATTR, RE_PERFORM_LANE, RE_PERFORM_LOCAL)
            if utype and kind == "port":
                # a nested `port x : Iface` is interface typing, not part
                # containment — giving it a composition (has-part) diamond
                # made port-typed elements like a fluid/electrical interface
                # def read as a *part* of everything that has one of its
                # ports, rather than as a type those ports are typed by.
                model.edges.append(
                    {"kind": "typing", "from": node["id"],
                     "to_name": utype, "label": ""}
                )
            elif utype:
                # the usage itself is an element: two usages of the same type
                # (inputTempSensor / outputTempSensor : Thermistor) are two
                # distinct parts of the owner, so give each its own node in
                # addition to the owner→type composition edge. Views pick
                # whichever level they want; the viewer drops the type-level
                # edge when its usage node is on the diagram.
                usage_id = f"{node['id']}::{uname}"
                model.add_node(
                    {
                        "id": usage_id,
                        "name": uname,
                        "kind": kind,
                        "shortName": um.group(3),
                        "abstract": False,
                        "package": node["package"],
                        "packagePath": node["packagePath"],
                        "attributes": list(entry["attrs"]),
                        "parts": [],
                        "doc": _collect_doc(child["children"], model),
                        "usageOwner": node["id"],
                        "usageType": utype,
                    },
                    warn,
                    index=False,
                )
                model.edges.append(
                    {"kind": "composition", "from": node["id"],
                     "to_name": utype, "label": uname, "usageId": usage_id}
                )
                model.edges.append(
                    {"kind": "composition", "from": node["id"],
                     "to_name": usage_id, "label": ""}
                )
                for name_ in [utype] + _more_types(header):
                    model.edges.append(
                        {"kind": "typing", "from": usage_id,
                         "to_name": name_, "label": ""}
                    )
            continue
        if owns_flow and re.match(r"attribute\b", header):
            quoted_attributes.append(child)
            continue
        _leave_out(child, warn)
    if behavior_children:
        behavior_children += quoted_attributes
    else:
        for child in quoted_attributes:
            _leave_out(child, warn)

    # A `perform` is shown when its activity draws it in this role's lane.
    for index, (child, shown, performs) in enumerate(roles):
        drawn = [sub for sub, activity in performs
                 if (index < drawn_activities.get(activity, 0) if activity
                     else owns_flow and behavior_children)]
        if not shown and not drawn:
            _leave_out(child, warn)
            continue
        for sub, _activity in performs:
            if sub not in drawn:
                _leave_out(sub, warn)

    if owns_flow and behavior_children:
        behavior = _read_behavior(name, behavior_children, model, warn)
        lanes = list(local_lanes)
        seen_roles = {lane["role"] for lane in lanes}
        for role, typ, _subject in actor_roles:
            if role not in seen_roles:
                lanes.append({"role": role, "type": typ, "action": ""})
                seen_roles.add(role)
        # A lane keeps its place, the one of its role in the text, when it
        # gets its first step or loses its last one.
        place = {role: n for n, (role, _type, _subject) in reversed(
            list(enumerate(actor_roles)))}
        if all(lane["role"] in place for lane in lanes):
            lanes.sort(key=lambda lane: place[lane["role"]])
        # The system has its lane before it does a step, so that a step can be
        # given to it (spec 0118). `subject` marks the lane that always stays.
        subjects = {role for role, _type, subject in actor_roles if subject}
        for lane in lanes:
            if lane["role"] in subjects:
                lane["subject"] = True
        behavior["lanes"] = lanes
        _emit_behavior(model, node["id"], behavior)
    _drop_repeated_doc(node)
    return node, super_names


def _emit_behavior(model, owner, behavior):
    """Attach an activity and any sub-activities nested inside its steps."""
    for sub in behavior.pop("subs", None) or []:
        sub_owner = f"{owner}::sub::{sub['name']}"
        for action in behavior["actions"]:
            if action.get("sub") == sub["name"]:
                action["sub"] = sub_owner
        _emit_behavior(model, sub_owner, sub)
    model.activities.append({"owner": owner, **behavior})


def _interpret_usage(header, children, model, pkg_path, warn):
    m = RE_USAGE.match(header)
    _, _, short, name, typ, _mult = m.groups()
    node = {
        "id": "::".join(pkg_path + [name]),
        "name": name,
        "kind": m.group(1),
        "shortName": short,
        "abstract": False,
        "package": "::".join(pkg_path[1:]),
        "packagePath": "::".join(pkg_path),
        "attributes": [],
        "parts": [],
        "doc": _collect_doc(children, model),
    }
    _add_named_docs(node, children, model)
    model.add_node(node, warn)
    if typ:
        model.edges.append(
            {"kind": "typing", "from": node["id"], "to_name": typ, "label": ""}
        )
    for child in children or []:
        header = child["header"]
        sh = RE_STAKEHOLDER.match(header)
        if sh:
            _add_stakeholder_edge(model, node["id"], sh.group(1), sh.group(2))
            _leave_out_rest(child, warn)
            continue
        am = RE_ATTR.match(header)
        if am:
            node["attributes"].append(_attr_line(am))
            _leave_out_rest(child, warn)
            continue
        if node["kind"] == "requirement" and re.match(r"subject\b", header):
            continue
        _leave_out(child, warn)
    _drop_repeated_doc(node)
    return node


def _read_book_trace(flat, block, model, warn):
    """Book trace forms. Returns True when `flat` is one of those forms.

    A derivation connection becomes a derive edge from the `#derive` end
    to the `#original` end. Refinement and trace dependencies use the
    same from/to direction as `#derivation dependency`.
    """
    if RE_DERIVATION_CONNECTION.match(flat):
        original = None
        derived = None
        for child in block.get("children") or []:
            end = re.sub(r"\s+", " ", child.get("header") or "").strip()
            match = RE_CONNECTION_END.match(end)
            if child.get("stray") or _RE_NO_CONTENT.match(end):
                continue
            if not match:
                warn(
                    "derivation connection end was not understood: "
                    f"'{_snippet(end)}'"
                )
                warn.skip(child)
                continue
            target = _plain(match.group(2))
            if match.group(1) == "original":
                if original is None:
                    original = target
                else:
                    warn("derivation connection repeats end #original")
            elif derived is None:
                derived = target
            else:
                warn("derivation connection repeats end #derive")
        if original and derived:
            model.edges.append({
                "kind": "derive",
                "from_name": derived,
                "to_name": original,
                "label": "«derive»",
            })
        else:
            warn("derivation connection needs end #original and end #derive")
            warn.skip(block)
        return True
    match = RE_BOOK_DEPENDENCY.match(flat)
    if not match:
        return False
    kind = "refine" if match.group(1) == "refinement" else "trace"
    model.edges.append({
        "kind": kind,
        "from_name": _plain(match.group(2)),
        "to_name": _plain(match.group(3)),
        "label": f"«{kind}»",
    })
    _leave_out_rest(block, warn)
    return True


def _walk(children, model, pkg_path, deferred_supers, warn):
    for block in children:
        header = block["header"]
        pm = RE_PACKAGE.match(header)
        if pm:
            name = pm.group(2).strip("'")
            if not pkg_path:
                model.packages.append(name)
            _walk(block["children"] or [], model, pkg_path + [name],
                  deferred_supers, warn)
            continue
        if RE_PART_DEF.match(header):
            node, supers = _interpret_def(block, model, pkg_path, warn)
            for s in supers:
                deferred_supers.append((node["id"], s))
            continue
        usage = RE_USE_CASE_USAGE.match(header)
        if usage:
            node, supers = _interpret_def(
                {"header": f"use case def {usage.group(1)}",
                 "children": block["children"], "line": block.get("line")},
                model, pkg_path, warn,
            )
            node["kind"] = "use case"
            for s in supers:
                deferred_supers.append((node["id"], s))
            continue
        if RE_USAGE.match(header):
            _interpret_usage(header, block["children"], model, pkg_path, warn)
            continue
        flat = re.sub(r"\s+", " ", header).strip()
        if _read_book_trace(flat, block, model, warn):
            continue
        derived = RE_DERIVE.match(flat)
        if derived:
            model.edges.append({
                "kind": "derive",
                "from_name": _plain(derived.group(1)),
                "to_name": _plain(derived.group(2)),
                "label": "«derive»",
            })
            _leave_out_rest(block, warn)
            continue
        about = RE_ABOUT_COMMENT.match(flat)
        if about:
            model.about_comments.append((
                about.group(2) or about.group(3),
                int(about.group(4)),
            ))
            continue
        named = RE_NAMED_DOC.match(flat)
        if named and pkg_path:
            model.records.read_doc(
                pkg_path[-1], named.group(1).strip("'"), model.docs[int(named.group(2))])
        unread = model.records.read_use(block)
        if unread is not None:
            for child in unread:
                _leave_out(child, warn)
            continue
        _leave_out(block, warn)


def read_statements(text, report=None, docs=None, about=None):
    """The tree of statements of one .sysml text, as `_parse_blocks` gives it."""
    text = _extract_docs(text, [] if docs is None else docs)
    text = _extract_about_comments(text, [] if about is None else about)
    text = _strip_comments(text)
    strings = []
    text = _protect_strings(text, strings)
    blocks = _parse_blocks(text, report)
    _restore_tree(blocks, strings)
    _read_names(blocks)
    return blocks


def parse_models(texts, names=None):
    """Parse and merge several .sysml sources into one model, so that
    cross-file references (e.g. satisfy of an imported requirement) resolve.

    Validation warnings (unbalanced braces, unrecognized statements,
    ambiguous names, unresolved references, spellings that are not standard,
    names that break a rule) are collected under "warnings" in the result;
    pass `names` (one per text) to prefix each parse-time warning with
    its source file. The statements no view shows are under "skipped", apart
    from the warnings (spec 0119)."""
    model = Model()
    deferred = []
    trees = []
    for i, text in enumerate(texts):
        label = names[i] if names else None
        warn = _Report(model, label)
        blocks = read_statements(text, warn, model.docs, model.about_bodies)
        for block in [b for b in blocks if b.get("unfinished")]:
            blocks.remove(block)
            _leave_out(block, warn)
        _walk(blocks, model, [], deferred, warn)
        trees.append((label, blocks, warn))
    from . import spelling  # it reads the patterns above
    spelling.check(trees, model)
    for label, line, name, rule, suggestion in naming.check(
            [(i, blocks) for i, (_label, blocks, _warn) in enumerate(trees)]):
        trees[label][2](naming.message(line, name, rule, suggestion))

    # references are resolved by simple/short name, so a name defined in
    # more than one place is ambiguous — resolution keeps the first
    for registry, what in ((model._by_name, "name"),
                           (model._by_short, "short name")):
        for name, ids in registry.items():
            if len(ids) > 1:
                model.warnings.append(
                    f"ambiguous {what} '{name}' defined in {len(ids)} places "
                    f"({', '.join(ids)}) — references resolve to the first"
                )

    # A `comment Name about X /* Deferred: reason */` records why a need
    # has no requirement yet (spec 0098). Other comments about an element
    # are recognized and not shown as a deferral.
    by_id = {node["id"]: node for node in model.nodes}
    for target, index in model.about_comments:
        if index >= len(model.about_bodies):
            continue
        reason = _deferred_reason(model.about_bodies[index])
        if reason is None:
            continue
        node_id = model.resolve(target)
        node = by_id.get(node_id) if node_id else None
        if node is None:
            model.warnings.append(f"unresolved comment target '{target}'")
            continue
        node["deferred"] = reason

    edges = []
    for child_id, super_name in deferred:
        to_id = model.resolve(super_name)
        if to_id:
            edges.append(
                {"kind": "specialization", "from": child_id, "to": to_id, "label": ""}
            )
        else:
            model.warnings.append(
                f"unresolved specialization target '{super_name}' "
                f"(from {child_id})"
            )
    for e in model.edges:
        if "from_name" in e:
            from_name = e.pop("from_name")
            from_id = model.resolve(from_name)
            if not from_id:
                model.warnings.append(
                    f"unresolved {e['kind']} source '{from_name}'"
                )
                e.pop("to_name", None)
                continue
            e["from"] = from_id
        to_name = e.pop("to_name", "") or ""
        to_id = model.resolve(to_name)
        if to_id:
            e["to"] = to_id
            edges.append(e)
        else:
            model.warnings.append(
                f"unresolved {e['kind']} target '{to_name}' (from {e['from']})"
            )

    connections = [
        {"owner": c["owner_id"], "name": c["name"], "from": c["from"], "to": c["to"],
         "doc": c.get("doc") or "", "tags": c.get("tags") or []}
        for c in model.connections
    ]

    # a `connect`/`connection` statement wires two *usages* together, but
    # that's really a relationship between the part defs those usages are
    # typed by (through a specific pair of ports) — surface it as an
    # ordinary edge too, resolving each role to its type via the owner's
    # own composition edges, so it renders in the block definition diagram
    # whenever both defs happen to be members of the active View.
    role_types_by_owner = {}
    role_usages_by_owner = {}
    for e in edges:
        if e["kind"] == "composition" and e["label"]:
            role_types_by_owner.setdefault(e["from"], {})[e["label"]] = e["to"]
            if e.get("usageId"):
                role_usages_by_owner.setdefault(e["from"], {})[e["label"]] = (
                    e["usageId"]
                )
    supers_of = {}
    for e in edges:
        if e["kind"] == "specialization":
            supers_of.setdefault(e["from"], []).append(e["to"])

    def _roles(owner, by_owner, seen=()):
        """The parts of a definition by name, its own before the inherited ones."""
        if not supers_of.get(owner) or owner in seen:
            return by_owner.get(owner, {})
        found = {}
        for above in reversed(supers_of[owner]):
            found.update(_roles(above, by_owner, (*seen, owner)))
        found.update(by_owner.get(owner, {}))
        return found

    def _end(owner, path):
        """(type id, usage id, port rest) for one end of a connect path.

        Walk every segment that names a part usage of the current type
        (`driveSubsystem.torqueSensor` ends on the sensor, not on the
        subsystem). A segment that is not a part is the port name
        (`pump.out`, or `drive.sensor.out`). The first segment must be a
        part of the owner, or the end does not resolve.
        """
        type_id, usage_id = owner, None
        segments = [segment for segment in (path or "").split(".") if segment]
        if not segments:
            return None, None, ""
        for index, role in enumerate(segments):
            types = _roles(type_id, role_types_by_owner)
            if role not in types:
                if index == 0:
                    return None, None, ""
                return type_id, usage_id, ".".join(segments[index:])
            usage_id = _roles(type_id, role_usages_by_owner).get(role)
            type_id = types[role]
        return type_id, usage_id, ""

    for c in connections:
        from_id, from_usage, from_rest = _end(c["owner"], c["from"])
        to_id, to_usage, to_rest = _end(c["owner"], c["to"])
        if not (from_id and to_id):
            continue
        doc = (c.get("doc") or "").strip()
        if doc:
            label = doc + (f" ({', '.join(c['tags'])})" if c["tags"] else "")
        else:
            label = " · ".join(filter(None, [c["name"], from_rest, to_rest]))
        # the same wire, once between the types and once between the two
        # usage nodes — each only renders when both of its endpoints are in
        # the View, and the viewer drops the type-level one when the
        # usage-level one is also on the diagram
        edge = {"kind": "connector", "from": from_id, "to": to_id, "label": label}
        if from_usage and to_usage:
            edge["fromUsage"] = from_usage
            edge["toUsage"] = to_usage
            edges.append(
                {"kind": "connector", "from": from_usage, "to": to_usage,
                 "label": label}
            )
        edges.append(edge)

    # associations come from actor/subject usages nested in a use case def;
    # two roles of the same type in one use case still mean one
    # relationship, so keep one edge per unordered pair
    seen_association_pairs = set()
    collapsed = []
    for e in edges:
        if e["kind"] == "association":
            pair = tuple(sorted((e["from"], e["to"])))
            if pair in seen_association_pairs:
                continue
            seen_association_pairs.add(pair)
        collapsed.append(e)

    package = " + ".join(model.packages) if model.packages else None
    return {"package": package, "nodes": model.nodes, "edges": collapsed,
            "connections": connections, "activities": model.activities,
            "warnings": model.warnings, "skipped": model.skipped,
            "lifeCycle": model.records.life_cycle(),
            "requirementsReview": model.records.requirements_review(model.resolve)}


def parse_sysml(text):
    return parse_models([text])


# ----------------------------------------------------------------------
# Server
# ----------------------------------------------------------------------

VIEWER = Path(__file__).with_name("viewer.html")
VERSION_META = '<meta name="explorer-version" content="">'


def viewer_page() -> str:
    """viewer.html with the package version in its explorer-version meta
    tag, so Help can show it before any project is open (spec 0126)."""
    page = VIEWER.read_text(encoding="utf-8")
    return page.replace(
        VERSION_META,
        f'<meta name="explorer-version" content="{__version__}">', 1)


def _sysml_files(folder: Path):
    """.sysml files directly inside folder (not recursive), name-sorted."""
    return sorted(folder.glob("*.sysml"), key=lambda p: p.name)


def load_folder(folder: Path):
    """Parse every .sysml file directly in `folder` into one model.

    Returns (model, paths); the model is None when there are no files.
    """
    paths = _sysml_files(folder)
    if not paths:
        return None, paths
    model = parse_models([p.read_text(encoding="utf-8") for p in paths],
                         [p.name for p in paths])
    return model, paths


RE_VIEW_ID = re.compile(r"^[a-z0-9-]+$")
RE_LEASE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,80}$")
# A packaged example, the folder itself, and a read-only checkout are not
# a team's project. Real projects are empty, copy, or project (spec 0101).
_LEASE_SKIP_KINDS = {"example", "repository", "model"}
_LEASE_SKIP_IDS = {"example", "infusion", "model", "repository"}


def view_order(view_id, data):
    """Where a view sits in the view list: the position of the guided
    activity that creates it, so the list follows the order the artifacts
    are made in. A view no activity creates ranks after all of them."""
    try:
        from assistant.activities import view_rank
    except ImportError:  # the assistant package is not installed
        return 0
    kind = data.get("kind") if isinstance(data, dict) else None
    return view_rank(view_id, kind)


def view_sort_key(view_id, data):
    """Activity order first, then the list of use cases before the activity
    views (spec 0111) and the life cycle after them (spec 0122), then
    creation order (`created`, written when a view is made from the
    explorer), then the name. A view without `created` was written before
    the stamp existed, so it comes first."""
    data = data if isinstance(data, dict) else {}
    created = data.get("created")
    return (view_order(view_id, data),
            {"activity": 1, "life-cycle": 2}.get(str(data.get("kind")), 0),
            created if isinstance(created, str) else "",
            str(data.get("name") or view_id).lower())
# Project folder ids, plus example / infusion / repository / model.
RE_PROJECT_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,80}$")
# Only these two query keys are safe to keep across a sign-in redirect.
_RETURN_VIEW_ID = re.compile(r"^[a-z0-9-]{1,120}$")


def explorer_return_path(raw):
    """A same-origin explorer URL, or ``/``.

    Keeps ``project`` and ``view`` when each is a token. Drops every other
    path, host, and parameter so a sign-in return cannot leave this site.
    See specs/0010-deep-links.md.
    """
    parts = urlsplit(raw or "")
    if parts.scheme or parts.netloc or parts.path not in ("", "/"):
        return "/"
    qs = parse_qs(parts.query, keep_blank_values=False)
    project = qs.get("project", [""])[0]
    view = qs.get("view", [""])[0]
    if not isinstance(project, str) or not isinstance(view, str):
        return "/"
    keep = []
    project = project.strip()
    view = view.strip()
    if project and RE_PROJECT_ID.match(project):
        keep.append(("project", project))
    if view and _RETURN_VIEW_ID.match(view):
        keep.append(("view", view))
    if not keep:
        return "/"
    return "/?" + urlencode(keep)


def _slugify(name, existing):
    """Filesystem-safe, stable view id derived from its display name. The
    id is fixed at creation time; renaming only changes the `name` field
    inside the file, never the id/filename."""
    base = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-") or "view"
    slug = base
    n = 2
    while slug in existing:
        slug = f"{base}-{n}"
        n += 1
    return slug


def make_handler(folder: Path, layout_path: Path, cloud=None, assistant_settings=None,
                 library=None, review_email="", checker=None):
    """Build the request handler class for `folder`.

    `cloud` is None for the local tool. When the server is hosted (see
    cloud.py) it is a CloudContext: requests must carry a signed-in session
    (`cloud.auth`, None = anonymous access), reads first pull the git
    checkout the folder lives in and every write is committed and pushed
    (`cloud.sync`), and linked documentation may not leave the checkout
    (`cloud.repo_root`).

    `assistant_settings` enables the SE assistant chat routes when set.

    `library` is a ProjectLibrary when `folder` is a workspace (hosted
    mode, or local ``--workspace``). Without it, `folder` is the single
    model, as before. The Projects menu still lists the packaged
    examples, read-only, in that mode.

    `review_email` turns on the Review form (spec 0081): the address the
    reviewers' answers are sent to. Empty means no Review button.

    `checker` runs the official parser after a named save (spec 0112).
    """
    review_email = review.review_address(review_email)
    checker = checker or BackgroundChecker()

    class Handler(BaseHTTPRequestHandler):
        user = None  # signed-in user dict in cloud mode (see _gate)

        def _gate(self):
            """Cloud mode front door; True when the request was answered here.

            /healthz is public (hosting platforms probe it), /auth/* is the
            sign-in flow, everything else needs a session — the page gets
            redirected to sign-in, the API gets a 401.

            The local tool has no sign-in. It refuses a request that does
            not name a loopback host, and a write sent by a page from
            another site (see request_guard.py).
            """
            if cloud is None:
                reason = local_refusal(self.command, self.headers)
                if reason:
                    self._discard_body()
                    self._send(json.dumps({"error": reason}), status=403)
                    return True
                return False
            path = self.path.split("?")[0]
            if path == "/healthz":
                self._send('{"ok": true}')
                return True
            if cloud.auth is not None:
                if path.startswith("/auth/"):
                    cloud.auth.handle(self, path)
                    return True
                self.user = cloud.auth.session_user(self.headers.get("Cookie"))
                if self.user is None:
                    if self.command == "GET" and path == "/":
                        self.send_response(302)
                        self.send_header("Location", "/auth/login")
                        # Remember only a sanitized project/view link. The
                        # callback reads it and clears it.
                        nxt = explorer_return_path(self.path)
                        if nxt != "/":
                            self.send_header(
                                "Set-Cookie", cloud.auth.next_cookie(nxt)
                            )
                        self.end_headers()
                    else:
                        self.send_error(401, "sign in required")
                    return True
            if self.command in ("GET", "HEAD"):
                cloud.sync.pull()  # throttled: picks up teammates' pushes
                store = getattr(cloud, "store", None)
                if store is not None:
                    store.pull_for_cookie(self.headers.get("Cookie"))
            return False

        def _saved(self, paths, message, named=False):
            # A save stays inside the open model's folder.
            if library is not None:
                kind = (getattr(self, "project", None) or {}).get("kind")
                check = (
                    library.assert_repository_file
                    if kind == "repository"
                    else library.assert_project_file
                )
                for path in paths:
                    check(path)
            if cloud is None:
                if named:
                    # spec 0085: a local baseline is committed and pushed
                    self._local_git = local_git.commit_and_push(
                        self._local_scope(paths), message)
                return
            # A project with its own repository commits there (spec 0095).
            # A legacy project stays on the code checkout.
            buckets = []
            index = {}
            for path in paths:
                sync = self._sync_for_path(path)
                key = id(sync)
                if key not in index:
                    index[key] = len(buckets)
                    buckets.append((sync, []))
                buckets[index[key]][1].append(path)
            for sync, group in buckets:
                self._commit_group(sync, group, message, named)

        def _project_store(self):
            if cloud is None:
                return None
            return getattr(cloud, "store", None)

        def _sync_for_path(self, path):
            store = self._project_store()
            if store is not None and library is not None:
                ext = library.external_id(path)
                if ext:
                    sync = store.sync_for(ext)
                    if sync is None:
                        raise RuntimeError(f"no repository for project {ext}")
                    return sync
            return cloud.sync

        def _current_sync(self):
            if cloud is None:
                return None
            if self.model_folder is None:
                return cloud.sync
            return self._sync_for_path(Path(self.model_folder) / "_")

        def _commit_group(self, sync, paths, message, named):
            if not getattr(sync, "deferred", False):
                sync.commit_and_push(paths, message, self.user)
                return
            # Deferred commits (spec 0082): a baseline commits its project
            # at once; any other save waits for autosave or Save version.
            by_scope = {}
            for path in paths:
                by_scope.setdefault(self._scope_of(path), []).append(path)
            for scope, group in by_scope.items():
                if named:
                    sync.commit_scope(scope, group, message, self.user)
                else:
                    sync.record(group, message, self.user, scope)

        def _local_scope(self, paths):
            """A project's whole folder; for anything else, the files written."""
            if library is not None:
                scopes = {self._scope_of(p) for p in paths}
                if len(scopes) == 1 and next(iter(scopes)):
                    return [library.root / next(iter(scopes))]
            return list(paths)

        def _scope_of(self, path):
            """`projects/<id>` for a legacy project file, the id for a
            project that has its own repository, "" for anything else."""
            if library is not None:
                ext = library.external_id(path)
                if ext:
                    return ext
                try:
                    rel = Path(path).resolve().relative_to(
                        library.projects_dir.resolve())
                except ValueError:
                    return ""
                if rel.parts:
                    return f"projects/{rel.parts[0]}"
            return ""

        def _current_scope(self):
            if self.model_folder is None:
                return None
            return self._scope_of(Path(self.model_folder) / "_")

        def _save_status(self):
            sync = self._current_sync()
            if sync is None or not getattr(sync, "deferred", False):
                return {"deferred": False, "pending": False,
                        "unnamedSeconds": None, "remindSeconds": None}
            scope = self._current_scope()
            if scope is None:  # no project open yet: keep the page polling
                return {"deferred": True, "pending": False,
                        "unnamedSeconds": None,
                        "remindSeconds": sync.remind_seconds}
            return sync.save_status(scope)

        def _save_version(self):
            """POST /api/save-version: commit the open project with a message."""
            sync = self._current_sync()
            scope = self._current_scope()
            if sync is None or not getattr(sync, "deferred", False) or scope is None:
                self.send_error(409, "saves are not deferred here")
                return
            try:
                body = self._read_json_body(want_object=True)
            except BadRequestBody as exc:
                self._reject_body(exc, "/api/save-version")
                return
            if not self._prepare_write(body):
                return
            message = " ".join(str(body.get("message") or "").split())[:200]
            if not message:
                self._send(json.dumps({"ok": False,
                                       "error": "Write what you changed."}),
                           status=400)
                return
            try:
                made = sync.commit_scope(scope, [], message, self.user)
            except RuntimeError as exc:
                self._send(json.dumps({"ok": False, "error": str(exc)}),
                           status=502)
                return
            checker.start(self.model_folder)  # spec 0112
            result = self._save_status()
            result.update({"ok": True, "committed": bool(made)})
            self._send(json.dumps(self._note_switch(result)))

        def _view_path(self, view_id):
            if not view_id or not RE_VIEW_ID.match(view_id):
                return None
            if self.views_dir is None:
                return None
            return self.views_dir / f"{view_id}.json"

        def _model_or_none(self):
            """The parsed model, or None when the folder has none or it
            does not parse; a computed view then keeps its saved members."""
            if self.model_folder is None:
                return None
            try:
                model, _paths = load_folder(self.model_folder)
            except Exception:  # a parse error shows on /api/model
                return None
            return model

        def _cookie_secure(self):
            return bool(cloud and cloud.auth and cloud.auth.secure)

        def _remember(self, project_id, max_age=31536000):
            self._set_cookies = [project_cookie_header(
                project_id, secure=self._cookie_secure(), max_age=max_age
            )]

        def _project_unlocked(self, project_id):
            """True when this session already entered that project's password.

            The password itself is not on the session.
            """
            user = getattr(self, "user", None)
            if not isinstance(user, dict) or not project_id:
                return False
            unlocked = user.get("unlocked")
            if isinstance(unlocked, dict) and unlocked.get(project_id) is True:
                return True
            return False

        def _password_active(self, project_id):
            """Hosted mode with that project's password set. Local mode never locks."""
            return cloud is not None and bool(project_password(project_id))

        def _lock_state(self, project):
            """Mark a password lock on the project the caller already named."""
            if not isinstance(project, dict):
                return project
            project_id = project.get("id")
            if not self._password_active(project_id):
                return project
            project = dict(project)
            project["protected"] = True
            project["locked"] = not self._project_unlocked(project_id)
            return project

        def _project_is_locked(self):
            project = getattr(self, "project", None) or {}
            return bool(project.get("locked"))

        def _send_locked(self):
            # JSON, not the HTML error page, so the viewer can show the prompt
            # and the body never includes the model.
            project = getattr(self, "project", None) or {}
            name = project.get("name") or ""
            self._send(json.dumps({
                "locked": True,
                "name": name,
                "id": project.get("id"),
                "error": f"{name} is locked" if name else "This project is locked",
            }), status=403)

        def _editor(self):
            """(login, display name) of the signed-in person, or None.

            A guest's login is ``guest:<name>``. The banner uses the
            display name. No session means there is nobody to name, so
            the lease is not enforced.
            """
            user = getattr(self, "user", None)
            if not isinstance(user, dict):
                return None
            login = user.get("login")
            if not isinstance(login, str) or not login:
                return None
            name = user.get("name")
            if not isinstance(name, str) or not name.strip():
                name = login
            return login, name.strip()

        def _lease_project_id(self):
            """The open project a lease applies to, or None.

            Local mode, a folder with no signed-in user, a locked
            project, an example, and the read-only repository model are
            not leased (spec 0101).
            """
            if cloud is None or self._editor() is None:
                return None
            project = getattr(self, "project", None) or {}
            if project.get("locked") or project.get("readOnly"):
                return None
            kind = project.get("kind")
            project_id = project.get("id")
            if not isinstance(project_id, str) or not project_id:
                return None
            if kind in _LEASE_SKIP_KINDS or project_id in _LEASE_SKIP_IDS:
                return None
            if kind not in ("empty", "copy", "project", None):
                return None
            return project_id

        def _lease_open_payload(self):
            revision = model_revision(self.model_folder) if self.model_folder else ""
            return {
                "enforced": False,
                "editing": True,
                "available": True,
                "holder": None,
                "holderName": "",
                "lost": False,
                "notice": "",
                "modelRevision": revision,
            }

        def _lease_payload(self, result):
            payload = dict(result)
            payload["modelRevision"] = (
                model_revision(self.model_folder) if self.model_folder else ""
            )
            return payload

        def _lease_post(self, body):
            """POST /api/projects/lease. Password first, then the lease."""
            if not isinstance(body, dict):
                body = {}
            action = body.get("action") or "status"
            if action == "release":
                editor = self._editor()
                if editor is None:
                    self._send(json.dumps(self._lease_open_payload()))
                    return
                project_id = body.get("project")
                if not isinstance(project_id, str) or not RE_LEASE_ID.match(project_id):
                    project_id = (self.project or {}).get("id")
                if not isinstance(project_id, str) or not project_id:
                    self._send(json.dumps(self._lease_open_payload()))
                    return
                result = edit_leases.release(project_id, editor[0])
                self._send(json.dumps(self._lease_payload(result)))
                return
            if self._project_is_locked():
                self._send_locked()
                return
            project_id = self._lease_project_id()
            editor = self._editor()
            if not project_id or not editor:
                self._send(json.dumps(self._lease_open_payload()))
                return
            key, name = editor
            if action == "acquire":
                result = edit_leases.acquire(project_id, key, name)
            elif action == "heartbeat":
                result = edit_leases.heartbeat(project_id, key, name)
            elif action == "takeover":
                result = edit_leases.takeover(project_id, key, name)
            else:
                result = edit_leases.status(project_id, key)
            self._send(json.dumps(self._lease_payload(result)))

        def _conflict(self, message, chat=False, **extra):
            payload = {
                "error": message,
                "modelRevision": (
                    model_revision(self.model_folder) if self.model_folder else ""
                ),
            }
            payload.update(extra)
            if chat:
                payload.setdefault("messages", [])
                payload.setdefault("notes", [])
            self._send(json.dumps(payload), status=409)

        def _claimed_revision(self, body):
            if not isinstance(body, dict) or "modelRevision" not in body:
                return None
            claimed = body.pop("modelRevision")
            if isinstance(claimed, str) and claimed:
                return claimed
            return None

        def _prepare_write(self, body, claimed=None, chat=False):
            """True when this write may change the model (spec 0101).

            A lease, when one applies, must be this person's. A
            ``modelRevision`` that is older than the folder is refused
            and the files are left as they are. Omitting it skips that
            check. The field is removed so it is not stored in the file.
            """
            if claimed is None:
                claimed = self._claimed_revision(body)
            project_id = self._lease_project_id()
            editor = self._editor()
            if project_id and editor:
                result = edit_leases.authorize(project_id, editor[0], editor[1])
                if not result["editing"]:
                    name = result.get("holderName") or "Someone"
                    self._conflict(
                        f"{name} is editing this project. You can view it, "
                        "not change it.",
                        chat=chat, lease=True, holderName=name,
                    )
                    return False
            if claimed is not None and self.model_folder is not None:
                current = model_revision(self.model_folder)
                if claimed != current:
                    self._conflict(
                        "This page has an older copy of the model. "
                        "Reload it before saving.",
                        chat=chat, stale=True,
                    )
                    return False
            return True

        def _apply_binding(self, binding, pin=False):
            self.model_folder = binding["folder"]
            self.layout_path = binding["folder"] / "layout.json"
            self.views_dir = binding["folder"] / "views"
            self.read_only = binding["readOnly"]
            self.project = self._lock_state(binding["project"])
            if pin:
                self._remember(binding["project"]["id"])

        def _owner_login(self):
            user = getattr(self, "user", None)
            if isinstance(user, dict):
                return user.get("login")
            return None

        def _query_project(self):
            raw = parse_qs(urlsplit(self.path).query).get("project", [""])[0]
            if not isinstance(raw, str):
                return ""
            return raw.strip()

        def _binding_locked(self, binding):
            """A password-locked project from a deep link, before this session unlocked it.

            Local mode never locks. A locked binding is not selected from
            the query; the cookie or the default project stays. The same
            rule covers Cool Spine and any other locked project.
            """
            project = (binding or {}).get("project") or {}
            project_id = project.get("id")
            return (
                self._password_active(project_id)
                and not self._project_unlocked(project_id)
            )

        def _bind_folder_model(self):
            self.model_folder = folder
            self.layout_path = layout_path
            self.views_dir = folder / "views"
            self.read_only = False
            self.project = {
                "id": "model",
                "name": folder.name,
                "readOnly": False,
                "kind": "model",
            }

        def _try_query_project(self, requested, wanted):
            """Bind ``?project=`` when that id is one this request may read.

            Returns False when the id should be ignored. The caller then
            keeps the cookie or the default project.
            """
            if not requested or not RE_PROJECT_ID.match(requested):
                return False
            if library is None:
                if requested == "model":
                    # Opening the folder clears an example cookie, same as
                    # POST /api/projects/open with id "model".
                    if wanted and wanted != "model":
                        self._remember("model", max_age=0)
                    self._bind_folder_model()
                    return True
                binding = example_binding(requested)
                if binding is None:
                    return False
                self._apply_binding(binding, pin=(wanted != requested))
                return True
            binding = library.resolve(requested)
            if binding is None or self._binding_locked(binding):
                return False
            self._apply_binding(binding, pin=(wanted != requested))
            return True

        def _bind_model(self):
            """Choose the folder this request reads. See specs 0004 and 0010."""
            self._set_cookies = []
            self._switched_project = False
            wanted = read_project_cookie(self.headers.get("Cookie"))
            requested = self._query_project()
            if requested and self._try_query_project(requested, wanted):
                return
            if library is None:
                binding = example_binding(wanted)
                if binding is not None:
                    self._apply_binding(binding)
                    return
                self._bind_folder_model()
                return

            binding = library.resolve(wanted) if wanted else None
            if binding is not None:
                self._apply_binding(binding)
                return
            if library.default_id:
                binding = library.resolve(library.default_id)
                if binding is not None:
                    self._apply_binding(binding, pin=not wanted)
                    return
            # No project is open. The page shows the project list, and the
            # person opens one or creates one. A request never creates a
            # project on its own (spec 0022).
            self.model_folder = None
            self.layout_path = None
            self.views_dir = None
            self.read_only = True
            self.project = None

        def _ensure_writable(self):
            """True when this request may write.

            The packaged example is copied into a new project on the first
            write when a workspace is in use. Cool Spine is written in
            place. A locked project is refused earlier, before this runs.
            """
            if self.model_folder is None:
                self.send_error(409, "no project")
                return False
            if not self.read_only:
                return True
            kind = (self.project or {}).get("kind")
            if kind == "example" and library is not None:
                spec = example_by_id((self.project or {}).get("id"))
                example_id = None if spec is None else spec["id"]
                store = self._project_store()
                try:
                    if store is not None and store.enabled:
                        info = store.copy_example(
                            owner=self._owner_login(),
                            example_id=example_id,
                            user=self.user,
                        )
                    else:
                        info = library.copy_example(
                            owner=self._owner_login(),
                            example_id=example_id,
                        )
                        self._saved(info["files"], f"Copy {info['name']}")
                except Exception as exc:
                    from .project_store import GitHubError
                    if isinstance(exc, GitHubError):
                        self._send(json.dumps({"error": str(exc)}),
                                   status=exc.status)
                        return False
                    raise
                self._apply_binding(library.resolve(info["id"]), pin=True)
                # The page was showing the packaged example. The write
                # continues in the copy, and the client must drop the
                # example's undo stack before it records anything else.
                self._switched_project = True
                editor = self._editor()
                if editor is not None and cloud is not None:
                    edit_leases.authorize(info["id"], editor[0], editor[1])
                return True
            if kind == "repository":
                self.send_error(403, "repository model is read-only")
            else:
                self.send_error(403, "example is read-only")
            return False

        def _note_switch(self, payload):
            """Tell the page it is no longer looking at the project it opened.

            The example is copied on the first write. Undo steps recorded
            against that read-only model must not be replayed in the copy.
            A successful write also returns the model revision the next
            save must name (spec 0101).
            """
            if not isinstance(payload, dict):
                return payload
            if not getattr(self, "_switched_project", False) and self.model_folder is None:
                return payload
            payload = dict(payload)
            if getattr(self, "_switched_project", False):
                payload["switchedProject"] = (self.project or {}).get("id")
            if self.model_folder is not None:
                payload["modelRevision"] = model_revision(self.model_folder)
            return payload

        def _examples_payload(self):
            return [
                {"id": item["id"], "name": item["name"]}
                for item in bundled_examples()
            ]

        def _projects_payload(self):
            if self.project is None:
                current = {
                    "id": None, "name": "", "readOnly": True, "kind": None,
                }
            else:
                current = self._lock_state(self.project)
            examples = self._examples_payload()
            if library is None:
                return {
                    "current": current,
                    "projects": [{
                        "id": "model",
                        "name": folder.name,
                        "readOnly": False,
                        "kind": "model",
                    }],
                    "examples": examples,
                    "canCreate": False,
                }
            return {
                "current": current,
                "projects": [
                    self._lock_state(item)
                    for item in library.list_projects()
                ],
                "examples": examples,
                "canCreate": True,
            }

        def _projects_post(self, path):
            try:
                body = self._read_json_body(empty={})
            except BadRequestBody as exc:
                self.send_error(exc.status, exc.message)
                return
            if not isinstance(body, dict):
                body = {}
            if path == "/api/projects":
                if library is None:
                    self.send_error(400, "this folder is a single model")
                    return
                # Omit name for the sign-in default. A present name is
                # checked, including null and blank, before any folder
                # is created.
                chosen = None
                if "name" in body:
                    chosen = body.get("name")
                    if chosen is None:
                        chosen = ""
                store = self._project_store()
                try:
                    if store is not None and store.enabled:
                        # Committed to the new repository before the
                        # response, including while autosave is on.
                        info = store.create_project(
                            owner=self._owner_login(), name=chosen,
                            user=self.user,
                        )
                    else:
                        info = library.create_empty(
                            owner=self._owner_login(), name=chosen
                        )
                        self._saved(
                            info["files"], f"Create project '{info['name']}'"
                        )
                except ProjectNameError as exc:
                    self.send_error(400, str(exc))
                    return
                except Exception as exc:
                    from .project_store import GitHubError
                    if isinstance(exc, GitHubError):
                        self._send(json.dumps({"error": str(exc)}),
                                   status=exc.status)
                        return
                    raise
                self._remember(info["id"])
                self._send(json.dumps({
                    "id": info["id"],
                    "name": info["name"],
                    "readOnly": False,
                }))
                return
            if path == "/api/projects/lease":
                self._lease_post(body)
                return
            if path == "/api/projects/presence":
                self._record_presence(body)
                return
            if path == "/api/projects/rename":
                if library is None:
                    self.send_error(400, "this folder is a single model")
                    return
                project = self.project or {}
                if self._project_is_locked():
                    self._send_locked()
                    return
                if (
                    self.read_only
                    or not project.get("id")
                    or project.get("kind") in ("example", "repository", "model")
                ):
                    self.send_error(403, "this project cannot be renamed")
                    return
                if not self._prepare_write(body):
                    return
                try:
                    info = library.rename(project["id"], body.get("name"))
                except ProjectNameError as exc:
                    self.send_error(400, str(exc))
                    return
                except FileNotFoundError:
                    self.send_error(404, "project not found")
                    return
                self._saved(
                    info["files"], f"Rename project to '{info['name']}'"
                )
                self.project = self._lock_state(
                    library.resolve(info["id"])["project"]
                )
                self._send(json.dumps(self._note_switch({
                    "id": info["id"],
                    "name": info["name"],
                    "system": info.get("system") or "",
                    # the system part def was renamed in the model files
                    # too (spec 0063): the page reloads them
                    "modelChanged": len(info["files"]) > 1,
                    "readOnly": False,
                })))
                return
            if path == "/api/projects/unlock":
                self._unlock_project(body)
                return
            if path not in ("/api/projects/example", "/api/projects/open"):
                self.send_error(404)
                return
            if path.endswith("/example"):
                requested = body.get("id") or EXAMPLE_ID
                if not isinstance(requested, str) or example_by_id(requested) is None:
                    self.send_error(404, "example not found")
                    return
                project_id = requested
            else:
                project_id = body.get("id") or ""
            if not isinstance(project_id, str) or not project_id:
                self.send_error(400, "missing project id")
                return
            if library is None:
                spec = example_by_id(project_id)
                if spec is not None:
                    self._remember(spec["id"])
                    self._send(json.dumps({
                        "id": spec["id"],
                        "name": spec["name"],
                        "readOnly": True,
                    }))
                    return
                if project_id == "model":
                    self._remember("model", max_age=0)
                    self._send(json.dumps({
                        "id": "model",
                        "name": folder.name,
                        "readOnly": False,
                    }))
                    return
                self.send_error(404, "project not found")
                return
            binding = library.resolve(project_id)
            if binding is None:
                self.send_error(404, "project not found")
                return
            shown = self._lock_state(binding["project"])
            self._remember(project_id)
            self._send(json.dumps({
                "id": project_id,
                "name": shown["name"],
                "readOnly": shown["readOnly"],
                "locked": bool(shown.get("locked")),
                "protected": bool(shown.get("protected")),
            }))

        def _record_presence(self, body):
            """Record who opened the project from a link (spec 0080)."""
            if self._project_is_locked():
                self._send_locked()
                return
            project = self.project or {}
            project_id = project.get("id")
            if (library is None or not project_id
                    or not library._is_project(project_id)):
                # an example, Cool Spine, or a single-model folder
                self._send(json.dumps({"recorded": False}))
                return
            try:
                info = library.record_person(project_id, body.get("name"))
            except ProjectNameError:
                self.send_error(400, "enter your name")
                return
            except FileNotFoundError:
                self.send_error(404, "project not found")
                return
            self._saved(info["files"], f"{info['name']} opened the project")
            self._send(json.dumps({
                "recorded": True,
                "name": info["name"],
                "people": info["people"],
            }))

        def _unlock_project(self, body):
            """Check the open project's password and remember that on the session.

            The project id comes from the bound project, not from the body,
            so a deep link cannot aim the password at a different project.
            The compare hashes both sides first. A miss does not set a cookie
            and does not echo the password.
            """
            if cloud is None or cloud.auth is None or not isinstance(self.user, dict):
                self.send_error(401, "sign in required")
                return
            project = self.project or {}
            project_id = project.get("id")
            expected = project_password(project_id) if project_id else ""
            if not expected:
                self.send_error(400, "this project is not password protected")
                return
            got = body.get("password")
            if not passwords_match(got, expected):
                self._send(
                    json.dumps({"ok": False, "error": "incorrect password"}),
                    status=403,
                )
                return
            self._set_cookies = [cloud.auth.unlock_cookie(self.user, project_id)]
            self._send(json.dumps({
                "ok": True,
                "id": project_id,
                "name": project.get("name") or "",
            }))

        def _review_mail(self):
            """Compose the review e-mail (spec 0081). Writes nothing."""
            if not review_email:
                self._discard_body()
                self.send_error(404, "no review address is set")
                return
            try:
                body = self._read_json_body(empty={})
            except BadRequestBody as exc:
                self.send_error(exc.status, exc.message)
                return
            body = body if isinstance(body, dict) else {}
            self._send(json.dumps(review.compose(
                body.get("answers"), to=review_email,
                project=body.get("project") or "",
                link=body.get("link") or "",
                reviewer=body.get("reviewer") or "",
            )))

        def _assistant_for_request(self):
            if not assistant_settings or self.model_folder is None:
                return assistant_settings
            settings = copy.copy(assistant_settings)
            settings.model_folder = self.model_folder
            # The assistant works on the one project that is open, and is
            # told its name so it does not reason about any other.
            settings.project_name = (self.project or {}).get("name") or ""
            # If the open folder is the workspace itself, do not read
            # projects/. Those folders are other projects.
            if library is not None and self.model_folder == library.root:
                settings.context_exclude = (library.projects_dir,)
            return settings

        def _write_all(self, data):
            # Paced chunked writes: antivirus loopback filters (verified with
            # AVG Web Shield on this machine — even stock http.server is hit)
            # nondeterministically swallow the tail of large fast responses.
            # ~32KB chunks with a short pause deliver reliably (6/6 vs 1/6).
            chunk = 32 * 1024
            view = memoryview(data)
            for i in range(0, len(view), chunk):
                self.wfile.write(view[i:i + chunk])
                self.wfile.flush()
                if i + chunk < len(view):
                    time.sleep(0.01)

        def _send(self, body, ctype="application/json", status=200):
            data = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", f"{ctype}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            for cookie in getattr(self, "_set_cookies", ()) or ():
                self.send_header("Set-Cookie", cookie)
            self.end_headers()
            self._write_all(data)

        def _send_file(self, p: Path, head=False):
            ctype = mimetypes.guess_type(str(p))[0] or "application/octet-stream"
            data = p.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            # inline = render in the tab (browser permitting), never download
            self.send_header(
                "Content-Disposition", f'inline; filename="{p.name}"'
            )
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            if not head:
                self._write_all(data)

        def _doc_path(self):
            qs = parse_qs(urlsplit(self.path).query)
            target = qs.get("path", [""])[0]
            if not target:
                return None
            if self.model_folder is None:
                return None
            p = Path(target)
            if not p.is_absolute():
                p = self.model_folder / target
            try:
                resolved = p.resolve()
            except OSError:
                return None
            if not resolved.is_file():
                return None
            if cloud is not None:
                allowed = self._hosted_doc_allowed(resolved)
            else:
                allowed = self._local_doc_allowed(resolved)
            return resolved if allowed else None

        def _overview_image_path(self):
            """The overview's picture, if it is an image inside the folder."""
            if self.model_folder is None:
                return None
            name = overview.load(self.model_folder).get("image") or ""
            if not name or overview.image_problem(name):
                return None
            root = self.model_folder.resolve()
            try:
                resolved = (root / name).resolve()
                rel = resolved.relative_to(root)
            except (OSError, ValueError):
                return None
            if any(part.lower() == ".git" for part in rel.parts):
                return None
            return resolved if resolved.is_file() else None

        def _overview_since(self):
            """The baseline the request compares with (`?since=`), or None."""
            return parse_qs(urlsplit(self.path).query).get("since", [None])[0]

        def _overview_payload(self, since=None):
            model, model_paths = load_folder(self.model_folder)
            return overview.payload(
                self.model_folder, model, model_paths,
                # the folder is only useful, and only shown, on the same machine
                local_folder=self.model_folder.resolve() if cloud is None else None,
                since=since,
            )

        def _send_progress_report(self):
            """The progress report since a baseline, as a .pptx download."""
            from . import report_pptx
            model, model_paths = load_folder(self.model_folder)
            name = (self.project or {}).get("name") or self.model_folder.name
            report = overview.report_data(
                self.model_folder, model, model_paths, name,
                since=self._overview_since())
            data = report_pptx.build(report)
            slug = re.sub(r"[^A-Za-z0-9]+", "-", str(name)).strip("-")[:40] or "project"
            filename = f"{slug}-progress-{report['generated'][:10]}.pptx"
            self.send_response(200)
            self.send_header("Content-Type", report_pptx.CONTENT_TYPE)
            self.send_header("Content-Disposition",
                             f'attachment; filename="{filename}"')
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self._write_all(data)

        def _path_owner(self, resolved):
            """Id of the project a file in the workspace belongs to, or None.

            A path under ``projects/<id>/`` belongs to that project, and so
            does a file in a project that has its own repository. A file
            in the workspace root belongs to no project.
            """
            if library is None:
                return None
            ext = library.external_id(resolved)
            if ext:
                return ext
            try:
                rel = resolved.relative_to(library.projects_dir.resolve())
            except ValueError:
                return None
            if rel.parts:
                return rel.parts[0]
            return None

        def _path_locked(self, resolved):
            """True when the path is inside a project this session has not unlocked."""
            owner = self._path_owner(resolved)
            return bool(
                owner
                and self._password_active(owner)
                and not self._project_unlocked(owner)
            )

        def _hosted_doc_allowed(self, resolved):
            """Hosted: a file in the clone, outside ``.git``, in no locked project.

            A link may point at a file elsewhere in the clone, so the
            check is on the file and not on the open project. Otherwise
            a request from an unlocked project could read a locked one.
            """
            roots = [cloud.repo_root.resolve()]
            if library is not None:
                roots.extend(library._external.values())
            inside = False
            for root in roots:
                try:
                    rel = resolved.relative_to(root)
                except ValueError:
                    continue
                if any(part.lower() == ".git" for part in rel.parts):
                    return False
                inside = True
                break
            if not inside:
                return False
            return not self._path_locked(resolved)

        def _local_doc_allowed(self, resolved):
            """Local: a file in the model folder, or one a documentation link names.

            The link list is ``docs`` in ``layout.json``. Any other path
            on the disk is refused, so the route is not a file reader.
            """
            base = self.model_folder.resolve()
            try:
                resolved.relative_to(base)
                return True
            except ValueError:
                pass
            for linked in self._linked_docs():
                candidate = Path(linked)
                if not candidate.is_absolute():
                    candidate = base / linked
                try:
                    if candidate.resolve() == resolved:
                        return True
                except OSError:
                    continue
            return False

        def _linked_docs(self):
            """File paths the documentation links in ``layout.json`` point at."""
            if not self.layout_path or not self.layout_path.is_file():
                return []
            try:
                layout = json.loads(self.layout_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return []
            docs = layout.get("docs") if isinstance(layout, dict) else None
            if not isinstance(docs, dict):
                return []
            return [
                value for value in docs.values()
                if isinstance(value, str) and value
                and not re.match(r"^https?://", value, re.I)
            ]

        def _browse_dir(self):
            # folder-tree browser for the "Add documentation link" dialog:
            # path is relative to the model folder and may not escape it
            if self.model_folder is None:
                return None
            qs = parse_qs(urlsplit(self.path).query)
            rel = qs.get("path", [""])[0]
            base = self.model_folder.resolve()
            target = (base / rel).resolve() if rel else base
            try:
                inside = target.relative_to(base)
            except ValueError:
                return None  # path traversal outside the model folder
            if cloud is not None and (
                self._hidden_in_browse(inside) or self._path_locked(target)
            ):
                return None
            return target if target.is_dir() else None

        def _hidden_in_browse(self, path):
            """Hosted: git's own folder is not offered as documentation.

            ``path`` is relative to the model folder, or a single entry.
            """
            return any(part.lower() == ".git" for part in Path(path).parts)

        def _check_assistant_auth(self):
            """Check Basic Auth for assistant in local mode. Returns True if authorized."""
            # Cloud mode uses the GitHub session, unless the server is
            # running with anonymous access (cloud.auth is None). The front
            # door already decided the request may proceed.
            if cloud is not None:
                if cloud.auth is None:
                    return True
                return self.user is not None
            # Local mode: check Basic Auth if configured
            if not assistant_settings:
                return True  # No settings = no auth required
            if not assistant_settings.auth_user or not assistant_settings.auth_password:
                return True  # Auth not configured
            try:
                from assistant.server import check_basic_auth
                auth_header = self.headers.get("Authorization", "")
                return check_basic_auth(auth_header, assistant_settings.auth_user, assistant_settings.auth_password)
            except (ImportError, ModuleNotFoundError):
                return False
        
        def _content_locked(self, path):
            """True when this path would show or change the locked model.

            The page, its scripts, and the project list stay available so
            the unlock prompt and the Projects menu still work.
            """
            if not self._project_is_locked():
                return False
            if path in ("/", "/assistant_panel.css", "/assistant_panel.js",
                        "/user-interface.png",
                        "/api/projects", "/api/review"):
                return False
            return True

        def do_GET(self):
            if self._gate():
                return
            self._bind_model()
            path = self.path.split("?")[0]
            if self._content_locked(path):
                self._send_locked()
                return
            if path == "/":
                self._send(viewer_page(), "text/html")
            elif path == "/assistant_panel.css":
                css_path = Path(__file__).parent / "assistant_panel.css"
                if css_path.is_file():
                    self._send(css_path.read_text(encoding="utf-8"), "text/css")
                else:
                    self.send_error(404)
            elif path == "/assistant_panel.js":
                js_path = Path(__file__).parent / "assistant_panel.js"
                if js_path.is_file():
                    self._send(js_path.read_text(encoding="utf-8"), "application/javascript")
                else:
                    self.send_error(404)
            elif path == "/user-interface.png":
                # the numbered picture in Help (spec 0103)
                picture = Path(__file__).parent / "user-interface.png"
                if picture.is_file():
                    self._send_file(picture)
                else:
                    self.send_error(404)
            elif path == "/auth/me" and cloud is None:
                # Nobody signs in to the local tool. The page still asks,
                # and gets an answer, not an error (spec 0123).
                self._send(json.dumps({"login": "", "name": ""}))
            elif path == "/api/projects":
                self._send(json.dumps(self._projects_payload()))
            elif path == "/api/review":
                self._send(json.dumps(review.review_config(review_email)))
            elif path == "/api/save-status":
                self._send(json.dumps(self._save_status()))
            elif path == "/api/official-check":
                self._send(json.dumps(checker.status(self.model_folder)))
            elif path == "/api/session" and assistant_settings:
                if not self._check_assistant_auth():
                    self.send_error(401, "Authentication required")
                    return
                try:
                    from assistant.server import no_project_payload, session_payload
                    if self.model_folder is None:
                        # The chat is about one open project. With none
                        # open it must not fall back to the workspace root.
                        payload = no_project_payload()
                    else:
                        payload = session_payload(self._assistant_for_request())
                    # Login only, so the page can keep one transcript per
                    # person. The session cookie and the API key stay out.
                    payload["user"] = self._owner_login() or ""
                    self._send(json.dumps(payload))
                except (ImportError, ModuleNotFoundError):
                    self.send_error(503, "Assistant not available")
            elif path == "/api/model":
                if self.model_folder is None:
                    self.send_error(409, "no project")
                    return
                try:
                    model, model_paths = load_folder(self.model_folder)
                    if model is None:
                        self._send(json.dumps(
                            {"error": f"no .sysml files found in {self.model_folder}",
                             "explorerVersion": __version__}))
                        return
                    model["file"] = ", ".join(p.name for p in model_paths)
                    model["explorerVersion"] = __version__
                    model["modelRevision"] = model_revision(self.model_folder)
                    self._send(json.dumps(model))
                except Exception as exc:  # surface parse errors in the UI
                    self._send(json.dumps(
                        {"error": str(exc), "explorerVersion": __version__}))
            elif path == "/api/stakeholders":
                if self.model_folder is None:
                    self.send_error(409, "no project")
                    return
                from .stakeholder_edit import options as stakeholder_options
                self._send(json.dumps(stakeholder_options(self.model_folder)))
            elif path == "/api/context":
                if self.model_folder is None:
                    self.send_error(409, "no project")
                    return
                from .context_edit import options as context_options
                self._send(json.dumps(context_options(self.model_folder)))
            elif path == "/api/element":
                # What the detail sheet's Edit dialog starts from (spec 0072).
                if self.model_folder is None:
                    self.send_error(409, "no project")
                    return
                from .element_edit import info as element_info
                query = parse_qs(urlsplit(self.path).query)
                element_id = (query.get("id") or [""])[0]
                self._send(json.dumps(element_info(self.model_folder, element_id)))
            elif path == "/api/layout":
                if self.layout_path and self.layout_path.exists():
                    self._send(self.layout_path.read_text(encoding="utf-8"))
                else:
                    self._send("{}")
            elif path == "/api/overview":
                if self.model_folder is None:
                    self.send_error(409, "no project")
                    return
                try:
                    self._send(json.dumps(
                        self._overview_payload(self._overview_since())))
                except Exception as exc:  # a parse error shows on the page
                    self._send(json.dumps({"error": str(exc)}))
            elif path == "/api/overview/report.pptx":
                if self.model_folder is None:
                    self.send_error(409, "no project")
                    return
                try:
                    self._send_progress_report()
                except Exception as exc:  # a model that does not parse
                    self.send_error(500, f"report failed: {exc}")
            elif path == "/api/overview/image":
                p = self._overview_image_path()
                if p:
                    self._send_file(p)
                else:
                    self.send_error(404, "no picture")
            elif path == "/api/views":
                views = []
                if self.views_dir is not None and self.views_dir.is_dir():
                    listed = []
                    for p in self.views_dir.glob("*.json"):
                        try:
                            data = json.loads(p.read_text(encoding="utf-8"))
                        except (OSError, ValueError):
                            continue
                        if isinstance(data, dict):
                            listed.append((p, data))
                    listed.sort(key=lambda pd: view_sort_key(pd[0].stem, pd[1]))
                    # the Traceability view's members come from the model
                    if any(traceability.is_traceability(d) for _, d in listed):
                        model = self._model_or_none()
                        listed = [(p, traceability.compute(model, d)
                                   if traceability.is_traceability(d) else d)
                                  for p, d in listed]
                    for p, data in listed:
                        # the home page shows a card per view, so the
                        # listing carries what a card needs (blurb + size)
                        # and callers stay at one request
                        elements = data.get("elements")
                        views.append({
                            "id": p.stem,
                            "name": data.get("name", p.stem),
                            "description": data.get("description", ""),
                            "elementCount":
                                len(elements) if isinstance(elements, list) else 0,
                            "kind": data.get("kind") or "bdd",
                            "activityOwner": data.get("activityOwner"),
                            "order": view_order(p.stem, data),
                        })
                self._send(json.dumps(views))
            elif path.startswith("/api/views/"):
                p = self._view_path(path[len("/api/views/"):])
                if p and p.is_file():
                    raw = p.read_bytes()
                    text = raw.decode("utf-8")
                    try:
                        data = json.loads(text)
                    except ValueError:
                        data = None
                    if traceability.is_traceability(data):
                        data = traceability.compute(self._model_or_none(), data)
                    if isinstance(data, dict):
                        # the file this copy was read from: a save made
                        # from an older copy is merged, not written over
                        # what the assistant or another tab wrote since
                        data = {**data, "revision": view_revision(raw)}
                        text = json.dumps(data, indent=2)
                    self._send(text)
                else:
                    self.send_error(404, "view not found")
            elif path == "/api/doc":
                # serve a linked documentation file (e.g. a PDF) so the
                # browser can open it; relative paths resolve against the
                # first model file's directory
                p = self._doc_path()
                if p:
                    self._send_file(p)
                else:
                    self.send_error(404, "documentation file not found")
            elif path == "/api/browse":
                # folder-tree listing for the documentation-link file picker
                d = self._browse_dir()
                if d is None:
                    self.send_error(404, "folder not found")
                else:
                    rel = d.relative_to(self.model_folder.resolve()).as_posix()
                    entries = [
                        {"name": p.name, "isDir": p.is_dir()}
                        for p in sorted(
                            d.iterdir(),
                            key=lambda p: (not p.is_dir(), p.name.lower()),
                        )
                        if cloud is None or not self._hidden_in_browse(p.name)
                    ]
                    self._send(json.dumps(
                        {"path": "" if rel == "." else rel, "entries": entries}
                    ))
            else:
                self.send_error(404)

        def do_HEAD(self):
            # PDF viewer extensions and download managers probe with HEAD;
            # answering 501 can make them fall back to downloading
            if self._gate():
                return
            self._bind_model()
            path = self.path.split("?")[0]
            if self._content_locked(path):
                self._send_locked()
                return
            if path == "/api/doc":
                p = self._doc_path()
                if p:
                    self._send_file(p, head=True)
                    return
            self.send_error(404)

        def _discard_body(self, limit=1024 * 1024):
            """Read and drop a request body the server refuses.

            Closing a socket with unread bytes makes Windows (and often
            Linux) send a reset, and the client then loses the answer and
            sees a dropped connection instead of the refusal. A body over
            `limit` is left unread; that client gets the reset.
            """
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                return
            if 0 < length <= limit:
                try:
                    self.rfile.read(length)
                except OSError:
                    pass

        def _read_json_body(self, empty=None, want_object=False):
            """The parsed JSON body. Raises BadRequestBody (400 or 413)."""
            return read_json_body(
                self.headers, self.rfile, empty=empty, want_object=want_object
            )

        def _chat_for_another_project(self, body):
            """True when the chat was typed against a project that is not open.

            The open project is a browser cookie, so a second tab can
            change it. The panel sends the id of the project it shows. A
            turn for any other project is refused before a tool can write
            into the wrong folder. A request that names no project (the
            standalone page, a script) is not checked.
            """
            claimed = body.get("project") if isinstance(body, dict) else None
            if not isinstance(claimed, str) or not claimed:
                return False
            current = (self.project or {}).get("id") or ""
            if claimed == current:
                return False
            self._send(json.dumps({
                "messages": [],
                "notes": [],
                "projectChanged": True,
                "error": (
                    "This tab shows a different project from the one that is "
                    "open now. Reload the page, then send the message again."
                ),
            }), status=409)
            return True

        def _reject_body(self, exc, path):
            """Answer a body that was not read, in the shape that route uses."""
            if path == "/api/chat":
                self._send(json.dumps({
                    "messages": [], "notes": [], "error": exc.message,
                }), status=exc.status)
            elif path in ("/api/model/edit", "/api/stakeholders", "/api/context",
                          "/api/overview"):
                message = (
                    "Request body must be JSON." if exc.status == 400
                    else "Request is too large."
                )
                self._send(json.dumps({"ok": False, "error": message}),
                           status=exc.status)
            else:
                self.send_error(exc.status, exc.message)

        def _assistant_complete(self, messages, tools):
            """Wrapper for assistant complete that handles model writes in hosted mode."""
            from assistant.provider import complete
            return complete(messages, self._assistant_for_request(), tools)

        def do_POST(self):
            if self._gate():
                return
            self._bind_model()
            path = self.path.split("?")[0]
            if path == "/api/projects" or path.startswith("/api/projects/"):
                self._projects_post(path)
                return
            if path == "/api/review/mail":
                self._review_mail()
                return
            if self._project_is_locked():
                self._discard_body()
                self._send_locked()
                return
            if path == "/api/save-version":
                self._save_version()
                return
            is_chat = path == "/api/chat"
            chatting = bool(is_chat and assistant_settings)
            writing = is_chat or path in (
                "/api/layout", "/api/views", "/api/model/edit", "/api/activity",
                "/api/stakeholders", "/api/context", "/api/overview",
            )
            if chatting and not self._check_assistant_auth():
                self._discard_body()
                self.send_error(401, "Authentication required")
                return
            body = None
            if writing:
                # The body is checked before anything is written. A first
                # write to a packaged example copies it into a project,
                # and a request that will be refused must not do that.
                # The lease is checked first, so a reader does not copy
                # the example and a chat turn is refused before the
                # assistant is asked (spec 0101).
                try:
                    body = self._read_json_body(
                        want_object=path in ("/api/layout", "/api/views",
                                             "/api/overview")
                    )
                except BadRequestBody as exc:
                    self._reject_body(exc, path)
                    return
                if chatting and self._chat_for_another_project(body):
                    return
                if not self._prepare_write(body, chat=is_chat):
                    return
                if not self._ensure_writable():
                    return
            if is_chat and not assistant_settings:
                self.send_error(503, "Assistant not available")
                return
            if chatting:
                try:
                    from assistant.server import chat_payload
                except (ImportError, ModuleNotFoundError):
                    self.send_error(503, "Assistant not available")
                    return
                request_settings = self._assistant_for_request()
                process = self.model_folder / "process"
                before = [*self.model_folder.glob("*.sysml"), *process.glob("*.yaml")]
                try:
                    payload = chat_payload(body, request_settings, self._assistant_complete)
                except Exception as exc:
                    print(f"assistant chat failed: {exc}", file=sys.stderr)
                    payload = {
                        "messages": [],
                        "notes": [],
                        "error": f"The assistant failed: {exc}",
                    }
                # If the assistant wrote model files, commit them. Only
                # *.sysml in the open folder are staged: a project's
                # folder, or the workspace root while Cool Spine is open.
                if cloud is not None and payload.get("notes"):
                    sysml_files = list(self.model_folder.glob("*.sysml"))
                    if process.is_dir():
                        sysml_files.extend(sorted(process.glob("*.yaml")))
                    # a register that went into the model is gone (spec 0113)
                    sysml_files.extend(p for p in before if not p.exists())
                    # The views the activities own, and the activity views
                    # a scenario writes for a new use case. Other views are
                    # the team's own diagrams and are not part of this save.
                    from assistant.activities import view_files, view_kinds
                    owned = set(view_files())
                    views_dir = self.model_folder / "views"
                    for view_path in sorted(views_dir.glob("*.json")) if views_dir.is_dir() else []:
                        if view_path.name in owned:
                            sysml_files.append(view_path)
                            continue
                        try:
                            kind = json.loads(view_path.read_text(encoding="utf-8")).get("kind")
                        except (OSError, ValueError, AttributeError):
                            continue
                        if str(kind) in view_kinds():
                            sysml_files.append(view_path)
                    # edit_system renamed the system (spec 0063), or
                    # rename_element an element (spec 0123): the project's
                    # name and every view that named it changed
                    if any("Updated the system" in str(note)
                           or "Renamed an element" in str(note)
                           for note in payload.get("notes") or []):
                        for extra in [self.model_folder / "project.json",
                                      self.model_folder / "layout.json",
                                      *(sorted(views_dir.glob("*.json"))
                                        if views_dir.is_dir() else [])]:
                            if extra.is_file() and extra not in sysml_files:
                                sysml_files.append(extra)
                    if sysml_files:
                        self._saved(sysml_files, "Assistant: update model")
                status = 200 if not payload.get("error") else 400
                if payload.get("error") and request_settings.configuration_error():
                    status = 503
                payload = self._note_switch(payload)
                data = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                for cookie in getattr(self, "_set_cookies", ()) or ():
                    self.send_header("Set-Cookie", cookie)
                self.end_headers()
                self.wfile.write(data)
                return
            if path == "/api/model/edit":
                from .model_edit import apply_edit
                try:
                    result = apply_edit(self.model_folder, body)
                except Exception as exc:
                    print(f"model edit failed: {exc}", file=sys.stderr)
                    self._send('{"ok": false, "error": "Could not update the model."}',
                               status=500)
                    return
                if result.get("ok") and result.get("changed"):
                    self._saved(
                        [self.model_folder / name for name in result["changed"]],
                        result.get("message") or "Update model",
                    )
                self._send(json.dumps(self._note_switch(result)),
                           status=200 if result.get("ok") else 400)
                return
            if path == "/api/stakeholders":
                # The Stakeholders view edits the list (spec 0037).
                from .stakeholder_edit import apply_edit as stakeholder_edit
                try:
                    result = stakeholder_edit(self.model_folder, body)
                except Exception as exc:
                    print(f"stakeholder edit failed: {exc}", file=sys.stderr)
                    self._send('{"ok": false, "error": "Could not update the stakeholders."}',
                               status=500)
                    return
                if result.get("ok") and result.get("changed"):
                    self._saved(
                        [self.model_folder / name for name in result["changed"]],
                        result.get("message") or "Update stakeholders",
                    )
                self._send(json.dumps(self._note_switch(result)),
                           status=200 if result.get("ok") else 400)
                return
            if path == "/api/context":
                # The Context view adds external entities (spec 0038).
                from .context_edit import apply_edit as context_edit
                try:
                    result = context_edit(self.model_folder, body)
                except Exception as exc:
                    print(f"context edit failed: {exc}", file=sys.stderr)
                    self._send('{"ok": false, "error": "Could not update the context."}',
                               status=500)
                    return
                if result.get("ok") and result.get("changed"):
                    self._saved(
                        [self.model_folder / name for name in result["changed"]],
                        result.get("message") or "Update context",
                    )
                self._send(json.dumps(self._note_switch(result)),
                           status=200 if result.get("ok") else 400)
                return
            if path == "/api/overview":
                # one operation: each changes only its own fields, so a
                # connector's report and a person's edit do not collide
                since = None
                written = []
                named = False
                try:
                    if body.get("op") == "picture":
                        # a picture dropped on the page (spec 0051): the
                        # file goes into the folder, then the overview names it
                        try:
                            raw = base64.b64decode(str(body.get("data") or ""),
                                                   validate=True)
                        except (binascii.Error, ValueError):
                            raise overview.OverviewError(
                                "The picture could not be read.") from None
                        image = overview.save_picture(
                            self.model_folder, body.get("name"), raw)
                        written.append(self.model_folder / image)
                        data = overview.apply(overview.load(self.model_folder),
                                              {"op": "describe", "image": image})
                        target = overview.save(self.model_folder, data)
                        message = "Add overview picture"
                    elif body.get("op") == "baseline":
                        # the state of the model now, kept beside the project
                        model, _paths = load_folder(self.model_folder)
                        record, target = overview.create_baseline(
                            self.model_folder, body.get("name"), model)
                        since = record["id"]
                        message = f"Set baseline {record['name']}"
                        named = True  # commits at once (spec 0082)
                    elif (body.get("op") == "describe" and "summary" in body
                          and system_element.name_of(self.model_folder)
                          and overview.system_info(
                              self.model_folder,
                              load_folder(self.model_folder)[0])):
                        # the description is the doc of the system part
                        # def (spec 0063): it is written into the model
                        name = system_element.name_of(self.model_folder)
                        try:
                            target = system_element.write_doc(
                                self.model_folder, name, body.get("summary"))
                        except system_element.SystemError_ as exc:
                            raise overview.OverviewError(str(exc)) from None
                        if target is None:
                            result = self._overview_payload(self._overview_since())
                            result["ok"] = True
                            self._send(json.dumps(self._note_switch(result)))
                            return
                        message = f"Describe {name}"
                    else:
                        data = overview.apply(overview.load(self.model_folder), body)
                        target = overview.save(self.model_folder, data)
                        message = "Update project overview"
                except overview.OverviewError as exc:
                    self._send(json.dumps({"ok": False, "error": str(exc)}),
                               status=400)
                    return
                self._local_git = None
                self._saved(written + [target], message, named=named)
                if named:
                    checker.start(self.model_folder)  # spec 0112
                result = self._overview_payload(since or self._overview_since())
                result["ok"] = True
                if self._local_git and self._local_git.get("repo"):
                    result["git"] = self._local_git  # spec 0085
                self._send(json.dumps(self._note_switch(result)))
                return
            if path == "/api/layout":
                self.layout_path.write_text(
                    json.dumps(body, indent=2) + "\n", encoding="utf-8"
                )
                self._saved([self.layout_path], "Update explorer layout")
                self._send(json.dumps(self._note_switch({"ok": True})))
            elif path == "/api/views":
                name = body.get("name")
                name = (name if isinstance(name, str) else "").strip() or "Untitled"
                kind = body.get("kind") or "bdd"
                activity_owner = body.get("activityOwner")
                description = body.get("description") or ""
                if kind == traceability.KIND and not description:
                    description = traceability.DESCRIPTION
                self.views_dir.mkdir(parents=True, exist_ok=True)
                # One activity view per use case (spec 0079): the page's
                # list can be older than the folder, e.g. after the
                # assistant wrote the view, so return the one on disk.
                if kind == "activity" and activity_owner:
                    for p in sorted(self.views_dir.glob("*.json")):
                        try:
                            other = json.loads(p.read_text(encoding="utf-8"))
                        except (OSError, ValueError):
                            continue
                        if (isinstance(other, dict)
                                and other.get("activityOwner") == activity_owner):
                            elements = other.get("elements")
                            self._send(json.dumps(self._note_switch({
                                "id": p.stem,
                                "name": other.get("name", p.stem),
                                "description": other.get("description", ""),
                                "elementCount": len(elements)
                                if isinstance(elements, list) else 0,
                                "kind": other.get("kind") or "bdd",
                                "activityOwner": activity_owner,
                                "order": view_order(p.stem, other),
                            })))
                            return
                existing = {p.stem for p in self.views_dir.glob("*.json")}
                view_id = _slugify(name, existing)
                data = {"version": 1, "name": name, "elements": [], "nodes": {},
                        "hiddenEdges": [], "view": None, "options": {},
                        # the view list keeps views in the order they were made
                        "created": datetime.now(timezone.utc).strftime(
                            "%Y-%m-%dT%H:%M:%S.%fZ")}
                if kind != "bdd":
                    data["kind"] = kind
                if activity_owner:
                    data["activityOwner"] = activity_owner
                if description:
                    data["description"] = description
                (self.views_dir / f"{view_id}.json").write_text(
                    json.dumps(data, indent=2) + "\n", encoding="utf-8"
                )
                self._saved([self.views_dir / f"{view_id}.json"],
                            f"Create view '{name}'")
                self._send(json.dumps(self._note_switch({
                    "id": view_id, "name": name,
                    "description": description,
                    "elementCount": 0,
                    "kind": kind,
                    "activityOwner": activity_owner,
                    "order": view_order(view_id, data),
                })))
            elif path == "/api/activity":
                from .activity_edit import ActivityEditError, SystemUnknown, apply_edit
                try:
                    result = apply_edit(self.model_folder, body)
                except ActivityEditError as exc:
                    refused = {"ok": False, "error": str(exc)}
                    if isinstance(exc, SystemUnknown):
                        # the page asks, and sends the edit again (spec 0118)
                        refused.update({"ask": "system", "choices": exc.choices})
                    self._send(json.dumps(self._note_switch(refused)), status=400)
                    return
                written = [
                    self.model_folder / name
                    for name in result.get("files") or [result["file"]]
                ]
                self._saved(written, result.get("message") or "Update activity")
                self._send(json.dumps(self._note_switch({
                    "ok": True,
                    "owner": result.get("owner"),
                    "file": result.get("file"),
                    "message": result.get("message"),
                    "snapshots": result.get("snapshots") or [],
                })))
            else:
                self._discard_body()
                self.send_error(404)

        def do_PUT(self):
            if self._gate():
                return
            self._bind_model()
            path = self.path.split("?")[0]
            if self._project_is_locked():
                self._discard_body()
                self._send_locked()
                return
            if not path.startswith("/api/views/"):
                self._discard_body()
                self.send_error(404)
                return
            # Checked before the write, and before an example is copied.
            view_id = path[len("/api/views/"):]
            if not RE_VIEW_ID.match(view_id):
                self._discard_body()
                self.send_error(400, "invalid view id")
                return
            try:
                data = self._read_json_body(want_object=True)
            except BadRequestBody as exc:
                self._reject_body(exc, path)
                return
            if not self._prepare_write(data):
                return
            if not self._ensure_writable():
                return
            # _ensure_writable may have moved the request into a copy of
            # the example, so the view path is taken after it.
            p = self._view_path(view_id)
            self.views_dir.mkdir(parents=True, exist_ok=True)
            base = data.pop("revision", None)
            merged = False
            if isinstance(base, str) and p.is_file():
                current = p.read_bytes()
                if view_revision(current) != base:
                    # the file changed after this copy was read (an
                    # activity regenerated it, or another tab saved)
                    try:
                        on_disk = json.loads(current.decode("utf-8"))
                    except ValueError:
                        on_disk = None
                    if isinstance(on_disk, dict):
                        data = merge_stale_view(on_disk, data)
                        merged = True
            text = json.dumps(data, indent=2) + "\n"
            p.write_text(text, encoding="utf-8")
            name = data.get("name", p.stem)
            self._saved([p], f"Update view '{name}'")
            result = {"ok": True, "revision": view_revision(p.read_bytes())}
            if merged:
                result["merged"] = True
                result["view"] = data
            self._send(json.dumps(self._note_switch(result)))

        def do_DELETE(self):
            if self._gate():
                return
            self._bind_model()
            path = self.path.split("?")[0]
            if self._project_is_locked():
                self._send_locked()
                return
            if not path.startswith("/api/views/"):
                self.send_error(404)
                return
            query = parse_qs(urlsplit(self.path).query)
            claimed = (query.get("modelRevision") or [""])[0]
            if not self._prepare_write(None, claimed=claimed or None):
                return
            if not self._ensure_writable():
                return
            p = self._view_path(path[len("/api/views/"):])
            if p and p.is_file():
                p.unlink()
                self._saved([p], f"Delete view '{p.stem}'")
                self._send(json.dumps(self._note_switch({"ok": True})))
            else:
                self.send_error(404, "view not found")

        def log_message(self, fmt, *args):
            pass  # keep the console quiet

    return Handler


def view_revision(raw):
    """A short fingerprint of a view file's bytes."""
    return hashlib.sha1(raw).hexdigest()[:16]


def merge_stale_view(on_disk, stale):
    """A save made from an older copy of a view, merged into the file.

    The file decides which elements are on the view: an activity may have
    regenerated it, or another tab may have added or removed one. The
    save keeps what the person did to the view: positions, pan and zoom,
    display options, hidden connections, name and description.
    """
    merged = dict(on_disk)
    for key in ("view", "options", "hiddenEdges", "name", "description"):
        if key in stale:
            merged[key] = stale[key]
    elements = on_disk.get("elements")
    elements = elements if isinstance(elements, list) else []
    disk_nodes = on_disk.get("nodes") if isinstance(on_disk.get("nodes"), dict) else {}
    mine = stale.get("nodes") if isinstance(stale.get("nodes"), dict) else {}
    nodes = {}
    for element_id in elements:
        if not isinstance(element_id, str):
            continue
        point = mine.get(element_id) or disk_nodes.get(element_id)
        if point is not None:
            nodes[element_id] = point
    merged["nodes"] = nodes
    return merged


def print_skipped(model):
    """The statements no view shows. They are no warnings and no failure (spec 0119)."""
    skipped = model["skipped"]
    for s in skipped:
        print(f"not shown: {s['file']}: line {s['line']}: {s['text']}")
    if skipped:
        print(f"{len(skipped)} statement(s) of the model are not shown in the views")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "--version", action="version", version=f"system-explorer {__version__}",
    )
    ap.add_argument(
        "folder",
        help="path to a folder containing .sysml files; every .sysml file "
             "directly inside it (not recursive) is merged into one model "
             "so cross-file references (e.g. satisfy) resolve",
    )
    ap.add_argument("--port", type=int, default=8199)
    ap.add_argument("--no-open", action="store_true", help="don't open the browser")
    ap.add_argument(
        "--print", action="store_true", help="print parsed model JSON and exit"
    )
    ap.add_argument(
        "--check", action="store_true",
        help="validate the model: print every warning and exit nonzero "
             "if there are any (usable as a pre-commit/CI gate)",
    )
    ap.add_argument(
        "--workspace", action="store_true",
        help="treat the folder as a workspace: projects live under "
             "projects/, and one is open at a time. The newest project "
             "opens; with none yet, the page offers New project. A folder "
             "with no .sysml files does this without the flag.",
    )
    ap.add_argument(
        "--review-email", metavar="ADDRESS",
        default=review.configured_address(os.environ.get("REVIEW_EMAIL")),
        help="the address the Review form's answers are e-mailed to "
             "(default: the REVIEW_EMAIL environment variable, else "
             f"{review.DEFAULT_ADDRESS}; 'off' hides the Review form)",
    )
    args = ap.parse_args()

    folder = Path(args.folder).resolve()
    if not folder.is_dir():
        sys.exit(f"not a folder: {folder}")
    model, model_paths = load_folder(folder)
    inspect_only = bool(args.check or args.print)
    if model is None and inspect_only:
        sys.exit(f"no .sysml files found directly in {folder}")
    # Hosted mode always uses a workspace. Locally, --workspace does the
    # same, and so does opening a folder that is not already a model.
    workspace = (not inspect_only) and (args.workspace or model is None)

    if args.check:
        for w in model["warnings"]:
            print(f"warning: {w}")
        print_skipped(model)
        if model["warnings"]:
            n = len(model["warnings"])
            sys.exit(f"{n} warning(s) in {len(model_paths)} file(s)")
        print(f"OK — {len(model['nodes'])} elements, no warnings")
        return

    if args.print:
        print(json.dumps(model, indent=2))
        return

    # the layout file lives in the folder, independent of which .sysml
    # files happen to be in it. A workspace serves projects/<id>/ instead;
    # the handler rebinds the layout path per request.
    layout_path = folder / "layout.json"
    url = f"http://127.0.0.1:{args.port}/"
    library = ProjectLibrary(folder) if workspace else None

    # Assistant configuration (optional, same as cloud.py).
    # The methodology file belongs to this tool, not to the model folder.
    # The handler points each chat turn at the project that is open.
    assistant_settings = None
    try:
        from assistant.config import explorer_settings, file_settings
        # Locally, a .env file (current directory, then the tool's repo
        # root) fills in what the environment leaves unset.
        env_files = file_settings()
        assistant_settings = explorer_settings(folder, url, args.port,
                                               files=env_files)
        if assistant_settings:
            print(
                f"SE assistant enabled: {assistant_settings.base_url} "
                f"model {assistant_settings.model}"
            )
        elif any(os.environ.get(name) or env_files.get(name)
                 for name in ("ASSISTANT_BASE_URL", "ASSISTANT_MODEL")):
            print("SE assistant partially configured (need both ASSISTANT_BASE_URL and ASSISTANT_MODEL)")
    except (ImportError, ModuleNotFoundError):
        print("SE assistant module not available; chat panel will be disabled")

    raw_review = review.configured_address(args.review_email)
    review_email = review.review_address(raw_review)
    if raw_review and not review_email:
        print(f"warning: not an e-mail address, Review is off: {args.review_email}")
    elif review_email:
        print(f"Review form on: answers are e-mailed to {review_email}")

    class _ExplorerServer(ThreadingHTTPServer):
        # HTTPServer defaults this True so a restart can bind during
        # TIME_WAIT. On Windows that also lets a *second* explorer bind
        # the same port; the browser then gets a reset connection and
        # looks like the viewer "isn't running".
        allow_reuse_address = False

    try:
        server = _ExplorerServer(
            ("127.0.0.1", args.port),
            make_handler(folder, layout_path, assistant_settings=assistant_settings,
                         library=library, review_email=review_email),
        )
    except OSError as exc:
        print(f"Port {args.port} is already in use — another explorer is "
              f"likely already serving {url}", file=sys.stderr)
        print(f"({exc})", file=sys.stderr)
        if not args.no_open:
            webbrowser.open(url)
        sys.exit(1)

    if library is not None:
        # Starting the tool does not create a project. The newest one
        # opens; with none yet, the page offers New project (spec 0022).
        latest = library.latest()
        print(f"Workspace {folder} at {url}")
        if latest is not None:
            library.default_id = latest["id"]
            print(f"Opening project '{latest['name']}' ({latest['id']})")
            print("Other projects are listed under Projects in the toolbar.")
        else:
            print("No project yet. Choose New project on the page to start one.")
    else:
        print(f"Serving {len(model_paths)} .sysml file(s) from {folder} at {url}")
        print(f"  ({', '.join(p.name for p in model_paths)})")
        for w in model["warnings"]:
            print(f"warning: {w}")
        print_skipped(model)
        print(f"Views will be saved to {folder / 'views'}")
        print(f"Global state will be saved to {layout_path}")
    print("Press Ctrl+C to stop.")
    if not args.no_open:
        threading.Timer(0.3, webbrowser.open, [url]).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
