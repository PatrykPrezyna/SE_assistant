"""Write a use-case activity as standard SysML v2.

The diagram and the chat both call `apply_edit`. The text uses `perform`
inside the actor who does each step, `first`/`then` for order, `decide` /
`merge` / `fork` / `join` for the control nodes. Item flows (`flow`) are
not offered (spec 0031). Existing `flow` lines are read and written back
so an edit does not drop them. See specs/0002-activity-diagram.md.
"""

import re
from pathlib import Path

from . import activity_files, names, spelling, system_element, use_case
from .activity_files import is_activity_file
from .app import parse_models
from .use_case import (
    ActivityEditError, SystemUnknown, find_definition as _find_definition,
    header_of as _header_of, matching_brace as _matching_brace,
    scan_statements as _scan_statements)

_IDENT = re.compile(r"[A-Za-z_]\w*")


def _finish(folder, before, result):
    """``result`` with the status that follows the edit, and the undo snapshot.

    Define operational scenarios reads the use cases. When the project has
    started it, it runs again, so its exit checks and the Use cases view
    say what the diagram says (spec 0123).
    """
    try:
        activity_files.follow(folder, result["files"])
    except activity_files.ActivityFileError:
        pass  # the diagram is right; the team settles the rest in the chat
    changed = before.changed()
    result["snapshots"] = changed
    result["files"] = list(dict.fromkeys(
        result["files"] + [row["name"] for row in changed]))
    return result


def apply_edit(folder, command):
    """Apply one activity command to the model folder. Returns a result dict."""
    folder = Path(folder)
    before = activity_files.Snapshot(folder)
    if not isinstance(command, dict):
        raise ActivityEditError("The edit was not understood.")
    command = _normalize_names(command)
    op = (command.get("op") or "").strip()
    if op == "add-activity":
        return _finish(folder, before, _add_activity(folder, command))
    owner = _resolve_owner(folder, command.get("owner"))
    text, path = _read_owner_file(folder, owner)
    behavior = _behavior_for(folder, owner)
    _know_people(folder, behavior)
    broken = _broken_links(behavior)
    changed = _mutate(behavior, command, op)
    for problem in _broken_links(behavior):
        if problem not in broken:
            raise ActivityEditError(problem)
    # A no-op (same name, same lane, drop on the current arrow) must not
    # rewrite the file, or Undo would record a formatting-only step.
    if changed is False:
        return {
            "ok": True,
            "owner": owner["id"],
            "file": path.name,
            "files": [],
            "snapshots": [],
            "message": "No change.",
            **_state_of(behavior),
        }
    if owner.get("nested"):
        text = _rewrite_nested(text, owner, behavior)
    else:
        text = _rewrite_definition(text, owner, behavior)
    text = _with_boolean_import(text)
    case = owner.get("parent") or owner
    if case["kind"] == "use case def" and use_case.needs_subject(text, case["name"]):
        # This raises when nobody knows the system, so it stands before any write.
        text = _with_system(folder, text, case["name"], behavior, command)
    text, extras = _ensure_part_defs(folder, path, text, behavior, command)
    text = _with_type_imports(folder, path, text, case["name"], case["kind"])
    path.write_text(text, encoding="utf-8", newline="\n")
    written = [path, *extras]
    return _finish(folder, before, {
        "ok": True,
        "owner": owner["id"],
        "file": path.name,
        "files": [p.name for p in written],
        "message": _message(op, command, owner),
        **_state_of(behavior),
    })


def order_text(activity):
    """The order of the steps in one line, with the names an edit takes."""
    edges, order, queue = activity.get("edges") or [], [], ["start"]
    while queue:
        node = queue.pop(0)
        if node not in order:
            order.append(node)
            queue = [e["to"] for e in edges if e["from"] == node] + queue
    parts = []
    for edge in sorted(edges, key=lambda e: order.index(e["from"])
                       if e["from"] in order else len(order)):
        label = edge.get("label") or ""
        when = "" if not label else (
            " (otherwise)" if label in ("no", "else") else f" (if {label})")
        parts.append(f"{edge['from']} -> {edge['to']}{when}")
    return "; ".join(parts)


def _state_of(behavior):
    """The order after an edit, and what is not connected in it yet."""
    arrives = {e["to"] for e in behavior["edges"]}
    leaves = {e["from"] for e in behavior["edges"]}
    nodes = [a["name"] for a in behavior["actions"]]
    for key in _CONTROL_KEYS.values():
        nodes.extend(behavior[key])
    return {"order": order_text(behavior),
            "loose": [n for n in nodes if n not in arrives or n not in leaves]}


def _broken_links(behavior):
    """What no order can have, whoever asked for it (spec 0123)."""
    found, seen = [], set()
    for edge in behavior["edges"]:
        source, target = edge["from"], edge["to"]
        if target == "start":
            found.append(f"Nothing comes before the start, so '{source}' cannot lead to it.")
        if source == "done":
            found.append(f"Nothing follows the end, so it cannot lead to '{target}'.")
        if source == target:
            found.append(f"'{source}' cannot follow itself.")
        if source in behavior["decisions"] and not edge.get("label"):
            found.append(
                f"The arrow from the decision '{source}' to '{target}' needs its condition. "
                "Ask when the path is taken.")
        key = (source, target, edge.get("label") or "")
        if key in seen:
            found.append(f"'{source}' already leads to '{target}'.")
        seen.add(key)
    return found


def _know_people(folder, behavior):
    """Give ``behavior`` the part defs and the system of the model.

    A lane that is typed as words is found by them, so `scrub nurse` is the
    ScrubNurse of the model and not a second one (spec 0118).
    """
    model, _paths = _load(folder)
    behavior["defs"] = [
        n["name"] for n in model["nodes"]
        if n["kind"] in ("part def", "actor def", "item def") and not n.get("usageOwner")
    ]
    behavior["system"] = system_element.find_system(folder)


def _with_system(folder, text, case, behavior, command):
    """``text`` with the system as the subject of ``case`` (spec 0118)."""
    system, new = use_case.system_for(folder, command.get("system"))
    if new:
        behavior.setdefault("newTypes", []).append(system)
    return use_case.with_subject(text, case, system)


def _with_type_imports(folder, path, text, case, kind):
    """``text`` with an import for each type the use case names."""
    return use_case.with_imports(
        text, case, use_case.types_in(text, case, kind),
        use_case.parsed(folder, {path.name: text}), kind)


def _mutate(behavior, command, op):
    if op == "add-lane":
        name = _need(command, "name", "Who is the new stakeholder?")
        if _find_lane(behavior, name):
            return False
        command["name"] = _add_lane(behavior, name)["type"]
    elif op == "remove-lane":
        _remove_lane(behavior, command)
    elif op == "add-action":
        return _add_action(behavior, command)
    elif op == "connect":
        return _connect(behavior, command)
    elif op == "disconnect":
        _disconnect(behavior, command)
    elif op == "add-decision":
        return _add_decision(behavior, command)
    elif op == "add-fork":
        return _add_fork(behavior, command)
    elif op == "add-merge":
        _add_merge(behavior, command)
    elif op == "add-join":
        _add_join(behavior, command)
    elif op == "rename":
        return _rename(behavior, command)
    elif op == "move-lane":
        return _move_lane(behavior, command)
    elif op == "reorder":
        return _reorder(behavior, command)
    elif op == "insert-action":
        return _insert_action(behavior, command)
    elif op == "insert-decision":
        return _insert_decision(behavior, command)
    elif op == "delete":
        _delete(behavior, command)
    elif op == "add-subactivity":
        _add_subactivity(behavior, command)
    else:
        raise ActivityEditError(
            f"Unknown edit '{op}'. Ask what should change on the diagram."
        )
    return True


def _need(command, key, question):
    value = command.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ActivityEditError(question)
    return value.strip().strip("'")


# Fields that name a step, a lane, or a person. q() cannot write an
# apostrophe inside a quoted name, so it drops it; the command drops it too,
# so the name checked, reported, and referred to later is the one written.
_NAME_FIELDS = ("name", "newName", "after", "lane", "who", "source", "target",
                "yes", "no", "yesLane", "noLane", "then")
_NAME_LISTS = ("sources", "actors")


def _normalize_names(command):
    def clean(value):
        return value.replace("'", "") if isinstance(value, str) else value
    out = dict(command)
    for key in _NAME_FIELDS:
        if key in out:
            out[key] = clean(out[key])
    for key in _NAME_LISTS:
        if isinstance(out.get(key), list):
            out[key] = [clean(item) for item in out[key]]
    if isinstance(out.get("branches"), list):
        out["branches"] = [
            {k: clean(v) for k, v in item.items()} if isinstance(item, dict)
            else clean(item)
            for item in out["branches"]
        ]
    return out


def _message(op, command, owner):
    name = command.get("name") or command.get("yes") or ""
    if op == "add-action" and name:
        return f"Added '{name}' to the activity in the SysML model."
    if op == "add-decision":
        return "Added a decision to the activity in the SysML model."
    if op == "add-fork":
        return "Added a fork and a join to the activity in the SysML model."
    if op == "connect":
        return (f"Connected '{command.get('source')}' to '{command.get('target')}' "
                "in the SysML model.")
    if op == "disconnect":
        return (f"Took out the arrow from '{command.get('source')}' to "
                f"'{command.get('target')}' in the SysML model.")
    if op == "delete" and name:
        return f"Deleted '{name}' from the activity in the SysML model."
    if op == "add-lane":
        return f"Added the {name} lane to the activity in the SysML model."
    if op == "remove-lane":
        return f"Removed the {name} lane from the activity in the SysML model."
    if op == "add-subactivity":
        return f"Added sub-activity '{name}' to the SysML model."
    if op == "rename":
        return "Renamed the step in the SysML model."
    if op == "move-lane":
        return "Moved the step to another lane in the SysML model."
    if op == "reorder":
        return "Reordered the step in the SysML model."
    if op == "insert-action" and name:
        return f"Inserted '{name}' in the SysML model."
    if op == "insert-decision":
        return "Inserted a decision in the SysML model."
    return f"Updated the activity in the SysML model ({owner['name']})."


# ---------------------------------------------------------------- resolve


def _load(folder):
    paths = sorted(Path(folder).glob("*.sysml"), key=lambda p: p.name)
    if not paths:
        return {"nodes": [], "edges": [], "activities": [], "warnings": []}, []
    texts = [p.read_text(encoding="utf-8") for p in paths]
    return parse_models(texts, [p.name for p in paths]), paths


def _resolve_owner(folder, owner):
    owner = (owner or "").strip()
    if not owner:
        raise ActivityEditError("Which use case should this change? Ask the user.")
    model, _paths = _load(folder)
    if "::sub::" in owner:
        parent_id, _, action = owner.partition("::sub::")
        parent = next((n for n in model["nodes"] if n["id"] == parent_id), None)
        if parent is None:
            raise ActivityEditError(
                "That sub-activity's use case is not in the model. Ask which one."
            )
        return {
            "id": owner, "name": action, "kind": "action",
            "nested": True, "parent": parent,
        }
    for node in model["nodes"]:
        if node["id"] == owner and node["kind"] in ("use case def", "action def"):
            return node
    matches = [
        n for n in model["nodes"]
        if n["name"] == owner and n["kind"] in ("use case def", "action def")
    ]
    if len(matches) == 1:
        return matches[0]
    if not matches:
        # `Deliver cooling` was written as DeliverCooling
        matches = [
            n for n in model["nodes"]
            if n["kind"] in ("use case def", "action def")
            and use_case.same_name(n["name"], owner)
        ]
        if len(matches) == 1:
            return matches[0]
    if len(matches) > 1:
        raise ActivityEditError(
            f"More than one '{owner}'. Ask which use case."
        )
    raise ActivityEditError(
        f"There is no use case named '{owner}'. "
        "Ask which activity, or whether to create one."
    )


def _behavior_for(folder, owner):
    if owner.get("nested"):
        model, _paths = _load(folder)
        found = next(
            (a for a in model["activities"] if a["owner"] == owner["id"]), None
        )
        if found:
            return _copy_behavior(found)
        return _empty_behavior(owner["name"])
    model, _paths = _load(folder)
    acts = [a for a in model["activities"] if a["owner"] == owner["id"]]
    standard = [a for a in acts if a.get("name") == owner["name"]]
    chosen = (standard or acts or [None])[0]
    if chosen is None:
        behavior = _empty_behavior(owner["name"])
        for edge in model["edges"]:
            if edge["kind"] != "association" or edge["from"] != owner["id"]:
                continue
            type_name = edge["to"].split("::")[-1]
            behavior["lanes"].append({
                "role": edge.get("label") or _role_for(type_name, behavior),
                "type": type_name, "action": "",
            })
        return behavior
    return _copy_behavior(chosen)


def _copy_behavior(activity):
    """What an edit changes: a copy of the parsed activity.

    A control node with no name is called by its kind in the parsed model.
    The standard has no way to refer to it, so it gets a name here.
    """
    used = {a["name"] for a in activity.get("actions") or []}
    for key in _CONTROL_KEYS.values():
        used.update(activity.get(key) or [])
    renamed = {}
    for kind, key in _CONTROL_KEYS.items():
        if kind in (activity.get(key) or []):
            n = 1
            while f"{kind}{n}" in used:
                n += 1
            renamed[kind] = f"{kind}{n}"
            used.add(renamed[kind])
    nodes = {key: [renamed.get(n, n) for n in activity.get(key) or []]
             for key in _CONTROL_KEYS.values()}
    edges = [
        {"from": renamed.get(e["from"], e["from"]), "to": renamed.get(e["to"], e["to"]),
         "label": e.get("label") or ""}
        for e in activity.get("edges") or []
    ]
    return {
        "name": activity.get("name") or "",
        "actions": [
            {"name": a["name"], "doc": a.get("doc"), "sub": a.get("sub")}
            for a in activity.get("actions") or []
        ],
        **nodes,
        "edges": edges,
        # the attributes that declare these are written again, or go with them
        "oldGuards": {e["label"] for e in edges if e["label"]},
        "flows": [
            {"from": f["from"], "to": f["to"], "item": f.get("item") or "payload"}
            for f in activity.get("flows") or []
        ],
        "lanes": [
            {"role": l["role"], "type": l.get("type") or "", "action": l.get("action") or "",
             "subject": bool(l.get("subject"))}
            for l in activity.get("lanes") or []
        ],
    }


def _empty_behavior(name):
    return {
        "name": name, "actions": [], "decisions": [], "forks": [],
        "joins": [], "merges": [],
        "edges": [{"from": "start", "to": "done", "label": ""}],
        "flows": [], "lanes": [],
    }


# ---------------------------------------------------------------- mutations

_CONTROL_KEYS = {"fork": "forks", "join": "joins",
                 "decide": "decisions", "merge": "merges"}


def _names(behavior):
    used = {a["name"] for a in behavior["actions"]}
    for key in ("decisions", "forks", "joins", "merges"):
        used.update(behavior[key])
    used.update(("start", "done"))
    return used


def _fresh(behavior, kind):
    used = _names(behavior)
    n = 1
    while f"{kind}{n}" in used:
        n += 1
    behavior[{"decide": "decisions", "merge": "merges",
              "fork": "forks", "join": "joins"}[kind]].append(f"{kind}{n}")
    return f"{kind}{n}"


def _role_for(type_name, behavior):
    taken = {lane["role"] for lane in behavior["lanes"]} | _names(behavior)
    return names.role_for(type_name, taken)


def _find_lane(behavior, who):
    who_l = (who or "").strip().lower()
    if not who_l:
        return None
    for lane in behavior["lanes"]:
        if lane["role"].lower() == who_l or (lane.get("type") or "").lower() == who_l:
            return lane
    known = _person(behavior, who)
    return next((lane for lane in behavior["lanes"]
                 if use_case.same_name(lane.get("type"), known)), None)


def _person(behavior, who):
    """The name in the model that ``who`` spells, or a name for a new person."""
    known = use_case.in_model(who, behavior.get("defs") or [])
    if known:
        return known
    if re.fullmatch(r"(?:the\s+)?system", who.strip(), re.I) and behavior.get("system"):
        return behavior["system"]
    return names.upper_camel(who) or who


def _add_lane(behavior, name):
    """The lane of ``name``, added when the activity has none."""
    lane = _find_lane(behavior, name)
    if lane:
        return lane
    name = _person(behavior, name)
    if not names.upper_camel(name):
        raise ActivityEditError("Use a name like Nurse or Notified body.")
    lane = {"role": _role_for(name, behavior), "type": name, "action": ""}
    behavior["lanes"].append(lane)
    behavior.setdefault("newTypes", []).append(name)
    return lane


LANE_NOT_EMPTY = (
    "A stakeholder can be removed only when no activity is assigned to it. "
    "Move or delete its steps first."
)


def _remove_lane(behavior, command):
    """Drop an empty stakeholder lane (its `actor` statement). Spec 0090."""
    who = _need(command, "name", "Which stakeholder should be removed?")
    lane = _find_lane(behavior, who)
    if not lane:
        raise ActivityEditError(f"There is no {who} lane in this activity.")
    role = lane["role"]
    if any(l["role"] == role and l.get("action") for l in behavior["lanes"]):
        raise ActivityEditError(LANE_NOT_EMPTY)
    if lane.get("subject"):
        raise ActivityEditError(
            f"{lane.get('type') or role} is the subject of this use case, so its "
            "lane stays. Every use case has one.")
    behavior["lanes"] = [l for l in behavior["lanes"] if l["role"] != role]
    behavior.setdefault("removedRoles", []).append(role)


def _lane_of(behavior, action):
    for lane in behavior["lanes"]:
        if lane.get("action") == action and lane.get("type"):
            return lane["type"]
    return ""


def _ensure_action(behavior, name, lane_name):
    if not any(a["name"] == name for a in behavior["actions"]):
        behavior["actions"].append({"name": name, "doc": None, "sub": None})
    elif _lane_of(behavior, name):
        return  # somebody does it already; move-lane changes who
    if not lane_name:
        return
    lane = _add_lane(behavior, lane_name)
    if not any(l["role"] == lane["role"] and l.get("action") == name
               for l in behavior["lanes"]):
        behavior["lanes"].append({
            "role": lane["role"], "type": lane.get("type") or "", "action": name,
        })


def _successors(behavior, source):
    return [
        e for e in behavior["edges"]
        if e["from"] == source and not e.get("label")
    ]


def _drop_edges_from(behavior, source, unguarded_only=True):
    behavior["edges"] = [
        e for e in behavior["edges"]
        if not (e["from"] == source and (not unguarded_only or not e.get("label")))
    ]


def _placed(behavior, name):
    """True when an arrow touches the step."""
    return any(name in (e["from"], e["to"]) for e in behavior["edges"])


def _follows(behavior, name):
    """'after "A"' for a message: what leads to the step now."""
    sources = [e["from"] for e in behavior["edges"] if e["to"] == name]
    return "after " + " and ".join(f"'{s}'" for s in sources) if sources else "not connected"


def _check_after(behavior, after, what):
    """Refuse a place where nothing can follow."""
    if after == "done":
        raise ActivityEditError(
            f"Nothing follows the end. Ask which step {what} comes after.")
    if after in behavior["decisions"]:
        outcomes = " or ".join(
            f"'{e['to']}'" for e in behavior["edges"] if e["from"] == after)
        raise ActivityEditError(
            f"'{after}' is a decision. Ask which outcome {what} comes after"
            + (f": {outcomes}." if outcomes else "."))


def _add_action(behavior, command):
    name = _need(command, "name", "What should the step be called?")
    lane = command.get("lane") or command.get("who") or ""
    if isinstance(lane, str):
        lane = lane.strip()
    if not lane:
        raise ActivityEditError(
            f"Who does '{name}'? Ask which stakeholder's lane it belongs in."
        )
    after = (command.get("after") or "").strip()
    if _known(behavior, name):
        # The same request twice must not draw the step twice (spec 0123).
        if _kind_of(behavior, name) != "action":
            raise ActivityEditError(f"'{name}' is already on the diagram. Use another name.")
        holder, wanted = _lane_of(behavior, name), _find_lane(behavior, lane)
        if holder and (wanted is None or wanted.get("type") != holder):
            raise ActivityEditError(
                f"'{name}' is already on the diagram, and {holder} does it. "
                "Move it to the other lane instead of adding it again.")
        if _placed(behavior, name):
            if not after or any(
                    e["from"] == after and e["to"] == name for e in behavior["edges"]):
                return False
            raise ActivityEditError(
                f"'{name}' is already on the diagram, {_follows(behavior, name)}. "
                "Move it instead of adding it again.")
    _ensure_action(behavior, name, lane)
    if not after:
        return True
    if after == name or not _known(behavior, after):
        raise ActivityEditError(
            f"There is no step '{after}' to place this after. Ask where it goes."
        )
    _check_after(behavior, after, f"'{name}'")
    succs = _successors(behavior, after)
    splice = bool(command.get("splice"))
    if splice and len(succs) == 1 and succs[0]["to"] != name:
        nxt = succs[0]["to"]
        _drop_edges_from(behavior, after)
        behavior["edges"].append({"from": after, "to": name, "label": ""})
        behavior["edges"].append({"from": name, "to": nxt, "label": ""})
        return True
    if (after == "start" and len(behavior["actions"]) == 1
            and any(e["from"] == "start" and e["to"] == "done"
                    for e in behavior["edges"])):
        behavior["edges"] = [
            e for e in behavior["edges"]
            if not (e["from"] == "start" and e["to"] == "done")
        ]
        behavior["edges"].append({"from": "start", "to": name, "label": ""})
        behavior["edges"].append({"from": name, "to": "done", "label": ""})
        return True
    if not any(e["from"] == after and e["to"] == name for e in behavior["edges"]):
        behavior["edges"].append({"from": after, "to": name, "label": ""})
    return True


def _known(behavior, name):
    if name in ("start", "done"):
        return True
    if any(a["name"] == name for a in behavior["actions"]):
        return True
    for key in ("decisions", "forks", "joins", "merges"):
        if name in behavior[key]:
            return True
    return False


def _named(behavior, name):
    """The step ``name`` spells, or ``name`` when it is not on the diagram.

    The team says "Clean UV lamp". The file has ``CleanUVLamp`` (spec 0124).
    """
    if _known(behavior, name):
        return name
    found = []
    for action in behavior.get("actions") or []:
        if use_case.same_name(action.get("name"), name):
            found.append(action["name"])
    for key in ("decisions", "forks", "joins", "merges"):
        for item in behavior.get(key) or []:
            if use_case.same_name(item, name):
                found.append(item)
    return found[0] if len(found) == 1 else name


def _connect(behavior, command):
    source = _named(behavior, _need(command, "source", "Which step does the arrow leave?"))
    target = _named(behavior, _need(command, "target", "Which step does the arrow go to?"))
    command["source"], command["target"] = source, target
    if not _known(behavior, source) or not _known(behavior, target):
        raise ActivityEditError(
            "One of those steps is not on the diagram. Ask which steps to connect."
        )
    guard = (command.get("guard") or "").strip()
    if guard and source not in behavior["decisions"]:
        raise ActivityEditError(
            f"'{source}' is not a decision, so its arrow has no condition. "
            "Add a decision after it instead.")
    if any(e["from"] == source and e["to"] == target for e in behavior["edges"]):
        return False
    edge = {"from": source, "to": target, "label": guard}
    if guard:
        # the otherwise path stays last, where it is written as `else`
        rest = [i for i, e in enumerate(behavior["edges"])
                if e["from"] == source and e.get("label") in ("no", "else")]
        if rest and guard not in ("no", "else"):
            behavior["edges"].insert(rest[0], edge)
            return True
    behavior["edges"].append(edge)
    return True


def _disconnect(behavior, command):
    source = _named(behavior, _need(command, "source", "Which step does the arrow leave?"))
    target = _named(behavior, _need(command, "target", "Which step does the arrow go to?"))
    command["source"], command["target"] = source, target
    left = [e for e in behavior["edges"]
            if not (e["from"] == source and e["to"] == target)]
    if len(left) == len(behavior["edges"]):
        raise ActivityEditError(f"There is no arrow from '{source}' to '{target}'.")
    behavior["edges"] = left


def _take_chain(behavior, after, members):
    """(what follows ``after`` past the steps in ``members``, the members passed).

    The arrows out of ``after`` and out of each member that stands right
    behind it are taken out: the caller draws the split there, and what came
    after the members comes after the split.
    """
    onward, passed, seen = [], [], set()
    queue = [e["to"] for e in _successors(behavior, after)]
    _drop_edges_from(behavior, after)
    while queue:
        target = queue.pop(0)
        if target in seen:
            continue
        seen.add(target)
        if (target in members and target != after
                and _kind_of(behavior, target) == "action"):
            passed.append(target)
            queue = [e["to"] for e in _successors(behavior, target)] + queue
            _drop_edges_from(behavior, target)
        else:
            onward.append(target)
    return onward, passed


def _enter(behavior, source, target, label):
    """An arrow into a step that something already leads to.

    The paths meet in a merge before the step: without one the step would
    wait for all of them.
    """
    if target != "done" and _kind_of(behavior, target) != "merge":
        arrows = [e for e in behavior["edges"] if e["to"] == target]
        if len(arrows) == 1 and _kind_of(behavior, arrows[0]["from"]) == "merge":
            target = arrows[0]["from"]
        elif arrows:
            merge = _fresh(behavior, "merge")
            for arrow in arrows:
                arrow["to"] = merge
            behavior["edges"].append({"from": merge, "to": target, "label": ""})
            target = merge
    behavior["edges"].append({"from": source, "to": target, "label": label})


def _past_merges(behavior, name):
    """The step a path goes to, past the merge it enters first."""
    seen = set()
    while _kind_of(behavior, name) == "merge" and name not in seen:
        seen.add(name)
        onward = _successors(behavior, name)
        if len(onward) != 1:
            break
        name = onward[0]["to"]
    return name


def _outcomes(behavior, decide):
    return [e for e in behavior["edges"] if e["from"] == decide and e.get("label")]


def _same_decision(behavior, after, guard, yes, no):
    """None when this decision is new, else whether the edit changes anything.

    The chat sends a request again when the reply before it looked
    unfinished. The decision that is there is then changed, and a second one
    is never drawn behind the same step (spec 0123).
    """
    for decide in behavior["decisions"]:
        outs = [(e, _past_merges(behavior, e["to"]))
                for e in _outcomes(behavior, decide)]
        targets = [target for _, target in outs]
        shared = {yes, no} & set(targets) - {"done"}
        here = any(e["from"] == after and e["to"] == decide for e in behavior["edges"])
        if here and len(outs) == 2 and set(targets) == {yes, no}:
            labels = {yes: guard, no: "no"}
            if all(_guard(e["label"]) == _guard(labels[target])
                   or {e["label"], labels[target]} <= {"no", "else"}
                   for e, target in outs):
                return False
            for edge, target in outs:
                edge["label"] = labels[target]
            # the otherwise path goes last, where it is written as `else`
            last = next(e for e, target in outs if target == no)
            _drop_edge(behavior, last)
            behavior["edges"].append(last)
            return True
        if shared and (here or len(shared) == 2):
            listed = " or ".join(f"'{name}'" for name in targets)
            raise ActivityEditError(
                f"There is already a decision '{decide}' {_follows(behavior, decide)}, "
                f"with the outcomes {listed}. Change that one instead of adding another.")
    return None


def _add_decision(behavior, command):
    after = _need(command, "after", "Which step does the decision follow?")
    guard = _need(command, "guard", "What is the condition on the yes path?")
    yes = _need(command, "yes", "What happens when the condition is true?")
    no = _need(command, "no", "What happens otherwise?")
    if not _known(behavior, after):
        raise ActivityEditError(
            f"There is no step '{after}'. Ask which step the decision follows."
        )
    _check_after(behavior, after, "the decision")
    if yes == no:
        raise ActivityEditError(
            "Both outcomes are the same step. Ask what happens otherwise.")
    if "start" in (yes, no):
        raise ActivityEditError(
            "A path cannot go back to the start. Ask which step it goes back to.")
    same = _same_decision(behavior, after, guard, yes, no)
    if same is not None:
        return same
    yes_lane = command.get("yesLane") or command.get("lane") or _lane_of(behavior, after)
    no_lane = command.get("noLane") or command.get("lane") or _lane_of(behavior, after)
    lanes = {yes: yes_lane, no: no_lane}
    new = [name for name in (yes, no) if not _known(behavior, name)]
    if any(not lanes[name] for name in new):
        raise ActivityEditError(
            "Who does each outcome? Ask which lane the two steps belong in."
        )
    loose = [name for name in (yes, no)
             if _kind_of(behavior, name) == "action"
             and not any(e["to"] == name for e in behavior["edges"])]
    for name in (yes, no):
        if name in new or _kind_of(behavior, name) == "action":
            _ensure_action(behavior, name, lanes[name])
    # What used to follow `after` should follow the merge, so both outcomes
    # rejoin. If that next step is itself an outcome, follow whatever came
    # after the outcome instead.
    onward, passed = _take_chain(behavior, after, (yes, no))
    decide = _fresh(behavior, "decide")
    behavior["edges"].append({"from": after, "to": decide, "label": ""})
    branches = [name for name in (yes, no) if name in new + loose + passed]
    for name, label in ((yes, guard), (no, "no")):
        if name in branches:
            behavior["edges"].append({"from": decide, "to": name, "label": label})
        else:
            # An outcome that stands elsewhere on the diagram: the path goes
            # on from there, so it does not come back to the merge here.
            _enter(behavior, decide, name, label)
    ends = [name for name in branches if not _successors(behavior, name)]
    if not onward and len(ends) == 1 and len(branches) == 2:
        # the other outcome already leads to a merge: this one joins it there
        other = next(name for name in branches if name not in ends)
        onward = [e["to"] for e in _successors(behavior, other)
                  if _kind_of(behavior, e["to"]) == "merge"]
    if len(ends) == 2:
        merge = _fresh(behavior, "merge")
        for name in ends:
            behavior["edges"].append({"from": name, "to": merge, "label": ""})
        ends = [merge]
    if ends:
        for target in onward or ["done"]:
            behavior["edges"].append({"from": ends[0], "to": target, "label": ""})
        return True
    for target in onward:
        if target != "done" and not any(e["to"] == target for e in behavior["edges"]):
            raise ActivityEditError(
                f"Neither outcome leads to '{target}', which follows '{after}' now. "
                f"Ask which outcome goes on to '{target}'.")
    return True


def _branch_list(command):
    raw = command.get("branches")
    if not isinstance(raw, list) or len(raw) < 2:
        raise ActivityEditError(
            "A fork needs at least two parallel steps, each with a name and a lane. "
            "Ask for the ones that are missing."
        )
    branches = []
    for item in raw:
        if isinstance(item, str):
            branches.append({"name": item.strip(), "lane": ""})
        elif isinstance(item, dict):
            branches.append({
                "name": (item.get("name") or "").strip(),
                "lane": (item.get("lane") or item.get("who") or "").strip(),
            })
        else:
            raise ActivityEditError("Each parallel step needs a name. Ask for it.")
    if any(not b["name"] for b in branches):
        raise ActivityEditError("Each parallel step needs a name. Ask for it.")
    if any(not b["lane"] for b in branches):
        raise ActivityEditError(
            "Who does each parallel step? Ask which lane each one is in."
        )
    return branches


def _add_fork(behavior, command):
    after = _need(command, "after", "Which step does the fork follow?")
    if not _known(behavior, after):
        raise ActivityEditError(
            f"There is no step '{after}'. Ask which step splits into parallel work."
        )
    _check_after(behavior, after, "the parallel work")
    branches = _branch_list(command)
    members = [b["name"] for b in branches]
    if len(set(members)) != len(members):
        raise ActivityEditError("Two of the parallel steps have the same name.")
    for edge in _successors(behavior, after):
        if edge["to"] in behavior["forks"] and set(members) <= {
                e["to"] for e in behavior["edges"] if e["from"] == edge["to"]}:
            return False  # the same request twice (spec 0123)
    loose = [name for name in members if not _placed(behavior, name)]
    onward, passed = _take_chain(behavior, after, members)
    for name in members:
        if name in loose + passed:
            continue
        raise ActivityEditError(
            f"'{name}' is already on the diagram, {_follows(behavior, name)}. "
            "Use another name, or move it first.")
    fork = _fresh(behavior, "fork")
    join = _fresh(behavior, "join")
    behavior["edges"].append({"from": after, "to": fork, "label": ""})
    for branch in branches:
        _ensure_action(behavior, branch["name"], branch["lane"])
        behavior["edges"].append({"from": fork, "to": branch["name"], "label": ""})
        behavior["edges"].append({"from": branch["name"], "to": join, "label": ""})
    for target in onward or ["done"]:
        behavior["edges"].append({"from": join, "to": target, "label": ""})
    return True


def _add_merge(behavior, command):
    sources = command.get("sources") or command.get("after")
    if isinstance(sources, str):
        sources = [s.strip() for s in sources.split(",") if s.strip()]
    if not isinstance(sources, list) or len(sources) < 2:
        raise ActivityEditError(
            "A merge needs the steps that come back together. Ask which ones."
        )
    merge = _fresh(behavior, "merge")
    for source in sources:
        if not _known(behavior, source):
            raise ActivityEditError(f"There is no step '{source}'.")
        behavior["edges"].append({"from": source, "to": merge, "label": ""})
    then = (command.get("then") or "").strip()
    if then:
        behavior["edges"].append({"from": merge, "to": then, "label": ""})


def _add_join(behavior, command):
    command = dict(command)
    command["op"] = "add-fork"
    # A join on its own is the same bar as the end of a fork. Callers that
    # already have the parallel steps use add-fork. This op joins named sources.
    sources = command.get("sources") or []
    if isinstance(sources, str):
        sources = [s.strip() for s in sources.split(",") if s.strip()]
    if len(sources) < 2:
        raise ActivityEditError(
            "A join needs the parallel steps that must all finish. Ask which ones."
        )
    join = _fresh(behavior, "join")
    for source in sources:
        if not _known(behavior, source):
            raise ActivityEditError(f"There is no step '{source}'.")
        behavior["edges"] = [
            e for e in behavior["edges"]
            if not (e["from"] == source and not e.get("label"))
        ]
        behavior["edges"].append({"from": source, "to": join, "label": ""})
    then = (command.get("then") or "done").strip()
    behavior["edges"].append({"from": join, "to": then, "label": ""})


def _rename(behavior, command):
    """Rename one action. The toolbar and the inline field both call this.

    Every reference is updated: the action, successions, item flows, and
    `perform` lanes. A name already used by a step or a control node is
    refused, so the diagram does not collapse two boxes into one.
    """
    old = _need(command, "name", "Which step should be renamed?")
    new = _need(command, "newName", "What is the new name?")
    if not any(a["name"] == old for a in behavior["actions"]):
        raise ActivityEditError(f"There is no step '{old}' to rename.")
    if new == old:
        return False
    if _known(behavior, new):
        raise ActivityEditError(f"'{new}' is already on the diagram.")
    for action in behavior["actions"]:
        if action["name"] == old:
            action["name"] = new
            if action.get("sub") == old:
                action["sub"] = new
    for edge in behavior["edges"]:
        if edge["from"] == old:
            edge["from"] = new
        if edge["to"] == old:
            edge["to"] = new
    for flow in behavior["flows"]:
        if flow["from"] == old:
            flow["from"] = new
        if flow["to"] == old:
            flow["to"] = new
    for lane in behavior["lanes"]:
        if lane.get("action") == old:
            lane["action"] = new
    return True


def _delete(behavior, command):
    name = _need(command, "name", "Which step should be deleted?")
    if _kind_of(behavior, name) in ("", "start", "done"):
        raise ActivityEditError(
            f"There is no step '{name}' to delete." if not _known(behavior, name)
            else "The start and the end of an activity stay.")
    idle = _idle_nodes(behavior)
    incoming = [e for e in behavior["edges"] if e["to"] == name]
    outgoing = [e for e in behavior["edges"] if e["from"] == name]
    behavior["actions"] = [a for a in behavior["actions"] if a["name"] != name]
    # Drop the perform, but keep the stakeholder's column (as an empty
    # actor) when this was its only step. Without it the old `actor { perform
    # ... }` statement would be kept verbatim, with a perform of a step that
    # no longer exists, and the lane order would change.
    kept_lanes = []
    for lane in behavior["lanes"]:
        if lane.get("action") != name:
            kept_lanes.append(lane)
            continue
        role = lane["role"]
        still = any(
            other["role"] == role and other.get("action") != name
            for other in behavior["lanes"]
        )
        if not still and not any(item["role"] == role for item in kept_lanes):
            kept_lanes.append({
                "role": role, "type": lane.get("type") or "", "action": "",
            })
    behavior["lanes"] = kept_lanes
    for key in ("decisions", "forks", "joins", "merges"):
        behavior[key] = [n for n in behavior[key] if n != name]
    behavior["flows"] = [
        f for f in behavior["flows"] if f["from"] != name and f["to"] != name
    ]
    if len(outgoing) == 1 or (
            len(incoming) == 1 and not incoming[0].get("label")
            and not any(e.get("label") for e in outgoing)):
        _bridge(behavior, name)
    else:
        behavior["edges"] = [
            e for e in behavior["edges"] if name not in (e["from"], e["to"])]
    _drop_idle(behavior, idle)


def _bridge(behavior, name):
    """Take a node out: what led to it leads to what came after it.

    The condition of a decision stays on its arrow and in its place, so a
    deleted outcome is an empty path and `else` stays last.
    """
    targets = list(dict.fromkeys(
        e["to"] for e in behavior["edges"] if e["from"] == name))
    edges = []
    for edge in behavior["edges"]:
        if edge["from"] == name:
            continue
        ends = targets if edge["to"] == name else [edge["to"]]
        for target in ends:
            new = {**edge, "to": target}
            if target != edge["from"] and _edge_key(new) not in map(_edge_key, edges):
                edges.append(new)
    behavior["edges"] = edges


def _idle_nodes(behavior):
    """Control nodes that split or bring together nothing."""
    idle = set()
    for key in ("decisions", "forks"):
        for name in behavior[key]:
            if len({e["to"] for e in behavior["edges"] if e["from"] == name}) < 2:
                idle.add(name)
    for key in ("merges", "joins"):
        for name in behavior[key]:
            if sum(e["to"] == name for e in behavior["edges"]) < 2:
                idle.add(name)
    return idle


def _drop_idle(behavior, before):
    """Take out the control nodes the deletion left with nothing to do."""
    while True:
        name = next(iter(sorted(_idle_nodes(behavior) - before)), None)
        if name is None:
            return
        for key in _CONTROL_KEYS.values():
            behavior[key] = [n for n in behavior[key] if n != name]
        _bridge(behavior, name)


_BRANCH_REFUSAL = "That move would break the branch structure."


def _kind_of(behavior, name):
    if name in ("start", "done"):
        return name
    if any(a["name"] == name for a in behavior["actions"]):
        return "action"
    for key, kind in (("decisions", "decide"), ("forks", "fork"),
                      ("joins", "join"), ("merges", "merge")):
        if name in behavior[key]:
            return kind
    return ""


def _edge_key(edge):
    return (edge["from"], edge["to"], edge.get("label") or "")


def _find_succession(behavior, source, target):
    matches = [
        e for e in behavior["edges"]
        if e["from"] == source and e["to"] == target
    ]
    if not matches:
        return None
    plain = [e for e in matches if not e.get("label")]
    return plain[0] if plain else matches[0]


def _drop_edge(behavior, edge):
    behavior["edges"] = [e for e in behavior["edges"] if e is not edge]


def _splice_edges(behavior, edge, replacements):
    """Replace one succession in place, so a trailing else stays last."""
    rewritten = []
    found = False
    for current in behavior["edges"]:
        if current is edge:
            rewritten.extend(replacements)
            found = True
        else:
            rewritten.append(current)
    if not found:
        rewritten.extend(replacements)
    behavior["edges"] = rewritten


def _ensure_edge(behavior, source, target, label=""):
    label = label or ""
    if any(e["from"] == source and e["to"] == target and (e.get("label") or "") == label
           for e in behavior["edges"]):
        return
    behavior["edges"].append({"from": source, "to": target, "label": label})


def _fresh_step_name(behavior, base):
    if not _known(behavior, base):
        return base
    n = 2
    while _known(behavior, f"{base} {n}"):
        n += 1
    return f"{base} {n}"


def _branch_regions(behavior):
    """Steps and arrows that sit inside a decision or a fork.

    Walking starts at each `decide` and stops at the matching `merge`
    (nested decisions count), and the same for `fork` / `join`. Those
    steps, and every arrow in the region including the arrow into the
    merge or join, are not a safe place to splice the main flow.
    """
    interior = set()
    blocked = set()

    def walk(origin, open_kind, close_kind):
        stack = [(origin, 1)]
        seen = {(origin, 1)}
        while stack:
            node, depth = stack.pop()
            for edge in behavior["edges"]:
                if edge["from"] != node:
                    continue
                nxt = edge["to"]
                blocked.add(_edge_key(edge))
                kind = _kind_of(behavior, nxt)
                if kind == close_kind:
                    depth2 = depth - 1
                    if depth2 <= 0:
                        continue
                elif kind == open_kind:
                    depth2 = depth + 1
                else:
                    depth2 = depth
                if nxt == origin or nxt == "start":
                    continue
                if kind != close_kind or depth2 > 0:
                    interior.add(nxt)
                state = (nxt, depth2)
                if state in seen or depth2 <= 0:
                    continue
                seen.add(state)
                stack.append(state)

    for name in behavior["decisions"]:
        walk(name, "decide", "merge")
    for name in behavior["forks"]:
        walk(name, "fork", "join")
    return interior, blocked


def _move_lane(behavior, command):
    """Move `perform 'Step';` into another actor. Successions stay put."""
    name = _need(command, "name", "Which step should move?")
    lane_name = _need(command, "lane", "Which stakeholder's lane?")
    if not any(a["name"] == name for a in behavior["actions"]):
        raise ActivityEditError(f"There is no step '{name}' to move.")
    target = _find_lane(behavior, lane_name)
    if target is None:
        raise ActivityEditError(
            f"There is no lane for '{lane_name}'. Add that stakeholder first."
        )
    holders = [lane for lane in behavior["lanes"] if lane.get("action") == name]
    if holders and all(lane["role"] == target["role"] for lane in holders):
        return False
    # Drop the perform, but keep each stakeholder's column in its old order.
    kept = []
    for lane in behavior["lanes"]:
        if lane.get("action") != name:
            kept.append(dict(lane))
            continue
        role = lane["role"]
        if role == target["role"]:
            continue
        still = any(
            other["role"] == role and other.get("action") != name
            for other in behavior["lanes"]
        )
        if not still and not any(item["role"] == role for item in kept):
            kept.append({
                "role": role, "type": lane.get("type") or "", "action": "",
            })
    kept = [
        lane for lane in kept
        if not (lane["role"] == target["role"] and lane.get("action") == name)
    ]
    entry = {
        "role": target["role"],
        "type": target.get("type") or "",
        "action": name,
    }
    insert_at = None
    for index, lane in enumerate(kept):
        if lane["role"] == target["role"]:
            insert_at = index + 1
    if insert_at is None:
        kept.append(entry)
    else:
        kept.insert(insert_at, entry)
    behavior["lanes"] = kept
    return True


def _simple_chain(behavior, name):
    """The one unguarded in-edge and out-edge, or an error string."""
    if _kind_of(behavior, name) != "action":
        return "Only an activity step can be reordered."
    incoming = [e for e in behavior["edges"] if e["to"] == name]
    outgoing = [e for e in behavior["edges"] if e["from"] == name]
    if (len(incoming) != 1 or len(outgoing) != 1
            or incoming[0].get("label") or outgoing[0].get("label")):
        return _BRANCH_REFUSAL
    pred, succ = incoming[0]["from"], outgoing[0]["to"]
    if pred == succ or pred == name or succ == name:
        return _BRANCH_REFUSAL
    return incoming[0], outgoing[0]


def _reorder(behavior, command):
    """Splice a step out of the main succession and insert it on another.

    See specs/0006-activity-direct-editing.md. A step inside a decision or
    a fork, or a drop onto an arrow inside one, is refused.
    """
    name = _need(command, "name", "Which step should move?")
    source = _need(command, "source", "Where should this step move?")
    target = _need(command, "target", "Where should this step move?")
    if not _known(behavior, source) or not _known(behavior, target):
        raise ActivityEditError("There is no connection between those steps.")
    chain = _simple_chain(behavior, name)
    if isinstance(chain, str):
        raise ActivityEditError(chain)
    incoming, outgoing = chain
    pred, succ = incoming["from"], outgoing["to"]
    # Dropping on the arrow that already touches the step changes nothing.
    if ((source == pred and target == name)
            or (source == name and target == succ)):
        return False
    interior, blocked = _branch_regions(behavior)
    edge = _find_succession(behavior, source, target)
    if edge is None:
        raise ActivityEditError("There is no connection between those steps.")
    if name in interior or _edge_key(edge) in blocked:
        raise ActivityEditError(_BRANCH_REFUSAL)
    if _kind_of(behavior, source) in ("decide", "fork"):
        raise ActivityEditError(_BRANCH_REFUSAL)
    if _kind_of(behavior, target) in ("merge", "join"):
        raise ActivityEditError(_BRANCH_REFUSAL)
    if edge.get("label"):
        raise ActivityEditError(_BRANCH_REFUSAL)
    _drop_edge(behavior, incoming)
    _drop_edge(behavior, outgoing)
    _ensure_edge(behavior, pred, succ, "")
    edge = _find_succession(behavior, source, target)
    if edge is None or edge.get("label"):
        raise ActivityEditError(_BRANCH_REFUSAL)
    _drop_edge(behavior, edge)
    _ensure_edge(behavior, source, name, "")
    _ensure_edge(behavior, name, target, "")
    return True


def _lane_for_insert(behavior, command, source, target):
    lane = command.get("lane") or command.get("who") or ""
    if isinstance(lane, str):
        lane = lane.strip()
    if not lane:
        lane = _lane_of(behavior, source) or _lane_of(behavior, target)
    return lane


def _insert_action(behavior, command):
    """Splice one new action onto a single succession arrow."""
    name = _need(command, "name", "What should the step be called?")
    source = _need(command, "source", "Which step does the arrow leave?")
    target = _need(command, "target", "Which step does the arrow go to?")
    if not _known(behavior, source) or not _known(behavior, target):
        raise ActivityEditError("There is no connection between those steps.")
    if _known(behavior, name):
        raise ActivityEditError(f"'{name}' is already on the diagram.")
    edge = _find_succession(behavior, source, target)
    if edge is None:
        raise ActivityEditError("There is no connection between those steps.")
    lane = _lane_for_insert(behavior, command, source, target)
    if not lane:
        raise ActivityEditError(
            f"Who does '{name}'? Ask which stakeholder's lane it belongs in."
        )
    label = edge.get("label") or ""
    _ensure_action(behavior, name, lane)
    # A guard stays on the first hop, in its old place, so `else` stays last.
    _splice_edges(behavior, edge, [
        {"from": source, "to": name, "label": label},
        {"from": name, "to": target, "label": ""},
    ])
    return True


def _insert_decision(behavior, command):
    """Splice a decide/merge pair onto one unguarded succession.

    Defaults match the Decision tool: a yes guard, an else, and a merge
    so the original target still follows both outcomes.
    """
    source = _need(command, "source", "Which step does the arrow leave?")
    target = _need(command, "target", "Which step does the arrow go to?")
    if not _known(behavior, source) or not _known(behavior, target):
        raise ActivityEditError("There is no connection between those steps.")
    edge = _find_succession(behavior, source, target)
    if edge is None:
        raise ActivityEditError("There is no connection between those steps.")
    if edge.get("label"):
        raise ActivityEditError("A decision can't be inserted on a guarded arrow.")
    lane = _lane_for_insert(behavior, command, source, target)
    if not lane:
        raise ActivityEditError(
            "Who does each outcome? Ask which lane the two steps belong in."
        )
    guard = (command.get("guard") or "yes").strip() or "yes"
    yes = (command.get("yes") or "").strip() or _fresh_step_name(behavior, "Yes")
    no = (command.get("no") or "").strip() or _fresh_step_name(behavior, "No")
    if yes == no or _known(behavior, yes) or _known(behavior, no):
        raise ActivityEditError(
            "The two outcomes need names that are not already on the diagram."
        )
    _ensure_action(behavior, yes, lane)
    _ensure_action(behavior, no, lane)
    decide = _fresh(behavior, "decide")
    merge = _fresh(behavior, "merge")
    _splice_edges(behavior, edge, [
        {"from": source, "to": decide, "label": ""},
        {"from": decide, "to": yes, "label": guard},
        {"from": decide, "to": no, "label": "no"},
        {"from": yes, "to": merge, "label": ""},
        {"from": no, "to": merge, "label": ""},
        {"from": merge, "to": target, "label": ""},
    ])
    return True


def _add_subactivity(behavior, command):
    name = _need(command, "name", "What should the sub-activity be called?")
    lane = (command.get("lane") or command.get("who") or "").strip()
    if not lane:
        raise ActivityEditError(
            f"Who performs '{name}'? Ask which lane the sub-activity sits in."
        )
    _ensure_action(behavior, name, lane)
    for action in behavior["actions"]:
        if action["name"] == name:
            action["sub"] = name
    after = (command.get("after") or "").strip()
    if after and _known(behavior, after) and not _placed(behavior, name):
        command = {"name": name, "lane": lane, "after": after, "splice": True}
        # The action already exists; add_action will only connect.
        _add_action(behavior, command)


# ---------------------------------------------------------------- render


def q(name):
    """A SysML name, quoted when it has spaces or would be read as a keyword."""
    return names.quoted(name)


def _guard(label):
    """A condition as the standard spells it: `battery low` is batteryLow."""
    if label in ("", "no", "else") or spelling.is_expression(label):
        return label
    return names.lower_camel(label) or "condition"


def _render_behavior(behavior, indent="    "):
    lines = []
    outgoing, incoming = {}, {}
    for flow in behavior["flows"]:
        item = flow.get("item") or "payload"
        outgoing[flow["from"]] = item
        incoming[flow["to"]] = item
    sub_actions = {a["name"] for a in behavior["actions"] if a.get("sub")}
    for action in behavior["actions"]:
        name = action["name"]
        pins = []
        if name in outgoing:
            pins.append(f"{indent}    out item {q(outgoing[name])};")
        if name in incoming:
            pins.append(f"{indent}    in item {q(incoming[name])};")
        if name in sub_actions:
            lines.append(f"{indent}action {q(name)} {{")
            lines.append(f"{indent}    first start then done;")
            lines.append(f"{indent}}}")
            continue
        if pins:
            lines.append(f"{indent}action {q(name)} {{")
            lines.extend(pins)
            lines.append(f"{indent}}}")
        else:
            lines.append(f"{indent}action {q(name)};")
    for kind, key in (("fork", "forks"), ("join", "joins"),
                      ("decide", "decisions"), ("merge", "merges")):
        for cname in behavior[key]:
            if cname == kind:
                lines.append(f"{indent}{kind};")
            else:
                lines.append(f"{indent}{kind} {q(cname)};")
            if kind == "decide":
                # The guards stand right after their `decide`: the only
                # place the official parser accepts them (spec 0105).
                lines.extend(_guard_lines(
                    [e for e in behavior["edges"]
                     if e["from"] == cname and e.get("label")], indent))
    guards = []
    for edge in behavior["edges"]:
        label = _guard(edge.get("label") or "")
        if (_IDENT.fullmatch(label) and label not in ("no", "else", "true", "false")
                and label not in guards):
            guards.append(label)
    for guard in guards:
        lines.append(f"{indent}attribute {q(guard)} : Boolean;")
    lines.extend(_succession_lines(behavior, indent))
    for flow in behavior["flows"]:
        item = q(flow.get("item") or "payload")
        lines.append(
            f"{indent}flow {q(flow['from'])}.{item} to {q(flow['to'])}.{item};"
        )
    return lines


def _succession_lines(behavior, indent):
    """The `first … then …;` lines. The guards of a decision are written
    with its `decide`, so they are left out here."""
    guarded = {}
    for edge in behavior["edges"]:
        if edge.get("label") and edge["from"] not in behavior["decisions"]:
            guarded.setdefault(edge["from"], []).append(edge)
    lines = []
    emitted = set()
    for edge in behavior["edges"]:
        if edge.get("label"):
            continue
        lines.append(
            f"{indent}first {q(edge['from'])} then {q(edge['to'])};"
        )
        if edge["to"] in guarded and edge["to"] not in emitted:
            lines.extend(_guard_lines(guarded[edge["to"]], indent))
            emitted.add(edge["to"])
    for source, outs in guarded.items():
        if source not in emitted:
            lines.extend(_guard_lines(outs, indent))
    return lines


def _guard_lines(outs, indent):
    lines = []
    for index, edge in enumerate(outs):
        label = _guard(edge.get("label") or "")
        if label in ("no", "else") and index == len(outs) - 1:
            lines.append(f"{indent}else {q(edge['to'])};")
        else:
            said = label if label in ("true", "false") or not _IDENT.fullmatch(label) \
                else q(label)
            lines.append(f"{indent}if {said} then {q(edge['to'])};")
    return lines


def _actor_blocks(behavior, indent="    ", keywords=None, other="actor", skip=()):
    """One role per lane. `keywords` maps a role to `subject` or `ref part`
    when the use case already wrote it that way; the rest are `other`. Only a
    use case has actors: the lanes of an action are `ref part` (spec 0118)."""
    keywords = keywords or {}
    order, actions, types = [], {}, {}
    for lane in behavior["lanes"]:
        role = lane["role"]
        if role in skip:
            continue
        if role not in actions:
            order.append(role)
            actions[role] = []
            types[role] = lane.get("type") or ""
        if lane.get("action") and lane["action"] not in actions[role]:
            actions[role].append(lane["action"])
    # The subject is the first parameter of a use case.
    order.sort(key=lambda role: keywords.get(role) != "subject")
    blocks = []
    for role in order:
        keyword = keywords.get(role, other)
        typed = f" : {q(types[role])}" if types[role] else ""
        performs = actions[role]
        if not performs:
            blocks.append(f"{indent}{keyword} {q(role)}{typed};")
            continue
        lines = [f"{indent}{keyword} {q(role)}{typed} {{"]
        for action in performs:
            lines.append(f"{indent}    perform {q(action)};")
        lines.append(f"{indent}}}")
        blocks.append("\n".join(lines))
    return blocks


# ---------------------------------------------------------------- splice

def _with_boolean_import(text):
    """`text` with `ScalarValues` imported when a guard needs `Boolean`."""
    if (not re.search(r":\s*Boolean\b", text)
            or re.search(r"\bimport\s+ScalarValues::", text)):
        return text
    match = re.search(r"\bpackage\s+(?:'[^']+'|\w+)\s*\{", text)
    if not match:
        return text
    return (text[:match.end()] + "\n    private import ScalarValues::*;"
            + text[match.end():])



def _is_dropped(header, behavior_name=""):
    from .app import _is_behavior_header
    if _is_behavior_header(header):
        return True
    # Only the older `perform action` block this edit rewrites is dropped.
    # Another one in the same use case stays as written (spec 0102).
    old = re.match(r"^perform\s+action\s+(\w+)$", header)
    if old and old.group(1) == behavior_name:
        return True
    return False


_ACTOR_HEAD = re.compile(
    r"^(actor|subject|part|ref\s+part)\s+(?:'([^']*)'|([A-Za-z_]\w*))"
    r"(?:\s*:\s*(?:'([^']*)'|([A-Za-z_]\w*)))?"
)


def _rewrite_definition(text, owner, behavior):
    kind = "use case def" if owner["kind"] == "use case def" else "action def"
    other = "actor" if kind == "use case def" else "ref part"
    span = _find_definition(text, kind, owner["name"])
    rendered = _render_behavior(behavior, "        ")
    if span is None:
        actors = _actor_blocks(behavior, "        ", other=other)
        block = _fresh_block(kind, owner["name"], actors, rendered)
        return _insert_in_package(text, block)
    start, open_brace, end = span
    if open_brace is None:
        actors = _actor_blocks(behavior, "        ", other=other)
        block = _fresh_block(kind, owner["name"], actors, rendered)
        return text[:start] + block.rstrip() + text[end:]
    body = text[open_brace + 1:end - 1]
    kept = []
    seen_roles = set()
    keywords = {}
    as_written = set()
    lane_roles = {lane["role"] for lane in behavior["lanes"]}
    busy = {lane["role"] for lane in behavior["lanes"] if lane.get("action")}
    for statement in _scan_statements(body):
        header = _header_of(statement)
        if not header or _is_dropped(header, behavior.get("name") or ""):
            continue
        declared = re.match(r"^attribute\s+(?:'([^']*)'|(\w+))\s*:\s*Boolean$", header)
        if declared and (declared.group(1) or declared.group(2)) in (
                behavior.get("oldGuards") or ()):
            continue
        actor = _ACTOR_HEAD.match(header)
        if actor:
            keyword = re.sub(r"\s+", " ", actor.group(1))
            role = actor.group(2) or actor.group(3)
            if role in lane_roles:
                # Rendered fresh below with `perform <step>;`. A subject or
                # a `ref part` keeps its keyword, so the role is written
                # once and an older `perform go.step;` is not left behind
                # (spec 0102).
                if (keyword == "subject" and role not in busy
                        and not re.search(r"\bperform\b", statement)):
                    kept.append(statement.strip())
                    as_written.add(role)
                    continue
                if keyword in ("subject", "ref part") and kind == "use case def":
                    keywords[role] = keyword
                seen_roles.add(role)
                continue
            if (keyword in ("actor", "part")
                    and role in (behavior.get("removedRoles") or [])):
                continue
        kept.append(statement.strip())
    actors = _actor_blocks(behavior, "        ", keywords, other, as_written)
    # Roles the behavior still wants are rendered fresh, so drop nothing
    # else. A subject with no step and docs stay in `kept`.
    # Kept statements were stripped; give each the body indent the rendered
    # actors and steps use. Their own inner lines keep their indent.
    pieces = ["        " + statement for statement in kept]
    pieces.extend(actors)
    pieces.extend(rendered)
    body_text = "\n".join(p for p in pieces if p)
    if body_text and not body_text.endswith("\n"):
        body_text += "\n"
    return text[:open_brace + 1] + "\n" + body_text + "    " + text[end - 1:]


def _fresh_block(kind, name, actors, rendered):
    lines = [f"    {kind} {q(name)} {{"]
    lines.extend(actors)
    lines.extend(rendered)
    lines.append("    }")
    return "\n".join(lines) + "\n"


def _rewrite_nested(text, owner, behavior):
    parent = owner["parent"]
    kind = "use case def" if parent["kind"] == "use case def" else "action def"
    span = _find_definition(text, kind, parent["name"])
    if span is None or span[1] is None:
        raise ActivityEditError(
            "The sub-activity's parent is not in the file that was edited."
        )
    _start, open_brace, end = span
    body = text[open_brace + 1:end - 1]
    action_span = _find_definition(body, "action", owner["name"])
    rendered = _render_behavior(behavior, "        ")
    actors = _actor_blocks(behavior, "        ", other="ref part")
    inner_lines = actors + rendered
    block = "    action " + q(owner["name"]) + " {\n" + "\n".join(inner_lines)
    if inner_lines:
        block += "\n"
    block += "    }"
    if action_span is None:
        new_body = body.rstrip() + "\n" + block + "\n"
    else:
        a_start, _a_open, a_end = action_span
        new_body = body[:a_start] + block + body[a_end:]
    return text[:open_brace + 1] + new_body + text[end - 1:]


def _insert_in_package(text, block):
    match = re.search(r"\bpackage\s+(?:'[^']+'|\w+)\s*\{", text)
    if not match:
        if text.strip():
            return text.rstrip() + "\n" + block
        return "package Model {\n" + block + "}\n"
    # Insert before the package's closing brace.
    span_end = _matching_brace(text, match.end() - 1)
    if span_end is None:
        return text.rstrip() + "\n" + block
    return text[:span_end] + "\n" + block + text[span_end:]


def _read_owner_file(folder, owner):
    target = owner["parent"]["name"] if owner.get("nested") else owner["name"]
    kind = "use case def"
    if owner.get("nested"):
        kind = "use case def" if owner["parent"]["kind"] == "use case def" else "action def"
    elif owner["kind"] == "action def":
        kind = "action def"
    paths = sorted(Path(folder).glob("*.sysml"), key=lambda p: p.name)
    for path in paths:
        text = path.read_text(encoding="utf-8")
        if _find_definition(text, kind, target):
            return text, path
    if not paths:
        path = Path(folder) / "UseCases.sysml"
        return "package UseCases {\n}\n", path
    return paths[0].read_text(encoding="utf-8"), paths[0]


def _ensure_part_defs(folder, edited_path, edited_text, behavior, command):
    """Make sure each lane's stakeholder exists as a part def."""
    types = []
    for lane in behavior["lanes"]:
        if lane.get("type"):
            types.append(lane["type"])
    for extra in behavior.get("newTypes") or []:
        if extra not in types:
            types.append(extra)
    # description only when the caller passed one for a lane just added
    description = (command.get("description") or "").strip()
    added_name = (command.get("name") or "").strip() if command.get("op") == "add-lane" else ""
    model, paths = _load(folder)
    existing = {
        n["name"] for n in model["nodes"]
        if n["kind"] in ("part def", "actor def", "item def")
    }
    # The file we are about to write is not on disk yet. Scan its text too.
    for match in re.finditer(
        r"\b(?:part|actor|item)\s+def\s+(?:'([^']+)'|([A-Za-z_]\w*))", edited_text
    ):
        existing.add(match.group(1) or match.group(2))
    # A new lane is listed once for its column and once per step in it.
    missing = list(dict.fromkeys(name for name in types if name not in existing))
    if not missing:
        return edited_text, []
    context = next((p for p in paths if p.name.endswith("Context.sysml")
                    and p.resolve() != edited_path.resolve()), None)
    chunks = []
    for name in missing:
        doc = description if name == added_name and description else ""
        if doc:
            chunks.append(
                f"    part def {q(name)} {{\n        doc /* {doc} */\n    }}\n"
            )
        else:
            chunks.append(f"    part def {q(name)};\n")
    block = "".join(chunks)
    if context is not None:
        current = context.read_text(encoding="utf-8")
        context.write_text(
            _insert_after_package_open(current, block), encoding="utf-8", newline="\n"
        )
        return edited_text, [context]
    return _insert_after_package_open(edited_text, block), []


def _insert_after_package_open(text, block):
    """Put new definitions just inside the package, ahead of the use cases."""
    match = re.search(r"\bpackage\s+(?:'[^']+'|\w+)\s*\{", text)
    if not match:
        return _insert_in_package(text, block)
    return text[:match.end()] + "\n" + block + text[match.end():]


SCENARIOS_FILE = "scenarios.sysml"


def _new_activity_file(folder, paths):
    """The file a new use case is written to, and its current text.

    Each activity keeps its list in a file of its own (stakeholders.sysml,
    context.sysml). A new use case goes to the first file that is not one
    of those. When there is none, it goes to scenarios.sysml, which
    imports their packages so the lanes resolve (specs 0026 and 0113).
    """
    if not paths:
        return folder / "UseCases.sysml", "package UseCases {\n}\n"
    packages = []
    for path in paths:
        text = path.read_text(encoding="utf-8")
        if not is_activity_file(path, text):
            return path, text
        match = re.search(r"(?m)^[ \t]*package\s+(\w+)\b", text)
        if match and match.group(1) not in packages:
            packages.append(match.group(1))
    imports = "".join(f"    private import {name}::*;\n" for name in packages)
    return folder / SCENARIOS_FILE, "package Scenarios {\n" + imports + "}\n"


def _add_activity(folder, command):
    name = _need(command, "name", "What should the new activity be called?")
    actors = command.get("actors") or command.get("lanes") or []
    if isinstance(actors, str):
        actors = [a.strip() for a in actors.split(",") if a.strip()]
    if not isinstance(actors, list):
        actors = []
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    paths = sorted(folder.glob("*.sysml"), key=lambda p: p.name)
    path, text = _new_activity_file(folder, paths)
    typed, name = name, names.upper_camel(name)
    if not name:
        raise ActivityEditError(f"'{typed}' has no letter. Use a name like Deliver cooling.")
    model, _paths = _load(folder)
    taken = next((n for n in model["nodes"]
                  if n["name"] == name and not n.get("usageOwner")), None)
    if taken and taken["kind"] == "use case def":
        raise ActivityEditError(
            f"'{name}' already exists. Open that activity instead of creating it."
        )
    if taken:
        raise ActivityEditError(
            f"'{name}' is a {taken['kind']} in the model. Use another name.")
    behavior = _empty_behavior(name)
    _know_people(folder, behavior)
    for actor in actors:
        if isinstance(actor, str) and actor.strip():
            _add_lane(behavior, actor.strip())
    block_lines = [f"    use case def {q(name)} {{"]
    block_lines.extend(_actor_blocks(behavior, "        "))
    block_lines.append("        first start then done;")
    block_lines.append("    }")
    block = "\n".join(block_lines) + "\n"
    text = _insert_in_package(text, block)
    text = _with_system(folder, text, name, behavior, command)
    text, extras = _ensure_part_defs(folder, path, text, behavior, command)
    text = _with_type_imports(folder, path, text, name, "use case def")
    path.write_text(text, encoding="utf-8", newline="\n")
    written = [path, *extras]
    model, _paths = _load(folder)
    owner = next(
        (n["id"] for n in model["nodes"]
         if n["name"] == name and n["kind"] == "use case def"),
        name,
    )
    return {
        "ok": True,
        "owner": owner,
        "file": path.name,
        "files": [p.name for p in written],
        "message": f"Added activity '{name}' to the SysML model.",
    }
