"""Methodology agent: the greeting, the system prompt, and the tool loop."""

import json
from pathlib import Path

from .provider import complete
from .tools import activity_brief, folder_context, run_tool, stakeholder_module

GREETING = (
    "Hi, I am your SE assistant. A new project starts with the context diagram. "
    "What is the system called, and what is it for, in one line?"
)

MAX_TOOL_ROUNDS = 4

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "context_check",
            "description": (
                "Read the context register and report which exit rules are "
                "still open. Also prints prompts about power, place, and "
                "maintenance. Those prompts do not mean the activity is open. "
                "Does not write files."
            ),
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "context_apply",
            "description": (
                "Write the confirmed context register and generate the SysML "
                "context diagram plus the Context view. Call this only after "
                "the team has confirmed the list. Omit the arguments to "
                "regenerate from the register already saved in the model folder."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "system": {
                        "type": "string",
                        "description": "UpperCamelCase name of the system of interest.",
                    },
                    "purpose": {
                        "type": "string",
                        "description": "One line on what the system is for.",
                    },
                    "entities": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string"},
                                "kind": {
                                    "type": "string",
                                    "enum": ["person", "system", "environment"],
                                },
                                "interaction": {
                                    "type": "string",
                                    "description": "One short line on what crosses the boundary.",
                                },
                                "direction": {
                                    "type": "string",
                                    "enum": ["in", "out", "both"],
                                },
                            },
                            "required": ["name", "kind", "interaction"],
                        },
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "stakeholder_check",
            "description": (
                "Read the stakeholder register and report which exit rules "
                "are still open. Also reports who might be missing and "
                "need-wording notes; those notes do not mean the activity "
                "is open. Does not write files."
            ),
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "stakeholder_apply",
            "description": (
                "Write the confirmed stakeholder register and generate the "
                "SysML model. Call this only after the team has confirmed "
                "the list. Omit the arguments to regenerate from the register "
                "already saved in the model folder."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "system": {
                        "type": "string",
                        "description": "UpperCamelCase name of the system of interest.",
                    },
                    "stakeholders": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string"},
                                "category": {
                                    "type": "string",
                                    "enum": ["customer", "internal", "regulatory", "other"],
                                    "description": (
                                        "Optional tag. Omit it when the team "
                                        "has not chosen one."
                                    ),
                                },
                                "interacts": {
                                    "type": "boolean",
                                    "description": (
                                        "Optional. True when this stakeholder "
                                        "interacts with the system (an actor; "
                                        "not necessarily human). False when "
                                        "they only have a stake."
                                    ),
                                },
                                "description": {"type": "string"},
                                "needs": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "id": {"type": "string"},
                                            "name": {"type": "string"},
                                            "text": {"type": "string"},
                                        },
                                        "required": ["id", "name", "text"],
                                    },
                                },
                            },
                            "required": ["name", "needs"],
                        },
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "system_requirements_check",
            "description": (
                "Read the system-requirements register and report which exit "
                "rules are still open, plus quality hints. Does not write files. "
                "Hints do not block a later apply."
            ),
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "system_requirements_apply",
            "description": (
                "Write the confirmed system-requirements register and generate "
                "system_requirements.sysml. Call this only after the team has "
                "confirmed the list. Omit the arguments to regenerate from the "
                "register already saved in the model folder."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "system": {
                        "type": "string",
                        "description": "UpperCamelCase name of the system of interest. It is the subject of each requirement.",
                    },
                    "requirements": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "id": {"type": "string", "description": "Short id such as REQ-1."},
                                "name": {"type": "string", "description": "UpperCamelCase name."},
                                "need": {"type": "string", "description": "Need id from user_needs.sysml, such as NEED-1."},
                                "text": {
                                    "type": "string",
                                    "description": "The <system> shall ... One EARS sentence. Singular, verifiable, no design.",
                                },
                            },
                            "required": ["id", "name", "need", "text"],
                        },
                    },
                    "deferred": {
                        "type": "array",
                        "description": "Needs that are explicitly not system requirements yet.",
                        "items": {
                            "type": "object",
                            "properties": {
                                "need": {"type": "string"},
                                "reason": {"type": "string"},
                            },
                            "required": ["need", "reason"],
                        },
                    },
                },
            },
        },
    },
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
                "which use cases involve them?). Only call this after you have enough information."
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
                "decisions, forks, and item flows. Writes standard SysML v2. "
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
                            "add-lane", "add-action", "connect", "add-decision",
                            "add-fork", "add-flow", "rename", "delete",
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
                        "description": "Insert between that step and whatever follows it.",
                    },
                    "source": {"type": "string"},
                    "target": {"type": "string"},
                    "guard": {
                        "type": "string",
                        "description": "Condition on the yes path, one word such as stable.",
                    },
                    "yes": {"type": "string", "description": "Step when the guard is true."},
                    "no": {"type": "string", "description": "Step otherwise."},
                    "yesLane": {"type": "string"},
                    "noLane": {"type": "string"},
                    "item": {"type": "string"},
                    "actors": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Stakeholders for a new activity.",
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

_NOTES = {
    "context_check": "Checked the context register.",
    "context_apply": "Updated the model from the context register.",
    "stakeholder_check": "Checked the stakeholder register.",
    "stakeholder_apply": "Updated the model from the stakeholder register.",
    "system_requirements_check": "Checked the system requirements register.",
    "system_requirements_apply": "Updated the model from the system requirements register.",
    "add_model_element": "Added a new element to the model.",
    "edit_activity": "Updated the activity in the SysML model.",
}

# View id the explorer should open after a tool that wrote that file.
_VIEW_BY_TOOL = {
    "context_apply": "context",
    "stakeholder_apply": "stakeholders",
    "system_requirements_apply": "system-requirements",
}

# marker, sentence, process file of the next activity (None when this is the last).
# The sentence is added to the reply when the model did not already name the marker.
_HANDOFF = {
    "context_apply": (
        "stakeholder analysis",
        "Context diagram is complete. Next is stakeholder analysis: "
        "who has a stake in the system, and at least one need each. "
        "A person already on the boundary can be reused.",
        "state.yaml",
    ),
    "stakeholder_apply": (
        "system requirements",
        "Stakeholder analysis is complete. Next is system requirements: "
        "pick a stakeholder need and write what the system shall do.",
        "system_requirements_state.yaml",
    ),
    "system_requirements_apply": (
        "three activities",
        "System requirements is complete. The three activities for this pass "
        "are done: the context diagram, the stakeholder needs, and the system "
        "requirements. Tell me if you want to review or change one.",
        None,
    ),
}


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


def _continue(state):
    activity = (state.get("activity") or "the current activity").replace("-", " ")
    lines = [f"{activity} is still open."]
    for rule in state.get("exit") or []:
        if isinstance(rule, dict) and not rule.get("met"):
            if rule.get("text"):
                lines.append(rule["text"])
            for detail in rule.get("detail") or []:
                lines.append(str(detail))
    for hint in state.get("hints") or []:
        if isinstance(hint, str):
            lines.append(hint)
    lines.append("We can continue from here.")
    return "\n".join(lines)


def opening_text(model_folder):
    """The first message. An open or finished activity replaces the greeting.

    A folder with no activity state starts at the context diagram.
    System requirements is the next step once stakeholder analysis
    is finished and that activity has not started.
    """
    folder = Path(model_folder)
    context = _load_state(folder / "process" / "context_state.yaml")
    stakeholder = _load_state(folder / "process" / "state.yaml")
    requirements = _load_state(folder / "process" / "system_requirements_state.yaml")
    if context and context.get("status") == "open":
        return _continue(context)
    if requirements and requirements.get("status") == "open":
        return _continue(requirements)
    if requirements and requirements.get("status") == "done":
        return (
            "System requirements is finished for this folder. "
            "Tell me if you want to review a requirement or change one."
        )
    if stakeholder and stakeholder.get("status") == "open":
        return _continue(stakeholder)
    if context and context.get("status") == "done" and not stakeholder:
        return (
            "The context diagram is finished for this folder. "
            "Next is stakeholder analysis: who has a stake, and at least one need each. "
            "A person already on the boundary can be reused. "
            "Tell me if you want to change the context first."
        )
    if stakeholder and stakeholder.get("status") == "done":
        return (
            "Stakeholder analysis is finished for this folder. "
            "The next activity is System requirements: pick a stakeholder need "
            "and write what the system shall do. "
            "Which need should we start with?"
        )
    return GREETING


def system_message(settings):
    methodology = Path(settings.methodology).read_text(encoding="utf-8")
    state_path = Path(settings.model_folder) / "process" / "state.yaml"
    if state_path.is_file():
        state = state_path.read_text(encoding="utf-8")[:4000]
    else:
        state = "(no process state yet)"
    context_state_path = Path(settings.model_folder) / "process" / "context_state.yaml"
    if context_state_path.is_file():
        context_state = context_state_path.read_text(encoding="utf-8")[:4000]
    else:
        context_state = "(context diagram has not started)"
    req_state_path = Path(settings.model_folder) / "process" / "system_requirements_state.yaml"
    if req_state_path.is_file():
        req_state = req_state_path.read_text(encoding="utf-8")[:4000]
    else:
        req_state = "(system requirements have not started)"
    documents = folder_context(Path(settings.model_folder))
    activities = activity_brief(Path(settings.model_folder))
    content = f"""You are the SE assistant for a small engineering team.
Guide them through the product-development methodology. Ask one question at a time.
The opening message is already in the transcript. Do not repeat it.

Methodology file:
{methodology}

Process state:
{state}

Context diagram state:
{context_state}

System requirements state:
{req_state}

Files in the model folder (quote a text file when you use it; PDFs are names only):
{documents}

Activities already in the model:
{activities}

Rules:
- A new or empty project starts with the context diagram, before stakeholder needs.
- Name the system of interest (UpperCamelCase) and one line of purpose.
- List people (roles), external systems (devices, software, utilities), and
  places or environments. Kind is person, system, or environment.
- For each, one short line on what flows or happens across the boundary.
  Direction is optional: in, out, or both.
- Do not invent entities, interactions, or directions the team did not state.
- These questions are prompts, not exit rules. Ask them once if the list does
  not already answer them. They do not block apply:
  who or what supplies power, data, or material?
  where is it used, stored, or transported?
  who maintains or disposes of it?
- Use context_check to see which exit rules are still open.
- Call context_apply only after the team has confirmed the list.
- When context_apply reports Status: done, offer stakeholder analysis next.
  Do not offer it while the context diagram is still open.
- When stakeholder_apply reports Status: done, offer system requirements next.
  Do not offer it while stakeholder analysis is still open.
- When system_requirements_apply reports Status: done, say the three
  activities are complete and ask if they want to review or change one.
- A person already named on the context diagram is defined once. Stakeholder
  analysis reuses that part def. Do not define it again.
- Do not invent stakeholders, needs, categories, or interacts values the team did not state.
- A category is an optional tag: customer, internal, regulatory, or other. Unset is fine.
- interacts is optional. true means this stakeholder interacts with the system (an actor; not necessarily a person). false means they have a stake and do not interact.
- System, stakeholder, and need names are UpperCamelCase. Need ids look like NEED-1.
- Every stakeholder needs at least one user need before the activity is done.
- A user need says why the stakeholder cares. Do not require the word shall, units, or EARS.
- Who-might-be-missing notes and need-wording notes do not mean the activity is still open.
- Do not write SysML yourself.
- When the folder already has .sysml files and the team asks to add a person or
  another element, use add_model_element. Do not call stakeholder_apply for that,
  and do not start a new stakeholder register.
- For a person, element_type is "stakeholder". That writes a part def (not an
  actor def) into the existing Context file, in the same shape as the people
  already there.
- Ask one or two short clarifying questions before the first add_model_element
  if the team has not yet said what the person does. Do not call the tool in
  that same turn. After they answer, call the tool. The description must use
  only their words.
- Call stakeholder_apply only after the team has confirmed the list, and only
  when they are building that register rather than editing a model that
  already has .sysml files.
- Use stakeholder_check to see which exit rules are still open.
- A stakeholder need says why. A system requirement says what observable
  property the system has. Do not prescribe a design.
- System requirements come after stakeholder analysis. The needs are the
  ones already in user_needs.sysml. Do not invent a need.
- Each requirement has an id like REQ-1, an UpperCamelCase name, the need
  id it derives from, and one sentence. The subject is the system.
- Write 'The <system> shall ...'. EARS patterns are a guide:
  When <trigger>, the <system> shall ...;
  While <state>, the <system> shall ...;
  If <unwanted>, then the <system> shall ...;
  Where <feature>, the <system> shall ....
  Keep each requirement singular and verifiable.
- A need that is not a system requirement yet needs an explicit deferred
  reason. Do not leave it untraced, and do not invent the reason.
- Call system_requirements_apply only after the team has confirmed the list.
- Use system_requirements_check to see open exit rules and hints. A hint
  does not block apply.
- Do not call stakeholder_apply while writing system requirements.
- After a successful apply or add_model_element, tell the team the diagram
  updates on its own. The explorer is at {settings.explorer_url}
- A process step, lane, decision, fork, or item flow is an activity edit.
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
- op add-action needs owner, name, lane, and after. Set splice to true when
  the new step should sit between that step and whatever already follows it.
- op add-fork needs owner, after, and branches (at least two, each with a
  name and a lane). The join is added for you.
- op add-lane needs owner and name (the stakeholder, such as Nurse).
- op add-flow needs owner, source, target, and optionally item.
"""
    return {"role": "system", "content": content}


def _focus_and_handoff(name, output, settings):
    """View to open, and the next-activity sentence, from one tool result.

    A refused or still-open apply does not offer the next activity. An
    apply that wrote its view does name that view, even while the
    activity is still open, so the diagram can update.
    """
    focus = ""
    view_id = _VIEW_BY_TOOL.get(name)
    if view_id and f"views/{view_id}.json" in (output or ""):
        focus = view_id
    spec = _HANDOFF.get(name)
    if not spec or "Status: done" not in (output or ""):
        return focus, None
    lowered = output.lower()
    if "was not written" in lowered or "was not applied" in lowered:
        return focus, None
    marker, sentence, next_state = spec
    if next_state:
        state = _load_state(Path(settings.model_folder) / "process" / next_state)
        if state and state.get("status") == "done":
            return focus, None
    return focus, (marker, sentence)


def _with_offer(text, handoff):
    text = (text or "").strip()
    if not text:
        text = "I could not produce a reply. Please try again."
    if not handoff:
        return text
    marker, sentence = handoff
    if marker.lower() in text.lower():
        return text
    return text.rstrip() + "\n\n" + sentence


def run_turn(messages, settings, complete_fn=None):
    """Append the assistant's reply to `messages`.

    Returns `(messages, notes, view_id)`. `view_id` is the activity view
    to open, or `""`. `messages` contains only user and assistant turns.
    Tool traffic stays inside this call.
    """
    if complete_fn is None:
        def complete_fn(msgs, tools):
            return complete(msgs, settings, tools)

    working = [system_message(settings)] + [
        {"role": item["role"], "content": item["content"]} for item in messages
    ]
    notes = []
    focus = ""
    handoff = None
    for _ in range(MAX_TOOL_ROUNDS):
        result = complete_fn(working, TOOLS)
        calls = result.get("tool_calls") or []
        if not calls:
            text = _with_offer(result.get("content") or "", handoff)
            return messages + [{"role": "assistant", "content": text}], notes, focus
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
            output = run_tool(call["name"], call["arguments"], settings)
            view_id, offer = _focus_and_handoff(call["name"], output, settings)
            if view_id:
                focus = view_id
            if offer:
                handoff = offer
            if output.startswith("Not written"):
                notes.append("Need a detail before changing the diagram.")
            else:
                notes.append(_NOTES.get(call["name"], f"Rejected {call['name']}."))
            working.append({
                "role": "tool",
                "tool_call_id": call["id"],
                "content": output,
            })
    return messages + [{
        "role": "assistant",
        "content": _with_offer(
            "I stopped after several tool calls without a final answer. "
            "Tell me how you want to continue.",
            handoff,
        ),
    }], notes, focus
