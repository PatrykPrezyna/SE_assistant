"""Benchmark competitive products: check a register and write the SysML it implies.

The activity is defined in product-development.yaml (steps, the rating
scale, exit rules, output paths). The team fills in process/benchmark.yaml
in a model folder: the products it competes with, how well each one
satisfies each stakeholder need (1 to 5), and what the team takes from
each. Need ids come from stakeholder_needs.sysml, written by Define
stakeholder needs. This script does not invent products or ratings. It
checks the register and, on `apply`, writes benchmark.sysml plus a view
(spec 0042).

    python methodology/competitive_benchmarking.py check <model-folder>
    python methodology/competitive_benchmarking.py apply <model-folder>

Exit codes: 0 when every exit rule is met, 2 when the activity is still
open, 1 when the register, the needs file, or the methodology file is
malformed.
"""

import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path

ACTIVITY_ID = "benchmark-competitive-products"
DEFAULT_METHODOLOGY = Path(__file__).resolve().parent / "product-development.yaml"
PACKAGE = "CompetitiveBenchmarking"
PRODUCT_DEF = "CompetingProduct"
RATING_PREFIX = "satisfies"
LOWEST = 1
HIGHEST = 5

IDENT = re.compile(r"^[A-Z][A-Za-z0-9]*$")
EXIT_IDS = (
    "has-product",
    "each-product-described",
    "each-need-rated",
    "each-product-has-lesson",
)

GENERATED_NOTE = (
    "Generated from process/benchmark.yaml by competitive_benchmarking.py. "
    "Edit the register and run the tool again. Hand edits to this file are overwritten."
)
PRODUCT_DOC = (
    "A product the team competes with, or that a customer would use instead. "
    "Each attribute satisfies<Need> rates how well it satisfies that stakeholder "
    f"need as the customers perceive it, from {LOWEST} (not satisfied) to "
    f"{HIGHEST} (fully satisfied)."
)

VIEW_NAME = "Competitive benchmark"
VIEW_DESCRIPTION = (
    "The products the team competes with. Each rates how well it satisfies "
    "each stakeholder need, from 1 to 5."
)
TOP = 40
ROW = 260
LEFT = 40
COLUMN = 320

_STAKEHOLDER = None
_REQUIREMENTS = None


class Result:
    def __init__(self, code, report, files):
        self.code = code
        self.report = report
        self.files = files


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
    """The needs reader lives with the system requirements. This tool reuses it."""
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
    inputs = activity.get("inputs")
    outputs = activity.get("outputs")
    if not isinstance(register, str) or not register:
        raise _error(f"{path}: {ACTIVITY_ID} is missing register")
    if not isinstance(inputs, dict) or not isinstance(inputs.get("needs"), str):
        raise _error(f"{path}: inputs.needs must be a relative path")
    if not isinstance(outputs, dict):
        raise _error(f"{path}: {ACTIVITY_ID} outputs must be a mapping")
    for key in ("benchmark", "view", "state"):
        if not isinstance(outputs.get(key), str) or not outputs[key]:
            raise _error(f"{path}: outputs.{key} must be a relative path")
    for label, relative in (
        ("register", register),
        ("inputs.needs", inputs["needs"]),
        *outputs.items(),
    ):
        _relative_path(relative, label)


def register_path(methodology_path=None):
    _methodology_id, activity = load_methodology(methodology_path or DEFAULT_METHODOLOGY)
    return _relative_path(activity["register"], "register")


def validate_register(register, model_folder, methodology_path=None):
    """Return error strings. Empty means the register can be applied."""
    _methodology_id, activity = load_methodology(methodology_path or DEFAULT_METHODOLOGY)
    model_folder = Path(model_folder)
    needs, _presence = _requirements()._load_needs(model_folder, activity)
    errors, _products, _system = _read_register(
        register, needs, _reserved_names(model_folder), _system_fallback(model_folder)
    )
    return errors


def execute(command, model_folder, methodology_path=None, method=None):
    """Run `check` or `apply`. `apply` writes Result.files; `check` does not.

    `method` picks one of the activity's methods; None keeps the recorded
    one (spec 0027).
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
        result = _analyse(model_folder, methodology_id, activity, command)
    except (_stakeholder().YamlError, _stakeholder().MethodologyError) as exc:
        return Result(1, f"{exc}\n", [])
    if command == "apply":
        for relative, text in result.files:
            _write(model_folder / relative, text)
    return result


def _analyse(model_folder, methodology_id, activity, command):
    try:
        needs, presence = _requirements()._load_needs(model_folder, activity)
    except _stakeholder().MethodologyError as exc:
        return Result(1, f"{exc}\nModel files were not changed.\n", [])
    register_rel = _relative_path(activity["register"], "register")
    path = model_folder / register_rel
    system_fallback = _system_fallback(model_folder)
    if not path.is_file():
        return _missing_register(model_folder, methodology_id, activity, needs, presence, command)
    try:
        register = load_yaml_file(path)
    except _stakeholder().YamlError as exc:
        return Result(1, f"{exc}\nModel files were not changed.\n", [])
    errors, products, system = _read_register(
        register, needs, _reserved_names(model_folder), system_fallback
    )
    if errors:
        lines = [f"{activity['name']} was not applied.", "", "The register has errors:"]
        lines.extend(f"  - {error}" for error in errors)
        lines.append("")
        lines.append("Model files were not changed.")
        return Result(1, "\n".join(lines) + "\n", [])
    rules = _exit_rules(activity, needs, presence, products)
    status = "done" if all(rule["met"] for rule in rules) else "open"
    outputs = activity["outputs"]
    sysml_rel = _relative_path(outputs["benchmark"], "outputs.benchmark")
    view_rel = _relative_path(outputs["view"], "outputs.view")
    state_rel = _relative_path(outputs["state"], "outputs.state")
    files = [
        (sysml_rel, _benchmark_sysml(products, needs)),
        (view_rel, _view_text(model_folder / view_rel, products)),
        (state_rel, _state_text(_state(
            methodology_id, activity, status, system, needs, products, rules, True
        ))),
    ]
    report = _report(activity, status, needs, products, rules, files, command)
    return Result(0 if status == "done" else 2, report, files)


def _missing_register(model_folder, methodology_id, activity, needs, presence, command):
    rules = _exit_rules(activity, needs, presence, [])
    system = _system_fallback(model_folder)
    state = _state(methodology_id, activity, "open", system, needs, [], rules, False)
    files = [
        (_relative_path(activity["register"], "register"), _register_template(system, needs)),
        (_relative_path(activity["outputs"]["state"], "outputs.state"), _state_text(state)),
    ]
    report = _report(activity, "open", needs, [], rules, files, command, missing=True)
    return Result(2, report, files)


def _system_fallback(model_folder):
    return _requirements()._system_fallback(model_folder)


def _reserved_names(model_folder):
    """Names a product cannot take: those other generated files already define."""
    names = {PRODUCT_DEF, PACKAGE}
    path = Path(model_folder) / "process" / "stakeholders.yaml"
    if path.is_file():
        try:
            data = load_yaml_file(path)
        except _stakeholder().YamlError:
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


def _read_register(register, needs, reserved, system_fallback):
    """(errors, products, system). Products keep the order of the register."""
    if not isinstance(register, dict):
        return ["the register must be a mapping"], [], None
    errors = []
    raw_system = register.get("system")
    if raw_system in (None, ""):
        system = system_fallback
    elif not isinstance(raw_system, str) or not IDENT.fullmatch(raw_system):
        errors.append(f"system must be an UpperCamelCase name, got {raw_system!r}")
        system = None
    else:
        system = raw_system
    need_ids = {need["id"] for need in needs}
    need_names = {need["name"] for need in needs}
    raw = register.get("products", [])
    if raw is None:
        raw = []
    if not isinstance(raw, list):
        return errors + ["products must be a list"], [], system
    products = []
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
        if name in reserved or name in need_names or name == system:
            errors.append(f"product name '{name}' is already used in the model")
            continue
        seen.add(name)
        product = {"name": name, "description": "", "lesson": "", "ratings": {}}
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
        ratings = item.get("ratings")
        if ratings is None:
            ratings = {}
        if not isinstance(ratings, dict):
            errors.append(f"{where}.ratings must map need ids to a rating")
            ratings = {}
        for need_id, value in ratings.items():
            if need_id not in need_ids:
                errors.append(
                    f"{where}.ratings: {need_id!r} is not a need in stakeholder_needs.sysml"
                )
                continue
            if isinstance(value, bool) or not isinstance(value, int) \
                    or not LOWEST <= value <= HIGHEST:
                errors.append(
                    f"{where}.ratings.{need_id} must be a whole number from "
                    f"{LOWEST} to {HIGHEST}, got {value!r}"
                )
                continue
            product["ratings"][need_id] = value
        products.append(product)
    if errors:
        return errors, [], system
    return [], products, system


def _exit_rules(activity, needs, presence, products):
    texts = {rule["id"]: rule["text"] for rule in activity["method"]["exit"]}
    if presence == "missing":
        needs_note = ["stakeholder_needs.sysml is missing. Finish Define stakeholder needs first."]
    elif presence == "empty":
        needs_note = ["stakeholder_needs.sysml lists no stakeholder needs."]
    else:
        needs_note = []
    unrated = []
    for product in products:
        missing = [need["id"] for need in needs if need["id"] not in product["ratings"]]
        if missing:
            unrated.append(f"{product['name']} has no rating for {', '.join(missing)}.")
    checks = {
        "has-product": (bool(products), ["The register lists no competing product."]),
        "each-product-described": (
            all(product["description"] for product in products),
            [f"{product['name']} has no description."
             for product in products if not product["description"]],
        ),
        "each-need-rated": (
            bool(needs) and not unrated,
            needs_note + unrated,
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


def _attribute_name(need_name):
    return RATING_PREFIX + need_name


def _benchmark_sysml(products, needs):
    lines = [
        f"// {GENERATED_NOTE}",
        f"package {PACKAGE} {{",
        f"    abstract part def {PRODUCT_DEF} {{",
        f"        doc /* {PRODUCT_DOC} */",
        "    }",
        "",
    ]
    for product in products:
        doc = product["description"]
        if product["lesson"]:
            doc = f"{doc} What we take from it: {product['lesson']}".strip()
        lines.append(f"    part def {product['name']} :> {PRODUCT_DEF} {{")
        if doc:
            lines.append(f"        doc /* {doc} */")
        for need in needs:
            if need["id"] in product["ratings"]:
                lines.append(
                    f"        attribute {_attribute_name(need['name'])} : Integer = "
                    f"{product['ratings'][need['id']]};"
                )
        lines.append("    }")
        lines.append("")
    if lines[-1] == "":
        lines.pop()
    lines.append("}")
    lines.append("")
    return "\n".join(lines)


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
        merged[element] = kept if kept is not None else positions[element]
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


def _state(methodology_id, activity, status, system, needs, products, rules, wrote_model):
    state = {
        "methodology": methodology_id,
        "activity": activity["id"],
        "method": activity["method"]["chosen"],
        "status": status,
        "register": activity["register"],
    }
    if system:
        state["system"] = system
    if wrote_model:
        state["outputs"] = [activity["outputs"]["benchmark"], activity["outputs"]["view"]]
    if needs:
        state["needs"] = [{"id": need["id"], "name": need["name"]} for need in needs]
    if products:
        state["products"] = [
            {
                "name": product["name"],
                "rated": [need["id"] for need in needs if need["id"] in product["ratings"]],
            }
            for product in products
        ]
    state["exit"] = rules
    return state


def _state_text(state):
    return (
        "# Written by competitive_benchmarking.py. "
        "Re-run the tool after editing the register.\n"
        + dump_yaml(state)
    )


def _register_template(system, needs):
    lines = [
        "# Competitive benchmark register.",
        "# Edit this file, then run:",
        "#   python methodology/competitive_benchmarking.py apply <model-folder>",
        "#",
        "# Each product has an UpperCamelCase name, a one-line description, a",
        "# lesson (what the team takes from it), and a rating from 1 (the need",
        "# is not satisfied) to 5 (fully satisfied) for each stakeholder need,",
        "# keyed by the need id. For example:",
        "#   products:",
        "#     - name: GardenFrame",
        "#       description: An unheated cold frame for seedlings.",
        "#       lesson: Cheap and simple; the box must beat it on cold nights.",
        "#       ratings:",
        "#         NEED-1: 2",
        "#",
    ]
    if needs:
        lines.append("# Needs in stakeholder_needs.sysml:")
        for need in needs:
            lines.append(f"#   {need['id']} {need['name']}")
    else:
        lines.append("# No stakeholder needs were found. Finish Define stakeholder needs first.")
    lines.append("")
    lines.append(f"system: {system}")
    lines.append("products: []")
    lines.append("")
    return "\n".join(lines)


def _report(activity, status, needs, products, rules, files, command, missing=False):
    lines = [f"{activity['name']} is {status}.", ""]
    summary = activity.get("summary")
    if isinstance(summary, str) and summary:
        lines.append(summary)
        lines.append("")
    lines.extend(_stakeholder().method_lines(activity, command))
    scale = activity["method"].get("satisfaction")
    if isinstance(scale, list) and scale:
        lines.append("Scale:")
        for item in scale:
            if isinstance(item, dict):
                lines.append(f"  {item.get('value')} — {item.get('label')}")
        lines.append("")
    if missing:
        lines.append("Register: missing.")
        lines.append("")
    if needs:
        lines.append(f"Needs: {len(needs)}")
        for need in needs:
            lines.append(f"  {need['id']} {need['name']}")
        lines.append("")
    if products:
        lines.append(f"Products: {len(products)}")
        for product in products:
            ratings = ", ".join(
                f"{need['id']} {product['ratings'][need['id']]}"
                for need in needs if need["id"] in product["ratings"]
            ) or "no ratings"
            lines.append(f"  {product['name']} — {ratings}")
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
    lines.append(f"Status: {status}")
    return "\n".join(lines) + "\n"


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
        if not text.endswith("\n"):
            handle.write("\n")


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
    args = parser.parse_args(argv)
    result = execute(args.command, args.model_folder, args.methodology, args.method)
    sys.stdout.write(result.report)
    return result.code


if __name__ == "__main__":
    sys.exit(main())
