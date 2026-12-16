"""Stakeholders and their needs: read them from the model and write them to it.

Two activities share this script (spec 0025). Both are defined in
product-development.yaml:

    identify-stakeholders       who has a stake            (--activity stakeholders)
    define-stakeholder-needs    at least one need for each (--activity needs)

The list is in the model: stakeholders.sysml and stakeholder_needs.sysml
(spec 0113). This script reads it from there, also after an edit by hand,
and checks it against the exit rules of the chosen activity. `apply` with a
changed list changes the two files in place and keeps everything else in
them. It also writes the Stakeholders view and that activity's process
state. It does not invent stakeholders or needs.

    python methodology/stakeholder_analysis.py check <model-folder>
    python methodology/stakeholder_analysis.py apply <model-folder>
    python methodology/stakeholder_analysis.py apply <model-folder> --activity needs

A project from before spec 0113 has the list in process/stakeholders.yaml
as well. The first `apply` moves what only that file has into the model and
deletes it. When the two disagree, nothing is written until the team picks
one: `--keep register` or `--keep model`.

Exit codes: 0 when every exit rule is met, 2 when the activity is still
open, 1 when the list, the model or the methodology file cannot be used.

`check` and `apply` also print notes that do not change the exit code:
guiding questions that look unanswered (the stakeholder activity), and
light wording hints on stakeholder needs (the needs activity). See
specs/0012 and specs/0025.

A project written before spec 0025 has user_needs.sysml and
process/state.yaml. `apply` writes stakeholder_needs.sysml and removes
the old needs file, so the model does not define each need twice.
"""

import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.append(_HERE)
import model_record as record  # noqa: E402
import sysml_text as st  # noqa: E402

ACTIVITY_ID = "identify-stakeholders"
NEEDS_ACTIVITY_ID = "define-stakeholder-needs"
DEFAULT_METHODOLOGY = Path(__file__).resolve().parent / "product-development.yaml"
SYSTEM_DEFAULT = "SystemOfInterest"

BASE_DEF = "Stakeholder"
CONTEXT_DEF = "OperationalContext"
NEED_DEF = "StakeholderNeed"
PACKAGE = "Stakeholders"
NEEDS_PACKAGE = "StakeholderNeeds"
CONTEXT_PACKAGE = "Context"
CONTEXT_FILE = "context.sysml"
OTHER_DEF = "OtherStakeholder"
RELATION_DEF = "StakeRelation"

# Names used before spec 0025. A project that still has them is read, and
# the next apply writes the new names.
LEGACY_NEEDS_FILE = "user_needs.sysml"
LEGACY_NEEDS_PACKAGE = "UserNeeds"
LEGACY_STATE_FILE = "process/state.yaml"

VIEW_NAME = "Stakeholders"
VIEW_DESCRIPTION = (
    "Each stakeholder, and the stakeholder needs they stated. "
    "A need says why they care. It is not yet a system requirement."
)
ROW = 180
LEFT = 40
RIGHT = 480
TOP = 40

IDENT = re.compile(r"^[A-Z][A-Za-z0-9]*$")
NEED_ID = re.compile(r"^[A-Za-z][A-Za-z0-9-]*$")
KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*$")
STAKEHOLDER_EXIT_IDS = ("has-stakeholder",)
NEEDS_EXIT_IDS = ("each-has-need",)
# Every exit rule a method of the activity may use (spec 0027). The first
# method must have the rules above; a method that extends it may add these.
STAKEHOLDER_KNOWN_EXIT = STAKEHOLDER_EXIT_IDS + ("each-has-relation",)
NEEDS_KNOWN_EXIT = NEEDS_EXIT_IDS + ("each-need-has-primary", "each-need-has-importance")
IMPORTANCE_VALUES = (1, 2, 3, 4, 5)
PRIMARY_MAX = 80
PHASES = ("stakeholders", "needs")
MIN_NEED_WORDS = 4
OTHER_CATEGORY = "other"
# A role inside the team that develops the product (spec 0058). Nobody asks
# it for a need, and the Stakeholders and Traceability views leave it out.
INTERNAL_CATEGORY = "internal"

# Guiding questions of the method "stakeholder list from guiding questions"
# (spec 0025). The classes come from the INCOSE handbook, p. 110, and from
# Ulrich and Eppinger, p. 68. The question text is in product-development.yaml;
# this table only says how the script guesses that a question is answered.
# Name words match the stakeholder name only, so "on a patient" in someone
# else's description does not count. Text words match that stakeholder's
# description and category.
QUESTIONS = (
    (
        "uses",
        ("user", "users", "operator", "operators", "clinician", "clinicians"),
        ("use", "uses", "using", "operate", "operates", "operating", "operator", "user"),
    ),
    (
        "buys",
        ("payer", "payers", "buyer", "buyers", "purchaser", "purchasers",
         "customer", "customers", "procurement"),
        ("pay", "pays", "paying", "payer", "purchase", "purchases", "buyer", "buy",
         "buys", "buying", "fund", "funds", "funding", "procure", "procures", "procurement"),
    ),
    (
        "maintains",
        ("maintainer", "maintainers", "technician", "technicians", "service"),
        ("maintain", "maintains", "maintaining", "maintenance", "repair", "repairs",
         "service", "services", "servicing"),
    ),
    (
        "develops",
        ("developer", "developers", "engineer", "engineers", "designer", "designers"),
        ("develop", "develops", "developing", "development", "developer", "engineer"),
    ),
    (
        "produces",
        ("manufacturer", "manufacturers", "producer", "producers", "production",
         "manufacturing", "assembler", "assemblers"),
        ("produce", "produces", "producing", "production", "manufacture",
         "manufactures", "manufacturing", "assemble", "assembles", "assembly"),
    ),
    (
        "sells",
        ("sales", "seller", "sellers", "distributor", "distributors", "reseller",
         "resellers", "dealer", "dealers", "marketing"),
        ("sell", "sells", "selling", "sales", "distribute", "distributes",
         "distribution", "marketing"),
    ),
    (
        "verifies",
        ("tester", "testers", "verifier", "verifiers", "validator", "validators",
         "inspector", "inspectors", "quality"),
        ("test", "tests", "testing", "verify", "verifies", "verification",
         "validate", "validates", "validation", "inspect", "inspects", "inspection"),
    ),
    (
        "regulates",
        ("regulator", "regulators", "notified", "authority", "authorities", "certifier"),
        ("regulate", "regulates", "regulating", "regulation", "regulatory", "regulator",
         "notified", "approve", "approves", "approval", "certify", "certifies",
         "certification"),
    ),
    (
        "decides",
        ("manager", "managers", "management", "owner", "owners", "sponsor",
         "sponsors", "director", "directors", "executive", "executives"),
        ("decide", "decides", "deciding", "decision", "decisions", "sponsor",
         "sponsors", "sponsoring", "budget"),
    ),
    (
        "external-systems",
        ("supplier", "suppliers", "vendor", "vendors", "provider", "providers",
         "integrator", "integrators", "partner", "partners"),
        ("supply", "supplies", "supplier", "interface", "interfaces", "interfacing",
         "integrates", "external"),
    ),
    (
        "affected",
        ("patient", "patients", "bystander", "bystanders", "neighbor", "neighbors",
         "public", "society", "community"),
        ("affected", "affects"),
    ),
    (
        "opposes",
        ("competitor", "competitors", "opponent", "opponents", "detractor",
         "detractors", "critic", "critics"),
        ("oppose", "opposes", "opposing", "against", "compete", "competes",
         "competing", "competitor"),
    ),
    (
        "agents",
        ("representative", "representatives", "agent", "agents", "proxy",
         "advocate", "advocates", "association", "union"),
        ("represent", "represents", "representing", "proxy", "behalf", "advocate"),
    ),
)
QUESTION_IDS = tuple(item[0] for item in QUESTIONS)
VAGUE_PHRASES = ("user-friendly", "user friendly", "easy to use")
VAGUE_WORDS = (
    "fast", "easy", "adequate", "flexible", "intuitive", "robust",
    "seamless", "efficient", "simple", "convenient",
)
DESIGN_WORDS = (
    "sensor", "motor", "valve", "microcontroller", "processor",
    "software", "firmware", "algorithm", "bluetooth", "wifi", "wi-fi",
    "battery", "screen", "display", "button", "database", "pcb",
    "actuator", "server",
)

STAKEHOLDERS_HEADER = (
    "// Who has a stake in the system. The activity Identify stakeholders reads and\n"
    "// changes this file in place. Edits by hand are kept.\n"
)
NEEDS_HEADER = (
    "// What each stakeholder needs. The activity Define stakeholder needs reads and\n"
    "// changes this file in place. Edits by hand are kept.\n"
)


class YamlError(Exception):
    def __init__(self, message, line=None):
        self.line = line
        prefix = f"line {line}: " if line else ""
        super().__init__(prefix + message)


class MethodologyError(Exception):
    pass


class Result:
    def __init__(self, code, report, files, removed=None):
        self.code = code
        self.report = report
        self.files = files  # list of (relative Path, text) to write on apply
        self.removed = removed or []  # relative Paths to delete on apply


def load_yaml(text):
    """Load the small YAML subset these methodology files use.

    Block mappings and lists, comments, plain scalars, single- and
    double-quoted strings, `[]`, `{}`, booleans, and integers. No anchors,
    no multiline `|` / `>` blocks, and no non-empty flow collections.
    """
    lines = _tokenize(text)
    if not lines:
        return None
    value, index = _parse_block(lines, 0)
    if index != len(lines):
        raise YamlError("unexpected content", lines[index][0])
    return value


def load_yaml_file(path):
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise YamlError(f"cannot read {path}: {exc}") from exc
    try:
        return load_yaml(text)
    except YamlError as exc:
        raise YamlError(f"{path}: {exc}", exc.line) from exc


def dump_yaml(value):
    """Serialize the structures this tool writes (state files)."""
    return "\n".join(_dump_lines(value, 0)) + "\n"


def _tokenize(text):
    lines = []
    for number, raw in enumerate(text.splitlines(), 1):
        if "\t" in raw:
            raise YamlError("tabs are not allowed; indent with spaces", number)
        stripped = _strip_comment(raw).rstrip()
        if not stripped.strip():
            continue
        indent = len(stripped) - len(stripped.lstrip(" "))
        lines.append((number, indent, stripped.strip()))
    return lines


def _strip_comment(line):
    out = []
    quote = None
    i = 0
    while i < len(line):
        char = line[i]
        if quote:
            out.append(char)
            if quote == "'" and char == "'" and i + 1 < len(line) and line[i + 1] == "'":
                out.append(line[i + 1])
                i += 2
                continue
            if char == quote:
                quote = None
            i += 1
            continue
        if char in ("'", '"'):
            quote = char
            out.append(char)
            i += 1
            continue
        if char == "#":
            break
        out.append(char)
        i += 1
    return "".join(out)


def _parse_block(lines, index):
    text = lines[index][2]
    indent = lines[index][1]
    if text.startswith("- ") or text == "-":
        return _parse_list(lines, index, indent)
    return _parse_map(lines, index, indent)


def _parse_list(lines, index, dash_indent):
    items = []
    total = len(lines)
    while (
        index < total
        and lines[index][1] == dash_indent
        and (lines[index][2].startswith("- ") or lines[index][2] == "-")
    ):
        line_no, _, text = lines[index]
        rest = text[2:].strip() if text.startswith("- ") else ""
        index += 1
        key_indent = dash_indent + 2
        if rest == "":
            if index >= total or lines[index][1] <= dash_indent:
                items.append(None)
            else:
                item, index = _parse_block(lines, index)
                items.append(item)
            continue
        if _is_key_line(rest):
            mapping = {}
            index = _fill_map(
                lines, index, key_indent, mapping, pending=(line_no, rest)
            )
            items.append(mapping)
        else:
            items.append(_parse_scalar(rest, line_no))
    return items, index


def _parse_map(lines, index, key_indent):
    if lines[index][1] != key_indent:
        raise YamlError(
            f"expected indent {key_indent} and found {lines[index][1]}",
            lines[index][0],
        )
    mapping = {}
    index = _fill_map(lines, index, key_indent, mapping, pending=None)
    return mapping, index


def _fill_map(lines, index, key_indent, mapping, pending):
    total = len(lines)
    while True:
        if pending is not None:
            line_no, text = pending
            pending = None
        else:
            if index >= total or lines[index][1] != key_indent:
                break
            if lines[index][2].startswith("- ") or lines[index][2] == "-":
                break
            line_no, _, text = lines[index]
            index += 1
        key, raw_value, has_value = _split_key(text, line_no)
        if key in mapping:
            raise YamlError(f"duplicate key '{key}'", line_no)
        if not has_value:
            if index < total and lines[index][1] > key_indent:
                child, index = _parse_block(lines, index)
                mapping[key] = child
            else:
                mapping[key] = None
        else:
            mapping[key] = _parse_scalar(raw_value, line_no)
    return index


def _is_key_line(text):
    try:
        _split_key(text, 0)
    except YamlError:
        return False
    return True


def _split_key(text, line_no):
    quote = None
    for i, char in enumerate(text):
        if quote:
            if char == quote:
                quote = None
            continue
        if char in ("'", '"'):
            quote = char
            continue
        if char == ":":
            key = text[:i].strip()
            rest = text[i + 1 :]
            if not KEY.fullmatch(key):
                raise YamlError(f"invalid key '{key}'", line_no)
            if rest.strip() == "":
                return key, "", False
            return key, rest.strip(), True
    raise YamlError(f"expected 'key:' and found '{text}'", line_no)


def _parse_scalar(text, line_no):
    if text == "[]":
        return []
    if text == "{}":
        return {}
    if text == "true":
        return True
    if text == "false":
        return False
    if text in ("null", "~"):
        return None
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    if len(text) >= 2 and text[0] == text[-1] == '"':
        return _unescape(text[1:-1], line_no)
    if len(text) >= 2 and text[0] == text[-1] == "'":
        return text[1:-1].replace("''", "'")
    if text[:1] in ("'", '"', "[", "{", ">", "|", "&", "*", "!", "%", "@"):
        raise YamlError(f"unsupported scalar '{text}'", line_no)
    return text


def _unescape(text, line_no):
    out = []
    i = 0
    while i < len(text):
        char = text[i]
        if char != "\\":
            out.append(char)
            i += 1
            continue
        if i + 1 >= len(text):
            raise YamlError("dangling escape in a double-quoted string", line_no)
        nxt = text[i + 1]
        if nxt == "n":
            out.append("\n")
        elif nxt == "t":
            out.append("\t")
        elif nxt in ('\\', '"'):
            out.append(nxt)
        else:
            raise YamlError(f"unknown escape '\\{nxt}'", line_no)
        i += 2
    return "".join(out)


def _dump_lines(value, indent):
    pad = " " * indent
    if isinstance(value, dict):
        lines = []
        for key, item in value.items():
            if not KEY.fullmatch(str(key)):
                raise YamlError(f"cannot write key '{key}'")
            if isinstance(item, (dict, list)) and item:
                lines.append(f"{pad}{key}:")
                lines.extend(_dump_lines(item, indent + 2))
            elif item == []:
                lines.append(f"{pad}{key}: []")
            elif item == {}:
                lines.append(f"{pad}{key}: {{}}")
            else:
                lines.append(f"{pad}{key}: {_dump_scalar(item)}")
        return lines
    if isinstance(value, list):
        lines = []
        for item in value:
            if isinstance(item, dict) and item:
                pairs = list(item.items())
                first_key, first_value = pairs[0]
                rest = pairs[1:]
                if isinstance(first_value, (dict, list)) and first_value:
                    lines.append(f"{pad}- {first_key}:")
                    lines.extend(_dump_lines(first_value, indent + 4))
                elif first_value == []:
                    lines.append(f"{pad}- {first_key}: []")
                else:
                    lines.append(f"{pad}- {first_key}: {_dump_scalar(first_value)}")
                for key, child in rest:
                    child_pad = " " * (indent + 2)
                    if isinstance(child, (dict, list)) and child:
                        lines.append(f"{child_pad}{key}:")
                        lines.extend(_dump_lines(child, indent + 4))
                    elif child == []:
                        lines.append(f"{child_pad}{key}: []")
                    else:
                        lines.append(f"{child_pad}{key}: {_dump_scalar(child)}")
            elif isinstance(item, list):
                raise YamlError("cannot write a list nested directly in a list")
            else:
                lines.append(f"{pad}- {_dump_scalar(item)}")
        return lines
    raise YamlError(f"cannot write a {type(value).__name__} at the root")


def _dump_scalar(value):
    if value is True:
        return "true"
    if value is False:
        return "false"
    if value is None:
        return "null"
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    if not isinstance(value, str):
        raise YamlError(f"cannot write a {type(value).__name__}")
    if value == "" or _needs_quotes(value):
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return value


def _needs_quotes(value):
    if value in ("true", "false", "null", "~") or re.fullmatch(r"-?\d+", value):
        return True
    if value[:1] in ("'", '"', "[", "{", ">", "|", "&", "*", "!", "%", "@", "-", "?"):
        return True
    if value != value.strip() or "\n" in value or "#" in value or ":" in value:
        return True
    return False


# Keys of a method that describe the method itself. Every other key (the
# categories, kinds, questions, patterns, importance scale) defines words a
# register may use, and is shared by all methods of the activity (spec 0027).
_METHOD_OWN_KEYS = frozenset(
    {"id", "name", "source", "choose", "extends", "steps", "exit", "optional"}
)


def method_chain(methods, chosen_id, activity_id, path):
    """The methods from the root to `chosen_id`, following `extends`."""
    by_id = {method["id"]: method for method in methods}
    if chosen_id not in by_id:
        listed = ", ".join(by_id)
        raise MethodologyError(
            f"{activity_id} has no method '{chosen_id}'. Its methods are: {listed}."
        )
    chain = []
    seen = set()
    current = by_id[chosen_id]
    while current is not None:
        if current["id"] in seen:
            raise MethodologyError(
                f"{path}: method '{current['id']}' of {activity_id} extends itself"
            )
        seen.add(current["id"])
        chain.insert(0, current)
        parent = current.get("extends")
        current = by_id.get(parent) if parent else None
    return chain


def merged_method(activity, path, chosen=None):
    """The method in use, as the one mapping the scripts read.

    Spec 0025: an activity has `methods`, a list, and each method has an
    id, a name, a source, steps, and exit rules. Spec 0027: the first
    method is the default and `chosen` picks another. A method that
    `extends` another has that method's steps and exit rules first, then
    its own. The words a register may use (categories, relations, kinds,
    questions, patterns) are taken from every method, so a register stays
    valid whichever method is in use. The older single `method` mapping is
    still read. `all` keeps the list, in order; `chain` is the methods in
    use, root first; `chosen` is the id in use.
    """
    activity_id = activity.get("id")
    methods = activity.get("methods")
    if methods is None and isinstance(activity.get("method"), dict) \
            and "all" not in activity["method"]:
        methods = [activity["method"]]
    if methods is None and isinstance(activity.get("method"), dict):
        methods = activity["method"]["all"]
    if not isinstance(methods, list) or not methods:
        raise MethodologyError(f"{path}: {activity_id} is missing method")
    seen = set()
    for index, method in enumerate(methods):
        if not isinstance(method, dict):
            raise MethodologyError(
                f"{path}: each method of {activity_id} must be a mapping"
            )
        method_id = method.get("id")
        if method_id is None and index == 0 and len(methods) == 1:
            method_id = method["id"] = "default"
        if not isinstance(method_id, str) or not method_id:
            raise MethodologyError(f"{path}: a method of {activity_id} is missing id")
        if method_id in seen:
            raise MethodologyError(
                f"{path}: {activity_id} has two methods with id '{method_id}'"
            )
        parent = method.get("extends")
        if parent is not None and parent not in seen:
            raise MethodologyError(
                f"{path}: method '{method_id}' of {activity_id} extends "
                f"'{parent}', which is not an earlier method of the activity"
            )
        seen.add(method_id)
    chosen = chosen or methods[0]["id"]
    chain = method_chain(methods, chosen, activity_id, path)
    merged = {}
    for method in methods:
        for key, value in method.items():
            if key not in _METHOD_OWN_KEYS:
                merged.setdefault(key, value)
    steps = []
    exit_rules = []
    for method in chain:
        steps.extend(method.get("steps") or [])
        for rule in method.get("exit") or []:
            if not any(
                isinstance(known, dict) and isinstance(rule, dict)
                and known.get("id") == rule.get("id")
                for known in exit_rules
            ):
                exit_rules.append(rule)
    top = chain[-1]
    for key in ("id", "name", "source", "choose", "extends"):
        if key in top:
            merged[key] = top[key]
    merged["steps"] = steps
    merged["exit"] = exit_rules
    merged["all"] = methods
    merged["chain"] = chain
    merged["chosen"] = top["id"]
    merged["previous"] = None
    merged["requested"] = False
    return merged


def recorded_method(model_folder, activity, default=None):
    """The method id recorded in the activity's state file.

    None when the activity has no state yet. A state written before
    methods were recorded (spec 0027) followed the default method, so it
    gives `default`.
    """
    outputs = activity.get("outputs")
    relative = outputs.get("state") if isinstance(outputs, dict) else None
    if not isinstance(relative, str) or not relative:
        return None
    path = Path(model_folder) / relative
    if not path.is_file():
        return None
    try:
        state = load_yaml_file(path)
    except YamlError:
        return default
    if not isinstance(state, dict):
        return default
    method = state.get("method")
    return method if isinstance(method, str) and method else default


def choose_method(activity, path, model_folder, requested=None, known_exit=None):
    """Put the method in use on `activity["method"]` (spec 0027).

    `requested` is the method the team asked for, or None to keep the one
    recorded in the activity's state file, or the default when there is
    none. A recorded id the methodology file no longer has falls back to
    the default. `known_exit` is every exit rule id the calling script can
    check; a method with another rule is refused, so a methodology file
    cannot ask for a check that does not exist.
    """
    if isinstance(requested, str):
        requested = requested.strip() or None
    base = merged_method(activity, path)
    ids = [method["id"] for method in base["all"]]
    previous = recorded_method(model_folder, activity, default=ids[0])
    if known_exit is not None:
        for method in base["all"]:
            for rule in method.get("exit") or []:
                rule_id = rule.get("id") if isinstance(rule, dict) else None
                if rule_id not in known_exit:
                    raise MethodologyError(
                        f"{path}: this tool does not check exit rule '{rule_id}' "
                        f"(method '{method['id']}' of {activity.get('id')})"
                    )
    if requested is not None:
        chosen = requested
    elif previous in ids:
        chosen = previous
    else:
        chosen = None
    method = merged_method(activity, path, chosen)
    method["previous"] = previous if previous in ids else None
    method["requested"] = requested is not None
    activity["method"] = method
    return method


def _method_label(method):
    return method.get("name") or method.get("id") or "a method"


def method_lines(activity, command="check"):
    """The method block of a report: the method in use and the others.

    Shared by every activity script, so each report says the same thing
    about methods (spec 0027).
    """
    method = activity["method"]
    chain = method.get("chain") or [method]
    top = chain[-1]
    lines = []
    previous = method.get("previous")
    chosen = method.get("chosen") or top.get("id")
    all_methods = method.get("all") or [top]
    by_id = {item.get("id"): item for item in all_methods}
    if method.get("requested") and previous and previous != chosen:
        old = by_id.get(previous) or {}
        if command == "apply":
            lines.append(
                f"Method changed from {_method_label(old)} to {_method_label(top)}. "
                "The list is kept."
            )
        else:
            lines.append(
                f"With method {_method_label(top)} in place of {_method_label(old)} "
                f"(apply with method {chosen} to change; nothing was written)."
            )
        old_rules = {
            rule.get("id"): rule.get("text")
            for rule in merged_method(
                {"id": "", "methods": all_methods}, "", previous
            )["exit"]
        }
        new_rules = {rule.get("id"): rule.get("text") for rule in method["exit"]}
        added = [text for rid, text in new_rules.items() if rid not in old_rules]
        dropped = [text for rid, text in old_rules.items() if rid not in new_rules]
        for text in added:
            lines.append(f"  Adds the exit rule: {text}")
        for text in dropped:
            lines.append(f"  Drops the exit rule: {text}")
        lines.append("")
    if len(all_methods) > 1:
        heading = f"Method in use: {_method_label(top)} ({chosen})"
        if len(chain) > 1:
            heading += f", which extends {_method_label(chain[-2])}"
        lines.append(heading + ":")
    else:
        lines.append("Method:")
    number = 1
    for item in chain:
        for step in item.get("steps") or []:
            lines.append(f"  {number}. {step['text']}")
            number += 1
    lines.append("")
    others = [item for item in all_methods if item.get("id") != chosen]
    if others:
        lines.append("Other methods (apply with method <id> to change; the list is kept):")
        in_chain = {item.get("id") for item in chain}
        for item in others:
            relation = ""
            if item.get("id") in in_chain:
                relation = " Simpler: drops the extra exit rules."
            elif chosen in {
                link.get("id")
                for link in method_chain(
                    all_methods, item["id"], activity.get("id"), ""
                )
            }:
                relation = " Extends the method in use: keeps everything and adds to it."
            choose = item.get("choose")
            text = f"  - {item.get('id')}: {_method_label(item)}.{relation}"
            if choose:
                text += f" {choose}"
            lines.append(text)
        lines.append("")
    return lines


def load_methodology(path, activity_id=None):
    """Return (methodology id, activity) for one of the two activities here."""
    activity_id = activity_id or ACTIVITY_ID
    methodology_id, identify, needs = _load_activities(path)
    if activity_id == ACTIVITY_ID:
        return methodology_id, identify
    if activity_id == NEEDS_ACTIVITY_ID:
        return methodology_id, needs
    raise MethodologyError(f"{path}: this tool does not run activity '{activity_id}'")


def _load_activities(path):
    data = load_yaml_file(path)
    if not isinstance(data, dict):
        raise MethodologyError(f"{path}: the methodology file must be a mapping")
    methodology_id = data.get("id")
    if not isinstance(methodology_id, str) or not methodology_id:
        raise MethodologyError(f"{path}: missing methodology id")
    activities = data.get("activities")
    if not isinstance(activities, list):
        raise MethodologyError(f"{path}: activities must be a list")
    found = []
    for wanted in (ACTIVITY_ID, NEEDS_ACTIVITY_ID):
        matches = [
            item for item in activities
            if isinstance(item, dict) and item.get("id") == wanted
        ]
        if len(matches) != 1:
            raise MethodologyError(f"{path}: expected exactly one activity '{wanted}'")
        activity = matches[0]
        activity["method"] = merged_method(activity, path)
        found.append(activity)
    identify, needs = found
    _require_identify(identify, path)
    _require_needs(needs, identify, path)
    return methodology_id, identify, needs


def _require_steps(activity, path):
    steps = activity["method"].get("steps")
    if not isinstance(steps, list) or not steps:
        raise MethodologyError(f"{path}: {activity['id']} needs at least one method step")
    for method in activity["method"]["all"]:
        for step in method.get("steps") or []:
            if not isinstance(step, dict) or not isinstance(step.get("text"), str):
                raise MethodologyError(f"{path}: each method step needs a text")


def _require_exit(activity, expected, path):
    exit_rules = activity["method"].get("exit")
    if not isinstance(exit_rules, list):
        raise MethodologyError(f"{path}: {activity['id']} method.exit must be a list")
    found = []
    for rule in exit_rules:
        if not isinstance(rule, dict) or not isinstance(rule.get("id"), str):
            raise MethodologyError(f"{path}: each exit rule needs an id")
        if not isinstance(rule.get("text"), str):
            raise MethodologyError(f"{path}: exit rule '{rule.get('id')}' needs text")
        if rule["id"] not in expected:
            raise MethodologyError(
                f"{path}: this tool does not check exit rule '{rule['id']}'"
            )
        found.append(rule["id"])
    missing = [rule_id for rule_id in expected if rule_id not in found]
    if missing:
        raise MethodologyError(
            f"{path}: {activity['id']} is missing exit rules: {', '.join(missing)}"
        )


def _require_outputs(activity, keys, path):
    register = activity.get("register")
    outputs = activity.get("outputs")
    if not isinstance(register, str) or not register:
        raise MethodologyError(f"{path}: {activity['id']} is missing register")
    if not isinstance(outputs, dict):
        raise MethodologyError(f"{path}: {activity['id']} outputs must be a mapping")
    for key in keys:
        if not isinstance(outputs.get(key), str) or not outputs[key]:
            raise MethodologyError(f"{path}: outputs.{key} must be a relative path")
    for label, relative in (("register", register), *outputs.items()):
        _relative_path(relative, label)


def _require_identify(activity, path):
    _require_steps(activity, path)
    method = activity["method"]
    categories = method.get("categories")
    if not isinstance(categories, list) or not categories:
        raise MethodologyError(f"{path}: {ACTIVITY_ID} needs categories")
    seen = set()
    for category in categories:
        if not isinstance(category, dict):
            raise MethodologyError(f"{path}: a category must be a mapping")
        cid = category.get("id")
        sysml = category.get("sysml")
        label = category.get("label")
        if not isinstance(cid, str) or not cid:
            raise MethodologyError(f"{path}: a category is missing id")
        if cid in seen:
            raise MethodologyError(f"{path}: duplicate category '{cid}'")
        seen.add(cid)
        if not isinstance(label, str) or not label:
            raise MethodologyError(f"{path}: category '{cid}' is missing label")
        if not isinstance(sysml, str) or not IDENT.fullmatch(sysml):
            raise MethodologyError(
                f"{path}: category '{cid}' sysml name must be UpperCamelCase"
            )
        doc = category.get("doc", "")
        if not isinstance(doc, str):
            raise MethodologyError(f"{path}: category '{cid}' doc must be a string")
        _reject_doc(doc, f"category '{cid}' doc")
    relations = method.get("relations", [])
    if not isinstance(relations, list):
        raise MethodologyError(f"{path}: {ACTIVITY_ID} relations must be a list")
    seen = set()
    for relation in relations:
        if not isinstance(relation, dict) or not isinstance(relation.get("id"), str):
            raise MethodologyError(f"{path}: each relation needs an id")
        if relation["id"] in seen:
            raise MethodologyError(f"{path}: duplicate relation '{relation['id']}'")
        seen.add(relation["id"])
        if not isinstance(relation.get("label"), str) or not relation["label"]:
            raise MethodologyError(
                f"{path}: relation '{relation['id']}' is missing label"
            )
        _reject_doc(relation["label"], f"relation '{relation['id']}' label")
    questions = method.get("questions", [])
    if not isinstance(questions, list):
        raise MethodologyError(f"{path}: {ACTIVITY_ID} questions must be a list")
    for question in questions:
        if not isinstance(question, dict) or not isinstance(question.get("id"), str):
            raise MethodologyError(f"{path}: each guiding question needs an id")
        if not isinstance(question.get("text"), str) or not question["text"]:
            raise MethodologyError(
                f"{path}: guiding question '{question['id']}' needs text"
            )
        if question["id"] not in QUESTION_IDS:
            raise MethodologyError(
                f"{path}: this tool does not check guiding question '{question['id']}'"
            )
    _require_exit(activity, STAKEHOLDER_EXIT_IDS, path)
    _require_outputs(activity, ("stakeholders", "view", "state"), path)


def _require_needs(activity, identify, path):
    _require_steps(activity, path)
    _require_exit(activity, NEEDS_EXIT_IDS, path)
    _require_outputs(activity, ("needs", "view", "state"), path)
    if activity["register"] != identify["register"]:
        raise MethodologyError(
            f"{path}: {NEEDS_ACTIVITY_ID} and {ACTIVITY_ID} must share one register"
        )


def _relative_path(relative, label):
    path = Path(relative)
    if path.is_absolute() or ".." in path.parts or path.parts == ():
        raise MethodologyError(f"{label} must stay inside the model folder: {relative}")
    return path


def _reject_doc(text, where):
    if "/*" in text or "*/" in text:
        raise MethodologyError(f"{where} cannot contain a comment delimiter")


def validate_register(register, methodology_path=None):
    """Return error strings for a register mapping. Empty means it can be applied."""
    if not isinstance(register, dict):
        return ["the list must be a mapping"]
    _methodology_id, activity = load_methodology(
        methodology_path or DEFAULT_METHODOLOGY
    )
    errors, _people, _system = _read_register(activity, register)
    return errors


def execute(command, model_folder, methodology_path=None, activity_id=None,
            method=None, register=None, keep=None):
    """Run `check` or `apply`. `apply` writes Result.files; `check` does not.

    `activity_id` is identify-stakeholders (the default) or
    define-stakeholder-needs. Both read the same list. `method` picks one
    of the activity's methods; None keeps the recorded one (spec 0027).
    `register` is the list as it should be; None keeps what the model says.
    `keep` says which one is right when a project still has a register that
    disagrees with the model (spec 0113).
    """
    if command not in ("check", "apply"):
        raise MethodologyError(f"unknown command '{command}'")
    activity_id = activity_id or ACTIVITY_ID
    if activity_id not in (ACTIVITY_ID, NEEDS_ACTIVITY_ID):
        raise MethodologyError(f"this tool does not run activity '{activity_id}'")
    phase = "needs" if activity_id == NEEDS_ACTIVITY_ID else "stakeholders"
    methodology_path = Path(methodology_path or DEFAULT_METHODOLOGY)
    model_folder = Path(model_folder)
    try:
        if not model_folder.is_dir():
            return Result(1, f"model folder does not exist: {model_folder}\n", [])
        methodology_id, identify, needs = _load_activities(methodology_path)
        choose_method(
            identify, methodology_path, model_folder,
            method if phase == "stakeholders" else None,
            STAKEHOLDER_KNOWN_EXIT,
        )
        choose_method(
            needs, methodology_path, model_folder,
            method if phase == "needs" else None,
            NEEDS_KNOWN_EXIT,
        )
        result = _analyse(model_folder, methodology_path, methodology_id, identify, needs,
                          phase, command, register, keep)
    except st.SysmlTextError as exc:
        return Result(1, f"{exc}\nNothing was changed.\n", [])
    except (YamlError, MethodologyError, ValueError) as exc:
        return Result(1, f"{exc}\n", [])
    if command == "apply":
        record.write(model_folder, result.files, result.removed)
    return result


def load(model_folder, methodology_path=None, keep=None):
    """The stakeholders and their needs as a mapping, or None before there are any.

    From the register while a project still has one, else from the model.
    Other activities and the chat read the list through this. It raises
    YamlError, MethodologyError or SysmlTextError when it cannot be read.
    """
    _mid, identify = load_methodology(methodology_path or DEFAULT_METHODOLOGY)
    current, _conflicts, _found, _rel = _current(Path(model_folder), identify, keep)
    return current


def _legacy_register(model_folder, identify):
    """(the mapping in process/stakeholders.yaml or None, its relative path)."""
    relative = _relative_path(identify["register"], "register")
    path = model_folder / relative
    if not path.is_file():
        return None, relative
    data = load_yaml_file(path)
    if not isinstance(data, dict):
        raise MethodologyError(f"{relative.as_posix()}: the register must be a mapping")
    return data, relative


def _current(model_folder, identify, keep=None):
    """(the list to go on with, conflict lines, what the model says, register path)."""
    model = st.Model(model_folder)
    found = read_model(model, identify)
    register, relative = _legacy_register(model_folder, identify)
    if register is None:
        return (found.register if found else None), [], found, None
    if found is None:
        return register, [], found, relative
    errors, people, system = _read_register(identify, register)
    if errors:
        return register, [], found, relative
    # what the tool wrote from the register before spec 0113, read back
    places = _places(model, identify, people, system)
    pending = {}
    old = _prose(model)
    if STAKEHOLDERS_FILE in model:
        pending[STAKEHOLDERS_FILE] = _stakeholders_sysml(identify, people, system, places, old)
    if NEEDS_FILE in model:
        pending[NEEDS_FILE] = _needs_sysml(people, system, places, old)
    expected = read_model(st.Model(model_folder, pending), identify)
    current, conflicts = record.settle(
        register, expected.register, found.register, keep)
    return current, conflicts, found, relative


STAKEHOLDERS_FILE = "stakeholders.sysml"
NEEDS_FILE = "stakeholder_needs.sysml"


def _prose(model):
    """True while the files still hold the text the old tool wrote."""
    return any(st.is_generated(model.texts.get(name)) for name in (STAKEHOLDERS_FILE, NEEDS_FILE))


# Every field a list before spec 0113 could have
REGISTER_FIELDS = ("system", "stakeholders", "name", "description", "category", "interacts", "relation",
                   "needs", "id", "text", "primary", "importance", "statement", "also_stated_by")


def _analyse(model_folder, methodology_path, methodology_id, identify, needs_activity,
             phase, command, register=None, keep=None):
    activity = needs_activity if phase == "needs" else identify
    current, conflicts, found, register_rel = _current(model_folder, identify, keep)
    if conflicts and keep is None and command == "apply":
        return Result(1, record.Conflict(register_rel.as_posix(), conflicts)
                      .report(activity["name"]), [])
    desired = current if register is None else register
    errors, people, system = _read_register(identify, desired if desired is not None else {})
    if errors:
        lines = [f"{activity['name']} was not applied.", "", "The list has errors:"]
        lines.extend(f"  - {error}" for error in errors)
        lines.append("")
        lines.append("Nothing was changed.")
        return Result(1, "\n".join(lines) + "\n", [])
    known = {entry["name"] for entry in (found.register["stakeholders"] if found else [])}
    if any(p["name"] not in known and not p["description"] for p in people) \
            and (model_folder / CONTEXT_FILE).is_file():
        # Somebody from the context joins the list: their definition moves
        # here, with its description.
        described = _context().descriptions(model_folder, methodology_path)
        for person in people:
            if person["name"] not in known and not person["description"]:
                person["description"] = described.get(person["name"], "")
    rules = _exit_rules(activity, people, phase)
    status = "done" if all(rule["met"] for rule in rules) else "open"
    files = []
    removed = []
    model_outputs = []
    notes = list(found.notes) if found else []
    notes += record.unknown_fields(model_folder, register_rel, load_yaml_file, REGISTER_FIELDS)
    view_ids = {}
    legacy_needs = Path(LEGACY_NEEDS_FILE)
    before = found.register if found else None
    if people or found:
        model = st.Model(model_folder)
        places = _places(model, identify, people, system, found)
        # The needs file belongs to the needs activity. The stakeholder
        # activity keeps it in step with the list once it exists, so the
        # model never lists a need of a stakeholder that is gone.
        writes_needs = (
            phase == "needs"
            or any(person["needs"] for person in people)
            or NEEDS_FILE in model
            or LEGACY_NEEDS_FILE in model
        )
        texts, more = _merged_files(model, identify, found, people, system, places, writes_needs)
        notes += more
        if writes_needs and LEGACY_NEEDS_FILE in model:
            removed.append(legacy_needs)
        after = st.Model(model_folder, {**texts, **{f.as_posix(): None for f in removed}})
        _check_read_back(identify, after, people, system, places)
        follow, view_ids = _context_follows(model_folder, methodology_path, texts)
        texts.update(follow)
        files.extend((Path(name), text) for name, text in texts.items()
                     if text != model.texts.get(name))
        model_outputs.append(identify["outputs"]["stakeholders"])
        if writes_needs:
            model_outputs.append(needs_activity["outputs"]["needs"])
        view_rel = _relative_path(activity["outputs"]["view"], "outputs.view")
        if view_ids:
            files.extend((path, text) for path, text in record.renamed_ids(model_folder, view_ids)
                         if path != view_rel)
        files.append((
            view_rel,
            _view_text(
                model_folder / view_rel, people, places.elsewhere,
                _drawn_categories(identify, people), view_ids,
            ),
        ))
        model_outputs.append(activity["outputs"]["view"])
    if register_rel is not None:
        removed.append(register_rel)
    state = _state(methodology_id, activity, status, system, people, rules, model_outputs)
    state_rel = _relative_path(activity["outputs"]["state"], "outputs.state")
    files.append((state_rel, _state_text(state)))
    legacy_state = Path(LEGACY_STATE_FILE)
    if state_rel != legacy_state and (model_folder / legacy_state).is_file():
        # One old state file becomes two. Write the other activity's state
        # as well, so no activity loses its status when the old file goes.
        other = identify if phase == "needs" else needs_activity
        other_phase = "stakeholders" if phase == "needs" else "needs"
        other_rules = _exit_rules(other, people, other_phase)
        other_status = "done" if all(rule["met"] for rule in other_rules) else "open"
        other_rel = _relative_path(other["outputs"]["state"], "outputs.state")
        if not (model_folder / other_rel).is_file():
            files.append((other_rel, _state_text(_state(
                methodology_id, other, other_status, system, people,
                other_rules, model_outputs,
            ))))
        removed.append(legacy_state)
    changes = record.change_lines(before, to_register(people, system)) if people or found else []
    notes += record.dangling(model_folder, files, removed)
    report = _report(activity, phase, status, people, rules, files, removed, command,
                     changes, notes, conflicts if command == "check" else [])
    code = 0 if status == "done" else 2
    return Result(code, report, files, removed)


def to_register(people, system):
    """The validated list as the plain mapping the tools pass around."""
    entries = []
    for person in people:
        entry = {"name": person["name"]}
        for field, value in (("category", person["category_id"]),
                             ("relation", person["relation_id"]),
                             ("interacts", person["interacts"]),
                             ("description", person["description"])):
            if value not in (None, ""):
                entry[field] = value
        entry["needs"] = [dict(need) for need in person["needs"]]
        entries.append(entry)
    return {"system": system, "stakeholders": entries}


# ------------------------------------------------------------ reading the model

class Found:
    """The list as the model has it, and how the files spell it."""

    def __init__(self, register, roles, primaries, notes):
        self.register = register
        self.roles = roles          # stakeholder -> its part in OperationalContext
        self.primaries = primaries  # phrase -> the name of the primary need
        self.notes = notes          # what was seen and not read


class Places:
    """Where names are defined that these two files use."""

    def __init__(self, owner, elsewhere, roles=None, primaries=None):
        self.owner = owner            # the package that defines the system, or ""
        self.elsewhere = elsewhere    # stakeholder -> package, for one defined outside
        self.roles = roles or {}
        self.primaries = primaries or {}

    def role(self, name):
        return self.roles.get(name) or _role(name)

    def primary(self, phrase):
        return self.primaries.get(phrase) or primary_name(phrase)

    def packages(self):
        """The packages to import besides Stakeholders."""
        found = [self.owner] if self.owner else []
        return found + sorted(set(self.elsewhere.values()) - set(found))


def _ancestors(name, supers):
    """The supertypes of a definition, the nearest first."""
    found, queue = [], list(supers.get(name, ()))
    while queue:
        parent = queue.pop(0)
        if parent not in found:
            found.append(parent)
            queue.extend(supers.get(parent, ()))
    return found


_CONTEXT_KINDS = {"ExternalEntity", "Person", "ExternalSystem", "Environment"}


def _is_context_def(statement):
    """True for a definition the context activity wrote in context.sysml."""
    return bool({st.last(n) for n in statement.info.supers} & _CONTEXT_KINDS)


def read_model(model, identify):
    """The stakeholders and needs in the .sysml files as a Found, or None.

    None when there is no package Stakeholders. A person is a part def that
    specializes Stakeholder, in any file, or one OperationalContext lists.
    """
    document = model.document(STAKEHOLDERS_FILE)
    package = document.package(PACKAGE) if document else None
    if package is None:
        return None
    prose = st.is_generated(model.texts[STAKEHOLDERS_FILE])
    method = identify["method"]
    categories = {item["sysml"]: item["id"] for item in method["categories"]}
    categories[OTHER_DEF] = OTHER_CATEGORY
    notes = []
    defs, supers = {}, {}
    for file, _package, statement in model.definitions("part def"):
        name = statement.info.name
        own = file == STAKEHOLDERS_FILE
        if name not in defs or own and defs[name][0] != STAKEHOLDERS_FILE:
            defs[name] = (file, statement)
            supers[name] = [st.last(n) for n in statement.info.supers]
    context = defs.get(CONTEXT_DEF)
    listed, roles = [], {}
    for part in st.members(context[1], "part") if context else []:
        for type_name in part.info.types[:1]:
            listed.append(st.last(type_name))
            roles.setdefault(st.last(type_name), part.info.name)

    def is_person(name):
        return (name in defs and name != BASE_DEF and name not in categories
                and "abstract" not in defs[name][1].info.prefixes
                and BASE_DEF in _ancestors(name, supers))

    system = _read_system(model, listed, is_person)
    names = [n for n in listed if n in defs and n != system]
    names += [n for n in defs if n not in names and n != system and is_person(n)]
    entries = []
    for name in names:
        file, statement = defs[name]
        entry = {"name": name}
        if is_person(name):
            entry.update(_read_person(statement, _ancestors(name, supers), categories,
                                      method, prose or st.is_generated(model.texts[file])))
        entry["needs"] = []
        entries.append(entry)
    for statement in package.children or []:
        info = statement.info
        if (info.what == "part def" and info.name not in names
                and info.name not in (system, BASE_DEF, CONTEXT_DEF)
                and info.name not in categories and "abstract" not in info.prefixes):
            notes.append(f"{STAKEHOLDERS_FILE} line {statement.line}: {info.name} is not on the "
                         f"list, because it does not specialize {BASE_DEF}.")
    primaries = _read_needs_file(model, entries, notes)
    for file, problem in model.unreadable.items():
        notes.append(f"{file} was not read: {problem}")
    return Found({"system": system or SYSTEM_DEFAULT, "stakeholders": entries},
                 roles, primaries, notes)


def _read_system(model, listed, is_person):
    """The system: the subject of the needs, or the part that is no stakeholder."""
    for file, name in ((NEEDS_FILE, NEEDS_PACKAGE),):
        document = model.document(file)
        package = document.package(name) if document else None
        for statement in package.children if package else []:
            for subject in st.members(statement, "subject"):
                if subject.info.types:
                    return st.last(subject.info.types[0])
    for name in listed:
        if not is_person(name):
            return name
    return ""


def _read_person(statement, ancestors, categories, method, prose):
    entry = {}
    description = st.docs(statement).get("", "")
    category = next((categories[n] for n in ancestors if n in categories), None)
    relation = st.word_value(st.attribute(statement, "relation"))
    if prose:
        # the sentences the old tool put after the description
        for item in method.get("relations") or []:
            sentence = f"Relation: {item['label']}."
            if description.endswith(sentence):
                relation = relation or item["id"]
                description = description[:-len(sentence)].rstrip()
        match = re.search(r"(?:^|\s)Category: ([^.]*)\.$", description)
        if match:
            if match.group(1) == "Other" and category is None:
                category = OTHER_CATEGORY
            description = description[:match.start()].rstrip()
    interacts = st.word_value(st.attribute(statement, "interacts"))
    if category:
        entry["category"] = category
    if relation:
        entry["relation"] = relation
    if interacts in ("true", "false"):
        entry["interacts"] = interacts == "true"
    if description:
        entry["description"] = description
    return entry


_OLD_NEED = re.compile(
    r"^(?P<text>.*?)(?: Stakeholder: [^.]*\.)?(?: Also stated by:? [^.]*\.)?(?: Primary need: [^.]*\.)?"
    r"(?: Importance: (?P<importance>[1-5]) of 5\.)?(?: In their words: (?P<statement>.*))?$", re.S)


def _read_needs_file(model, entries, notes):
    """Put the needs in ``entries``. Returns {phrase: name of the primary need}."""
    document = model.document(NEEDS_FILE)
    package = document.package(NEEDS_PACKAGE) if document else None
    if package is None:
        return {}
    prose = st.is_generated(model.texts[NEEDS_FILE])
    by_name = {entry["name"]: entry for entry in entries}
    needs, plain = {}, {}
    for statement in package.children or []:
        info = statement.info
        if info.what != "requirement":
            continue
        if not info.short:
            plain[info.name] = statement
            continue
        people = [st.last((s.info.types or [s.info.name])[0])
                  for s in st.members(statement, "stakeholder")]
        owners = [n for n in people if n in by_name]
        for name in people:
            if name not in by_name:
                notes.append(f"{NEEDS_FILE} line {statement.line}: {info.short} names {name}, "
                             "who is not on the stakeholder list.")
        if not owners:
            notes.append(f"{NEEDS_FILE} line {statement.line}: {info.short} {info.name} names no "
                         "stakeholder on the list, so it is not read.")
            continue
        text = st.docs(statement).get("", "")
        need = {"id": info.short, "name": info.name, "text": text}
        importance = st.word_value(st.attribute(statement, "importance"))
        words = st.text_value(st.attribute(statement, "statement"))
        if prose:
            match = _OLD_NEED.match(text)
            need["text"] = match.group("text").strip()
            importance = importance or match.group("importance")
            words = words or match.group("statement")
        if importance and importance.isdigit():
            need["importance"] = int(importance)
        if words and not _same_text(words, need["text"]):
            need["statement"] = words
        if len(owners) > 1:
            need["also_stated_by"] = [n for n in owners[1:] if n != owners[0]]
        by_name[owners[0]]["needs"].append(need)
        needs[info.name] = needs[info.short] = need
    primaries = {}
    for statement in st.members(package, "dependency"):
        info = statement.info
        if "#refinement" not in info.prefixes or len(info.ends) != 2:
            continue
        need, group = needs.get(st.last(info.ends[0])), plain.get(st.last(info.ends[1]))
        if need is None or group is None:
            continue
        phrase = st.docs(group).get("", "")
        match = re.match(r"Primary need: (.*?)\.(?: Groups .*)?$", phrase, re.S)
        phrase = match.group(1) if match else phrase.rstrip(".") or _name_words(group.info.name)
        need["primary"] = phrase
        primaries[phrase] = group.info.name
    return primaries


def _places(model, identify, people, system, found=None):
    """Where the system and the stakeholders are defined."""
    owner = ""
    own = False
    defined = {}
    for file, package, statement in model.definitions("part def"):
        name = statement.info.name
        if name == system:
            if file == STAKEHOLDERS_FILE:
                own = True
            elif not owner:
                owner = package
        if file == STAKEHOLDERS_FILE:
            defined[name] = None
        elif name not in defined:
            movable = file == CONTEXT_FILE and _is_context_def(statement)
            base = {st.last(n) for n in statement.info.supers}
            known = {BASE_DEF, OTHER_DEF} | {c["sysml"] for c in identify["method"]["categories"]}
            if file == CONTEXT_FILE or base & known:
                defined[name] = package if not movable or _prose(model) else None
    names = {person["name"] for person in people}
    elsewhere = {n: p for n, p in defined.items() if p and n in names}
    return Places("" if own else owner, elsewhere,
                  found.roles if found else None, found.primaries if found else None)


def _merged_files(model, identify, found, people, system, places, writes_needs):
    """({file: new text}, notes): the difference from what the model says, in place."""
    old_form = _prose(model)
    texts, notes = {}, []
    here = Places(places.owner, {} if old_form else places.elsewhere,
                  places.roles, places.primaries)
    if found:
        _errors, was, was_system = _read_register(identify, found.register)
        if _errors:
            raise MethodologyError(
                "The list in the model has errors:\n  - " + "\n  - ".join(_errors))
        was_places = _places(model, identify, was, was_system, found)
    wanted = {STAKEHOLDERS_FILE: _stakeholders_sysml(identify, people, system, here)}
    if writes_needs:
        wanted[NEEDS_FILE] = _needs_sysml(people, system, here)
    for name, new in wanted.items():
        text = model.texts.get(name)
        if not found and st.is_generated(text):
            text = None
        if text is None or not found:
            texts[name], more = st.merge(text, new, new, name)
        else:
            base = (_stakeholders_sysml(identify, was, was_system, was_places, old_form)
                    if name == STAKEHOLDERS_FILE
                    else _needs_sysml(was, was_system, was_places, old_form))
            texts[name], more = st.merge(text, base, new, name)
        notes += more
    if not writes_needs and NEEDS_FILE in texts:
        texts.pop(NEEDS_FILE)
    return texts, notes


def _check_read_back(identify, model, people, system, places):
    """Refuse when the changed files do not say the list that was asked for."""
    found = read_model(model, identify)
    outside = [f"{name} (package {package})" for name, package in places.elsewhere.items()]
    hint = ("\nThese are defined in a file this activity does not write: "
            + ", ".join(outside) + ". Change them there.") if outside else ""
    record.check_read_back(to_register(people, system), found.register if found else None,
                           "The list", hint)


def _context_follows(model_folder, methodology_path, texts):
    """({file: text}, {old id: new id}) when a person moved to or from the context.

    The context activity defines a person who is not a stakeholder. Once
    they are one, the definition is in stakeholders.sysml, and the context
    names it (spec 0113).
    """
    if CONTEXT_FILE not in {path.name for path in model_folder.glob("*.sysml")}:
        return {}, {}
    return _context().follow(model_folder, methodology_path, texts)


_CONTEXT = None


def _context():
    """The context script, loaded when it is needed."""
    global _CONTEXT
    if _CONTEXT is None:
        path = Path(__file__).resolve().parent / "context_diagram.py"
        spec = importlib.util.spec_from_file_location("context_diagram_for_stakeholders", path)
        _CONTEXT = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_CONTEXT)
    return _CONTEXT


def _read_register(activity, register):
    errors = []
    if not isinstance(register, dict):
        return ["the list must be a mapping"], [], None
    categories = {item["id"]: item for item in activity["method"]["categories"]}
    relations = {item["id"]: item for item in activity["method"].get("relations") or []}
    reserved = {BASE_DEF, CONTEXT_DEF, NEED_DEF, OTHER_DEF, RELATION_DEF}
    reserved.update(item["sysml"] for item in categories.values())
    system = register.get("system", SYSTEM_DEFAULT)
    if not isinstance(system, str) or not IDENT.fullmatch(system):
        errors.append(
            f"system must be an UpperCamelCase name, got {system!r}"
        )
        system = None
    elif system in reserved:
        errors.append(f"system name '{system}' is used by the generated model")
        system = None
    raw_people = register.get("stakeholders", [])
    if raw_people is None:
        raw_people = []
    if not isinstance(raw_people, list):
        errors.append("stakeholders must be a list")
        return errors, [], system
    people = []
    seen_names = set()
    seen_need_ids = set()
    seen_need_names = set()
    listed = ", ".join(categories)
    for index, raw in enumerate(raw_people):
        where = f"stakeholders[{index}]"
        if not isinstance(raw, dict):
            errors.append(f"{where} must be a mapping")
            continue
        name = raw.get("name")
        if not isinstance(name, str) or not IDENT.fullmatch(name):
            errors.append(
                f"{where}.name must be UpperCamelCase, got {name!r}"
            )
            continue
        where = name
        if name in seen_names:
            errors.append(f"duplicate stakeholder '{name}'")
            continue
        if name in reserved or name == system:
            errors.append(f"stakeholder name '{name}' is used by the generated model")
            continue
        seen_names.add(name)
        description = raw.get("description", "")
        if description is None:
            description = ""
        if not isinstance(description, str):
            errors.append(f"{name}.description must be a string")
            description = ""
        else:
            try:
                _reject_doc(description, f"{name}.description")
            except MethodologyError as exc:
                errors.append(str(exc))
        category_id = raw.get("category")
        category = None
        if category_id in (None, ""):
            category_id = None
        elif not isinstance(category_id, str):
            errors.append(
                f"{name}.category {category_id!r} is not one of {listed}, or other"
            )
            category_id = None
        elif category_id == OTHER_CATEGORY:
            category = None
        elif category_id not in categories:
            errors.append(
                f"{name}.category {category_id!r} is not one of {listed}, or other"
            )
            category_id = None
        else:
            category = categories[category_id]
        interacts = raw.get("interacts", None)
        if interacts in (None, ""):
            interacts = None
        elif not isinstance(interacts, bool):
            errors.append(
                f"{name}.interacts must be true or false, got {interacts!r}"
            )
            interacts = None
        relation_id = raw.get("relation")
        if relation_id in (None, ""):
            relation_id = None
        elif not isinstance(relation_id, str) or relation_id not in relations:
            errors.append(
                f"{name}.relation {relation_id!r} is not one of {', '.join(relations) or 'none defined'}"
            )
            relation_id = None
        needs, need_errors = _read_needs(
            name, raw.get("needs", []), seen_need_ids, seen_need_names
        )
        errors.extend(need_errors)
        people.append({
            "name": name,
            "description": description.strip(),
            "category_id": category_id,
            "category": category,
            "relation_id": relation_id,
            "relation": relations.get(relation_id) if relation_id else None,
            "interacts": interacts,
            "needs": needs,
        })
    for person in people:
        for need in person["needs"]:
            if need["name"] in seen_names or need["name"] == system or need["name"] in reserved:
                errors.append(
                    f"{person['name']} need '{need['name']}' collides with another element name"
                )
    for person in people:
        for need in person["needs"]:
            others = [name for name in need.get("also_stated_by") or []
                      if name != person["name"]]
            for name in others:
                if name not in seen_names:
                    errors.append(
                        f"{need['id']} also_stated_by names '{name}', "
                        "who is not on the stakeholder list"
                    )
            if others:
                need["also_stated_by"] = others
            else:
                need.pop("also_stated_by", None)
    taken = set(seen_names) | set(reserved) | {system}
    taken.update(need["name"] for person in people for need in person["needs"])
    for person in people:
        for need in person["needs"]:
            if not need.get("primary"):
                continue
            name = primary_name(need["primary"])
            if name in taken:
                errors.append(
                    f"{need['id']} primary need '{need['primary']}' would be named "
                    f"{name}, which is already a stakeholder, a need, or the system"
                )
    if errors:
        return errors, [], system
    return [], people, system


def _read_needs(owner, raw_needs, seen_ids, seen_names):
    if raw_needs is None:
        raw_needs = []
    if not isinstance(raw_needs, list):
        return [], [f"{owner}.needs must be a list"]
    needs = []
    errors = []
    for index, raw in enumerate(raw_needs):
        where = f"{owner}.needs[{index}]"
        if not isinstance(raw, dict):
            errors.append(f"{where} must be a mapping")
            continue
        need_id = raw.get("id")
        name = raw.get("name")
        text = raw.get("text")
        if not isinstance(need_id, str) or not NEED_ID.fullmatch(need_id):
            errors.append(f"{where}.id must be a short name such as NEED-1, got {need_id!r}")
            continue
        if not isinstance(name, str) or not IDENT.fullmatch(name):
            errors.append(f"{where}.name must be UpperCamelCase, got {name!r}")
            continue
        if not isinstance(text, str):
            errors.append(f"{where}.text must be a string, got {text!r}")
            continue
        try:
            _reject_doc(text, f"{where}.text")
        except MethodologyError as exc:
            errors.append(str(exc))
            continue
        if need_id in seen_ids:
            errors.append(f"duplicate need id '{need_id}'")
            continue
        if name in seen_names:
            errors.append(f"duplicate need name '{name}'")
            continue
        extra, extra_errors = _read_need_extras(where, raw)
        if extra_errors:
            errors.extend(extra_errors)
            continue
        seen_ids.add(need_id)
        seen_names.add(name)
        need = {"id": need_id, "name": name, "text": " ".join(text.split())}
        need.update(extra)
        # The doc is the need. The same sentence is not also a statement.
        if _same_text(need.get("statement"), need["text"]):
            need.pop("statement", None)
        needs.append(need)
    return needs, errors


def primary_name(phrase):
    """`Protects the vaccines` -> `ProtectsTheVaccines`; '' when nothing is left."""
    words = re.findall(r"[A-Za-z0-9]+", phrase or "")
    name = "".join(word[:1].upper() + word[1:] for word in words)
    if name and not name[0].isalpha():
        name = "Need" + name
    return name


def _read_need_extras(where, raw):
    """The fields the five-step method adds to a need (spec 0027).

    They are read whichever method is in use, so a register keeps them
    when the team switches back to the simpler method.
    """
    extra = {}
    errors = []
    primary = raw.get("primary")
    if primary not in (None, ""):
        if not isinstance(primary, str):
            errors.append(f"{where}.primary must be a short phrase, got {primary!r}")
        else:
            phrase = " ".join(primary.split())
            if len(phrase) > PRIMARY_MAX:
                errors.append(
                    f"{where}.primary is longer than {PRIMARY_MAX} characters"
                )
            elif not primary_name(phrase):
                errors.append(f"{where}.primary must contain a word, got {primary!r}")
            else:
                try:
                    _reject_doc(phrase, f"{where}.primary")
                except MethodologyError as exc:
                    errors.append(str(exc))
                else:
                    extra["primary"] = phrase
    importance = raw.get("importance")
    if importance not in (None, ""):
        if isinstance(importance, str) and importance.strip().isdigit():
            importance = int(importance.strip())
        if isinstance(importance, bool) or importance not in IMPORTANCE_VALUES:
            errors.append(
                f"{where}.importance must be a whole number from 1 to 5, got {raw.get('importance')!r}"
            )
        else:
            extra["importance"] = importance
    statement = raw.get("statement")
    if statement not in (None, ""):
        if not isinstance(statement, str):
            errors.append(f"{where}.statement must be a string, got {statement!r}")
        else:
            try:
                _reject_doc(statement, f"{where}.statement")
            except MethodologyError as exc:
                errors.append(str(exc))
            else:
                extra["statement"] = " ".join(statement.split())
    # Other stakeholders who share the need (spec 0037). The need stays
    # under the stakeholder who stated it first.
    also = raw.get("also_stated_by")
    if also not in (None, "", []):
        if isinstance(also, str):
            also = [also]
        if not isinstance(also, list) or not all(
            isinstance(name, str) and IDENT.fullmatch(name) for name in also
        ):
            errors.append(
                f"{where}.also_stated_by must be a list of stakeholder names, got {also!r}"
            )
        else:
            names = []
            for name in also:
                if name not in names:
                    names.append(name)
            extra["also_stated_by"] = names
    return extra, errors


def is_internal(person):
    """True for a stakeholder of the category internal (spec 0058)."""
    return person.get("category_id") == INTERNAL_CATEGORY


def _same_text(left, right):
    """True when two sentences are the same need, ignoring space and a final stop."""
    def norm(text):
        return " ".join(str(text or "").split()).rstrip(".").lower()
    return bool(norm(left)) and norm(left) == norm(right)


def _exit_rules(activity, people, phase):
    """The exit rules of one activity: the list, or the needs."""
    del phase
    by_id = {rule["id"]: rule["text"] for rule in activity["method"]["exit"]}
    # A stakeholder who shares someone else's need has a need (spec 0037).
    sharing = {
        name for person in people for need in person["needs"]
        for name in need.get("also_stated_by") or []
    }
    # Internal stakeholders are not asked for needs (spec 0058).
    asked = [person for person in people if not is_internal(person)]
    without_needs = []
    for person in asked:
        if person["needs"] or person["name"] in sharing:
            continue
        if person.get("category_id"):
            without_needs.append(f"{person['name']} has no stakeholder need.")
        else:
            without_needs.append(
                f"{person['name']} has no category and no stakeholder need. "
                "Ask whether they are customer, internal, regulatory, or other. "
                "An internal stakeholder is not asked for a need."
            )
    without_relation = [person["name"] for person in people if not person.get("relation_id")]
    all_needs = [need for person in people for need in person["needs"]]
    without_primary = [need["id"] for need in all_needs if not need.get("primary")]
    without_importance = [need["id"] for need in all_needs if not need.get("importance")]
    nothing = [] if people else ["There are no stakeholders to check."]
    no_needs = [] if all_needs else ["There are no stakeholder needs to check."]
    checks = {
        "has-stakeholder": (
            bool(people),
            [] if people else ["The list has no stakeholders."],
        ),
        "each-has-need": (
            bool(asked) and not without_needs,
            list(without_needs)
            or nothing
            or ["Every stakeholder is internal: there is nobody to ask for a need."],
        ),
        "each-has-relation": (
            bool(people) and not without_relation,
            [f"{name} has no relation." for name in without_relation] or nothing,
        ),
        "each-need-has-primary": (
            bool(all_needs) and not without_primary,
            [f"{need_id} is not grouped under a primary need." for need_id in without_primary]
            or no_needs,
        ),
        "each-need-has-importance": (
            bool(all_needs) and not without_importance,
            [f"{need_id} has no importance." for need_id in without_importance]
            or no_needs,
        ),
    }
    rules = []
    for rule in activity["method"]["exit"]:
        met, detail = checks[rule["id"]]
        item = {"id": rule["id"], "met": met, "text": by_id[rule["id"]]}
        if not met:
            item["detail"] = detail
        rules.append(item)
    return rules


def _role(name):
    return name[0].lower() + name[1:]


def _name_words(name):
    split = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)
    split = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", split)
    return split.lower()


def _has_word(text, word):
    return re.search(
        r"(?<![a-z0-9])" + re.escape(word.lower()) + r"(?![a-z0-9])",
        text.lower(),
    ) is not None


def _covers_role(person, name_words, text_words):
    if any(_has_word(_name_words(person["name"]), word) for word in name_words):
        return True
    parts = [person.get("description") or ""]
    if person.get("category_id"):
        parts.append(person["category_id"])
    category = person.get("category")
    if category and category.get("label"):
        parts.append(category["label"])
    blob = " ".join(parts)
    return any(_has_word(blob, word) for word in text_words)


def _unanswered_questions(activity, people):
    """Guiding questions that no stakeholder on the list seems to answer."""
    texts = {
        item["id"]: item["text"]
        for item in activity["method"].get("questions") or []
    }
    missing = []
    for question_id, name_words, text_words in QUESTIONS:
        if question_id not in texts:
            continue
        if not any(_covers_role(person, name_words, text_words) for person in people):
            missing.append(texts[question_id])
    return missing


def _matching_terms(text, phrases, words):
    masked = text.lower()
    found = []
    for phrase in phrases:
        pattern = re.compile(
            r"(?<![a-z0-9])" + re.escape(phrase) + r"(?![a-z0-9])"
        )
        if pattern.search(masked):
            found.append(phrase)
            masked = pattern.sub(lambda match: " " * len(match.group(0)), masked)
    for word in words:
        if _has_word(masked, word):
            found.append(word)
    return found


def _wording_hints(people):
    hints = []
    for person in people:
        for need in person["needs"]:
            text = need["text"]
            where = f"{need['id']} ({need['name']})"
            words = text.split()
            if not words:
                hints.append(f"{where}: text is empty.")
                continue
            if len(words) < MIN_NEED_WORDS:
                hints.append(
                    f"{where}: text is very short (fewer than {MIN_NEED_WORDS} words)."
                )
            vague = _matching_terms(text, VAGUE_PHRASES, VAGUE_WORDS)
            if vague:
                shown = ", ".join(f"'{term}'" for term in vague)
                hints.append(
                    f"{where}: vague wording ({shown}). "
                    "Say what this stakeholder needs and why."
                )
            if re.search(r"\sand\s", text, re.IGNORECASE):
                hints.append(
                    f"{where}: 'and' may hide two needs. Consider splitting it."
                )
            if re.search(r"\sor\s", text, re.IGNORECASE):
                hints.append(
                    f"{where}: 'or' may hide two needs. Consider splitting it."
                )
            design = _matching_terms(text, (), DESIGN_WORDS)
            if design:
                shown = ", ".join(f"'{term}'" for term in design)
                hints.append(
                    f"{where}: mentions a component or technology ({shown}). "
                    "A need says why; a system requirement says what."
                )
    return hints


def _note_lines(title, items):
    lines = [title]
    if items:
        lines.extend(f"  - {item}" for item in items)
    else:
        lines.append("  - none")
    return lines


def _stakeholders_sysml(activity, people, system, places, prose=False):
    """The text of stakeholders.sysml for a list.

    ``prose`` gives the text the tool wrote before spec 0113, with the
    relation and the category Other as sentences of the doc. It is what a
    converted file is compared with.
    """
    relations = activity["method"].get("relations") or []
    own = [person for person in people if person["name"] not in places.elsewhere]
    # `Boolean`, for `interacts`: the official parser resolves it only
    # through this import (spec 0105).
    imports = ["ScalarValues"] if any(p["interacts"] in (True, False) for p in own) else []
    imports += places.packages()
    lines = [(st.GENERATED if prose else STAKEHOLDERS_HEADER).rstrip("\n"), f"package {PACKAGE} {{"]
    lines += [f"    private import {name}::*;" for name in imports]
    if imports:
        lines.append("")
    if not prose and any(person.get("relation") for person in own):
        lines.append(f"    enum def {RELATION_DEF} {{")
        lines.append("        doc /* How a stakeholder relates to the system. */")
        for relation in relations:
            lines.append(f"        enum {relation['id']} {{ doc /* {relation['label']}. */ }}")
        lines += ["    }", ""]
    lines.append(f"    abstract part def {BASE_DEF} {{")
    lines.append("        doc /* A role with a stake in the system of interest. */")
    lines += ["    }", ""]
    for category in activity["method"]["categories"]:
        doc = category.get("doc") or category["label"]
        lines.append(f"    abstract part def {category['sysml']} :> {BASE_DEF} {{")
        lines.append(f"        doc /* {doc} */")
        lines += ["    }", ""]
    if not prose and any(person["category_id"] == OTHER_CATEGORY for person in own):
        lines.append(f"    abstract part def {OTHER_DEF} :> {BASE_DEF} {{")
        lines.append("        doc /* A stakeholder in none of the other categories. */")
        lines += ["    }", ""]
    for person in own:
        if person["category"] is not None:
            super_name = person["category"]["sysml"]
        elif person["category_id"] == OTHER_CATEGORY and not prose:
            super_name = OTHER_DEF
        else:
            super_name = BASE_DEF
        body = (person["description"] or "").strip()
        if prose:
            extra = []
            if person["category_id"] == OTHER_CATEGORY:
                extra.append("Category: Other.")
            if person.get("relation"):
                extra.append(f"Relation: {person['relation']['label']}.")
            if body and extra and body[-1] not in ".!?":
                body += "."  # a sentence follows: end the description first
            body = " ".join(part for part in [body, *extra] if part)
        lines.append(f"    part def {person['name']} :> {super_name} {{")
        if body:
            lines.append(f"        doc /* {body} */")
        if person.get("relation") and not prose:
            lines.append(f"        attribute relation : {RELATION_DEF} = "
                         f"{RELATION_DEF}::{person['relation']['id']};")
        if person["interacts"] in (True, False):
            value = "true" if person["interacts"] else "false"
            lines.append(f"        attribute interacts : Boolean = {value};")
        lines += ["    }", ""]
    if not places.owner:
        lines.append(f"    part def {system} {{")
        lines.append("        doc /* System of interest named in the stakeholder register. Later activities add its structure. */"
                     if prose else
                     "        doc /* The system of interest. Later activities add its structure. */")
        lines += ["    }", ""]
    lines.append(f"    part def {CONTEXT_DEF} {{")
    lines.append("        doc /* The system of interest and the stakeholders around it. */")
    lines.append(f"        part {st.spell(places.role(system))} : {system};")
    for person in people:
        lines.append(f"        part {st.spell(places.role(person['name']))} : {person['name']};")
    lines += ["    }", "}", ""]
    return "\n".join(lines)


def _needs_sysml(people, system, places, prose=False):
    """The text of stakeholder_needs.sysml.

    A requirement that names a stakeholder needs a subject before it, or
    the official parser rejects it (spec 0105). The subject is the system.
    """
    needs = [need for person in people for need in person["needs"]]
    with_importance = not prose and any(need.get("importance") for need in needs)
    with_statement = not prose and any(need.get("statement") for need in needs)
    subject = f"        subject system : {system};"
    primaries = primary_needs(people)
    imports = ["ScalarValues"] if with_importance or with_statement else []
    if primaries:
        imports.append("ModelingMetadata")  # `#refinement`
    imports += ([places.owner] if places.owner else []) + [PACKAGE]
    imports += [name for name in places.packages() if name not in imports]
    lines = [(st.GENERATED if prose else NEEDS_HEADER).rstrip("\n"), f"package {NEEDS_PACKAGE} {{"]
    lines += [f"    private import {name}::*;" for name in imports]
    lines.append("")
    lines.append(f"    requirement def {NEED_DEF} {{")
    lines.append("        doc /* A need stated by one stakeholder, before it is turned into a system requirement. */")
    lines.append(subject)
    if with_importance:
        lines.append("        attribute importance : Natural {")
        lines.append("            doc /* From 1, the feature is undesirable, to 5, it is critical. */")
        lines.append("        }")
    if with_statement:
        lines.append("        attribute statement : String {")
        lines.append("            doc /* The stakeholder's own words the need was interpreted from. */")
        lines.append("        }")
    lines += ["    }", ""]
    for person in people:
        for need in person["needs"]:
            # Who stated it and its primary need are the stakeholder
            # usages and the refinement below, not doc text (spec 0071).
            body = (need["text"] or "").strip()
            if prose:
                if body and (need.get("importance") or need.get("statement")) \
                        and body[-1] not in ".!?":
                    body += "."  # a sentence follows: end the text first
                if need.get("importance"):
                    body += f" Importance: {need['importance']} of 5."
                if need.get("statement"):
                    body += f" In their words: {need['statement']}"
                    if not need["statement"].endswith((".", "!", "?")):
                        body += "."
                body = body.strip()
            lines.append(f"    requirement <'{need['id']}'> {need['name']} : {NEED_DEF} {{")
            lines.append(subject)
            if body:
                lines.append(f"        doc /* {body} */")
            if need.get("importance") and not prose:
                lines.append(f"        attribute :>> importance = {need['importance']};")
            if (need.get("statement") and not prose
                    and not _same_text(need.get("statement"), body)):
                lines.append(f"        attribute :>> statement = {st.quote(need['statement'])};")
            for name in [person["name"], *(need.get("also_stated_by") or [])]:
                lines.append(f"        stakeholder {st.spell(_role(name))} : {name};")
            lines += ["    }", ""]
    for _name, phrase, _members in primaries:
        # The needs it groups are the refinements below (spec 0071).
        lines.append(f"    requirement {places.primary(phrase)} : {NEED_DEF} {{")
        lines.append(f"        doc /* Primary need: {phrase}. */")
        lines += ["    }", ""]
    for _name, phrase, members in primaries:
        for need in members:
            # A need refines the primary need it is grouped under (spec 0027).
            lines.append(
                f"    #refinement dependency from {need['name']} to {places.primary(phrase)};")
    if primaries:
        lines.append("")
    if lines[-1] == "":
        lines.pop()
    lines += ["}", ""]
    return "\n".join(lines)


def primary_needs(people):
    """[(element name, phrase, [needs])] in the order they first appear.

    Two phrases that give the same element name are one primary need; the
    first spelling is kept.
    """
    groups = {}
    order = []
    for person in people:
        for need in person["needs"]:
            phrase = need.get("primary")
            if not phrase:
                continue
            name = primary_name(phrase)
            if name not in groups:
                groups[name] = (phrase, [])
                order.append(name)
            groups[name][1].append(need)
    return [(name, groups[name][0], groups[name][1]) for name in order]


def _drawn_categories(identify, people):
    """The categories of the method, and Other when somebody is in it."""
    categories = list(identify["method"]["categories"])
    if any(person["category_id"] == OTHER_CATEGORY for person in people):
        categories.append({"id": OTHER_CATEGORY, "sysml": OTHER_DEF})
    return categories


def _view_text(path, people, elsewhere, categories=(), moved=None):
    """Columns from left to right: the classification, then the stakeholders,
    each one's needs, and the primary needs (spec 0038).

    The classification is the abstract `Stakeholder` and one abstract part
    def per category of the method. Its columns are left of the
    stakeholders, at negative x, so a saved view keeps every position and
    the new columns do not land on top of it.

    ``elsewhere`` names the package of a stakeholder who is defined in
    another file. ``moved`` maps the id an element had to the one it has.
    """
    column = RIGHT - LEFT
    elements = []
    positions = {}
    y = TOP
    first_row = {}
    # Internal stakeholders, their needs and their category are not drawn
    # (spec 0058).
    people = [person for person in people if not is_internal(person)]
    categories = [
        category for category in categories
        if category.get("id") != INTERNAL_CATEGORY
    ]
    for person in people:
        package = elsewhere.get(person["name"], PACKAGE)
        person_id = f"{package}::{person['name']}"
        elements.append(person_id)
        positions[person_id] = {"x": LEFT, "y": y}
        if person["category_id"]:
            drawn = (person["category"] or {"sysml": OTHER_DEF})["sysml"]
            first_row.setdefault(drawn, y)
        needs = person["needs"]
        for index, need in enumerate(needs):
            need_id = f"{NEEDS_PACKAGE}::{need['name']}"
            elements.append(need_id)
            positions[need_id] = {"x": RIGHT, "y": y + index * ROW}
        y += max(len(needs), 1) * ROW
    # Each category beside its first stakeholder; a category nobody is in
    # goes under the rest. The base Stakeholder is level with the middle
    # of the categories.
    classification = [f"{PACKAGE}::{BASE_DEF}"]
    spare_y = y
    category_ys = []
    for category in categories:
        element_id = f"{PACKAGE}::{category['sysml']}"
        classification.append(element_id)
        if category["sysml"] in first_row:
            category_y = first_row[category["sysml"]]
        else:
            category_y = spare_y
            spare_y += ROW
        category_ys.append(category_y)
        positions[element_id] = {"x": LEFT - column, "y": category_y}
    if category_ys:
        base_y = (min(category_ys) + max(category_ys)) // 2
    else:
        base_y = TOP
    positions[classification[0]] = {"x": LEFT - 2 * column, "y": base_y}
    elements = classification + elements
    # Primary needs of the five-step method, in a third column beside the
    # needs they group (spec 0027).
    primary_y = TOP
    for name, _phrase, _members in primary_needs(people):
        element_id = f"{NEEDS_PACKAGE}::{name}"
        elements.append(element_id)
        positions[element_id] = {"x": RIGHT + (RIGHT - LEFT), "y": primary_y}
        primary_y += ROW
    existing = None
    existed = path.is_file()
    if existed:
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            loaded = None
        if isinstance(loaded, dict):
            existing = record._renamed(loaded, moved or {})
    return _merge_view(existing, existed, elements, positions)


def _merge_view(existing, existed, elements, positions):
    current = existing or {}
    nodes = current.get("nodes") if isinstance(current.get("nodes"), dict) else {}
    merged = {}
    for element_id in elements:
        kept = _point(nodes.get(element_id))
        if kept is None and element_id.startswith(NEEDS_PACKAGE + "::"):
            legacy_id = LEGACY_NEEDS_PACKAGE + element_id[len(NEEDS_PACKAGE):]
            kept = _point(nodes.get(legacy_id))
        if kept is None:
            kept = record.nudge_clear(positions[element_id], list(merged.values()))
        merged[element_id] = kept
    name = current.get("name")
    if not isinstance(name, str) or not name.strip():
        name = VIEW_NAME
    description = current.get("description")
    if not isinstance(description, str) or not description.strip():
        description = VIEW_DESCRIPTION
    if existed and isinstance(current.get("options"), dict):
        options = current["options"]
    else:
        options = {}  # follow the explorer's Display defaults
    hidden = current.get("hiddenEdges")
    if not isinstance(hidden, list):
        hidden = []
    view = current.get("view") if isinstance(current.get("view"), dict) else None
    document = {
        "version": 1,
        "name": name,
        "description": description,
        "elements": elements,
        "nodes": merged,
        "hiddenEdges": hidden,
        "view": view,
        "options": options,
    }
    return json.dumps(document, indent=2) + "\n"


def _point(value):
    if not isinstance(value, dict):
        return None
    x, y = value.get("x"), value.get("y")
    if isinstance(x, bool) or isinstance(y, bool):
        return None
    if isinstance(x, (int, float)) and isinstance(y, (int, float)):
        return {"x": x, "y": y}
    return None


def _state(methodology_id, activity, status, system, people, rules, model_outputs):
    state = {
        "methodology": methodology_id,
        "activity": activity["id"],
        "method": activity["method"]["chosen"],
        "status": status,
    }
    if system:
        state["system"] = system
    if model_outputs:
        state["outputs"] = list(model_outputs)
    if people:
        entries = []
        for person in people:
            entry = {
                "name": person["name"],
                "category": person["category_id"] if person["category_id"] else "unset",
            }
            if person.get("relation_id"):
                entry["relation"] = person["relation_id"]
            if person["interacts"] is not None:
                entry["interacts"] = person["interacts"]
            entry["needs"] = [need["id"] for need in person["needs"]]
            entries.append(entry)
        state["stakeholders"] = entries
        primaries = primary_needs(people)
        if primaries:
            state["primaryNeeds"] = [
                {
                    "name": phrase,
                    "needs": [
                        {"id": need["id"], "importance": need["importance"]}
                        if need.get("importance") else {"id": need["id"]}
                        for need in members
                    ],
                }
                for _name, phrase, members in primaries
            ]
    state["exit"] = rules
    return state


def _state_text(state):
    return (
        "# Written by stakeholder_analysis.py: where the activity stands. "
        "The list itself is in the SysML model.\n"
        + dump_yaml(state)
    )


def _report(activity, phase, status, people, rules, files, removed, command,
            changes=(), notes=(), conflicts=()):
    lines = [f"{activity['name']} is {status}.", ""]
    summary = activity.get("summary")
    if isinstance(summary, str) and summary:
        lines.append(summary)
        lines.append("")
    lines.extend(method_lines(activity, command))
    if people:
        lines.append(f"Stakeholders: {len(people)}")
        for person in people:
            bits = [person["name"], person["category_id"] or "unset"]
            if person.get("relation_id"):
                bits.append(person["relation_id"])
            if person["interacts"] is True:
                bits.append("interacts")
            elif person["interacts"] is False:
                bits.append("does not interact")
            count = len(person["needs"])
            noun = "need" if count == 1 else "needs"
            if phase == "needs" and is_internal(person) and not count:
                bits.append("internal, no needs asked")
            else:
                bits.append(f"{count} {noun}")
            lines.append("  " + " — ".join(bits))
        lines.append("")
        if phase == "stakeholders":
            lines.extend(_note_lines(
                "Who might be missing (does not block done):",
                _unanswered_questions(activity, people),
            ))
        else:
            lines.extend(_needs_lines(people))
            lines.extend(_note_lines(
                "Need wording (does not block done):",
                _wording_hints(people),
            ))
        lines.append("")
    lines.extend(record.report_lines(changes, notes, conflicts, removed))
    lines.append("Exit:")
    for rule in rules:
        mark = "met" if rule["met"] else "open"
        lines.append(f"  [{mark}] {rule['text']}")
        for detail in rule.get("detail", []):
            lines.append(f"         {detail}")
    lines.append("")
    if files:
        written = ", ".join(relative.as_posix() for relative, _text in files)
        if command == "apply":
            lines.append(f"Wrote {written}.")
        else:
            lines.append(f"apply would write {written}.")
    lines.extend(record.removed_lines(removed, command))
    lines.append(f"Status: {status}")
    return "\n".join(lines) + "\n"


def _needs_lines(people):
    """Each need with its id, and its primary need and importance when set."""
    lines = []
    for person in people:
        for need in person["needs"]:
            bits = [f"{need['id']} {need['name']}", person["name"]]
            if need.get("primary"):
                bits.append(f"primary: {need['primary']}")
            if need.get("importance"):
                bits.append(f"importance {need['importance']}")
            lines.append("  " + " — ".join(bits))
    if not lines:
        return []
    return ["Needs:"] + lines + [""]


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=(
            "Check or apply Identify stakeholders, or Define stakeholder needs "
            "with --activity needs."
        )
    )
    parser.add_argument("command", choices=("check", "apply"))
    parser.add_argument("model_folder", type=Path)
    parser.add_argument(
        "--methodology",
        type=Path,
        default=None,
        help="activities file (default: product-development.yaml beside this script)",
    )
    parser.add_argument(
        "--activity",
        choices=PHASES,
        default="stakeholders",
        help="stakeholders (the list, default) or needs (at least one need each)",
    )
    parser.add_argument(
        "--method",
        default=None,
        help="the activity's method to use; apply records it (default: the recorded one)",
    )
    parser.add_argument(
        "--keep",
        choices=record.KEEP,
        default=None,
        help="which one is right when process/stakeholders.yaml and the model disagree",
    )
    args = parser.parse_args(argv)
    activity_id = NEEDS_ACTIVITY_ID if args.activity == "needs" else ACTIVITY_ID
    result = execute(
        args.command, args.model_folder, args.methodology, activity_id, args.method,
        keep=args.keep,
    )
    sys.stdout.write(result.report)
    return result.code


if __name__ == "__main__":
    sys.exit(main())
