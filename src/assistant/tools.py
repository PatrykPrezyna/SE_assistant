"""The commands the model may run: activity check and apply, plus model edits."""

import importlib.util
from pathlib import Path
import re

from . import activities
from .config import repo_root

_MODULES = {}
MAX_OUTPUT = 8000


def methodology_module(file_name):
    """A script from methodology/, loaded once."""
    if file_name not in _MODULES:
        path = repo_root() / "methodology" / file_name
        spec = importlib.util.spec_from_file_location(path.stem, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _MODULES[file_name] = module
    return _MODULES[file_name]


def stakeholder_module():
    return methodology_module("stakeholder_analysis.py")


def context_module():
    return methodology_module("context_diagram.py")


def requirements_module():
    return methodology_module("system_requirements.py")


def architecture_module():
    return methodology_module("system_architecture.py")


def benchmark_module():
    return methodology_module("competitive_benchmarking.py")


def run_tool(name, arguments, settings):
    """Run one allowed tool. Any other name is rejected and nothing is written."""
    arguments = arguments or {}
    if not isinstance(arguments, dict):
        return "Rejected: tool arguments must be an object."
    activity, command = activities.for_tool(name)
    if activity is not None:
        # The method is a choice, not register data (spec 0027). An apply
        # that passes only a method switches and regenerates from the
        # register already saved.
        arguments = dict(arguments)
        method = arguments.pop("method", None)
        if method is not None and not isinstance(method, str):
            return "Rejected: method must be the id of one of the activity's methods."
        if command == "apply" and arguments:
            writer = _WRITERS.get(activity.id)
            if writer is None:
                return f"Rejected: {name} takes no arguments other than method."
            refusal = _check_method(activity, method, settings)
            if refusal:
                return refusal
            refusal = writer(arguments, settings)
            if refusal:
                return refusal
        return _report(_execute(activity, command, settings, method))
    if name == "add_model_element":
        return _add_model_element(arguments, settings)
    if name == "edit_activity":
        return _edit_activity(arguments, settings)
    return f"Rejected unknown tool '{name}'."


def _execute(activity, command, settings, method=None):
    module = methodology_module(activity.script)
    if activity.script_activity:
        return module.execute(
            command, settings.model_folder, settings.methodology,
            activity.script_activity, method,
        )
    return module.execute(
        command, settings.model_folder, settings.methodology, method=method
    )


def methods_of(activity_id, methodology_path):
    """[{id, name, choose, extends}] of an activity's methods, or [] when unreadable."""
    module = stakeholder_module()
    try:
        data = module.load_yaml_file(Path(methodology_path))
    except (OSError, module.YamlError):
        return []
    if not isinstance(data, dict):
        return []
    for item in data.get("activities") or []:
        if isinstance(item, dict) and item.get("id") == activity_id:
            found = []
            for method in item.get("methods") or []:
                if isinstance(method, dict) and isinstance(method.get("id"), str):
                    found.append({
                        "id": method["id"],
                        "name": method.get("name") or method["id"],
                        "choose": method.get("choose") or "",
                        "extends": method.get("extends") or "",
                    })
            return found
    return []


def method_ids(activity_id, methodology_path):
    """The ids of an activity's methods, in order, or [] when unreadable."""
    return [method["id"] for method in methods_of(activity_id, methodology_path)]


def _check_method(activity, method, settings):
    """A refusal when `method` is not one of the activity's, before any write."""
    if method is None:
        return ""
    ids = method_ids(activity.id, settings.methodology)
    if ids and method not in ids:
        return (
            f"Register was not written.\n- {activity.name} has no method "
            f"'{method}'. Its methods are: {', '.join(ids)}."
        )
    return ""


def _load_register(settings, relative):
    """A register the team already confirmed, as a mapping, or None."""
    module = stakeholder_module()
    path = Path(settings.model_folder) / relative
    if not path.is_file():
        return None
    try:
        data = module.load_yaml_file(path)
    except module.YamlError:
        return None
    return data if isinstance(data, dict) else None


def _save_register(settings, relative, register):
    text = (
        "# Written by the SE assistant after the team confirmed the list.\n"
        + stakeholder_module().dump_yaml(register)
    )
    path = Path(settings.model_folder) / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def _refusal(errors):
    return "Register was not written.\n" + "\n".join(f"- {error}" for error in errors)


def _write_context_register(arguments, settings):
    """Validate and write process/context.yaml. Return an error string, or ''."""
    module = context_module()
    register = {
        "system": arguments.get("system") or "SystemOfInterest",
        "purpose": arguments.get("purpose") or "",
        "entities": _clean_entities(arguments.get("entities")),
    }
    try:
        errors = module.validate_register(register, settings.methodology)
    except module._sa().MethodologyError as exc:
        return f"Register was not written.\n{exc}"
    if errors:
        return "Register was not written.\n" + "\n".join(f"- {error}" for error in errors)
    text = (
        "# Written by the SE assistant after the team confirmed the list.\n"
        + module.dump_yaml(register)
    )
    path = Path(settings.model_folder) / "process" / "context.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    return ""


def _clean_entities(raw):
    if raw is None:
        return []
    if not isinstance(raw, list):
        return raw
    entities = []
    for item in raw:
        if not isinstance(item, dict):
            entities.append(item)
            continue
        entity = {
            "name": item.get("name"),
            "kind": _clean_kind(item.get("kind")),
            "interaction": item.get("interaction") or "",
        }
        direction = _clean_direction(item.get("direction"))
        if direction:
            entity["direction"] = direction
        entities.append(entity)
    return entities


def _clean_kind(kind):
    if kind is None or kind == "":
        return None
    if not isinstance(kind, str):
        return kind
    key = " ".join(kind.strip().lower().replace("_", " ").replace("-", " ").split())
    aliases = {
        "person": "person",
        "people": "person",
        "role": "person",
        "human": "person",
        "system": "system",
        "external system": "system",
        "device": "system",
        "software": "system",
        "utility": "system",
        "environment": "environment",
        "place": "environment",
        "location": "environment",
    }
    return aliases.get(key, kind.strip().lower())


def _clean_direction(direction):
    if direction is None or direction == "":
        return None
    if not isinstance(direction, str):
        return direction
    key = direction.strip().lower()
    aliases = {
        "in": "in",
        "input": "in",
        "out": "out",
        "output": "out",
        "both": "both",
        "bidirectional": "both",
    }
    return aliases.get(key, key)


STAKEHOLDER_REGISTER = "process/stakeholders.yaml"
ARCHITECTURE_REGISTER = "process/architecture.yaml"


def _write_register(arguments, settings):
    """Validate and write the stakeholder list. Return an error string, or ''.

    Needs belong to the needs activity. A stakeholder passed without
    needs keeps the needs already in the register.
    """
    module = stakeholder_module()
    existing = _load_register(settings, STAKEHOLDER_REGISTER) or {}
    kept = {}
    for person in existing.get("stakeholders") or []:
        if isinstance(person, dict) and isinstance(person.get("name"), str):
            kept[person["name"]] = person
    register = {
        "system": arguments.get("system") or existing.get("system") or "SystemOfInterest",
        "stakeholders": _clean_stakeholders(arguments.get("stakeholders"), kept),
    }
    try:
        errors = module.validate_register(register, settings.methodology)
    except module.MethodologyError as exc:
        return f"Register was not written.\n{exc}"
    if errors:
        return _refusal(errors)
    _save_register(settings, STAKEHOLDER_REGISTER, register)
    return ""


def _write_needs_register(arguments, settings):
    """Validate and write the stakeholder needs. Return an error string, or ''.

    The stakeholder list is not changed here. A need for someone who is
    not on the list is refused.
    """
    module = stakeholder_module()
    existing = _load_register(settings, STAKEHOLDER_REGISTER)
    people = [
        person for person in (existing or {}).get("stakeholders") or []
        if isinstance(person, dict) and isinstance(person.get("name"), str)
    ]
    if not people:
        return _refusal([
            "There is no stakeholder list yet. Finish Identify stakeholders first."
        ])
    raw = arguments.get("needs")
    if not isinstance(raw, list):
        return _refusal(["needs must be a list"])
    by_name = {person["name"]: [] for person in people}
    # Fields of the five-step method already recorded, by need id. A need
    # sent again without them keeps them, so a later apply under either
    # method does not drop what the team confirmed (spec 0027).
    recorded = {}
    for person in people:
        for need in person.get("needs") or []:
            if isinstance(need, dict) and isinstance(need.get("id"), str):
                recorded[need["id"]] = need
    errors = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            errors.append(f"needs[{index}] must be a mapping")
            continue
        owner = item.get("stakeholder")
        if not isinstance(owner, str) or owner not in by_name:
            errors.append(
                f"needs[{index}].stakeholder {owner!r} is not on the stakeholder list. "
                "Add them in Identify stakeholders first."
            )
            continue
        need = {
            "id": item.get("id"),
            "name": item.get("name"),
            "text": item.get("text"),
        }
        before = recorded.get(item.get("id")) or {}
        for key in ("primary", "importance", "statement"):
            value = item.get(key)
            if value in (None, ""):
                value = before.get(key)
            if value not in (None, ""):
                need[key] = value
        # Stakeholders who share the need, linked on the diagram (spec 0037).
        if before.get("also_stated_by"):
            need["also_stated_by"] = before["also_stated_by"]
        by_name[owner].append(need)
    if errors:
        return _refusal(errors)
    register = dict(existing)
    register["stakeholders"] = _prune_shared([
        {**person, "needs": by_name[person["name"]]} for person in people
    ])
    try:
        errors = module.validate_register(register, settings.methodology)
    except module.MethodologyError as exc:
        return f"Register was not written.\n{exc}"
    if errors:
        return _refusal(errors)
    _save_register(settings, STAKEHOLDER_REGISTER, register)
    return ""


def _write_chunks(arguments, settings):
    """Validate and write the chunks. Interfaces whose ends still exist are kept."""
    module = architecture_module()
    existing = _load_register(settings, ARCHITECTURE_REGISTER) or {}
    raw = arguments.get("chunks")
    chunks = []
    if isinstance(raw, list):
        for item in raw:
            if not isinstance(item, dict):
                chunks.append(item)
                continue
            chunk = {"name": item.get("name"), "description": item.get("description") or ""}
            if item.get("elements"):
                chunk["elements"] = item.get("elements")
            if item.get("requirements"):
                chunk["requirements"] = item.get("requirements")
            chunks.append(chunk)
    else:
        chunks = raw
    names = {
        chunk.get("name") for chunk in chunks or []
        if isinstance(chunk, dict)
    } if isinstance(chunks, list) else set()
    before = {
        chunk.get("name") for chunk in existing.get("chunks") or []
        if isinstance(chunk, dict)
    }
    interfaces = []
    for interface in existing.get("interfaces") or []:
        if not isinstance(interface, dict):
            continue
        # An end that was a chunk and is gone takes its interfaces with it.
        gone = [
            end for end in (interface.get("from"), interface.get("to"))
            if end in before and end not in names
        ]
        if not gone:
            interfaces.append(interface)
    register = {"chunks": chunks if chunks is not None else [], "interfaces": interfaces}
    system = arguments.get("system") or existing.get("system")
    if isinstance(system, str) and system.strip():
        register = {"system": system.strip(), **register}
    return _validate_architecture(module, register, settings)


def _write_interfaces(arguments, settings):
    """Validate and write the interfaces. The chunks are kept as they are."""
    module = architecture_module()
    existing = _load_register(settings, ARCHITECTURE_REGISTER)
    if not existing or not existing.get("chunks"):
        return _refusal(["There are no chunks yet. Finish Decompose the system first."])
    raw = arguments.get("interfaces")
    interfaces = []
    if isinstance(raw, list):
        for item in raw:
            if not isinstance(item, dict):
                interfaces.append(item)
                continue
            interface = {
                "from": item.get("from"),
                "to": item.get("to"),
                "item": item.get("item") or "",
            }
            if item.get("kind"):
                interface["kind"] = item.get("kind")
            if item.get("incidental") is True:
                interface["incidental"] = True
            interfaces.append(interface)
    else:
        interfaces = raw
    register = dict(existing)
    register["interfaces"] = interfaces if interfaces is not None else []
    return _validate_architecture(module, register, settings)


def _validate_architecture(module, register, settings):
    try:
        errors = module.validate_register(
            register, settings.model_folder, settings.methodology
        )
    except Exception as exc:
        if type(exc).__name__ not in ("MethodologyError", "YamlError"):
            raise
        return f"Register was not written.\n{exc}"
    if errors:
        return _refusal(errors)
    if "system" not in register:
        register = {
            "system": module._system_fallback(Path(settings.model_folder)),
            **register,
        }
    _save_register(settings, ARCHITECTURE_REGISTER, register)
    return ""


def _write_requirements_register(arguments, settings):
    """Validate and write the system-requirements register. Error string, or ''."""
    module = requirements_module()
    system = arguments.get("system")
    if not isinstance(system, str) or not system.strip():
        system = None
    register = {
        "requirements": _clean_requirements(arguments.get("requirements")),
        "deferred": _clean_deferred(arguments.get("deferred")),
    }
    if system:
        register["system"] = system.strip()
    try:
        errors = module.validate_register(
            register, settings.model_folder, settings.methodology
        )
    except Exception as exc:
        if type(exc).__name__ not in ("MethodologyError", "YamlError"):
            raise
        return f"Register was not written.\n{exc}"
    if errors:
        return "Register was not written.\n" + "\n".join(f"- {error}" for error in errors)
    if "system" not in register:
        register["system"] = module._system_fallback(Path(settings.model_folder))
    text = (
        "# Written by the SE assistant after the team confirmed the list.\n"
        + module.dump_yaml(register)
    )
    path = Path(settings.model_folder) / module.register_path(settings.methodology)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    return ""


def _clean_requirements(raw):
    if not isinstance(raw, list):
        return raw
    rows = []
    for item in raw:
        if not isinstance(item, dict):
            rows.append(item)
            continue
        row = {
            "id": item.get("id"),
            "name": item.get("name"),
            "need": item.get("need"),
            "text": item.get("text"),
        }
        rows.append(row)
    return rows


def _clean_deferred(raw):
    if raw is None:
        return []
    if not isinstance(raw, list):
        return raw
    rows = []
    for item in raw:
        if not isinstance(item, dict):
            rows.append(item)
            continue
        rows.append({"need": item.get("need"), "reason": item.get("reason")})
    return rows


def _clean_stakeholders(raw, kept=None):
    """The stakeholder list to store.

    `kept` maps a name to the stakeholder already in the register. A field
    the new list leaves out (needs, category, relation, description,
    interacts) keeps the stored value, so re-sending the list to add one
    person does not drop what the team confirmed for the others.
    """
    kept = kept or {}
    if not isinstance(raw, list):
        return raw
    people = []
    for item in raw:
        if not isinstance(item, dict):
            people.append(item)
            continue
        before = kept.get(item.get("name"))
        if not isinstance(before, dict):
            before = {}
        item = dict(item)
        for key in ("category", "relation", "description", "interacts"):
            if item.get(key) in (None, "") and before.get(key) not in (None, ""):
                item[key] = before[key]
        category = item.get("category")
        if isinstance(category, str):
            category = (
                category.strip().lower()
                .replace(" ", "").replace("-", "").replace("_", "")
            )
            if category in ("internalstakeholder", "internal"):
                category = "internal"
            elif category == "regulatory":
                category = "regulatory"
            elif category == "customer":
                category = "customer"
            elif category == "other":
                category = "other"
        needs = item.get("needs")
        if needs is None:
            needs = before.get("needs") or []
        person = {"name": item.get("name")}
        # An unset category is left out, not written as null.
        if category not in (None, ""):
            person["category"] = category
        person["needs"] = needs
        relation = item.get("relation")
        if isinstance(relation, str) and relation.strip():
            person["relation"] = relation.strip().lower()
        description = item.get("description")
        if isinstance(description, str) and description.strip():
            person["description"] = description.strip()
        if "interacts" in item and item.get("interacts") is not None:
            person["interacts"] = item.get("interacts")
        people.append(person)
    return _prune_shared(people)


def _prune_shared(people):
    """Drop `also_stated_by` names that are no longer on the list (spec 0037)."""
    names = {
        person.get("name") for person in people if isinstance(person, dict)
    }
    for person in people:
        if not isinstance(person, dict) or not isinstance(person.get("needs"), list):
            continue
        needs = []
        for need in person["needs"]:
            shared = need.get("also_stated_by") if isinstance(need, dict) else None
            if isinstance(shared, list):
                need = dict(need)
                kept = [name for name in shared
                        if name in names and name != person.get("name")]
                if kept:
                    need["also_stated_by"] = kept
                else:
                    need.pop("also_stated_by")
            needs.append(need)
        person["needs"] = needs
    return people


def _write_benchmark_register(arguments, settings):
    """Validate and write the benchmark register (spec 0042). Error string, or ''."""
    module = benchmark_module()
    register = {"products": _clean_products(arguments.get("products"))}
    system = arguments.get("system")
    if isinstance(system, str) and system.strip():
        register["system"] = system.strip()
    try:
        errors = module.validate_register(
            register, settings.model_folder, settings.methodology
        )
    except Exception as exc:
        if type(exc).__name__ not in ("MethodologyError", "YamlError"):
            raise
        return f"Register was not written.\n{exc}"
    if errors:
        return _refusal(errors)
    if "system" not in register:
        register["system"] = module._system_fallback(Path(settings.model_folder))
    _save_register(settings, module.register_path(settings.methodology), register)
    return ""


def _clean_products(raw):
    """The products as the register holds them: ratings keyed by need id."""
    if not isinstance(raw, list):
        return raw
    rows = []
    for item in raw:
        if not isinstance(item, dict):
            rows.append(item)
            continue
        row = {"name": item.get("name")}
        for key in ("description", "lesson"):
            if item.get(key) is not None:
                row[key] = item.get(key)
        ratings = item.get("ratings")
        if isinstance(ratings, list):
            mapped = {}
            for entry in ratings:
                if isinstance(entry, dict) and isinstance(entry.get("need"), str):
                    mapped[entry["need"]] = entry.get("rating")
            ratings = mapped
        if ratings is not None:
            row["ratings"] = ratings
        rows.append(row)
    return rows


_WRITERS = {
    "identify-stakeholders": _write_register,
    "define-system-context": _write_context_register,
    "define-stakeholder-needs": _write_needs_register,
    "benchmark-competitive-products": _write_benchmark_register,
    "define-system-requirements": _write_requirements_register,
    "decompose-the-system": _write_chunks,
    "define-the-interfaces": _write_interfaces,
}


def activity_brief(folder):
    """A short list of activities, so the chat can name the use case it edits."""
    folder = Path(folder)
    paths = sorted(folder.glob("*.sysml"), key=lambda p: p.name)
    if not paths:
        return "(none yet)"
    try:
        from system_explorer.app import parse_models
        model = parse_models(
            [p.read_text(encoding="utf-8") for p in paths],
            [p.name for p in paths],
        )
    except (OSError, ValueError):
        return "(the model could not be read)"
    lines = []
    for act in model.get("activities") or []:
        owner = act.get("owner") or ""
        label = owner.split("::")[-1]
        lanes = []
        for lane in act.get("lanes") or []:
            who = lane.get("type") or lane.get("role")
            if who and who not in lanes:
                lanes.append(who)
        steps = [a.get("name") for a in act.get("actions") or [] if a.get("name")]
        lines.append(
            f"- {label} (owner {owner}); "
            f"lanes: {', '.join(lanes) or 'none'}; "
            f"steps: {', '.join(steps) or 'none'}"
        )
    return "\n".join(lines[:12]) if lines else "(none yet)"


def _edit_activity(arguments, settings):
    from system_explorer.activity_edit import ActivityEditError, apply_edit
    try:
        result = apply_edit(settings.model_folder, arguments)
    except ActivityEditError as exc:
        return "Not written. Ask the user this before trying again: " + str(exc)
    return result.get("message") or "Updated the activity in the SysML model."


def _report(result):
    text = result.report or ""
    if len(text) > MAX_OUTPUT:
        text = text[:MAX_OUTPUT] + "\n…(truncated)"
    return text


def _doc_body(description):
    """A SysML doc comment, or ` {}` when there is nothing to say.

    Sentences keep a single trailing period. Splitting on '. ' and then
    appending another period used to write 'anesthesiologist..'.
    """
    text = (description or "").strip()
    if not text:
        return " {}"
    sentences = []
    for raw in text.replace("\r\n", "\n").split("\n"):
        for piece in raw.split(". "):
            piece = piece.strip().strip(".").strip()
            if piece:
                sentences.append(piece)
    if not sentences:
        return " {}"
    lines = "\n".join(f"        {sentence}." for sentence in sentences)
    return " {\n        doc /*\n" + lines + "\n        */\n    }"


def _add_model_element(arguments, settings):
    """Add a model element following existing model conventions.
    
    Stakeholders (people) should be part def in Context, not actor def.
    Use cases can reference them as actor/subject roles.
    """
    element_type = arguments.get("element_type", "").strip().lower()
    name = arguments.get("name", "").strip()
    description = arguments.get("description", "").strip()
    
    if not element_type or not name:
        return "Error: Both element_type and name are required."
    
    # Validate element type - note: "stakeholder" creates a part def for a person
    valid_types = {
        "stakeholder": "part def",  # People: Nurse, Patient, Surgeon, etc.
        "part": "part def",         # Equipment/components
        "requirement": "requirement def",
        "use_case": "use case def",
    }
    
    if element_type not in valid_types:
        return f"Error: Invalid element_type. Must be one of: {', '.join(valid_types.keys())}"
    
    # Sanitize name (must be valid SysML identifier)
    if not re.match(r'^[A-Z][A-Za-z0-9]*$', name):
        return f"Error: Name '{name}' must be UpperCamelCase (start with capital letter, no spaces or special chars)"
    
    sysml_keyword = valid_types[element_type]
    
    # Find appropriate file based on conventions
    folder = Path(settings.model_folder)
    
    # For stakeholders, use or create a Context file
    if element_type == "stakeholder":
        # Look for existing Context file
        context_files = [f for f in folder.glob("*Context.sysml")]
        if context_files:
            target_file = context_files[0]
        else:
            target_file = folder / "SystemContext.sysml"
    else:
        # For other elements, use a general file
        target_file = folder / "ModelElements.sysml"
    
    # Check if element already exists in any file
    for file in folder.glob("*.sysml"):
        try:
            content = file.read_text(encoding="utf-8")
            # Look for the definition
            if re.search(rf'\b{sysml_keyword}\s+{name}\s*[{{;]', content):
                return f"Element '{name}' already exists in {file.name}. Use a different name or modify the existing element manually."
        except (OSError, UnicodeError):
            continue
    
    # Build the SysML element with proper doc comment formatting
    doc_text = _doc_body(description)
    
    sysml_text = f"\n    {sysml_keyword} {name}{doc_text}\n"
    
    # Insert into file following conventions
    if target_file.exists():
        content = target_file.read_text(encoding="utf-8")
        # Find the package and insert before closing brace
        # Simple: insert before last } of the file
        lines = content.split("\n")
        insert_pos = len(lines) - 1
        while insert_pos > 0 and not lines[insert_pos].strip():
            insert_pos -= 1
        if lines[insert_pos].strip() == "}":
            lines.insert(insert_pos, sysml_text)
            content = "\n".join(lines)
        else:
            # Just append
            if not content.endswith("\n"):
                content += "\n"
            content += sysml_text
    else:
        # Create new file with proper package
        package_name = target_file.stem
        content = f"package {package_name} {{\n{sysml_text}}}\n"
    
    target_file.write_text(content, encoding="utf-8")
    
    return f"Added {sysml_keyword} '{name}' to {target_file.name}. The model will refresh automatically."


def folder_context(folder, limit=12000, exclude=()):
    """Names of files the team may have shared, plus the text of small text files.

    PDFs are listed and not parsed. Nothing outside `folder` is read.
    A folder in `exclude` is neither listed nor read, with everything
    under it. The explorer passes `projects/` while the workspace-root
    model is open, so one project's chat does not see another project.
    """
    folder = folder.resolve()
    excluded = [Path(item).resolve() for item in exclude or ()]
    lines = []
    used = 0
    text_suffixes = {".md", ".txt", ".csv"}
    skip_names = {".env", ".git"}
    for path in sorted(folder.rglob("*")):
        if not path.is_file():
            continue
        try:
            resolved = path.resolve()
            relative = resolved.relative_to(folder)
        except (OSError, ValueError):
            continue
        if any(resolved.is_relative_to(item) for item in excluded):
            continue
        if any(part in skip_names or part == "__pycache__" for part in relative.parts):
            continue
        if path.suffix.lower() == ".pdf":
            lines.append(f"{relative.as_posix()} (PDF, not read)")
            continue
        if path.suffix.lower() not in text_suffixes:
            lines.append(relative.as_posix())
            continue
        if used >= limit:
            lines.append(f"{relative.as_posix()} (not included; context is full)")
            continue
        try:
            body = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            lines.append(f"{relative.as_posix()} (not read)")
            continue
        chunk = body[: min(4000, limit - used)]
        used += len(chunk)
        lines.append(f"{relative.as_posix()}:\n{chunk}")
    return "\n".join(lines) if lines else "(no extra files)"
