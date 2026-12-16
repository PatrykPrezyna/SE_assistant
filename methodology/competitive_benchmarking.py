"""Competitive benchmark: read the products from the model and write them to it.

The activity is in product-development.yaml (steps, exit rules, and output
paths). The products are in benchmark.sysml (spec 0113): this script reads
them from there, also after an edit by hand, and checks them against the
exit rules. `apply` with a changed list changes the file in place and keeps
everything else in it. It does not judge a product, and there are no scores
for now (spec 0093).

    python methodology/competitive_benchmarking.py check <model-folder>
    python methodology/competitive_benchmarking.py apply <model-folder>

A project from before spec 0113 has the list in process/benchmark.yaml as
well. The first `apply` moves what only that file has into the model and
deletes it. When the two disagree, nothing is written until the team picks
one: `--keep register` or `--keep model`.

Exit codes: 0 when every exit rule is met, 2 when the activity is still
open, 1 when the list, the model or the methodology file cannot be used.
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

ACTIVITY_ID = "benchmark-competitive-products"
DEFAULT_METHODOLOGY = Path(__file__).resolve().parent / "product-development.yaml"
PACKAGE = "CompetitiveBenchmarking"
PRODUCT_DEF = "CompetingProduct"

IDENT = re.compile(r"^[A-Z][A-Za-z0-9]*$")
EXIT_IDS = (
    "has-product",
    "each-product-described",
    "each-product-has-lesson",
)

BENCHMARK_FILE = "benchmark.sysml"
HEADER = (
    "// The products the team compares the system with. The activity Benchmark\n"
    "// competitive products reads and changes this file in place. Edits by hand\n"
    "// are kept.\n"
)
# How the lesson was written before spec 0113: the end of the description
LESSON_MARK = "What we take from it:"
PRODUCT_DOC = (
    "A product the team competes with, or that a customer would use instead."
)

VIEW_NAME = "Competitive benchmark"
VIEW_DESCRIPTION = (
    "The products the team competes with, and what the team takes from each."
)
TOP = 40
ROW = 260
LEFT = 40
COLUMN = 320

_STAKEHOLDER = None
_REQUIREMENTS = None


class Result:
    def __init__(self, code, report, files, removed=None):
        self.code = code
        self.report = report
        self.files = files  # list of (relative Path, text) to write on apply
        self.removed = removed or []  # relative Paths to delete on apply


def _load_sibling(file_name, module_name):
    path = Path(__file__).resolve().parent / file_name
    spec = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _stakeholder():
    """YAML and method helpers live with the first activity. This tool does not copy them."""
    global _STAKEHOLDER
    if _STAKEHOLDER is None:
        _STAKEHOLDER = _load_sibling(
            "stakeholder_analysis.py", "stakeholder_analysis_for_benchmarking"
        )
    return _STAKEHOLDER


def _requirements():
    """The system name fallback and view helpers live with the system requirements."""
    global _REQUIREMENTS
    if _REQUIREMENTS is None:
        _REQUIREMENTS = _load_sibling(
            "system_requirements.py", "system_requirements_for_benchmarking"
        )
    return _REQUIREMENTS


def load_yaml_file(path):
    return _stakeholder().load_yaml_file(path)


def dump_yaml(value):
    return _stakeholder().dump_yaml(value)


def _error(message):
    return _stakeholder().MethodologyError(message)


def _relative_path(relative, label):
    path = Path(relative)
    if path.is_absolute() or ".." in path.parts or path.parts == ():
        raise _error(f"{label} must stay inside the model folder: {relative}")
    return path


def load_methodology(path):
    data = load_yaml_file(path)
    if not isinstance(data, dict):
        raise _error(f"{path}: the methodology file must be a mapping")
    methodology_id = data.get("id")
    if not isinstance(methodology_id, str) or not methodology_id:
        raise _error(f"{path}: missing methodology id")
    activities = data.get("activities")
    if not isinstance(activities, list):
        raise _error(f"{path}: activities must be a list")
    matches = [
        item for item in activities
        if isinstance(item, dict) and item.get("id") == ACTIVITY_ID
    ]
    if len(matches) != 1:
        raise _error(f"{path}: expected exactly one activity '{ACTIVITY_ID}'")
    activity = matches[0]
    activity["method"] = _stakeholder().merged_method(activity, path)
    _require_activity(activity, path)
    return methodology_id, activity


def _require_activity(activity, path):
    method = activity["method"]
    steps = method.get("steps")
    if not isinstance(steps, list) or not steps:
        raise _error(f"{path}: {ACTIVITY_ID} needs at least one method step")
    for step in steps:
        if not isinstance(step, dict) or not isinstance(step.get("text"), str):
            raise _error(f"{path}: each method step needs a text")
    exit_rules = method.get("exit")
    if not isinstance(exit_rules, list):
        raise _error(f"{path}: {ACTIVITY_ID} method.exit must be a list")
    found = []
    for rule in exit_rules:
        if not isinstance(rule, dict) or not isinstance(rule.get("id"), str):
            raise _error(f"{path}: each exit rule needs an id")
        if not isinstance(rule.get("text"), str):
            raise _error(f"{path}: exit rule '{rule.get('id')}' needs text")
        if rule["id"] not in EXIT_IDS:
            raise _error(f"{path}: this tool does not check exit rule '{rule['id']}'")
        found.append(rule["id"])
    missing = [rule_id for rule_id in EXIT_IDS if rule_id not in found]
    if missing:
        raise _error(f"{path}: {ACTIVITY_ID} is missing exit rules: {', '.join(missing)}")
    register = activity.get("register")
    outputs = activity.get("outputs")
    if not isinstance(register, str) or not register:
        raise _error(f"{path}: {ACTIVITY_ID} is missing register")
    if not isinstance(outputs, dict):
        raise _error(f"{path}: {ACTIVITY_ID} outputs must be a mapping")
    for key in ("benchmark", "view", "state"):
        if not isinstance(outputs.get(key), str) or not outputs[key]:
            raise _error(f"{path}: outputs.{key} must be a relative path")
    for label, relative in (("register", register), *outputs.items()):
        _relative_path(relative, label)


def register_path(methodology_path=None):
    _methodology_id, activity = load_methodology(methodology_path or DEFAULT_METHODOLOGY)
    return _relative_path(activity["register"], "register")


def validate_register(register, model_folder, methodology_path=None):
    """Return error strings. Empty means the register can be applied."""
    load_methodology(methodology_path or DEFAULT_METHODOLOGY)
    model_folder = Path(model_folder)
    errors, _products, _system, _ignored = _read_register(
        register, _reserved_names(model_folder), _system_fallback(model_folder)
    )
    return errors


def execute(command, model_folder, methodology_path=None, method=None,
            register=None, keep=None):
    """Run `check` or `apply`. `apply` writes Result.files; `check` does not.

    `method` picks one of the activity's methods; None keeps the recorded
    one (spec 0027). `register` is the list as it should be; None keeps
    what the model says. `keep` says which one is right when a project
    still has a register that disagrees with the model (spec 0113).
    """
    if command not in ("check", "apply"):
        raise _error(f"unknown command '{command}'")
    methodology_path = Path(methodology_path or DEFAULT_METHODOLOGY)
    model_folder = Path(model_folder)
    try:
        if not model_folder.is_dir():
            return Result(1, f"model folder does not exist: {model_folder}\n", [])
        methodology_id, activity = load_methodology(methodology_path)
        _stakeholder().choose_method(
            activity, methodology_path, model_folder, method, EXIT_IDS
        )
        result = _analyse(model_folder, methodology_id, activity, command, register, keep)
    except st.SysmlTextError as exc:
        return Result(1, f"{exc}\nNothing was changed.\n", [])
    except (_stakeholder().YamlError, _stakeholder().MethodologyError, ValueError) as exc:
        return Result(1, f"{exc}\n", [])
    if command == "apply":
        record.write(model_folder, result.files, result.removed)
    return result


def load(model_folder, methodology_path=None, keep=None):
    """The products as a mapping, or None when there are none yet (spec 0113)."""
    model_folder = Path(model_folder)
    _mid, activity = load_methodology(methodology_path or DEFAULT_METHODOLOGY)
    current, _conflicts, _found, _rel = _current(model_folder, activity, keep)
    return current


def _current(model_folder, activity, keep=None):
    """(the list to go on with, conflict lines, what the model says, register path)."""
    model = st.Model(model_folder)
    found = read_model(model)
    reserved = _reserved_names(model_folder)
    fallback = _system_fallback(model_folder)

    def expected(register):
        errors, products, _system, _ignored = _read_register(register, reserved, fallback)
        if errors:
            return None
        text = _benchmark_sysml(products, prose=st.is_generated(model.texts[BENCHMARK_FILE]))
        return read_model(st.Model(model_folder, {BENCHMARK_FILE: text})).register

    relative = _relative_path(activity["register"], "register")
    current, conflicts, legacy = record.resolve(
        model_folder, relative, load_yaml_file, found, expected, keep)
    if isinstance(current, dict) and not current.get("system"):
        current = {"system": fallback, **current}
    return current, conflicts, found, legacy


# Every field a list before spec 0113 could have
REGISTER_FIELDS = ("system", "products", "name", "description", "lesson")


def _analyse(model_folder, methodology_id, activity, command, register=None, keep=None):
    current, conflicts, found, register_rel = _current(model_folder, activity, keep)
    if conflicts and keep is None and command == "apply":
        return Result(1, record.Conflict(register_rel.as_posix(), conflicts)
                      .report(activity["name"]), [])
    desired = current if register is None else register
    started = desired is not None
    errors, products, system, ignored = _read_register(
        desired if started else {}, _reserved_names(model_folder), _system_fallback(model_folder)
    )
    if errors:
        return Result(1, record.refused(activity["name"], errors), [])
    rules = _exit_rules(activity, products)
    status = "done" if all(rule["met"] for rule in rules) else "open"
    outputs = activity["outputs"]
    sysml_rel = _relative_path(outputs["benchmark"], "outputs.benchmark")
    view_rel = _relative_path(outputs["view"], "outputs.view")
    state_rel = _relative_path(outputs["state"], "outputs.state")
    files, changes = [], []
    removed = [register_rel] if register_rel is not None else []
    seen = list(found.notes) if found else []
    seen += record.unknown_fields(model_folder, register_rel, load_yaml_file, REGISTER_FIELDS)
    if started:
        model = st.Model(model_folder)
        wanted = {"products": [record.clean(product) for product in products]}
        text, more = _merged(model, found, products)
        seen += more
        after = read_model(st.Model(model_folder, {BENCHMARK_FILE: text}))
        record.check_read_back(wanted, after.register if after else None, "The products")
        if text != model.texts.get(BENCHMARK_FILE):
            files.append((sysml_rel, text))
        files.append((view_rel, _view_text(model_folder / view_rel, products)))
        changes = record.change_lines(found.register if found else None, wanted)
    files.append((state_rel, _state_text(_state(
        methodology_id, activity, status, system, products, rules, started))))
    seen += record.dangling(model_folder, files, removed)
    report = _report(
        activity, status, products, rules, files, command, ignored=ignored,
        about=record.report_lines(
            changes, seen, conflicts if command == "check" else [], removed),
        removed=removed)
    return Result(0 if status == "done" else 2, report, files, removed)


class Found:
    """The products as the model has them."""

    def __init__(self, register, notes):
        self.register = register
        self.notes = notes


def read_model(model):
    """What benchmark.sysml says as a Found, or None without the package."""
    document = model.document(BENCHMARK_FILE)
    package = document.package(PACKAGE) if document else None
    if package is None:
        return None
    old = st.is_generated(model.texts[BENCHMARK_FILE])
    products, notes = [], []
    for statement in package.children or []:
        info = statement.info
        if info.what != "part def" or info.name == PRODUCT_DEF:
            continue
        if PRODUCT_DEF not in [st.last(name) for name in info.supers]:
            continue
        description = st.docs(statement).get("", "")
        lesson = st.text_value(st.attribute(statement, "lesson")) or ""
        if old and not lesson and LESSON_MARK in description:
            description, _, lesson = description.partition(LESSON_MARK)
        products.append(record.clean({"name": info.name, "description": description,
                                      "lesson": lesson}))
    for file, problem in model.unreadable.items():
        notes.append(f"{file} was not read: {problem}")
    return Found({"products": products}, notes)


def _merged(model, found, products):
    """(the new text of the file, notes): what differs from the model, in place."""
    text = model.texts.get(BENCHMARK_FILE)
    new = _benchmark_sysml(products)
    if found is None:
        return st.merge(None if st.is_generated(text) else text, new, new, BENCHMARK_FILE)
    was = [{"description": "", "lesson": "", **product}
           for product in found.register["products"]]
    return st.merge(text, _benchmark_sysml(was, prose=st.is_generated(text)), new, BENCHMARK_FILE)


def _system_fallback(model_folder):
    return _requirements()._system_fallback(model_folder)


def _reserved_names(model_folder):
    """Names a product cannot take: those other files of the model already define."""
    names = {PRODUCT_DEF, PACKAGE}
    for file, _package, statement in st.Model(model_folder).definitions("part def"):
        if file != BENCHMARK_FILE:
            names.add(statement.info.name)
    try:
        data = _stakeholder().load(model_folder)
    except (_stakeholder().YamlError, _stakeholder().MethodologyError, ValueError):
        data = None
    if isinstance(data, dict):
        if isinstance(data.get("system"), str):
            names.add(data["system"])
        for person in data.get("stakeholders") or []:
            if isinstance(person, dict) and isinstance(person.get("name"), str):
                names.add(person["name"])
    return names


def _clean_text(value):
    return " ".join(value.split())


def _read_register(register, reserved, system_fallback):
    """(errors, products, system, ignored). Products keep the order of the register.

    `ignored` names the products whose `ratings` were dropped: scores are
    not part of the benchmark for now (spec 0093).
    """
    if not isinstance(register, dict):
        return ["the list must be a mapping"], [], None, []
    errors = []
    raw_system = register.get("system")
    if raw_system in (None, ""):
        system = system_fallback
    elif not isinstance(raw_system, str) or not IDENT.fullmatch(raw_system):
        errors.append(f"system must be an UpperCamelCase name, got {raw_system!r}")
        system = None
    else:
        system = raw_system
    raw = register.get("products", [])
    if raw is None:
        raw = []
    if not isinstance(raw, list):
        return errors + ["products must be a list"], [], system, []
    products = []
    ignored = []
    seen = set()
    for index, item in enumerate(raw):
        where = f"products[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{where} must be a mapping")
            continue
        name = item.get("name")
        if not isinstance(name, str) or not IDENT.fullmatch(name):
            errors.append(f"{where}.name must be UpperCamelCase, got {name!r}")
            continue
        if name in seen:
            errors.append(f"duplicate product '{name}'")
            continue
        if name in reserved or name == system:
            errors.append(f"product name '{name}' is already used in the model")
            continue
        seen.add(name)
        product = {"name": name, "description": "", "lesson": ""}
        for key in ("description", "lesson"):
            value = item.get(key)
            if value is None:
                continue
            if not isinstance(value, str):
                errors.append(f"{where}.{key} must be text")
                continue
            if "/*" in value or "*/" in value:
                errors.append(f"{where}.{key} cannot contain a comment delimiter")
                continue
            product[key] = _clean_text(value)
        if item.get("ratings"):
            ignored.append(name)
        products.append(product)
    if errors:
        return errors, [], system, []
    return [], products, system, ignored


def _exit_rules(activity, products):
    texts = {rule["id"]: rule["text"] for rule in activity["method"]["exit"]}
    checks = {
        "has-product": (bool(products), ["The list has no competing product."]),
        "each-product-described": (
            all(product["description"] for product in products),
            [f"{product['name']} has no description."
             for product in products if not product["description"]],
        ),
        "each-product-has-lesson": (
            all(product["lesson"] for product in products),
            [f"{product['name']} has no note on what the team takes from it."
             for product in products if not product["lesson"]],
        ),
    }
    rules = []
    for rule in activity["method"]["exit"]:
        met, detail = checks[rule["id"]]
        item = {"id": rule["id"], "met": met, "text": texts[rule["id"]]}
        if not met and detail:
            item["detail"] = detail
        rules.append(item)
    return rules


def _benchmark_sysml(products, prose=False):
    """The file. `prose` gives the form from before spec 0113, to compare with."""
    lessons = not prose and any(product["lesson"] for product in products)
    lines = [(st.GENERATED if prose else HEADER).rstrip("\n"), f"package {PACKAGE} {{"]
    if lessons:
        lines += ["    private import ScalarValues::*;", ""]
    lines += [f"    abstract part def {PRODUCT_DEF} {{", f"        doc /* {PRODUCT_DOC} */"]
    if lessons:
        lines.append("        attribute lesson : String;")
    lines += ["    }", ""]
    for product in products:
        doc = product["description"]
        if prose and product["lesson"]:
            doc = f"{doc} {LESSON_MARK} {product['lesson']}".strip()
        lines.append(f"    part def {product['name']} :> {PRODUCT_DEF} {{")
        if doc:
            lines.append(f"        doc /* {doc} */")
        if lessons and product["lesson"]:
            lines.append(f"        attribute :>> lesson = {st.quote(product['lesson'])};")
        lines += ["    }", ""]
    if lines[-1] == "":
        lines.pop()
    return "\n".join(lines + ["}", ""])


def _view_text(path, products):
    root = f"{PACKAGE}::{PRODUCT_DEF}"
    elements = [root]
    width = max(len(products), 1)
    positions = {root: {"x": LEFT + (width - 1) * COLUMN // 2, "y": TOP}}
    for index, product in enumerate(products):
        element = f"{PACKAGE}::{product['name']}"
        elements.append(element)
        positions[element] = {"x": LEFT + index * COLUMN, "y": TOP + ROW}
    existing = None
    existed = path.is_file()
    if existed:
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            loaded = None
        if isinstance(loaded, dict):
            existing = loaded
    return _merge_view(existing, existed, elements, positions)


def _merge_view(existing, existed, elements, positions):
    current = existing or {}
    nodes = current.get("nodes") if isinstance(current.get("nodes"), dict) else {}
    merged = {}
    for element in elements:
        kept = _requirements()._point(nodes.get(element))
        if kept is None:
            kept = record.nudge_clear(positions[element], list(merged.values()))
        merged[element] = kept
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


def _state(methodology_id, activity, status, system, products, rules, wrote_model):
    state = {
        "methodology": methodology_id,
        "activity": activity["id"],
        "method": activity["method"]["chosen"],
        "status": status,
    }
    if system:
        state["system"] = system
    if wrote_model:
        state["outputs"] = [activity["outputs"]["benchmark"], activity["outputs"]["view"]]
    if products:
        state["products"] = [{"name": product["name"]} for product in products]
    state["exit"] = rules
    return state


def _state_text(state):
    return (
        "# Written by competitive_benchmarking.py. "
        "The products are in benchmark.sysml.\n"
        + dump_yaml(state)
    )


def _report(activity, status, products, rules, files, command, ignored=(), about=(),
            removed=()):
    lines = [f"{activity['name']} is {status}.", ""]
    summary = activity.get("summary")
    if isinstance(summary, str) and summary:
        lines.append(summary)
        lines.append("")
    lines.extend(_stakeholder().method_lines(activity, command))
    lines.extend(about)
    if products:
        lines.append(f"Products: {len(products)}")
        for product in products:
            lines.append(f"  {product['name']} — {product['description'] or 'no description'}")
        lines.append("")
    if ignored:
        lines.append(
            "Ratings were ignored for " + ", ".join(ignored) + ": the benchmark has "
            "no scores for now. Measures of merit to compare products and concepts "
            "are future work."
        )
        lines.append("")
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


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check or apply Benchmark competitive products.")
    parser.add_argument("command", choices=("check", "apply"))
    parser.add_argument("model_folder", type=Path)
    parser.add_argument(
        "--methodology",
        type=Path,
        default=None,
        help="activities file (default: product-development.yaml beside this script)",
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
        help="which one is right when process/benchmark.yaml and the model disagree",
    )
    args = parser.parse_args(argv)
    result = execute(args.command, args.model_folder, args.methodology, args.method,
                     keep=args.keep)
    sys.stdout.write(result.report)
    return result.code


if __name__ == "__main__":
    sys.exit(main())
