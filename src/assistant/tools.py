"""The commands the model may run: activity check and apply, plus model edits."""

import importlib.util
import json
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


_WRITING_TOOLS = ("add_model_element", "edit_activity", "edit_system", "rename_element")


def run_tool(name, arguments, settings):
    """Run one allowed tool. Any other name is rejected and nothing is written.

    After a tool that writes, the explorer's new warnings about the model
    are added to the result (spec 0067). Two elements with one name, for
    one, make a reference resolve to the wrong element; the assistant
    sees it and can fix it in the same turn.
    """
    activity, command = activities.for_tool(name)
    writes = name in _WRITING_TOOLS or (activity is not None and command == "apply")
    before = _model_warnings(settings) if writes else None
    output = _run_tool(name, arguments, settings)
    if before is None:
        return output
    from system_explorer.app import DIALECT_MARK  # it loaded for `before`
    from system_explorer.names import NAME_MARK
    after = _model_warnings(settings) or []
    # A name that breaks a rule is the team's to change: an agreed name is
    # never renamed for them (spec 0121).
    misnamed = [w for w in after if NAME_MARK in w]
    after = [w for w in after if NAME_MARK not in w]
    # A write that adds lines above a statement moves its line number. That
    # is the same warning, not a new one (spec 0102).
    seen = {_without_line(w) for w in before}
    added = [w for w in after if _without_line(w) not in seen]
    # Spelling the official parser rejects is reported after every write,
    # even when it was there before, so the team hears about it (spec 0102).
    standing = [w for w in after if DIALECT_MARK in w and w not in added]
    if not added and not standing and not misnamed:
        return output
    output = output.rstrip()
    if added:
        output += (
            "\n\nThe explorer now warns about the model:\n"
            + "\n".join(f"- {warning}" for warning in added[:10])
            + "\nTell the team, and fix it before going on (for example, rename "
            "the element you just added so that no two elements share a name)."
        )
    if standing:
        output += (
            "\n\nThe model still uses spelling that is not standard SysML v2 "
            "(it was there before this change):\n"
            + "\n".join(f"- {warning}" for warning in standing[:10])
            + "\nTell the team. The explorer reads it, but the official "
            "parser rejects it. Do not rewrite it unless the team asks."
        )
    if misnamed:
        output += (
            "\n\nThese names break a naming rule:\n"
            + "\n".join(f"- {warning}" for warning in misnamed[:10])
            + (f"\n- and {len(misnamed) - 10} more" if len(misnamed) > 10 else "")
            + "\nTell the team the name and the suggested name. Do not rename "
            "anything unless the team agrees."
        )
    return output


_LINE_PREFIX = re.compile(r"\bline \d+: ")


def _without_line(warning):
    return _LINE_PREFIX.sub("", warning, count=1)


def _model_warnings(settings):
    """The explorer's warnings for the model folder, or None when it cannot be read."""
    folder = getattr(settings, "model_folder", None)
    if not folder:
        return None
    try:
        from system_explorer.app import load_folder
        model, _paths = load_folder(Path(folder))
    except Exception:  # a model that does not parse is reported by the tool
        return None
    if not isinstance(model, dict):
        return []
    return [str(w) for w in model.get("warnings") or []]


def _run_tool(name, arguments, settings):
    arguments = arguments or {}
    if not isinstance(arguments, dict):
        return "Rejected: tool arguments must be an object."
    activity, command = activities.for_tool(name)
    if activity is not None:
        # The method is a choice, not a part of the list (spec 0027). An
        # apply that passes only a method switches and keeps the list that
        # is in the model.
        arguments = dict(arguments)
        # complete is the team's "the list is finished" signal (spec 0097).
        # It does not mark the activity done. The exit check does that.
        wanted_complete = arguments.pop("complete", None) is True
        # keep says which one is right when a project from before spec 0113
        # has a register that disagrees with the model.
        keep = arguments.pop("keep", None)
        if keep not in (None, "", "register", "model"):
            return "Rejected: keep must be register or model."
        keep = keep or None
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
            refusal = _check_system(arguments, settings)
            if refusal:
                return refusal
            register, refusal = writer(arguments, settings, keep)
            if refusal:
                return refusal
            report = _report(_execute(activity, command, settings, method, register, keep))
            if wanted_complete and command == "apply" and "Status: open" in report:
                report = _completion_refused(report)
            return report
        report = _report(_execute(activity, command, settings, method, keep=keep))
        if wanted_complete and command == "apply" and "Status: open" in report:
            report = _completion_refused(report)
        if command == "check":
            report += _not_recorded(activity, report, settings)
        return report
    if name == "add_model_element":
        return _add_model_element(arguments, settings)
    if name == "edit_activity":
        return _edit_activity(arguments, settings)
    if name == "edit_system":
        return _edit_system(arguments, settings)
    if name == "rename_element":
        return _rename_element(arguments, settings)
    return f"Rejected unknown tool '{name}'."


def _not_recorded(activity, report, settings):
    """A line when a check passes and the project still has the activity open.

    Only an apply records the status (spec 0123). Without the line the reply
    says it is done, and the Overview says it is not.
    """
    if "Status: done" not in report:
        return ""
    module = stakeholder_module()
    try:
        state = module.load_yaml_file(Path(settings.model_folder) / activity.state_file)
    except (OSError, module.YamlError):
        return ""
    if not isinstance(state, dict) or state.get("status") == "done":
        return ""
    return (f"\nThe project still records this activity as open. Call {activity.apply_tool} "
            "without arguments to record the result.\n")


def _execute(activity, command, settings, method=None, register=None, keep=None):
    module = methodology_module(activity.script)
    if activity.script == "project_description.py":
        return module.execute(
            command, settings.model_folder, settings.methodology, method=method)
    more = {"method": method, "register": register, "keep": keep}
    if activity.script_activity:
        return module.execute(
            command, settings.model_folder, settings.methodology,
            activity.script_activity, **more,
        )
    return module.execute(command, settings.model_folder, settings.methodology, **more)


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
            f"Not written.\n- {activity.name} has no method "
            f"'{method}'. Its methods are: {', '.join(ids)}."
        )
    return ""


# The lists a call changes entry by entry, and what identifies an entry
_ENTRY_KEYS = {"stakeholders": "name", "entities": "name", "subsystems": "name",
               "requirements": "id", "products": "name"}


def _load(module, settings, keep=None):
    """(the list the model has or None, a refusal or '')."""
    try:
        found = module.load(settings.model_folder, settings.methodology, keep=keep)
    except Exception as exc:
        if not _is_our_error(exc):
            raise
        return None, f"Not written.\n{exc}"
    # Only a list written by hand before spec 0113 can have such an entry.
    # Going on without it would lose it.
    errors = [
        f"The recorded {part} has an entry without {'an id' if key == 'id' else 'a name'}: "
        f"{entry!r}. Correct it first."
        for part, key in _ENTRY_KEYS.items() for entry in (found or {}).get(part) or []
        if not isinstance(entry, dict) or not isinstance(entry.get(key), str)]
    return (None, _refusal(errors)) if errors else (found, "")


def _is_our_error(exc):
    """An error a methodology script raises about the list, the model or its file."""
    return isinstance(exc, ValueError) or type(exc).__name__ in (
        "MethodologyError", "YamlError", "SysmlTextError")


def _checked(register, validate):
    """(the list, '') when it can be applied, else (None, the refusal)."""
    try:
        errors = validate(register)
    except Exception as exc:
        if not _is_our_error(exc):
            raise
        return None, f"Not written.\n{exc}"
    return (None, _refusal(errors)) if errors else (register, "")


def _refusal(errors):
    return "Not written.\n" + "\n".join(f"- {error}" for error in errors)


def _names(raw):
    """`remove` as a list of names, whatever shape it came in."""
    if isinstance(raw, str):
        raw = raw.split(",")
    return [item.strip() for item in raw or [] if isinstance(item, str) and item.strip()]


def _changed(existing, sent, key, remove=(), join=None):
    """(the list with what was sent in it, errors). Spec 0113.

    An entry that is there is changed, a new one goes to the end, and one
    that was not sent stays. `remove` takes one out. The order of the call
    counts when it names every entry. `join` combines an entry with what
    was recorded for it; the default keeps each field the call leaves out.
    """
    if not isinstance(sent, list):
        return sent, []
    join = join or (lambda before, item: {**before, **item})
    old = {item.get(key): item for item in existing if isinstance(item, dict)}
    errors = [f"{name!r} is not on the list, so it cannot be removed."
              for name in remove if name not in old]
    entries, named, odd = {}, [], []
    for item in sent:
        name = item.get(key) if isinstance(item, dict) else None
        if not isinstance(name, str) or name in entries:
            odd.append(item)  # the check of the list says what is wrong with it
            continue
        entries[name] = join(old.get(name) or {}, item)
        named.append(name)
    stay = [name for name in old if name not in remove]
    if all(name in entries for name in stay):
        order = named
    else:
        order = stay + [name for name in named if name not in stay]
    return [entries.get(name) or old[name] for name in order] + odd, errors


def _write_context_register(arguments, settings, keep=None):
    """(the context with what the call changes, a refusal or '')."""
    module = context_module()
    existing, refusal = _load(module, settings, keep)
    if refusal:
        return None, refusal
    existing = existing or {}
    purpose = arguments.get("purpose")
    entities, errors = _changed(
        existing.get("entities") or [], _clean_entities(arguments.get("entities")),
        "name", _names(arguments.get("remove")))
    if errors:
        return None, _refusal(errors)
    register = {
        "system": (arguments.get("system") or existing.get("system")
                   or project_system(settings.model_folder) or "SystemOfInterest"),
        "purpose": existing.get("purpose") or "" if purpose is None else purpose,
        "entities": entities,
    }
    return _checked(register, lambda r: module.validate_register(r, settings.methodology))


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
        entity = {"name": item.get("name")}
        kind = _clean_kind(item.get("kind"))
        if kind is not None:
            entity["kind"] = kind
        for field in ("interaction", "description"):
            if item.get(field) is not None:
                entity[field] = item[field]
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


def _write_register(arguments, settings, keep=None):
    """(the stakeholder list with what the call changes, a refusal or '').

    Needs belong to the needs activity. A stakeholder passed without
    needs keeps the needs already recorded.
    """
    module = stakeholder_module()
    existing, refusal = _load(module, settings, keep)
    if refusal:
        return None, refusal
    existing = existing or {}
    recorded = existing.get("stakeholders") or []
    kept = {person["name"]: person for person in recorded}
    people, errors = _changed(
        recorded, _clean_stakeholders(arguments.get("stakeholders"), kept), "name",
        _names(arguments.get("remove")), join=lambda _before, person: person)
    if errors:
        return None, _refusal(errors)
    register = {
        "system": (arguments.get("system") or existing.get("system")
                   or project_system(settings.model_folder) or "SystemOfInterest"),
        "stakeholders": _prune_shared(people) if isinstance(people, list) else people,
    }
    return _checked(register, lambda r: module.validate_register(r, settings.methodology))


def _write_needs_register(arguments, settings, keep=None):
    """(the stakeholder list with the changed needs, a refusal or '').

    The people are not changed here. A need for someone who is not on the
    list, or a new need for an internal stakeholder (spec 0058), is
    refused. A need already recorded for one is kept.
    """
    module = stakeholder_module()
    existing, refusal = _load(module, settings, keep)
    if refusal:
        return None, refusal
    people = (existing or {}).get("stakeholders") or []
    if not people:
        return None, _refusal([
            "There is no stakeholder list yet. Finish Identify stakeholders first."
        ])
    raw = arguments.get("needs", [] if arguments.get("remove") else None)
    if not isinstance(raw, list):
        return None, _refusal(["needs must be a list"])
    names = [person["name"] for person in people]
    internal = {
        person["name"] for person in people
        if isinstance(person.get("category"), str)
        and person["category"].strip().lower() == "internal"
    }
    recorded, owners = [], {}
    for person in people:
        for need in person.get("needs") or []:
            recorded.append({**need, "stakeholder": person["name"]})
            owners[need.get("id")] = person["name"]
    errors = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            errors.append(f"needs[{index}] must be a mapping")
            continue
        owner = item.get("stakeholder") or owners.get(item.get("id"))
        if not isinstance(owner, str) or owner not in names:
            errors.append(
                f"needs[{index}].stakeholder {owner!r} is not on the stakeholder list. "
                "Add them in Identify stakeholders first."
            )
        elif owner in internal and owners.get(item.get("id")) != owner:
            errors.append(
                f"needs[{index}].stakeholder {owner!r} is an internal stakeholder. "
                "Internal stakeholders are not asked for needs: leave this need out."
            )
    if errors:
        return None, _refusal(errors)

    def join(before, item):
        # A field the call leaves out or empty keeps what is recorded, so a
        # later apply under either method does not drop it (spec 0027).
        # Who shares the need is set on the diagram (spec 0037).
        fields = ("stakeholder", "id", "name", "text", "primary", "importance", "statement")
        said = {name: item[name] for name in fields if item.get(name) not in (None, "")}
        return {**before, **said}

    needs, errors = _changed(recorded, raw, "id", _names(arguments.get("remove")), join)
    if errors:
        return None, _refusal(errors)
    by_name = {name: [] for name in names}
    for need in needs:
        need = dict(need)
        by_name[need.pop("stakeholder")].append(need)
    register = dict(existing)
    register["stakeholders"] = _prune_shared([
        {**person, "needs": by_name[person["name"]]} for person in people
    ])
    return _checked(register, lambda r: module.validate_register(r, settings.methodology))


def _part_names(parts):
    """Every subsystem and component name in a list of subsystems."""
    names = set()
    for part in parts or []:
        if isinstance(part, dict):
            names.add(part.get("name"))
            names |= _part_names(part.get("components"))
    names.discard(None)
    return names


def _without_parts(parts, gone):
    """The parts without the ones named in `gone`, at any depth."""
    kept = []
    for part in parts or []:
        if isinstance(part, dict):
            if part.get("name") in gone:
                continue
            if part.get("components"):
                part = {**part, "components": _without_parts(part["components"], gone)}
        kept.append(part)
    return kept


def _clean_part(item, depth):
    """One subsystem or component from the tool's arguments, in register form."""
    if not isinstance(item, dict):
        return item  # refused by the register check, with its position
    part = {"name": item.get("name")}
    for field in ("description", "requirements"):
        if item.get(field) is not None:
            part[field] = item[field]
    if depth == 0 and item.get("components") is not None:
        part["parts"] = [_clean_part(component, depth + 1)
                         for component in item["components"] or []]
    # words: grouped here, not a component of their own yet
    if item.get("unmodeled") is not None:
        part["words"] = list(item["unmodeled"])
    return part


def _join_part(before, part):
    """A subsystem or component with what the call changes in it.

    Components that were not sent stay. The words of `unmodeled` are one
    field: sent, they replace the ones recorded.
    """
    recorded = before.get("components") or []
    parts = [item for item in recorded if isinstance(item, dict)]
    words = [item for item in recorded if not isinstance(item, dict)]
    joined = {**before, **{k: v for k, v in part.items() if k not in ("parts", "words")}}
    if "parts" in part:
        parts, _errors = _changed(parts, part["parts"], "name", join=_join_part)
    components = parts + part.get("words", words)
    joined.pop("components", None)
    if components:
        joined["components"] = components
    return joined


def _write_subsystems(arguments, settings, keep=None):
    """(the architecture with the changed parts, a refusal or ''). Spec 0069.

    Interfaces whose ends still exist are kept.
    """
    if "chunks" in arguments and "subsystems" not in arguments:
        return None, ("Rejected: pass subsystems, each with its components. "
                      "chunks is the old name and is not read.")
    module = architecture_module()
    existing, refusal = _load(module, settings, keep)
    if refusal:
        return None, refusal
    existing = existing or {}
    recorded = existing.get("subsystems") or []
    before = _part_names(recorded)
    gone = _names(arguments.get("remove"))
    unknown = [name for name in gone if name not in before]
    if unknown:
        return None, _refusal([f"{name!r} is not a subsystem or component, so it cannot be "
                               "removed." for name in unknown])
    recorded = _without_parts(recorded, gone)
    raw = arguments.get("subsystems", [])
    subsystems = raw
    if isinstance(raw, list):
        sent = [_clean_part(item, 0) for item in raw]
        # a part that now belongs somewhere else leaves the place it had
        placed = {}
        for part in sent:
            if isinstance(part, dict):
                for child in part.get("parts") or []:
                    if isinstance(child, dict):
                        placed[child.get("name")] = part.get("name")
        top = {part.get("name") for part in sent if isinstance(part, dict)}
        moved = {}

        def leave(parts, owner):
            rest = []
            for part in parts:
                if isinstance(part, dict):
                    name = part.get("name")
                    wanted = placed.get(name, None if name in top else owner)
                    if (name in placed or name in top) and wanted != owner:
                        moved[name] = part
                        continue
                    part = {**part, "components": leave(part.get("components") or [], name)}
                rest.append(part)
            return rest

        recorded = leave(recorded, None)

        def arrive(part):
            if not isinstance(part, dict):
                return part
            if part.get("name") in moved:
                old = moved[part["name"]]
                old = {k: v for k, v in old.items() if k != "name" and k not in part}
                components = old.pop("components", None) or []
                part = {**old, **part}
                if components:
                    part.setdefault("parts", [c for c in components if isinstance(c, dict)])
                    part.setdefault("words", [c for c in components if not isinstance(c, dict)])
            if "parts" in part:
                part = {**part, "parts": [arrive(child) for child in part["parts"]]}
            return part

        subsystems, _errors = _changed(recorded, [arrive(part) for part in sent], "name",
                                       join=_join_part)
    names = _part_names(subsystems) if isinstance(subsystems, list) else set()
    register = {
        "subsystems": subsystems if subsystems is not None else [],
        # An end that was a part of the system and is gone takes its interfaces with it.
        "interfaces": [
            interface for interface in existing.get("interfaces") or []
            if not any(end in before and end not in names
                       for end in (interface.get("from"), interface.get("to")))],
    }
    if _context_note(existing):
        register["context"] = "none"
    system = arguments.get("system") or existing.get("system")
    if isinstance(system, str) and system.strip():
        register = {"system": system.strip(), **register}
    return _checked_architecture(module, register, settings)


def _write_interfaces(arguments, settings, keep=None):
    """(the architecture with the changed interfaces, a refusal or '')."""
    module = architecture_module()
    existing, refusal = _load(module, settings, keep)
    if refusal:
        return None, refusal
    if not existing or not existing.get("subsystems"):
        return None, _refusal(["There are no subsystems yet. Finish Decompose the system first."])
    raw = arguments.get("interfaces", [])
    interfaces = raw
    if isinstance(raw, list):
        interfaces = list(existing.get("interfaces") or [])
        errors = []
        for gone in arguments.get("remove") or []:
            found = _interfaces_named(interfaces, gone)
            if not found:
                errors.append(_no_interface(interfaces, gone, "remove"))
            interfaces = [i for i in interfaces if i not in found]
        for turned in arguments.get("reverse") or []:
            found = _interfaces_named(interfaces, turned)
            if len(found) != 1:
                errors.append(_no_interface(interfaces, turned, "reverse"))
                continue
            new = {**found[0], "from": found[0]["to"], "to": found[0]["from"]}
            # A copy the other way is what a reversal left behind before
            # (spec 0123): one of the two stays.
            there = any(_interface_key(i) == _interface_key(new) for i in interfaces)
            interfaces = [new if i is found[0] else i for i in interfaces
                          if not (there and i is found[0])]
        errors += _turned_round(interfaces, raw)
        if errors:
            return None, _refusal(errors)
        sent, places = [], {}
        for item in raw:
            if not isinstance(item, dict):
                sent.append(item)
                continue
            key = tuple(" ".join(str(item.get(name) or "").split())
                        for name in ("from", "to", "item"))
            before = next((i for i in interfaces if isinstance(i, dict) and
                           (i.get("from"), i.get("to"), i.get("item")) == key), {})
            interface = {"from": item.get("from"), "to": item.get("to"),
                         "item": item.get("item") or ""}
            kind = item.get("kind") if item.get("kind") is not None else before.get("kind")
            if kind:
                interface["kind"] = kind
            if item.get("incidental", before.get("incidental")) is True:
                interface["incidental"] = True
            if key not in places:
                places[key] = len(sent)
            sent.append(interface)
        if all((i.get("from"), i.get("to"), i.get("item")) in places for i in interfaces):
            interfaces = sent
        else:
            done = set()
            for index, interface in enumerate(interfaces):
                key = (interface.get("from"), interface.get("to"), interface.get("item"))
                if key in places:
                    interfaces[index] = sent[places[key]]
                    done.add(places[key])
            interfaces += [item for index, item in enumerate(sent) if index not in done]
    register = dict(existing)
    register["interfaces"] = interfaces if interfaces is not None else []
    if _context_note(arguments):
        register["context"] = "none"
    return _checked_architecture(module, register, settings)


def _interface_key(interface):
    """What an interface is known by: its ends and its item, as plain text."""
    return tuple(" ".join(str(interface.get(name) or "").split()).casefold()
                 for name in ("from", "to", "item"))


def _interfaces_named(interfaces, wanted):
    """The interfaces a call means with its from, to and item.

    The item is a sentence, and a call does not always repeat it word for
    word: when one interface joins the two ends, that is the one.
    """
    if not isinstance(wanted, dict):
        return []
    source, target, item = _interface_key(wanted)
    if not source or not target:
        return []
    between = [i for i in interfaces if _interface_key(i)[:2] == (source, target)]
    exact = [i for i in between if _interface_key(i)[2] == item]
    return exact or (between if not item or len(between) == 1 else [])


def _no_interface(interfaces, wanted, verb):
    """Why an interface cannot be taken out or reversed, with the ones there are."""
    ends = set(_interface_key(wanted)[:2]) if isinstance(wanted, dict) else set()
    near = [f"{i['from']} -> {i['to']} '{i.get('item') or ''}'" for i in interfaces
            if ends and set(_interface_key(i)[:2]) == ends]
    return (f"There is no interface {wanted!r} to {verb}. "
            + (f"Between these two the model has: {'; '.join(near)}."
               if near else "Give its from, to and item as they are in the model."))


def _turned_round(interfaces, sent):
    """Refuse an interface that is there with its ends the other way (spec 0123).

    Adding it would leave both directions in the model when the team asked
    to reverse one.
    """
    there = {_interface_key(i): i for i in interfaces}
    rows = [i for i in sent if isinstance(i, dict)]
    keys = {_interface_key(i) for i in rows}
    errors = []
    for row in rows:
        source, target, item = _interface_key(row)
        other = (target, source, item)
        if (source, target, item) in there or other not in there or other in keys:
            continue
        old = there[other]
        errors.append(
            f"The model has this interface the other way round: {old['from']} -> {old['to']} "
            f"'{old['item']}'. To reverse it, pass it in reverse. When both directions are "
            "wanted, pass both in interfaces.")
    return errors


def _context_note(arguments):
    """True when a call or the recorded architecture says the system has no context."""
    if not isinstance(arguments, dict):
        return False
    note = arguments.get("context")
    return isinstance(note, str) and note.strip().lower() == "none"


def _checked_architecture(module, register, settings):
    own = project_system(settings.model_folder)
    if "system" not in register and own:
        register = {"system": own, **register}
    return _checked(register, lambda r: module.validate_register(
        r, settings.model_folder, settings.methodology))


def _write_requirements_register(arguments, settings, keep=None):
    """(the requirements with what the call changes, a refusal or '').

    The requirements are changed one by one. Another part of the list (the
    deferred needs, the issues, the reviews) is replaced when it is sent and
    stays when it is not (specs 0077 and 0078).
    """
    module = requirements_module()
    saved, refusal = _load(module, settings, keep)
    if refusal:
        return None, refusal
    saved = saved or {}
    remove = _names(arguments.get("remove"))
    requirements, errors = _changed(
        saved.get("requirements") or [], _clean_requirements(arguments.get("requirements", [])),
        "id", remove)
    if errors:
        return None, _refusal(errors)
    register = {
        "requirements": requirements,
        "deferred": (_clean_deferred(arguments.get("deferred"))
                     if "deferred" in arguments else saved.get("deferred") or []),
    }
    for key in _REQUIREMENT_PARTS:
        if key in arguments:
            register[key] = arguments[key]
        elif key in saved:
            register[key] = saved[key]
    system = arguments.get("system")
    for name in (system, saved.get("system"), project_system(settings.model_folder)):
        if isinstance(name, str) and name.strip():
            register["system"] = name.strip()
            break
    return _checked(register, lambda r: module.validate_register(
        r, settings.model_folder, settings.methodology))


def new_deferrals(arguments, settings):
    """What a requirements call would defer that the model does not defer yet.

    The ids of the needs, and the steps and constraints in the team's words.
    """
    parts = {"deferred": "need", "deferred_steps": "step",
             "deferred_constraints": "constraint"}
    if not isinstance(arguments, dict) or not any(arguments.get(p) for p in parts):
        return []
    saved, _refused = _load(requirements_module(), settings)
    new = []
    for part, key in parts.items():
        def named(rows):
            return [str(row.get(key) or "").strip() for row in rows or []
                    if isinstance(row, dict)]
        known = named((saved or {}).get(part))
        sent = arguments.get(part)
        new += [name for name in named(sent if isinstance(sent, list) else [])
                if name and name not in known and name not in new]
    return new


_REQUIREMENT_PARTS = ("deferred_steps", "deferred_constraints", "analysis", "issues", "reviews")
_REQUIREMENT_ATTRIBUTES = ("kind", "metric", "unit", "marginal", "ideal", "critical", "verification",
                           "criterion", "rationale", "scenario_steps", "constraint")


def _clean_requirements(raw):
    if not isinstance(raw, list):
        return raw
    rows = []
    for item in raw:
        if not isinstance(item, dict):
            rows.append(item)
            continue
        # An attribute that is left out stays as recorded; an empty text
        # takes it away.
        row = {key: item[key] for key in ("id", "name", "need", "text")
               if item.get(key) is not None}
        for key in _REQUIREMENT_ATTRIBUTES:
            if item.get(key) is not None:
                row[key] = item[key] if item[key] not in ("", []) else None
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

    `kept` maps a name to the stakeholder already recorded. A field
    the new list leaves out (needs, category, relation, description,
    interacts) keeps the stored value.
    """
    kept = kept or {}
    if raw is None:
        return []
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
    return people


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


def scenarios_module():
    return methodology_module("operational_scenarios.py")


_LIFE_CYCLE_KEYS = ("stages", "usability", "constraints", "no_constraints",
                    "operational_concept")


def _write_life_cycle_register(arguments, settings, keep=None):
    """(the life cycle concepts with what the call changes, a refusal or '').

    Each part passed replaces the part recorded; a part omitted is kept
    (spec 0076).
    """
    unknown = [key for key in arguments if key not in _LIFE_CYCLE_KEYS]
    if unknown:
        return None, (f"Rejected: scenarios_apply takes {', '.join(_LIFE_CYCLE_KEYS)} "
                      f"and method, not {', '.join(unknown)}.")
    module = scenarios_module()
    saved, refusal = _load(module, settings, keep)
    if refusal:
        return None, refusal
    register = dict(saved or {})
    for key in _LIFE_CYCLE_KEYS:
        if key in arguments:
            register[key] = arguments[key]
    if "constraints" in arguments and arguments["constraints"]:
        register.pop("no_constraints", None)
    if arguments.get("no_constraints"):
        register.pop("constraints", None)
    register = {key: register[key] for key in _LIFE_CYCLE_KEYS if key in register}
    return _checked(register, lambda r: module.validate_register(
        r, settings.model_folder, settings.methodology))


def _write_benchmark_register(arguments, settings, keep=None):
    """(the products with what the call changes, a refusal or ''). Spec 0042."""
    module = benchmark_module()
    existing, refusal = _load(module, settings, keep)
    if refusal:
        return None, refusal
    existing = existing or {}
    products, errors = _changed(
        existing.get("products") or [], _clean_products(arguments.get("products", [])),
        "name", _names(arguments.get("remove")))
    if errors:
        return None, _refusal(errors)
    register = {"products": products}
    for name in (arguments.get("system"), existing.get("system"),
                 project_system(settings.model_folder)):
        if isinstance(name, str) and name.strip():
            register["system"] = name.strip()
            break
    return _checked(register, lambda r: module.validate_register(
        r, settings.model_folder, settings.methodology))


def _clean_products(raw):
    """The products as the list holds them. No ratings (spec 0093)."""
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
        rows.append(row)
    return rows


def _write_description(arguments, settings, _keep=None):
    """Describe the project (spec 0083): write the description itself."""
    text = arguments.get("description")
    if not isinstance(text, str) or not text.strip():
        return None, "Rejected: description must be the text the team confirmed."
    module = methodology_module("project_description.py")
    try:
        module.write_description(settings.model_folder, text)
    except module.DescriptionError as exc:
        return None, "Not written. " + str(exc)
    return None, ""


_WRITERS = {
    "describe-the-project": _write_description,
    "identify-stakeholders": _write_register,
    "define-system-context": _write_context_register,
    "define-operational-scenarios": _write_life_cycle_register,
    "define-stakeholder-needs": _write_needs_register,
    "benchmark-competitive-products": _write_benchmark_register,
    "define-system-requirements": _write_requirements_register,
    "decompose-the-system": _write_subsystems,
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
    from system_explorer.activity_edit import order_text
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
            f"steps: {', '.join(steps) or 'none'}; "
            f"order: {order_text(act) or 'none'}"
        )
    return "\n".join(lines[:12]) if lines else "(none yet)"


def activity_view(folder, arguments):
    """The id of the view that shows the activity an edit changed, or "".

    A new use case has no view yet; scenarios_apply writes it.
    """
    owner = arguments.get("owner") if isinstance(arguments, dict) else ""
    if not isinstance(owner, str) or not owner.strip() or not folder:
        return ""
    wanted = owner.strip()
    for path in sorted((Path(folder) / "views").glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        shown = data.get("activityOwner") if isinstance(data, dict) else None
        if isinstance(shown, str) and (
                shown == wanted or ("::sub::" not in shown
                                    and shown.split("::")[-1] == wanted)):
            return path.stem
    return ""


def _new_people(arguments, folder):
    """(names an edit would add to the model as new people, names it knows).

    Only in a project with a stakeholder list or a context: there the team
    has a list, and a name that is not in the model is more often a
    misspelling than a new person (spec 0111).
    """
    folder = Path(folder)

    def listed(module):
        try:
            return module.load(folder) is not None
        except Exception as exc:
            if not _is_our_error(exc):
                raise
            return True

    if not (listed(stakeholder_module()) or listed(context_module())):
        return [], []
    asked = [arguments.get(key) for key in ("lane", "who", "yesLane", "noLane")]
    if arguments.get("op") == "add-lane":
        asked.append(arguments.get("name"))
    actors = arguments.get("actors") or []
    asked.extend(actors.split(",") if isinstance(actors, str) else actors)
    for branch in arguments.get("branches") or []:
        if isinstance(branch, dict):
            asked.append(branch.get("lane") or branch.get("who"))
    from system_explorer.app import parse_models
    paths = sorted(folder.glob("*.sysml"), key=lambda p: p.name)
    try:
        model = parse_models([p.read_text(encoding="utf-8") for p in paths],
                             [p.name for p in paths])
    except (OSError, ValueError):
        return [], []
    from system_explorer.system_element import find_system
    from system_explorer.use_case import in_model
    known = [
        node["name"] for node in model.get("nodes") or []
        if node.get("kind") in ("part def", "actor def", "item def")
    ]
    system = find_system(folder)
    lanes = {
        str(lane.get(key)).lower() for activity in model.get("activities") or []
        for lane in activity.get("lanes") or [] for key in ("role", "type")
        if lane.get(key)
    }
    new = []
    for name in asked:
        name = name.strip() if isinstance(name, str) else ""
        if system and re.fullmatch(r"(?:the\s+)?system", name, re.I):
            continue  # the lane of the subject
        if (name and not in_model(name, known) and name.lower() not in lanes
                and name not in new):
            new.append(name)
    people = []
    for edge in model.get("edges") or []:
        if (edge.get("kind") == "composition" and edge.get("usageId")
                and edge["from"].split("::")[-1] in ("OperationalContext", "SystemContext")):
            who = edge["to"].split("::")[-1]
            if who not in people:
                people.append(who)
    return new, people


def _edit_activity(arguments, settings):
    from system_explorer.activity_edit import ActivityEditError, SystemUnknown, apply_edit
    if arguments.get("op") == "add-action":
        # A new step goes between the step it follows and the next one.
        # Two arrows out of one step would be two things at once.
        arguments = {"splice": True, **arguments}
    if arguments.get("newPerson") is not True:
        new, people = _new_people(arguments, settings.model_folder)
        if new:
            listed = f" The model has {', '.join(people)}." if people else ""
            return (
                "Not written. Ask the user this before trying again: "
                f"{', '.join(new)} is not in the model.{listed} Is this one of "
                "them, or somebody new? Use the name as it is in the model, or "
                "pass newPerson true when the team says the person is new."
            )
    try:
        result = apply_edit(settings.model_folder, arguments)
    except SystemUnknown as exc:
        return _ask_system(exc)
    except ActivityEditError as exc:
        return "Not written. Ask the user this before trying again: " + str(exc)
    lines = [result.get("message") or "Updated the activity in the SysML model."]
    if not result.get("files"):
        lines = ["No change. The diagram already says this. Do not send it again."]
    if result.get("order"):
        lines.append(f"The order is now: {result['order']}")
    if result.get("loose"):
        lines.append(f"Not connected on both sides yet: {', '.join(result['loose'])}. "
                     "Connect them when the team has said the order, or ask.")
    open_checks = _open_scenario_checks(settings.model_folder)
    if open_checks:
        lines.append("Exit checks of Define operational scenarios that are still open:")
        lines += [f"- {check}" for check in open_checks]
    return "\n".join(lines)


def _open_scenario_checks(folder):
    """The open exit rules as the project records them after the edit."""
    module = stakeholder_module()
    try:
        state = module.load_yaml_file(Path(folder) / "process" / "scenarios_state.yaml")
    except (OSError, module.YamlError):
        return []
    rules = state.get("exit") if isinstance(state, dict) else None
    return [str(rule.get("text") or rule.get("id")) for rule in rules or []
            if isinstance(rule, dict) and not rule.get("met")]


def _rename_element(arguments, settings):
    """Rename one element everywhere in the project (spec 0123).

    The same edit as Rename on the diagram: every file, view and review
    that names the element follows.
    """
    from system_explorer import element_edit
    from system_explorer.app import load_folder
    old, new = arguments.get("name"), arguments.get("newName")
    if not isinstance(old, str) or not old.strip() or not isinstance(new, str) or not new.strip():
        return "Not written. Ask the user this before trying again: What is renamed, and to what?"
    old, new = old.strip().split("::")[-1], new.strip()
    model, _paths = load_folder(Path(settings.model_folder))
    nodes = (model or {}).get("nodes") or []
    found = [n for n in nodes if n.get("name") == old]
    found = [n for n in found if not n.get("usageOwner")] or found
    if not found:
        close = sorted({n["name"] for n in nodes if str(n.get("name")).lower() == old.lower()})
        return (f"Not written. The model has no element named {old}."
                + (f" It has {', '.join(close)}." if close else "")
                + " A step of a use case is renamed with edit_activity.")
    if len(found) > 1:
        return (f"Not written. More than one element is named {old}: "
                f"{', '.join(n['id'] for n in found)}. Tell the team; one of them is "
                "renamed on the diagram.")
    result = element_edit.apply_edit(settings.model_folder, {"id": found[0]["id"], "name": new})
    if not result.get("ok"):
        return "Not written. " + (result.get("error") or "It cannot be renamed.")
    return (f"{result['message']} Every file and view that names it follows "
            f"({', '.join(result['changed'])}).")


def _ask_system(exc):
    return (
        "Not written. Ask the user this before trying again: " + str(exc)
        + " Then call the tool again with system set to the answer. Do not choose "
        "the system yourself."
    )


def _edit_system(arguments, settings):
    """Rename the project's system part def, or set its doc (spec 0063)."""
    from system_explorer import system_element
    name = arguments.get("name")
    description = arguments.get("description")
    if name is not None and not isinstance(name, str):
        return "Rejected: name must be text."
    if description is not None and not isinstance(description, str):
        return "Rejected: description must be text."
    try:
        message, _files = system_element.edit(
            settings.model_folder, name=name, description=description)
    except system_element.SystemError_ as exc:
        return "Not written. " + str(exc)
    return message


def _check_system(arguments, settings):
    """Refuse a list that names another system than the project's.

    A project made from the Projects menu has one system part def (spec
    0063). A list that named a different one would define a second
    system. Renaming it is edit_system's job.
    """
    asked = arguments.get("system")
    own = project_system(settings.model_folder)
    if own and isinstance(asked, str) and asked.strip() and asked.strip() != own:
        return (
            f"Rejected: the system of this project is {own}. Pass system={own} "
            f"or leave system out. To rename the system, call edit_system "
            f"with name={asked.strip()} first, after the team agrees."
        )
    return ""


def project_system(folder):
    """The project's system part def name, or None."""
    from system_explorer import system_element
    return system_element.name_of(folder) if folder else None


_OPEN_RULE = re.compile(r"^  \[open\] (.*)$")


def _completion_refused(report):
    """The team's request to finish, with the exit checks that are still open.

    Status stays open. The report names each failing check so the reply
    cannot treat the activity as done.
    """
    lines = ["Completion refused. The activity is not done. These exit checks are still open:"]
    for line in (report or "").splitlines():
        found = _OPEN_RULE.match(line)
        if found:
            lines.append("- " + found.group(1).strip())
    if len(lines) == 1:
        lines.append("- An exit check is still open. Read the Exit section below.")
    lines.append("Do not tell the team the activity is done.")
    return "\n".join(lines) + "\n\n" + (report or "")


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
    
    if element_type == "use_case":
        # the system is the subject of a use case (spec 0118)
        from system_explorer import use_case
        try:
            content = use_case.complete(
                folder, target_file.name, content, name, arguments.get("system"), new=True)
        except use_case.SystemUnknown as exc:
            return _ask_system(exc)
        except use_case.ActivityEditError as exc:
            return "Not written. Ask the user this before trying again: " + str(exc)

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
