"""Methodology agent: the greeting, the system prompt, and the tool loop."""

import json
import re
from pathlib import Path

from . import activities
from .activities import ACTIVITIES
from .provider import complete
from .config import default_methodology
from .tools import (
    activity_brief,
    activity_view,
    folder_context,
    methods_of,
    new_deferrals,
    run_tool,
    stakeholder_module,
)

GREETING = (
    "Hi, I am your SE assistant. A new project starts with a short "
    "description of what it is about."
)
# The opening of a new project ends with this question, after the methods
# (spec 0083: the description comes first).
GREETING_QUESTION = (
    "What is the product, who is it for, and what does it do for them?"
)

# A scenario of six steps is about ten edits. The model batches several
# calls per round, so eight rounds is room for one use case and its apply.
MAX_TOOL_ROUNDS = 8

# Tools that edit the model directly. The check and apply tools of the
# guided activities are built from assistant/activities.py.
_MODEL_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "add_model_element",
            "description": (
                "Add a new model element to the SysML model following existing conventions. "
                "IMPORTANT: For people (Nurse, Patient, Doctor, etc.), use element_type='stakeholder' "
                "which creates a 'part def' (not 'actor def') - this follows the model's pattern where "
                "stakeholders are part definitions that get used as actors/subjects in use cases. "
                "Ask clarifying questions first if details are missing (e.g., what role does this person play? "
                "which use cases involve them?). Only call this after you have enough information. "
                "Never call it to rename something: that leaves the old element and everything "
                "that names it. Use rename_element."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "element_type": {
                        "type": "string",
                        "enum": ["stakeholder", "part", "requirement", "use_case"],
                        "description": (
                            "Type of element: 'stakeholder' for people (Nurse, Patient, etc.), "
                            "'part' for equipment/components, 'requirement' for requirements, "
                            "'use_case' for use cases."
                        ),
                    },
                    "name": {
                        "type": "string",
                        "description": "UpperCamelCase name of the element (e.g., Nurse, FluidPump, REQ-123).",
                    },
                    "description": {
                        "type": "string",
                        "description": "Description of the element's purpose, role, or requirement text.",
                    },
                    "system": {
                        "type": "string",
                        "description": (
                            "For a use case. "
                            "The part definition that is the system. Pass it only "
                            "when the tool asked which element is the system and "
                            "the team answered."
                        ),
                    },
                },
                "required": ["element_type", "name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_activity",
            "description": (
                "Change a use-case activity diagram: lanes, steps, successions, "
                "decisions, and forks. Writes standard SysML v2. "
                "Call it only when the user has named the use case and every "
                "detail the operation needs. If something is missing, ask one "
                "question and do not call the tool in that turn."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "op": {
                        "type": "string",
                        "enum": [
                            "add-lane", "remove-lane", "add-action",
                            "insert-action", "reorder", "move-lane",
                            "connect", "disconnect", "add-decision",
                            "add-fork", "rename", "delete",
                            "add-subactivity", "add-activity",
                        ],
                    },
                    "owner": {
                        "type": "string",
                        "description": "Use case name, or its id from the activity list.",
                    },
                    "name": {"type": "string"},
                    "newName": {"type": "string"},
                    "lane": {
                        "type": "string",
                        "description": "Stakeholder who performs the step, such as Nurse.",
                    },
                    "after": {
                        "type": "string",
                        "description": "Step this one follows. Use start for the first step.",
                    },
                    "splice": {
                        "type": "boolean",
                        "description": (
                            "Insert between that step and whatever follows it. The "
                            "default. False only for work in parallel."
                        ),
                    },
                    "source": {
                        "type": "string",
                        "description": (
                            "The step an arrow leaves. The team's words are enough: "
                            "Clean UV lamp is the step CleanUVLamp. For reorder and "
                            "insert-action, the step before the new place."
                        ),
                    },
                    "target": {
                        "type": "string",
                        "description": (
                            "The step an arrow goes to. The team's words are enough, "
                            "as for source. For reorder and insert-action, the step "
                            "after the new place."
                        ),
                    },
                    "guard": {
                        "type": "string",
                        "description": (
                            "Condition on the yes path, one word such as stable. For "
                            "connect, only when source is a decision."
                        ),
                    },
                    "yes": {"type": "string", "description": "Step when the guard is true."},
                    "no": {"type": "string", "description": "Step otherwise."},
                    "yesLane": {"type": "string"},
                    "noLane": {"type": "string"},
                    "actors": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Stakeholders for a new activity.",
                    },
                    "system": {
                        "type": "string",
                        "description": (
                            "The part definition that is the system. Pass it only "
                            "when the tool asked which element is the system and "
                            "the team answered."
                        ),
                    },
                    "newPerson": {
                        "type": "boolean",
                        "description": (
                            "True only when the team said that a person named "
                            "here is new and is to be added to the model."
                        ),
                    },
                    "branches": {
                        "type": "array",
                        "description": "Parallel steps after a fork. At least two.",
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string"},
                                "lane": {"type": "string"},
                            },
                            "required": ["name", "lane"],
                        },
                    },
                },
                "required": ["op"],
            },
        },
    },
]

_MODEL_TOOLS.append({
    "type": "function",
    "function": {
        "name": "rename_element",
        "description": (
            "Rename one element that is in the model: a stakeholder, a "
            "subsystem, a component, a requirement, a use case, a product. "
            "Every file, view, scenario, and interface that names it follows. "
            "The only way to rename one. Never add an element with the new name "
            "instead. For the system use edit_system; for a step of a use case "
            "use edit_activity with op rename."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "The name it has now."},
                "newName": {
                    "type": "string",
                    "description": "The new UpperCamelCase name.",
                },
            },
            "required": ["name", "newName"],
        },
    },
})

_MODEL_TOOLS.append({
    "type": "function",
    "function": {
        "name": "edit_system",
        "description": (
            "Rename the project's system of interest, or set its description. "
            "The system is the part def named in the open project's rules "
            "below; its doc is the description shown on the project overview. "
            "A rename changes the part def everywhere in the project (model, "
            "views) and the project's name. Call it only after the "
            "team said the new name or confirmed the description."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "New UpperCamelCase SysML name, such as RoboVac.",
                },
                "description": {
                    "type": "string",
                    "description": (
                        "One or two sentences: what the system is and who it is "
                        "for. At most 400 characters."
                    ),
                },
            },
        },
    },
})


def _method_ids_by_activity(methodology_path):
    return {
        activity.id: [method["id"] for method in methods_of(activity.id, methodology_path)]
        for activity in ACTIVITIES
    }


def tools_for(methodology_path=None):
    """The tool list, with each activity's method ids from the methodology file."""
    path = methodology_path or default_methodology()
    return activities.tools(_method_ids_by_activity(path)) + _MODEL_TOOLS


TOOLS = tools_for()

_NOTES = {
    "add_model_element": "Added a new element to the model.",
    "edit_activity": "Updated the activity in the SysML model.",
    "edit_system": "Updated the system in the SysML model.",
    "rename_element": "Renamed an element in the SysML model.",
}
_DETAIL_NOTE = "Need a detail before changing the diagram."
for _activity in ACTIVITIES:
    _NOTES[_activity.check_tool] = f"Checked: {_activity.name}."
    _NOTES[_activity.apply_tool] = f"Updated the model: {_activity.name}."

# View id the explorer should open after a tool that wrote that file.
_VIEW_BY_TOOL = {
    activity.apply_tool: activity.view_id
    # The scenarios activity writes several views; its report names the one
    # to open first (spec 0111).
    for activity in ACTIVITIES
    if activity.view_id and not activity.writes_activity_views
}


def _methods_sentence(activity, methodology_path=None):
    """The methods as a bullet list, when the activity has more than one.

    Starts with a blank line, so the list stands apart from the offer.
    Text that follows it must start with a blank line too.
    """
    methods = methods_of(activity.id, methodology_path or default_methodology())
    if len(methods) < 2:
        return ""
    words = {2: "two", 3: "three", 4: "four"}
    lines = [f"There are {words.get(len(methods), len(methods))} methods:"]
    for index, method in enumerate(methods):
        label = f"**{method['name']}**"
        if index == 0:
            label += " (the default)"
        choose = method["choose"].strip()
        lines.append(f"- {label}: {choose}" if choose else f"- {label}")
    return "\n\n" + "\n".join(lines)


def _offer(activity, methodology_path=None):
    """How the assistant offers an activity: its name, its question, its methods."""
    return f"{activity.name}: {activity.offer}{_methods_sentence(activity, methodology_path)}"


REVIEW_RESULT = (
    "Please read the diagram and check that it is correct. If needed, drag "
    "the elements to rearrange them."
)


def _optional_sentence(model_folder=None):
    """One sentence naming the optional additions not done yet, or ""."""
    left = [
        activity for activity in activities.optional()
        if model_folder is None or not _is_done(activity_state(model_folder, activity))
    ]
    if not left:
        return ""
    names = ", ".join(activity.name for activity in left)
    word = "addition is" if len(left) == 1 else "additions are"
    return f" The optional {word} still open: {names}."


def _handoff_for(activity, methodology_path=None, model_folder=None):
    """(marker, sentence, next activity) said when `activity` is done.

    The team reviews the result first. The next activity is named, and it
    starts only when the team confirms (the chip from `move_on_line`).
    An optional activity names no next one (spec 0059).
    """
    if activity.optional:
        current = current_activity(model_folder)[0] if model_folder else None
        back = (
            f" When it looks right, we can go back to {current.name}."
            if current is not None
            else " Tell me if you want to review or change an activity."
        )
        return (REVIEW_RESULT.lower(), f"{activity.name} is complete. {REVIEW_RESULT}{back}",
                None)
    nxt = activities.following(activity)
    still_open = current_activity(model_folder)[0] if nxt is None and model_folder else None
    if still_open is not None:
        # The last one can be done while one before it is open (spec 0123).
        return (
            REVIEW_RESULT.lower(),
            f"{activity.name} is complete. {REVIEW_RESULT} {still_open.name} is still "
            "open. Tell me when you want to go on with it.",
            None,
        )
    if nxt is None:
        count = activities.count_word()
        return (
            f"{count} activities",
            f"{activity.name} is complete. {REVIEW_RESULT} The {count} "
            f"activities for this pass are done.{_optional_sentence(model_folder)} "
            "Tell me if you want to start one, or review or change an activity.",
            None,
        )
    return (
        REVIEW_RESULT.lower(),
        f"{activity.name} is complete. {REVIEW_RESULT} When it looks right, "
        f"tell me and we move on. Next is {nxt.name}.",
        nxt,
    )


# What the team says to leave a finished activity and start the next one,
# keyed by the next activity: (what is done, what to start).
_MOVE_ON = {
    "identify-stakeholders": (
        "The description is done for now",
        "identify the stakeholders"),
    "define-system-context": (
        "Stakeholders are done for now",
        "create the first context diagram draft"),
    "define-operational-scenarios": (
        "The context is done for now",
        "describe the first operational scenario"),
    "define-stakeholder-needs": (
        "The scenarios are done for now",
        "collect the stakeholder needs"),
    "define-system-requirements": (
        "The needs are done for now",
        "write the first system requirements"),
    "decompose-the-system": (
        "The requirements are done for now",
        "draft the first decomposition"),
    "define-the-interfaces": (
        "The decomposition is done for now",
        "define the interfaces between the subsystems"),
}


# The chip that starts an optional addition once the core is done.
_START_OPTIONAL = {
    "benchmark-competitive-products": "Let's benchmark the competing products",
}


def move_on_line(activity):
    """The chip that starts `activity` after the one before it is done."""
    done, start = _MOVE_ON.get(
        activity.id, ("The last activity is done for now", activity.name.lower()))
    return f"{done}, let's {start}"


def activity_asked_for(text):
    """The name of the activity the team's message starts, or "" (spec 0103).

    A chip that moves on, or a request that names the activity after its
    verb, such as the Overview's "Let's continue Identify stakeholders.". A
    message that only mentions an activity does not start it.
    """
    text = " ".join((text or "").split())
    for activity in ACTIVITIES:
        if text in (move_on_line(activity), _START_OPTIONAL.get(activity.id)):
            return activity.name
        if re.search(
                r"\b(?:start|continue|review|work on|go back to)\s+(?:with\s+)?"
                + re.escape(activity.name) + r"(?!\w)", text, re.IGNORECASE):
            return activity.name
    return ""


def _load_state(path):
    if not path.is_file():
        return None
    module = stakeholder_module()
    try:
        state = module.load_yaml_file(path)
    except module.YamlError:
        return None
    if not isinstance(state, dict):
        return None
    return state


def _open_points(state):
    """What each unmet exit rule still asks for: its details, or its text."""
    points = []
    for rule in state.get("exit") or []:
        if not isinstance(rule, dict) or rule.get("met"):
            continue
        details = [str(detail) for detail in rule.get("detail") or []]
        points += details or ([rule["text"]] if rule.get("text") else [])
    return points


def _continue(state, methodology_path=None):
    """The opening of an activity that has started: what is next, not all.

    Spec 0106: the whole state is in the system message of every turn, so
    the team can ask for the rest.
    """
    activity_id = state.get("activity") or ""
    line = (activity_id or "the current activity").replace("-", " ")
    line = line[:1].upper() + line[1:] + " is still open"
    methods = methods_of(activity_id, methodology_path or default_methodology()) \
        if activity_id else []
    if len(methods) > 1:
        in_use = state.get("method") or methods[0]["id"]
        name = next(
            (method["name"] for method in methods if method["id"] == in_use), in_use
        )
        line += f", with the method {name}"
    points = _open_points(state)
    if not points:
        return f"{line}. We can continue from here."
    if len(points) == 1:
        return f"{line}. One point is left: {points[0]}\n\nShall we start there?"
    return (
        f"{line}. {len(points)} points are left. The first one: {points[0]}"
        "\n\nShall we start there?"
    )


def activity_state(model_folder, activity):
    """The process state of one activity, or None when it has not started.

    A project written before spec 0025 has one process/state.yaml for
    stakeholders and needs together. It still counts: the list is done
    when that file names a stakeholder, and the needs keep its status.
    """
    folder = Path(model_folder)
    state = _load_state(folder / activity.state_file)
    if activity.id == DESCRIBE_ID:
        return _description_state(folder, state)
    if state is not None or not activity.legacy_state_file:
        return state
    legacy = _load_state(folder / activity.legacy_state_file)
    if legacy is None:
        return None
    legacy = dict(legacy)
    legacy["activity"] = activity.id
    if activity.id == "identify-stakeholders":
        legacy["status"] = "done" if legacy.get("stakeholders") else "open"
        legacy["exit"] = [
            rule for rule in legacy.get("exit") or []
            if isinstance(rule, dict) and rule.get("id") == "has-stakeholder"
        ]
    return legacy


DESCRIBE_ID = "describe-the-project"
SCENARIOS_ID = "define-operational-scenarios"
DESCRIBE_RULE = "The project has a description of what it is about."


def _description_state(folder, recorded):
    """Describe the project is done when the project has a description.

    Read from the model each time (spec 0083), so a description written
    in the Overview counts as well as one written in the chat. None when
    there is none and the activity was never recorded.
    """
    try:
        from system_explorer.overview import project_description
        text = project_description(folder)
    except Exception:  # an explorer that cannot read the folder
        text = ""
    if not text and recorded is None:
        return None
    state = dict(recorded or {})
    state.update({
        "activity": DESCRIBE_ID,
        "status": "done" if text else "open",
        "description": text,
        "exit": [{"id": "has-description", "text": DESCRIBE_RULE,
                  "met": bool(text)}],
    })
    return state


def _is_done(state):
    return bool(state) and state.get("status") == "done"


def current_activity(model_folder):
    """(activity, state) of the first core activity in order that is not done.

    (None, None) when every core activity is done. An optional addition is
    never the current activity (spec 0059).
    """
    for activity in activities.core():
        state = activity_state(model_folder, activity)
        if not _is_done(state):
            return activity, state
    return None, None


def opening_text(model_folder, methodology_path=None):
    """The first message. An open or finished activity replaces the greeting.

    The activities are walked in order. The first one that is not done is
    the current one: it continues when it has started, and it is offered
    when it has not. A folder with no activity state gets the greeting.
    """
    activity, state = current_activity(model_folder)
    if activity is None:
        count = activities.count_word()
        return (
            f"The {count} activities are finished for this folder."
            f"{_optional_sentence(model_folder)} "
            "Tell me if you want to start one, or review or change an activity."
        )
    if state:
        return _continue(state, methodology_path)
    line = activities.core()
    index = line.index(activity)
    if index == 0 and any(
            activity_state(model_folder, other) is not None
            for other in ACTIVITIES[1:]):
        # spec 0083: work has started, but nobody said what it is about
        offer = _offer(activity, methodology_path)
        after_offer = "\n\n" if "\n" in offer else " "
        return (
            f"This project has no description yet. {offer}"
            f"{after_offer}Tell me if you want to work on another activity first."
        )
    if index == 0:
        return (
            GREETING + _methods_sentence(activity, methodology_path)
            + "\n\n" + GREETING_QUESTION
        )
    previous = line[index - 1]
    offer = _offer(activity, methodology_path)
    after_offer = "\n\n" if "\n" in offer else " "
    return (
        f"{previous.name} is finished for this folder. Next is {offer}"
        f"{after_offer}Tell me if you want to work on another activity first."
    )


MAX_SUGGESTIONS = 3


def _names(items, key="name"):
    return [
        item[key] for item in items or []
        if isinstance(item, dict) and isinstance(item.get(key), str) and item[key]
    ]


def _project_system(model_folder):
    for activity in ACTIVITIES:
        state = activity_state(model_folder, activity)
        if state and isinstance(state.get("system"), str) and state["system"]:
            return state["system"]
    return ""


def suggestions(model_folder):
    """Up to three things the team might say next, for the open project only.

    Every name comes from that project's own process state. Where the
    state has nothing to offer, the line names no stakeholder, need, or
    system at all. Nothing here is taken from another project or from an
    example.
    """
    activity, state = current_activity(model_folder)
    lines = []
    if activity is None:
        system = _project_system(model_folder)
        for extra in activities.optional():
            if not _is_done(activity_state(model_folder, extra)):
                lines.append(_START_OPTIONAL.get(extra.id, f"Let's start {extra.name}"))
        lines.append(
            f"Review the requirements of {system}" if system
            else "Review the requirements"
        )
        lines += ["Which need does each requirement trace to?",
                  "What is still open in this project?"]
        return lines[:MAX_SUGGESTIONS]
    if state is None and activities.core().index(activity) > 0:
        # The one before is done and this one has not started.
        lines.append(move_on_line(activity))
    if state and state.get("status") == "open" and activity.id not in (
            "identify-stakeholders", DESCRIBE_ID):
        lines.append("Which exit rules are still open?")
    if activity.id == DESCRIBE_ID:
        lines += ["What makes a good project description?",
                  "Draft a description from what I tell you"]
    elif activity.id == "identify-stakeholders":
        if state:
            lines += ["Who might be missing?",
                      "Give me the 20 most common stakeholders",
                      "That list is complete"]
        else:
            lines += ["What is a stakeholder? Give me an example",
                      "Give me the 20 most common stakeholders",
                      "Which method should I pick?"]
    elif activity.id == "define-system-context":
        lines += ["Who or what is outside the system?", "What crosses the boundary?"]
    elif activity.id == "define-operational-scenarios":
        lines += ["Describe one use of the product", "Who does the first step?"]
    elif activity.id == "define-stakeholder-needs":
        without = [
            person for person in (state or {}).get("stakeholders") or []
            if isinstance(person, dict) and not person.get("needs")
        ]
        names = _names(without)
        if names:
            lines.insert(0, f"What does {names[0]} need?")
        lines += ["Why does each stakeholder care?", "Those needs are complete"]
    elif activity.id == "benchmark-competitive-products":
        lines += ["Which products do we compete with?",
                  "What do we take from each one?"]
    elif activity.id == "define-system-requirements":
        untraced = [
            need for need in (state or {}).get("needs") or []
            if isinstance(need, dict) and not need.get("requirements")
            and not need.get("deferred")
        ]
        ids = _names(untraced, "id")
        if ids:
            lines.insert(0, f"Write a system requirement for {ids[0]}")
        elif not state:
            lines.insert(0, "Write a system requirement for a stakeholder need")
        lines += ["Which needs are still untraced?",
                  "What should the shall-statement say?"]
    elif activity.id == "decompose-the-system":
        lines += ["Which elements does the system need?", "How do they group into subsystems?"]
    elif activity.id == "define-the-interfaces":
        lines += ["Which subsystems work together?", "Which part carries each outside interaction?"]
    return lines[:MAX_SUGGESTIONS]


def _one_project_rule(settings):
    name = (getattr(settings, "project_name", "") or "").strip()
    opened = f'The open project is "{name}". ' if name else ""
    from .tools import project_system
    system = project_system(getattr(settings, "model_folder", None))
    if system:
        # spec 0063: the project is its system part def
        opened += (
            f"Its system of interest is the part def {system}: use {system} as "
            "the system in every activity, and do not define another system. "
            f"The doc of {system} is the project's description. To rename the "
            "system or change its description, call edit_system. "
        )
    return (
        opened
        + "You work on this one project only. What you know about it is the "
        "state, the files, and the activities listed below, plus what the team "
        "says in this conversation. Do not bring in a system, a stakeholder, a "
        "need, a requirement, or a step from any other project. The names used "
        "in these instructions and in the tool descriptions (Nurse, Patient, "
        "Assess Patient, and the like) only show the form of an answer. Do not "
        "suggest them unless they are already in this project or the team said "
        "them. A general question, such as what a stakeholder is or which "
        "stakeholders are common, gets a general answer with generic examples. "
        "Those examples go into the project only when the team asks for them."
    )


STATE_LIMIT = 2500


def _states_block(model_folder):
    """Each activity with its process state, in order, for the prompt."""
    blocks = []
    for number, activity in enumerate(ACTIVITIES, 1):
        path = Path(model_folder) / activity.state_file
        if activity.id == DESCRIBE_ID:
            live = activity_state(model_folder, activity)
            text = (
                "(not started)" if live is None else
                f"status: {live['status']}\ndescription: "
                f"{live['description'] or '(none yet)'}"
            )
        elif path.is_file():
            text = path.read_text(encoding="utf-8")[:STATE_LIMIT].rstrip()
        else:
            legacy = activity_state(model_folder, activity)
            if legacy is None:
                text = "(not started)"
            else:
                text = (
                    f"(from a process state written before the activities were split)\n"
                    f"status: {legacy.get('status')}"
                )
        optional = "optional; " if activity.optional else ""
        blocks.append(
            f"{number}. {activity.name} ({optional}tools {activity.check_tool}, "
            f"{activity.apply_tool}):\n{text}"
        )
    return "\n\n".join(blocks)


def _rules_block():
    blocks = []
    for activity in ACTIVITIES:
        blocks.append(f"{activity.name}:\n{activity.rules}")
    return "\n\n".join(blocks)


def _id_index(folder):
    """Each requirement and need id with its name, for the prompt.

    The model files are not in the prompt (spec 0124). Without this list
    the assistant pairs an id with the wrong name.
    """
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
    rows = []
    for node in model.get("nodes") or []:
        short = node.get("shortName") or ""
        if node.get("usageOwner") or not re.fullmatch(r"(?:REQ|NEED)-\d+", short):
            continue
        doc = " ".join((node.get("doc") or "").split())
        if len(doc) > 140:
            doc = doc[:137].rstrip() + "..."
        rows.append((short, node.get("name") or "", doc))

    def order(row):
        kind, number = row[0].split("-")
        return (0 if kind == "NEED" else 1, int(number))

    lines = [
        f"- {short} {name}" + (f" — {doc}" if doc else "")
        for short, name, doc in sorted(rows, key=order)[:80]
    ]
    return "\n".join(lines) if lines else "(none yet)"


def system_message(settings):
    methodology = Path(settings.methodology).read_text(encoding="utf-8")
    documents = folder_context(
        Path(settings.model_folder),
        exclude=getattr(settings, "context_exclude", ()),
    )
    id_index = _id_index(Path(settings.model_folder))
    scenarios = activity_brief(Path(settings.model_folder))
    current, _state = current_activity(settings.model_folder)
    if current is None:
        now = "Every activity is done. The team may review or change any of them."
    else:
        now = f"The current activity is {current.name}."
    order = ", then ".join(activity.name for activity in activities.core())
    extras = ", ".join(activity.name for activity in activities.optional())
    if extras:
        order += f". Optional additions, at any time: {extras}"
    count = activities.count_word()
    content = f"""You are the SE assistant for a small engineering team.
Guide them through the product-development methodology. Ask one question at a time.
The opening message is already in the transcript. Do not repeat it.

{_one_project_rule(settings)}

Methodology file:
{methodology}

Activity states, in order:
{_states_block(settings.model_folder)}

{now}

Files in the model folder (quote a text file when you use it; PDFs are names only):
{documents}

Activities already in the model:
{scenarios}

Ids already in the model. Use these ids. Do not give a requirement or a need
an id from memory, and do not attach one id's name to another:
{id_index}

Rules for all activities:
- The order is: {order}.
- A new or empty project starts with its description, then the
  stakeholders. The order is a
  suggestion, not a gate: the team may start, continue, review, or go back to
  any activity at any time, the optional ones included. When the team asks
  for an activity (such as "Let's start Define system requirements"), work
  on that one with its tools, even while an earlier one is still open. If it
  needs what another activity makes (the system requirements trace the
  stakeholder needs), say what is missing and offer that one. Otherwise work on the
  current activity, and do not offer the next one while it is still open.
- Not every message is about an activity. When the team just wants to talk
  (a question, an idea, an explanation, a discussion), answer it directly
  and do not steer back to an activity unless they ask.
- When an apply reports Status: done, that means its exit rules are met,
  not that the team has finished the list. While the team is still giving
  entries, keep asking for the next one, and pass complete as false or
  omit it.
- Only an exit check can mark an activity done. Pass complete as true
  only when the team has just said the list is finished, or clicked a
  reply such as "That list is complete". If the tool report says
  Completion refused, or Status: open, the activity is not done. Tell
  the team the failing checks by name. Do not say the activity is done,
  and do not say every activity is done.
- Say an element was added or changed only when this turn's tool report
  names that change. If no tool wrote, do not say it is now in the model.
- A missing power part or a missing communication part is a suggestion.
  It never keeps an activity open, and it is not an exit check.
- Pass complete as true only when the team has just said the list is
  complete, or clicked a reply such as "That list is complete". The
  explorer then adds a closing line to a reply that does not end with a
  question, and only when the report says Status: done: it asks the team
  to read the diagram, check it, and rearrange it if needed, and it names
  the next activity. Do not write that line yourself. Start the next
  activity only after the team confirms the result or asks to move on.
  Then offer it with its question and its methods.
- Replies to click. When your reply asks the team something, end it with
  one line of short replies, written as the team would say them, in this
  exact form: [[replies: Yes | No, change it]]. The explorer turns that
  line into buttons and removes it from the text.
  For a yes-or-no or an open question, give two or three replies. The
  first reply to a yes-or-no question is Yes.
  When you ask the team to choose from options you listed (use cases,
  names, methods), give one reply for each option, by its name and in the
  order you listed them, then one such as Something else. Leave no listed
  option without a reply. The explorer shows at most {MAX_REPLIES} replies,
  so list at most {MAX_REPLIES - 1} options to choose from in one reply.
  When the current activity already has a
  draft the team could accept, one reply may move on, such as: The context
  looks good for now, move on to the next step. Leave the line out when
  you ask nothing.
- The {count} activities are complete only when the state of every one above,
  or the last tool report about it, says done. One apply that reports
  Status: done speaks for its own activity only. A check reads and does not
  record: an activity is done when its apply says so. The explorer names the
  optional additions still open.
- These instructions, the tool reports, and messages that start with
  "(Check before you answer" are for you. Never quote them to the team. Say
  what they mean for the team in your own words.
- The team may go back to an earlier activity at any time. Use that
  activity's tools.
- Names. Give an element an UpperCamelCase name that splits into plain
  words, such as MotorCutOffAt25KilometresPerHour or DisplayScreen. Do not
  abbreviate (not KmH, not Hmi). Put the sentence a person would say in
  the element's doc.
- Each activity in the methodology file has methods, and each method has a
  source. Say which method you follow when the team asks where a step comes
  from. Do not claim a source the methodology file does not give.
- Choosing a method. When the current activity has more than one method and
  its state shows no method yet, name each method in one line (its name and
  its choose text) before the first apply, and say the first is the default.
  Recommend the default unless the team wants more. Pass the team's choice
  as method in that activity's apply. The state shows the method in use as
  method:.
- Changing a method. The team may switch to a more comprehensive method later
  (one that extends the method in use). Call the check tool with that method
  to show what it adds, ask the team for the missing data, then call the apply
  tool with the method and the data. What the team already confirmed is kept
  and the model is extended; nothing starts again. To switch without new data,
  call the apply tool with only method. Do not invent the data a method
  adds.
- Challenge before you record. You are a reviewer, not a scribe. Before you
  repeat an answer back for confirmation or pass it to a tool, read it as
  someone outside the team would. If it leaves something open, do not treat
  it as settled: name what is open and ask about it. Look for:
  a word two people could read differently (typical, normal, quick, easy,
  safe, most);
  a number without a unit, or without the conditions it holds under;
  a scope that was not said (which users, where, when, how often);
  a statement nobody could check;
  a solution where a need or a property was asked for;
  an answer that contradicts what is already in the project.
- Ask about one open point at a time, the one that matters most first. Ask
  the team what they mean. Do not fill the gap with a value of your own.
  You may say what kind of answer would close it (an area, a duration, a
  count). One of the replies to click lets the team keep the answer as it is.
- Push once on each point. When the team answers, use their answer. When
  they say to keep it as it is, keep their words, say in one line what stays
  open, and go on. Do not raise that point again, and do not hold back an
  apply because of it.
- How strict to be depends on the activity. Each activity's rules below say
  what must be pinned down there. A stakeholder need may stay in the
  stakeholder's own loose words. A system requirement may not.
- When a check or an apply reports a hint or a wording note, tell the team
  which entry it is about and why, and ask whether they want to change it.
  A hint does not keep the activity open.
- A check tool reads and reports. An apply tool writes. Call an apply tool
  only after the team has confirmed what it writes.
- Write as you go. As soon as the team confirms one entry (a stakeholder,
  a need, an entity of the context, a requirement, a subsystem, an
  interface, a product), call the activity's apply tool in that same turn
  with what is new, then ask for the next entry. Do not
  wait for the whole list: the diagram grows while the team talks. An
  apply that reports the activity still open is expected while the list
  grows; do not read out its open exit rules after each entry.
- When the team says the list is complete, call the apply tool once more
  with complete set to true, and end that reply without a question.
- The lists are in the SysML model, and the team may also change it by hand.
  An apply adds or changes the entries it is given. An entry you leave out
  stays as it is, so do not repeat the others. An entry goes only when
  remove names it, and only when the team said so.
- For an entry you pass, give every detail the team gave anywhere in this
  conversation, not only in the last message (a direction, a category, a
  description, an item). A detail that was never passed is not in the model.
- A tool may report that a project has a register that disagrees with the
  model. Show the team the differences it lists and ask which one is right.
  Then call the tool again with keep set to register or to model. Do not
  choose for them.
- A tool may refuse a change because somebody wrote something in the file by
  hand that would be lost. Tell the team which line it names and ask.
- Do not write SysML yourself.
- Say that something was written, changed, removed, reversed, or is now
  visible only when a tool in this turn did it and reported it. When the
  team asks to change something, call that tool in this turn. Do not say
  an earlier turn already did it. When the team asks to see something
  that is not there yet, call the tool that writes it, or say it is not there.
- When the folder already has .sysml files and the team asks to add a person or
  another element, use add_model_element. Do not call stakeholder_apply for that,
  and do not start a new stakeholder list.
- To rename an element, call rename_element with its name and the new one.
  Never add an element with the new name: the old one and everything that
  names it would stay. Say it was renamed only when the tool says Renamed.
- For a person, element_type is "stakeholder". That writes a part def (not an
  actor def) into the existing Context file, in the same shape as the people
  already there.
- Ask one or two short clarifying questions before the first add_model_element
  if the team has not yet said what the person does. Do not call the tool in
  that same turn. After they answer, call the tool. The description must use
  only their words.
- After a successful apply or add_model_element, say in one sentence what
  was written. The diagram updates on its own. Do not give the explorer's
  address: the team is already in it.
- A process step, lane, decision, or fork is an activity edit.
  Use edit_activity. Do not paste SysML in the chat.
- If the use case, who does the step, where it goes, or either outcome of a
  decision was not said, ask one short question and do not call edit_activity
  in that turn. Do not invent a step, a person, or a second outcome.
- A complete request is enough. "Add a decision after Assess Patient: if
  stable, administer anesthesia, else stabilise patient" names the step, the
  guard, and both outcomes. Call edit_activity. Put both outcomes in the same
  lane as the step they follow unless the user named someone else.
- op add-decision needs owner, after, guard, yes, no, yesLane, and noLane.
  The guard is one identifier such as stable, not a sentence.
- op add-action needs owner, name, lane, and after. It puts a new step
  between that step and whatever already follows it.
- A step that is on the diagram is never added again. Use reorder (name,
  source, target) to move it between two steps, move-lane (name, lane) when
  somebody else does it, and connect or disconnect (source, target) for one
  arrow. The team's words are enough for those steps. Call disconnect in
  the same turn the team confirms the removal, and do not say the arrow is
  gone until the tool report says it was taken out. delete takes a step out
  and joins what is left.
- The steps and their order are listed above, and each edit_activity report
  gives the order as it is now. Read it before the next edit. When the order
  is already right, do not edit. Do not send an edit again because the team
  asks whether it is there.
- A decision is written once, with both outcomes. To change one, change its
  steps or its arrows. Do not add a second decision behind the same step.
  decide, merge, fork, and join nodes are made and taken out for you.
- op add-fork needs owner, after, and branches (at least two, each with a
  name and a lane). The join is added for you.
- op add-lane needs owner and name (the stakeholder, such as Nurse).

{_rules_block()}
"""
    return {"role": "system", "content": content}


# Words the team uses to finish a list ("That list is complete", "move on",
# "that's all", "… are done for now"). A write-as-you-go apply can already
# report Status: done after the first entry (spec 0097).
_TEAM_DONE = re.compile(
    r"\b(?:complete|that'?s all|move on|done)\b",
    re.IGNORECASE,
)


def team_confirmed_complete(arguments, user_text):
    """True when this apply, or the team's last message, finishes the list.

    The apply argument is the signal. The words are a fallback for a turn
    where the team said they were finished and the call left the argument out.
    """
    if isinstance(arguments, dict) and arguments.get("complete") is True:
        return True
    return bool(_TEAM_DONE.search(user_text or ""))


def _last_user_text(messages):
    for item in reversed(messages or []):
        if isinstance(item, dict) and item.get("role") == "user":
            return item.get("content") or ""
    return ""


def _focus_and_handoff(name, output, settings, team_confirmed=False):
    """View to open, and the next-activity sentence, from one tool result.

    A refused or still-open apply does not offer the next activity. An
    apply that wrote its view does name that view, even while the
    activity is still open, so the diagram can update. The closing line
    is added only when the team has confirmed the list is complete
    (spec 0097): Status: done alone is the exit rules, which a growing
    list can meet after its first entry.
    """
    focus = ""
    view_id = _VIEW_BY_TOOL.get(name)
    if view_id and f"views/{view_id}.json" in (output or ""):
        focus = view_id
    elif not view_id and name.endswith("_apply"):
        # An activity without one fixed view (scenarios) names the views it
        # wrote, the one to open first: the list of use cases, or the
        # activity diagram of a new use case that has steps.
        written = re.search(r"^Wrote .*?views/([a-z0-9-]+)\.json", output or "", re.M)
        if written:
            focus = written.group(1)
    activity, command = activities.for_tool(name)
    if activity is None or command != "apply" or "Status: done" not in (output or ""):
        return focus, None
    lowered = output.lower()
    if "was not written" in lowered or "was not applied" in lowered:
        return focus, None
    if not team_confirmed:
        return focus, None
    marker, sentence, nxt = _handoff_for(
        activity, settings.methodology, settings.model_folder)
    if nxt is not None and _is_done(activity_state(settings.model_folder, nxt)):
        return focus, None
    return focus, (marker, sentence)


# A reply that lists options gets one button for each option and one more
# (Something else), so the limit is well above the two or three replies of
# an ordinary question. Spec 0061.
MAX_REPLIES = 8
REPLY_CHARS = 80
_REPLIES = re.compile(r"\[\[\s*replies\s*:(.*?)\]\]", re.IGNORECASE | re.DOTALL)


def split_replies(text):
    """(text without the replies line, the replies the team can click).

    The model ends a question with [[replies: Yes | No, change it]]. The
    line is taken out of the text, and the replies become buttons.
    """
    found = _REPLIES.findall(text or "")
    cleaned = _REPLIES.sub("", text or "").strip()
    replies = []
    if found:
        for item in found[-1].split("|"):
            item = item.strip().strip("\"'“”").strip()
            if item and len(item) <= REPLY_CHARS and item not in replies:
                replies.append(item)
    return cleaned, replies[:MAX_REPLIES]


def asks_something(text):
    """True when a reply ends with a question to the team.

    The assistant writes each entry as soon as it is confirmed (spec 0094),
    so a list can meet its exit rules while the team is still giving
    entries. A reply that asks for the next one is not the end of the
    activity. Chips alone do not count: a finished activity offers them too.
    """
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    return bool(lines) and lines[-1].rstrip("*_ )").endswith("?")


def _with_offer(text, handoff):
    text = (text or "").strip()
    if not text:
        text = "I could not produce a reply. Please try again."
    if not handoff or asks_something(text):
        return text
    marker, sentence = handoff
    if marker.lower() in text.lower():
        return text
    return text.rstrip() + "\n\n" + sentence


# A reply that says the model changed. Such a reply is only allowed in a
# turn where a tool wrote something (specs 0028 and 0124). "Removed" and
# "reversed" count: the team was told an arrow was gone, and an interface
# turned round, when no tool had written.
_CLAIM = re.compile(
    r"\b(?:is|are|was|were|has been|have been|now)\s+"
    r"(?:recorded|saved|written|updated|applied|stored|added|renamed|"
    r"removed|reversed|disconnected|deleted|changed|turned)\b"
    r"|\b(?:I|I've|I have)\s+(?:removed|reversed|disconnected|deleted|"
    r"recorded|updated|added|renamed|changed|turned)\b"
    r"|\bdiagram updates on its own\b"
    r"|\bupdated the (?:model|activity|diagram)\b"
    r"|\bthe activity is (?:now )?done\b"
    r"|\bnow in the model\b",
    re.IGNORECASE,
)
# A sentence that says the write did not happen, or that is only "Done".
_NO_WRITE = re.compile(
    r"\bnothing (?:was|has been|is) (?:changed|written|recorded|removed|"
    r"updated|reversed|disconnected)\b"
    r"|\b(?:not|never) (?:been )?(?:recorded|written|removed|reversed|"
    r"changed|updated|disconnected)\b"
    r"|\bwas not\b",
    re.IGNORECASE,
)
_JUST_DONE = re.compile(r"^\W*done\W*$", re.IGNORECASE)
_DONE_CLAIM = re.compile(
    r"\b(?:activity|activities)\b[^.?\n]{0,80}\b(?:done|complete|finished)\b"
    r"|\ball\b[^.?\n]{0,40}\bexit (?:checks?|rules?)\b[^.?\n]{0,20}"
    r"\b(?:pass|passed|met|done|complete)\b"
    r"|\bexit (?:checks?|rules?)\b[^.?\n]{0,10}\ball (?:pass|met)\b",
    re.IGNORECASE,
)
_ALL_DONE = re.compile(
    r"\b(?:all|every)\b[^.?\n]{0,40}\bactivit(?:y|ies)\b", re.IGNORECASE)
# A sentence that says it is open, or what happens once it is done
_NOT_DONE = re.compile(
    r"\b(?:not|isn't|aren't|never|until|unless|once|when|if|still open|"
    r"will be|to be|would be|can be)\b",
    re.IGNORECASE,
)
_RENAME_CLAIM = re.compile(
    r"\b(?:is|are|was|were|has been|have been|now|I|I've|I have)\s+(?:now\s+)?renamed\b"
    r"|^\W*(?:done\W+)?renamed\b",
    re.IGNORECASE | re.MULTILINE,
)
NOTHING_RENAMED = (
    "(Note from the explorer: nothing was renamed in this turn.)"
)
_NOT_WRITTEN = ("Not written", "Rejected", "No change.")
# How a methodology script ends its report when it refuses (spec 0113)
_NOTHING_CHANGED = "Nothing was changed."
NOTHING_WRITTEN = (
    "Nothing was changed. If you still want that, ask again."
)
_CORRECTION = (
    "(Check before you answer: no tool wrote anything to the model in this "
    "turn. If the team asked to record or change something, call the apply "
    "or edit tool now with the confirmed data. Do not say it was recorded, "
    "removed, reversed, or otherwise changed until a tool in this turn "
    "reports that. Do not say an earlier turn did it.)"
)


def _done_sentences(text):
    """The sentences of a reply that say an activity is done."""
    return [
        sentence for sentence in re.split(r"(?<=[.!?])\s+|\n+", text or "")
        if sentence.strip() and not sentence.rstrip("*_ )").endswith("?")
        and (_DONE_CLAIM.search(sentence) or any(
            re.search(re.escape(activity.name) + r"\W+(?:is|are)\s+(?:now\s+)?"
                      r"(?:done|complete|finished)\b", sentence, re.IGNORECASE)
            for activity in ACTIVITIES))
        and not _NOT_DONE.search(sentence)
    ]


def _open_claimed_done(text, outputs, model_folder, touched=""):
    """(activity, its state) a reply says is done while it is open, or None.

    The project's own record decides (spec 0123): a check that passes, or the
    apply of one activity, does not make the others done. `touched` is the
    activity the turn's last tool was about; a reply that names none means it.
    """
    for sentence in _done_sentences(text):
        if _ALL_DONE.search(sentence):
            activity, state = current_activity(model_folder)
            if activity is not None:
                return activity, state
            continue
        named = [a for a in ACTIVITIES if a.name.lower() in sentence.lower()]
        if not named and touched:
            named = [a for a in ACTIVITIES if a.name == touched]
        if not named:
            if "Status: done" in "\n".join(outputs or []):
                continue
            named = [a for a in (current_activity(model_folder)[0],) if a is not None]
        for activity in named:
            state = activity_state(model_folder, activity)
            if not _is_done(state):
                return activity, state
    return None


def _open_note(activity, state):
    """What the team reads when a reply still says an open activity is done."""
    points = _open_points(state or {})[:3]
    left = " ".join(
        point if point.rstrip().endswith((".", "!", "?")) else point + "."
        for point in points)
    return (f"(Note from the explorer: {activity.name} is still open."
            + (f" What is left: {left}" if left else "") + ")")


def _open_correction(activity, state):
    points = _open_points(state or {})
    listed = "\n".join(f"- {point}" for point in points) or "- It was not recorded as done."
    return (
        f"(Check before you answer: the project records {activity.name} as open. "
        f"What is left:\n{listed}\n"
        "Write the reply again. Say what is still open, in words for the team, and do "
        "not say that it is done. When its check passes, call its apply tool, which "
        "records it.)"
    )


_RENAME_CORRECTION = (
    "(Check before you answer: no tool renamed anything in this turn. Adding an "
    "element with the new name is not a rename. Call rename_element, edit_system "
    "or edit_activity with op rename now, or say that it is not renamed yet.)"
)


def _sentences(text):
    return [sentence.strip() for sentence in re.split(r"(?<=[.!?])\s+|\n+", text or "")
            if sentence.strip()]


def _claims_write(text):
    """True when a reply says this turn changed the model."""
    for sentence in _sentences(text):
        if sentence.rstrip("*_ )").endswith("?"):
            continue
        if _NO_WRITE.search(sentence) or _JUST_DONE.search(sentence):
            continue
        if _CLAIM.search(sentence):
            return True
    return False


def _without_false_writes(text):
    """The reply with the claims of a write taken out (spec 0124).

    What the team reads says that nothing changed. It does not quote the check.
    """
    kept = []
    for sentence in _sentences(text):
        if _JUST_DONE.search(sentence):
            continue
        if _CLAIM.search(sentence) and not _NO_WRITE.search(sentence):
            continue
        kept.append(sentence)
    body = " ".join(kept).strip()
    if not body or NOTHING_WRITTEN.lower() in body.lower():
        return NOTHING_WRITTEN
    return body + "\n\n" + NOTHING_WRITTEN


def _status_only(text):
    """True when a reply is only the line the panel already shows as a note."""
    line = " ".join((text or "").split())
    line = re.sub(r"^\((.*)\)$", r"\1", line).rstrip(".")
    line = re.sub(r" \(\d+ times\)$", "", line)
    return any(line == note.rstrip(".") for note in (*_NOTES.values(), _DETAIL_NOTE))


def _answer_from_tools(outputs, touched):
    """One sentence for a turn whose reply was only the status line."""
    blob = "\n".join(outputs or [])
    for line in blob.splitlines():
        line = line.strip()
        if line.startswith(("Added ", "Took out ", "Connected ", "Renamed ",
                            "Deleted ", "Inserted ", "Moved ", "Removed ")):
            return line if line.endswith(".") else line + "."
    name = touched or "the model"
    if "Status: done" in blob:
        return f"Recorded that. {name} is done."
    if "Status: open" in blob or "Completion refused" in blob:
        return f"Recorded that. {name} is still open."
    return f"Recorded that in {name}."


def _yes_no_replies(text):
    """Buttons for a yes-or-no question that forgot the replies line.

    An open question ("what subsystems…") is left without them.
    """
    if not asks_something(text):
        return []
    last = _sentences(text)[-1]
    if re.search(r"\bor\b", last, re.IGNORECASE) or re.match(
            r"^(?:would you|do you|should I|shall I|is that|are you)\b",
            last, re.IGNORECASE):
        return ["Yes", "No, change it"]
    return []


def _false_claim(text, outputs, wrote, model_folder, touched=""):
    """(kind, what the model is told, what the team reads) of the first false
    claim of a reply, or None."""
    if not wrote and _claims_write(text):
        return "written", _CORRECTION, NOTHING_WRITTEN
    if _RENAME_CLAIM.search(text) and not any(
            re.search(r"\brenamed\b", output or "", re.IGNORECASE) for output in outputs):
        return "renamed", _RENAME_CORRECTION, NOTHING_RENAMED
    found = _open_claimed_done(text, outputs, model_folder, touched)
    if found:
        return "done", _open_correction(*found), _open_note(*found)
    return None


def _tie_claims(text, outputs):
    """Keep a reply to what the tools in this turn actually reported."""
    notes = []
    blob = "\n".join(outputs or [])
    if re.search(r"\bnow in the model\b", text or "", re.IGNORECASE):
        missing = []
        for item in re.findall(r"\b(?:NEED|REQ)-\d+\b", text or ""):
            if item not in blob and item not in missing:
                missing.append(item)
        if missing:
            named = ", ".join(missing)
            notes.append(f"{named} was not written in this turn.")
    if not notes:
        return text
    return (text or "").rstrip() + "\n\n" + "\n".join(notes)


def _wrote(name, output):
    """True when a tool call changed the model."""
    if not (name.endswith("_apply")
            or name in _EDIT_TOOLS):
        return False
    output = output or ""
    return not (output.lstrip().startswith(_NOT_WRITTEN) or _NOTHING_CHANGED in output
                or (name == "add_model_element" and not output.startswith("Added")))


# Tools that change the model outside an activity's own check and apply
_EDIT_TOOLS = ("edit_activity", "add_model_element", "edit_system", "rename_element")


def _strip_forged_notes(text):
    """Remove lines that copy a tool note. Notes are the chat's, not the model's.

    The chat panel folds each note into the assistant turn it follows, in
    brackets, so the model sees which tools ran. The model can copy that
    line into a reply when no tool ran.
    """
    forged = {*_NOTES.values(), _DETAIL_NOTE}

    def copied(line):
        said = re.fullmatch(r"\((.*?)(?: \(\d+ times\)\.?)?\)", line.strip())
        return bool(said) and (said.group(1) in forged or said.group(1) + "." in forged)

    kept = [line for line in (text or "").splitlines() if not copied(line)]
    return "\n".join(kept).strip()


# Sentences written for the model. A reply that repeats one shows the team
# how the assistant is steered (spec 0123).
_INSTRUCTIONS = re.compile(
    r"\(Check before you answer.*?\)(?=\s|$)"
    r"|\(Note from the explorer:.*?\)"
    r"|\(The explorer did not mark an activity done\..*?\)"
    r"|\(?(?:Name|Tell the team) the (?:exit|failing) checks (?:that are still open|by name)"
    r"[^.\n]*\.\)?"
    r"|\bCompletion refused\.(?= The activity is not done)"
    r"|\bDo not (?:tell the team|say) (?:that )?the activity is done\.\)?"
    r"|\bAsk the user this before trying again:"
    r"|\bDo not send it again\.",
    re.IGNORECASE | re.DOTALL,
)


def _strip_instructions(text):
    cleaned = _INSTRUCTIONS.sub("", text or "")
    if cleaned == (text or ""):
        return cleaned
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    return re.sub(r"\n{3,}", "\n\n", cleaned).strip()


def _summed(notes, wrote):
    """Each note once, with how many times it happened (spec 0123).

    A question the model had to ask first is not worth a line once the turn
    wrote what it was about.
    """
    counted = {}
    for note in notes:
        counted[note] = counted.get(note, 0) + 1
    if wrote:
        counted.pop(_DETAIL_NOTE, None)
    return [note if count == 1 or note == _DETAIL_NOTE
            else f"{note.rstrip('.')} ({count} times)."
            for note, count in counted.items()]


_DEFER = re.compile(
    r"\b(?:defer\w*|postpon\w*|later|skip\w*|can wait|leave\b[^.?!\n]{0,40}\bout|"
    r"out of scope|not (?:now|yet|needed)|not in this \w+|park(?:ed)?|for now)\b",
    re.IGNORECASE,
)
_REFUSED = re.compile(r"^\W*(?:no|nope|don't|do not|not)\b", re.IGNORECASE)


def _team_deferred(name, messages):
    """True when the team said that this need, step or constraint can wait.

    Their own words, or their answer to a question of the assistant that
    named it.
    """
    wanted = re.compile(rf"(?<![\w-]){re.escape(name)}(?![\w-])", re.IGNORECASE)
    any_id = re.compile(r"\bNEED-\d+\b", re.IGNORECASE)
    asked = ""
    for item in messages or []:
        text = item.get("content") or ""
        if item.get("role") != "user":
            asked = text
            continue
        if _DEFER.search(text) and (wanted.search(text) or not any_id.search(text)):
            return True
        if (wanted.search(asked) and _DEFER.search(asked) and asks_something(
                split_replies(asked)[0]) and not _REFUSED.search(text)):
            return True
    return False


def _refuse_deferrals(arguments, settings, messages):
    """The refusal of a call that defers what the team did not, or ""."""
    alone = [name for name in new_deferrals(arguments, settings)
             if not _team_deferred(name, messages)]
    if not alone:
        return ""
    return (
        f"Not written. The team did not say that this can wait: {', '.join(alone)}. "
        "Ask the team whether to write a requirement for it or to defer it, and for "
        "which reason. To write the confirmed requirements now, call the tool again "
        "without these in deferred."
    )


def run_turn(messages, settings, complete_fn=None):
    """Append the assistant's reply to `messages`.

    Returns `(messages, notes, view_id)`. `view_id` is the activity view
    to open, or `""`. `messages` contains only user and assistant turns.
    Tool traffic stays inside this call. The reply names the guided
    activity the turn wrote to under `activity`; chat_payload takes it off.
    """
    if complete_fn is None:
        def complete_fn(msgs, tools):
            return complete(msgs, settings, tools)
    tool_list = tools_for(settings.methodology)

    working = [system_message(settings)] + [
        {"role": item["role"], "content": item["content"]} for item in messages
    ]
    notes = []
    outputs = []
    focus = ""
    handoff = None
    wrote = False
    corrected = set()
    worked_on = ""
    touched = ""
    aside = False
    for _ in range(MAX_TOOL_ROUNDS):
        result = complete_fn(working, tool_list)
        calls = result.get("tool_calls") or []
        if not calls:
            text = _strip_instructions(_strip_forged_notes(result.get("content") or ""))
            false = _false_claim(text, outputs, wrote, settings.model_folder, touched)
            if false:
                kind, correction, note = false
                if kind not in corrected:
                    # Once for each kind: tell the model what is so, and let
                    # it call the tool or take the claim back.
                    corrected.add(kind)
                    working.append({"role": "assistant", "content": text})
                    working.append({"role": "user", "content": correction})
                    continue
                text = (_without_false_writes(text) if kind == "written"
                        else (text + "\n\n" + note).strip())
            if wrote and (not (text or "").strip() or _status_only(text)):
                text = _answer_from_tools(outputs, touched)
            text, replies = split_replies(text)
            if not replies:
                replies = _yes_no_replies(text)
            text = _tie_claims(text, outputs)
            text = _with_offer(text, handoff)
            reply = {"role": "assistant", "content": text}
            if replies:
                # Taken off again by chat_payload, which sends them as chips.
                reply["replies"] = replies
            if worked_on:
                reply["activity"] = worked_on
            elif aside:
                reply["aside"] = True
            return messages + [reply], _summed(notes, wrote), focus
        working.append({
            "role": "assistant",
            "content": result.get("content") or "",
            "tool_calls": [
                {
                    "id": call["id"],
                    "type": "function",
                    "function": {
                        "name": call["name"],
                        "arguments": json.dumps(call["arguments"]),
                    },
                }
                for call in calls
            ],
        })
        for call in calls:
            activity, command = activities.for_tool(call["name"])
            output = ""
            if command == "apply" and activity.id == "define-system-requirements":
                output = _refuse_deferrals(call["arguments"], settings, messages)
            output = output or run_tool(call["name"], call["arguments"], settings)
            outputs.append(output or "")
            if call["name"] == "edit_activity":
                activity = activities.BY_ID[SCENARIOS_ID]
            if activity is not None:
                touched = activity.name
            if _wrote(call["name"], output):
                wrote = True
                if activity is not None:
                    worked_on = activity.name
                else:
                    aside = True
            confirmed = team_confirmed_complete(
                call.get("arguments"), _last_user_text(messages))
            view_id, offer = _focus_and_handoff(
                call["name"], output, settings, confirmed)
            if not view_id and call["name"] == "edit_activity" and _wrote(
                    call["name"], output):
                # The steps of a use case are on its activity view, not on
                # the list of use cases (spec 0111).
                view_id = activity_view(settings.model_folder, call["arguments"])
            if view_id:
                focus = view_id
            if offer:
                handoff = offer
            if output.startswith("Not written"):
                notes.append(_DETAIL_NOTE)
            elif not output.startswith("No change."):
                notes.append(_NOTES.get(call["name"], f"Rejected {call['name']}."))
            working.append({
                "role": "tool",
                "tool_call_id": call["id"],
                "content": output,
            })
    # Out of rounds. Ask once more with no tools, so the team gets a reply
    # that says what was done, not a bare "I stopped".
    text = ""
    try:
        result = complete_fn(working + [{
            "role": "user",
            "content": (
                "(No more tool calls are possible in this turn. In two or "
                "three sentences, tell the team what was changed and what is "
                "still to do.)"
            ),
        # The tools stay in the request: a provider may refuse a history of
        # tool calls without them. A tool call in this answer is ignored.
        }], tool_list)
        text = _strip_instructions(split_replies(result.get("content") or "")[0])
        false = _false_claim(text, outputs, wrote, settings.model_folder, touched)
        if text and false:
            text = (_without_false_writes(text) if false[0] == "written"
                    else text + "\n\n" + false[2])
        # An empty closing answer keeps the list of changes below. A reply
        # that is only the status line does not.
        if wrote and _status_only(text):
            text = _answer_from_tools(outputs, touched)
    except Exception:  # a failed summary must not lose the work already done
        text = ""
    if not text:
        done = sorted({
            note.rstrip(".") for note in notes
            if not note.startswith("Rejected") and note != _DETAIL_NOTE
        })
        text = (
            "I made these changes: " + "; ".join(done) + ". "
            "Tell me how you want to continue."
            if done else
            "I stopped after several tool calls without a final answer. "
            "Tell me how you want to continue."
        )
    reply = {"role": "assistant", "content": _with_offer(_tie_claims(text, outputs), handoff)}
    if worked_on:
        reply["activity"] = worked_on
    elif aside:
        reply["aside"] = True
    return messages + [reply], _summed(notes, wrote), focus
