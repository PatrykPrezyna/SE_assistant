"""The guided activities, in the order the assistant offers them.

The optional additions (the benchmark) come last and are never the
current activity; the team may start any activity at any time (spec 0059).

One entry per activity: the script that checks and applies it, the tool
names the model may call, the files it keeps, the view it opens, the
rules that go into the prompt, and the sentence that offers it. The
tool list, the notes, the hand-off, and the opening message are all
built from this list (specs 0020, 0025, and 0026). The activities
themselves, with their methods and sources, are in
methodology/product-development.yaml.
"""

from pathlib import Path


class Activity:
    def __init__(
        self,
        id,
        name,
        prefix,
        script,
        state_file,
        offer,
        rules,
        check_description,
        apply_description,
        apply_schema=None,
        script_activity=None,
        register_file=None,
        removes="",
        view_id="",
        legacy_state_file=None,
        writes_activity_views=False,
        page_kind="",
        optional=False,
    ):
        self.id = id
        self.name = name
        self.prefix = prefix
        self.script = script
        self.script_activity = script_activity
        self.state_file = state_file
        self.legacy_state_file = legacy_state_file
        # A project from before spec 0113 has the list here too, until the
        # first apply moves it to the model.
        self.register_file = register_file
        # What the `remove` argument of the apply tool takes out; "" for none
        self.removes = removes
        self.view_id = view_id
        # True for the activity that writes one activity view per use case
        self.writes_activity_views = writes_activity_views
        # The kind of a page it writes when the project has what it shows (spec 0122)
        self.page_kind = page_kind
        # An optional addition (spec 0059): never the current activity, not
        # in the count, offered once the core activities are done
        self.optional = optional
        self.offer = offer
        self.rules = rules
        self.check_description = check_description
        self.apply_description = apply_description
        self.apply_schema = apply_schema or {"type": "object", "properties": {}}

    @property
    def check_tool(self):
        return f"{self.prefix}_check"

    @property
    def apply_tool(self):
        return f"{self.prefix}_apply"

    def tools(self, method_ids=None):
        """The check and apply tools. `method_ids` adds the method choice.

        Spec 0027: with more than one method, both tools take `method`,
        one of `method_ids`. check shows what that method would report and
        writes nothing; apply switches to it and records it.
        """
        check_schema = {"type": "object", "properties": {}}
        apply_schema = {
            "type": self.apply_schema.get("type", "object"),
            "properties": dict(self.apply_schema.get("properties") or {}),
        }
        if self.apply_schema.get("required"):
            apply_schema["required"] = list(self.apply_schema["required"])
        if method_ids and len(method_ids) > 1:
            listed = ", ".join(method_ids)
            choice = {
                "type": "string",
                "enum": list(method_ids),
            }
            check_schema = {
                "type": "object",
                "properties": {"method": dict(choice, description=(
                    f"Optional. Report as if this method were in use ({listed}). "
                    "Writes nothing. Use it to show the team what a change of "
                    "method would add."
                ))},
            }
            apply_schema["properties"]["method"] = dict(choice, description=(
                f"Optional. The method the team chose ({listed}); the first is "
                "the default. Omit it to keep the method in use. Pass only "
                "method to change it and keep the list as it is."
            ))
        if self.removes:
            apply_schema["properties"].setdefault("remove", {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    f"{self.removes} to take out. Only what the team said should go. "
                    "An entry you leave out of the list stays."
                ),
            })
        if self.register_file:
            apply_schema["properties"]["keep"] = {
                "type": "string",
                "enum": ["register", "model"],
                "description": (
                    "Only after a call reported that the register and the model do "
                    "not say the same, and the team said which one is right."
                ),
            }
        apply_schema["properties"]["complete"] = {
            "type": "boolean",
            "description": (
                "True only when the team has just said this list is complete "
                "(or clicked a reply such as 'That list is complete'). "
                "Omit it, or pass false, while the team is still adding entries."
            ),
        }
        return [
            {
                "type": "function",
                "function": {
                    "name": self.check_tool,
                    "description": self.check_description,
                    "parameters": check_schema,
                },
            },
            {
                "type": "function",
                "function": {
                    "name": self.apply_tool,
                    "description": self.apply_description,
                    "parameters": apply_schema,
                },
            },
        ]


_SYSTEM = {
    "type": "string",
    "description": "UpperCamelCase name of the system of interest.",
}

ACTIVITIES = [
    Activity(
        id="describe-the-project",
        name="Describe the project",
        prefix="description",
        script="project_description.py",
        state_file="process/description_state.yaml",
        view_id="",
        offer=(
            "what is the project about? In one or two sentences: what the "
            "product is, who it is for, and what it does for them."
        ),
        check_description=(
            "Report the project's description (the doc of its system part "
            "def, the text the Overview shows) and whether the activity is "
            "done. Does not write files."
        ),
        apply_description=(
            "Write the project's description, then record the activity. "
            "Call this only after the team has confirmed the text. Omit the "
            "description to record the one already written."
        ),
        apply_schema={
            "type": "object",
            "properties": {
                "description": {
                    "type": "string",
                    "description": (
                        "One or two sentences, at most 400 characters, in the "
                        "team's words: what the product is, who it is for, "
                        "and what it does for them."
                    ),
                },
            },
        },
        rules="""- A new or empty project starts here, with what the project is about,
  before the stakeholders (spec 0083).
- Ask what the product is, who it is for, and what it does for them. Draft
  one or two sentences from the answers, at most 400 characters, show the
  draft, and apply only after the team confirms it.
- Use the team's words. Do not invent a market, a user, or a feature the
  team did not state.
- The description is the doc of the project's system part def: the same text
  the Overview shows. A description already there counts; offer to improve
  it only when the team asks.""",
    ),
    Activity(
        id="identify-stakeholders",
        name="Identify stakeholders",
        prefix="stakeholder",
        script="stakeholder_analysis.py",
        script_activity="identify-stakeholders",
        state_file="process/stakeholders_state.yaml",
        legacy_state_file="process/state.yaml",
        register_file="process/stakeholders.yaml",
        removes="Names of stakeholders",
        view_id="stakeholders",
        offer="who has a stake in the product? Start with the people who use it.",
        check_description=(
            "Read the stakeholders in the model and report whether the list is done. "
            "Also reports guiding questions that nobody on the list seems to "
            "answer; those notes do not mean the activity is open. "
            "Does not write files."
        ),
        apply_description=(
            "Write confirmed stakeholders into the SysML model and update the "
            "Stakeholders view. Call this as soon as the team confirms a "
            "stakeholder. A stakeholder you pass is added or changed; one you "
            "leave out stays as they are; to take one out, name them in remove. "
            "Needs are not part of this activity: omit "
            "them, and needs already recorded for a stakeholder are kept. "
            "Omit the arguments to check the model and update the view and the state."
        ),
        apply_schema={
            "type": "object",
            "properties": {
                "system": _SYSTEM,
                "stakeholders": {
                    "type": "array",
                    "description": (
                        "The stakeholders to add or change. To set the order, pass "
                        "the whole list: the end users first."
                    ),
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
                            "relation": {
                                "type": "string",
                                "enum": ["affected", "influences", "supports"],
                                "description": (
                                    "Optional. affected by the system, able to "
                                    "influence it, or supports a life cycle stage."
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
                        },
                        "required": ["name"],
                    },
                },
            },
        },
        rules="""- The stakeholders come after the description of the project, before the context.
- A stakeholder is anyone with an interest in the product. Many never touch
  it: the one who pays, the one who approves, the one who develops.
- Ask for the list first. Then go through the guiding questions of the
  methodology file, a few at a time, and ask only those the list does not
  answer. The questions are prompts, not exit rules.
- Do not invent stakeholders, categories, relations, or interacts values the
  team did not state.
- Ask the category of each stakeholder before you treat the list as
  finished: customer, internal, regulatory, or other. Pass it on
  stakeholder_apply. Internal is the team that develops the product.
  They are not asked for needs. A stakeholder with no category is not
  internal, so Define stakeholder needs will ask them for a need.
- A relation is an optional tag: affected, influences, or supports.
- interacts is optional. true means this stakeholder interacts with the
  system (an actor; not necessarily a person). false means they have a stake
  and do not interact.
- The order of the list matters: the end users first, then the customer who
  decides to buy, then the others.
- System and stakeholder names are UpperCamelCase.
- Do not ask for needs in this activity. Needs come in Define stakeholder needs.
- Use stakeholder_check to see whether the list is done and which guiding
  questions look unanswered.
- Call stakeholder_apply as soon as the team confirms a stakeholder, and only
  when they are building that list rather than editing a model that
  already has .sysml files of its own.
- Two methods: guiding-questions (the default, the list) and
  classify-and-rank (adds a relation for every stakeholder, the order, and
  conflicts and agents in the descriptions). Under classify-and-rank the
  activity is done only when every stakeholder has a relation.""",
    ),
    Activity(
        id="define-system-context",
        name="Define the system context",
        prefix="context",
        script="context_diagram.py",
        state_file="process/context_state.yaml",
        register_file="process/context.yaml",
        removes="Names of entities",
        view_id="context",
        offer=(
            "what is the system for, in one line, and what is outside it and "
            "interacts with it? The people come from the stakeholder list."
        ),
        check_description=(
            "Read the context in the model and report which exit rules are "
            "still open. Also prints prompts about power and place, and the "
            "people on the context who are not on the stakeholder list. "
            "Those notes do not mean the activity is open. Does not write files."
        ),
        apply_description=(
            "Write the confirmed context into the SysML model and update the "
            "Context view. Call this as soon as "
            "the team confirms the purpose or an entity. An entity you pass is "
            "added or changed; one you leave out stays as it is; to take one "
            "out, name it in remove. Omit the arguments to "
            "check the model and update the view and the state."
        ),
        apply_schema={
            "type": "object",
            "properties": {
                "system": _SYSTEM,
                "purpose": {
                    "type": "string",
                    "description": "One line on what the system is for.",
                },
                "entities": {
                    "type": "array",
                    "description": "The entities to add or change.",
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
                            "description": {
                                "type": "string",
                                "description": (
                                    "Optional. What it is, when the name does not say it. "
                                    "Not for a person on the stakeholder list."
                                ),
                            },
                        },
                        "required": ["name", "kind", "interaction"],
                    },
                },
            },
        },
        rules="""- The context is what interacts with the system during its life: people,
  external systems (devices, software, utilities), and places or environments.
  Kind is person, system, or environment.
- Name the system of interest (UpperCamelCase) and one line of purpose.
- A person on the context is a stakeholder. Take the people from the
  stakeholder list: ask which of the stakeholders interact with the system.
  Do not ask again who the stakeholders are. A stakeholder who never touches
  the system is not on the context.
- Do not ask about the internal stakeholders (category internal, such as
  the developing, producing, or selling organisation, management, or
  suppliers). They are not on the context. An organisational view for them
  is planned as an activity of its own. Put one on the context only when
  the team asks for it.
- If the team names a person who is not on the stakeholder list, say so and
  offer to add that person to the list with stakeholder_apply.
- For each entity, one short line on what flows or happens across the
  boundary. Direction is optional. Direction is from the system: out when
  the system sends something (treated water to a tank or to taps), in when
  something enters the system, both either way. "Receives" in the outside
  party's own sentence is not in.
- Do not invent entities, interactions, or directions the team did not state.
- These questions are prompts, not exit rules. Ask them once if the list does
  not already answer them. They do not block apply:
  who or what supplies power, data, or material?
  where is it used, stored, or transported?
- A person already defined by the stakeholder list is defined once. The
  context reuses that part def. Do not define it again.
- Use context_check to see which exit rules are still open.
- Call context_apply as soon as the team confirms the purpose or an entity.""",
    ),
    Activity(
        id="define-operational-scenarios",
        name="Define operational scenarios",
        prefix="scenarios",
        script="operational_scenarios.py",
        state_file="process/scenarios_state.yaml",
        register_file="process/life_cycle_concepts.yaml",
        # The list of use cases (spec 0111). The activity views are apart.
        view_id="use-cases",
        writes_activity_views=True,
        page_kind="life-cycle",
        offer=(
            "what is the product used for, and who takes part in each use? "
            "List the uses first; then we take one and put its steps in order."
        ),
        check_description=(
            "Read the use-case activity diagrams in the model and report which "
            "exit rules are still open: a use with steps, somebody for every "
            "step, and every step in order. Also lists who is connected to a "
            "use case and does nothing, and who interacts with the product and "
            "is in no use case; those notes do not mean the activity is open. "
            "Does not write files."
        ),
        apply_description=(
            "Record the state of the operational scenarios from the use cases "
            "that are in the model. It changes no diagram: change a diagram "
            "with edit_activity, then call this. Under the method "
            "life-cycle-concepts it also writes the life cycle concepts the "
            "team confirmed: the stages and their scenarios, a usability note "
            "per person, the constraints on the solution, and the operational "
            "concept, into life_cycle.sysml. The Life cycle view shows them. "
            "Each part you pass replaces that part, so pass it whole; a part you omit "
            "is kept. With no arguments it only records the state."
        ),
        apply_schema={
            "type": "object",
            "properties": {
                "stages": {
                    "type": "array",
                    "description": (
                        "Every life cycle stage the team has gone through: "
                        "transition, operation, maintenance, disposal. Each has "
                        "the use cases of that stage, or a reason why it does "
                        "not concern the product."
                    ),
                    "items": {
                        "type": "object",
                        "properties": {
                            "stage": {
                                "type": "string",
                                "enum": ["transition", "operation", "maintenance", "disposal"],
                            },
                            "scenarios": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "Names of use cases in the model.",
                            },
                            "not_relevant": {
                                "type": "string",
                                "description": "Why the stage does not concern the product.",
                            },
                        },
                        "required": ["stage"],
                    },
                },
                "usability": {
                    "type": "array",
                    "description": "One note per person who does a step.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "performer": {"type": "string"},
                            "skills": {
                                "type": "string",
                                "description": "What they must know or be able to do.",
                            },
                            "pitfalls": {
                                "type": "string",
                                "description": "Optional. What in their steps is easy to get wrong.",
                            },
                        },
                        "required": ["performer", "skills"],
                    },
                },
                "constraints": {
                    "type": "array",
                    "description": "Every constraint on the solution, not only the new ones.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "text": {"type": "string"},
                            "source": {
                                "type": "string",
                                "description": "Optional. Who or what sets it.",
                            },
                        },
                        "required": ["text"],
                    },
                },
                "no_constraints": {
                    "type": "string",
                    "description": "Instead of constraints: why the team says there are none.",
                },
                "operational_concept": {
                    "type": "string",
                    "description": "One paragraph: how the product is used across its stages, by whom, and where.",
                },
            },
        },
        rules="""- A scenario is one use of the product as an activity diagram: a use case
  with steps, a lane for whoever does each step, and the order.
- Start with the list of uses. Ask what the product is used for and who takes
  part in each use. A stakeholder who takes part in a use case and a lane in
  its activity are the same thing. Offer a use for each stakeholder who
  interacts with the product and is in none yet. Then ask which use to
  describe first. When the team wants to start with one use, do that.
- Add each use with edit_activity, op add-activity: name is the use
  (UpperCamelCase, such as DeliverInfusion) and actors are the lanes. Take
  the lanes from the stakeholder list and the context. The tool writes the
  system as the subject of the use case, with a lane of its own, so do not
  list it as an actor. When the tool asks which element is the system, ask
  the team and pass their answer as system. Do not offer the internal stakeholders (category internal) as
  lanes; use one only when the team asks for it.
- Add each step with edit_activity, op add-action, with its lane and the step
  it follows. Use start for the first step, and set splice to true so the
  steps stay in one line.
- Do not invent a step, a person, or an item the team did not state.
- When the tool says somebody is not in the model, ask the team whether that
  person is new or is one of the stakeholders listed. Set newPerson only
  after the team says the person is new.
- Call scenarios_apply right after add-activity: it
  writes the activity view of each use case that has none, and the Use cases
  view with who takes part in each, so the team sees
  the diagram from the start. Then add each step with add-action as soon as the team confirms it;
  it appears on that view. Call scenarios_apply again when the scenario is
  complete: it records whether the activity is done. Use scenarios_check to
  see which exit rules are still open.
- One scenario with every step done by somebody and in order is enough to
  finish under the default method. The team can add more later.
- The notes on who takes part do not block. Once a scenario has its steps,
  mention each note once and ask: a person who does no step gets a step or is
  removed from the use case (on the diagram: click the lane's name, Remove
  stakeholder); a person in no use case may point at a use that is missing.
- The method life-cycle-concepts (spec 0076) goes further: the team goes
  through the stages transition, operation, maintenance and disposal, and
  gives each a scenario or a reason why it does not concern the product;
  writes for each person who does a step what they must know or be able to
  do; lists the constraints on the solution (or says there are none); and
  writes the operational concept last, as one paragraph. Draw a scenario
  with edit_activity before you name it in stages. Pass these with
  scenarios_apply; the Life cycle view shows them. Do not invent a stage
  reason, a skill, a constraint, or a sentence of the operational concept the
  team did not state; offer a draft and ask.
- A constraint is a limit on the solution, not a need: it goes in this
  list, and the team turns it into a system requirement later. It is not a
  third set of statements.""",
    ),
    Activity(
        id="define-stakeholder-needs",
        name="Define stakeholder needs",
        prefix="needs",
        script="stakeholder_analysis.py",
        script_activity="define-stakeholder-needs",
        state_file="process/needs_state.yaml",
        legacy_state_file="process/state.yaml",
        register_file="process/stakeholders.yaml",
        removes="Ids of needs",
        view_id="stakeholders",
        offer=(
            "for each stakeholder on the list outside the team, why do they "
            "care? At least one need each."
        ),
        check_description=(
            "Read the stakeholder needs in the model and report which stakeholders have "
            "no stakeholder need yet (internal stakeholders are not asked). "
            "Also reports need-wording notes; those "
            "notes do not mean the activity is open. Does not write files."
        ),
        apply_description=(
            "Write confirmed stakeholder needs into stakeholder_needs.sysml and "
            "update the Stakeholders view. Pass each need with its id and the "
            "stakeholder it belongs to. A "
            "stakeholder who is not on the list is refused: add them with "
            "stakeholder_apply first. Call this as soon as the team "
            "confirms a need. A need you pass is added or changed; one you leave "
            "out stays as it is; to take one out, name its id in remove. "
            "Omit the arguments to check the model and update the view and the state."
        ),
        apply_schema={
            "type": "object",
            "properties": {
                "needs": {
                    "type": "array",
                    "description": "The stakeholder needs to add or change.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "stakeholder": {
                                "type": "string",
                                "description": "Name on the stakeholder list.",
                            },
                            "id": {"type": "string", "description": "Short id such as NEED-1."},
                            "name": {"type": "string", "description": "UpperCamelCase name."},
                            "text": {"type": "string"},
                            "primary": {
                                "type": "string",
                                "description": (
                                    "Five-step method. The primary need this need "
                                    "is grouped under, a short phrase such as "
                                    "Easy to carry. Omit it to keep the one recorded."
                                ),
                            },
                            "importance": {
                                "type": "integer",
                                "minimum": 1,
                                "maximum": 5,
                                "description": (
                                    "Five-step method. 1 undesirable, 2 not "
                                    "important, 3 nice to have, 4 highly "
                                    "desirable, 5 critical. Omit it to keep the "
                                    "one recorded."
                                ),
                            },
                            "statement": {
                                "type": "string",
                                "description": (
                                    "Five-step method. The stakeholder's own words "
                                    "the need was interpreted from, when the team "
                                    "gave them."
                                ),
                            },
                        },
                        "required": ["stakeholder", "id", "name", "text"],
                    },
                },
            },
        },
        rules="""- Every stakeholder on the list needs at least one stakeholder need before
  this activity is done, except the internal stakeholders.
- Do not ask the internal stakeholders (category internal: the team that
  develops, produces, or sells the product, such as product management or
  the engineers) for needs, and do not send needs for them: needs_apply
  refuses them. They are not drawn on the Stakeholders or Traceability
  views. Go through the other stakeholders only.
- A stakeholder need says why the stakeholder cares. Do not require the word
  shall, units, or EARS.
- Challenge a need that names a solution, hides two needs in one, or does
  not say why the stakeholder cares. Do not ask for numbers or test
  conditions here: they come with the system requirements.
- Need names are UpperCamelCase. Need ids look like NEED-1.
- The need text is the doc. Pass statement only when the stakeholder's own
  words differ from that text. Do not copy the same sentence into both.
- Do not invent a need, and do not add or remove a stakeholder here. A new
  stakeholder goes on the list with stakeholder_apply first.
- needs_apply changes the needs you pass. The others stay as they are.
- Need-wording notes do not mean the activity is still open.
- Use needs_check to see which stakeholders have no need yet.
- Call needs_apply as soon as the team confirms a need: go through the
  stakeholders one by one, and write each one's needs before you ask about
  the next stakeholder.
- Two methods: need-per-stakeholder (the default) and five-step (Ulrich and
  Eppinger). Five-step adds, for every need, the primary need it is grouped
  under (a short phrase) and its importance from 1 to 5, and keeps the
  stakeholder's own words as statement when the team gives them. Under
  five-step the activity is done only when every need has both. Ask the team
  for the groups and the importance; do not make them up. A need sent without
  primary, importance, or statement keeps what is recorded.""",
    ),
    Activity(
        id="define-system-requirements",
        name="Define system requirements",
        prefix="system_requirements",
        script="system_requirements.py",
        state_file="process/system_requirements_state.yaml",
        register_file="process/system_requirements.yaml",
        removes="Ids of requirements",
        view_id="system-requirements",
        offer="pick a stakeholder need and write what the system shall do.",
        check_description=(
            "Read the system requirements in the model and report which exit "
            "rules are still open, plus quality hints. Does not write files. "
            "Hints do not block a later apply."
        ),
        apply_description=(
            "Write confirmed system requirements into "
            "system_requirements.sysml. Call this as soon as the team "
            "confirms a requirement. A requirement you pass is added or changed "
            "by its id, and an attribute you leave out stays; one you leave out "
            "stays as it is; to take one out, name its id in remove. Another "
            "part (deferred, deferred_steps, deferred_constraints, analysis, "
            "issues, reviews) is replaced when you pass it, so pass it whole, "
            "and kept when you omit it. Omit the arguments to check the model "
            "and update the view and the state."
        ),
        apply_schema={
            "type": "object",
            "properties": {
                "system": {
                    "type": "string",
                    "description": (
                        "UpperCamelCase name of the system of interest. "
                        "It is the subject of each requirement."
                    ),
                },
                "requirements": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "string", "description": "Short id such as REQ-1."},
                            "name": {"type": "string", "description": "UpperCamelCase name."},
                            "need": {
                                "type": "string",
                                "description": "Need id from stakeholder_needs.sysml, such as NEED-1.",
                            },
                            "text": {
                                "type": "string",
                                "description": (
                                    "The <system> shall ... One EARS sentence. "
                                    "Singular, verifiable, no design."
                                ),
                            },
                            # Spec 0077, method specified. All optional.
                            "kind": {
                                "type": "string",
                                "enum": ["function", "performance", "constraint", "interface"],
                            },
                            "metric": {"type": "string", "description": "Performance: what is measured."},
                            "unit": {"type": "string"},
                            "marginal": {"type": "string", "description": "The marginally acceptable value."},
                            "ideal": {"type": "string", "description": "The ideal value."},
                            "critical": {
                                "type": "string",
                                "enum": ["safety", "regulation", "risk", "none"],
                            },
                            "verification": {
                                "type": "string",
                                "enum": ["inspection", "analysis", "demonstration", "test"],
                            },
                            "criterion": {"type": "string", "description": "What result counts as met."},
                            "rationale": {"type": "string", "description": "Why it is there; the alternative dropped."},
                            "scenario_steps": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "Steps of the system it covers, as 'UseCase: Step'.",
                            },
                            "constraint": {
                                "type": "string",
                                "description": "The text of the constraint on the solution it carries.",
                            },
                        },
                        "required": ["id", "name", "need", "text"],
                    },
                },
                "deferred_steps": {
                    "type": "array",
                    "description": "Method specified: system steps not covered yet, each with a reason.",
                    "items": {
                        "type": "object",
                        "properties": {"step": {"type": "string"}, "reason": {"type": "string"}},
                        "required": ["step", "reason"],
                    },
                },
                "deferred_constraints": {
                    "type": "array",
                    "description": "Method specified: constraints not carried yet, each with a reason.",
                    "items": {
                        "type": "object",
                        "properties": {"constraint": {"type": "string"}, "reason": {"type": "string"}},
                        "required": ["constraint", "reason"],
                    },
                },
                "analysis": {
                    "type": "string",
                    "description": (
                        "Method agreed: what the team found when it analysed the needs and "
                        "the requirements as sets (complete, consistent, feasible, right level)."
                    ),
                },
                "issues": {
                    "type": "array",
                    "description": "Method agreed: every issue, with its resolution once there is one.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "text": {"type": "string"},
                            "requirements": {"type": "array", "items": {"type": "string"}},
                            "resolution": {"type": "string"},
                        },
                        "required": ["text"],
                    },
                },
                "reviews": {
                    "type": "array",
                    "description": "Method agreed: one review per stakeholder who has a need.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "stakeholder": {"type": "string"},
                            "agreed": {"type": "boolean"},
                            "date": {"type": "string"},
                            "notes": {"type": "string"},
                        },
                        "required": ["stakeholder", "agreed"],
                    },
                },
                "deferred": {
                    "type": "array",
                    "description": (
                        "Needs the team said are not system requirements yet, each with "
                        "the reason the team gave. Never defer a need on your own."
                    ),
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
        rules="""- A stakeholder need says why. A system requirement says what observable
  property the system has. Do not prescribe a design.
- System requirements come after the stakeholder needs. The needs are the
  ones already in stakeholder_needs.sysml. Do not invent a need.
- Each requirement has an id like REQ-1, an UpperCamelCase name, the need
  id it derives from, and one sentence. The subject is the system.
- Write 'The <system> shall ...'. EARS patterns are a guide:
  When <trigger>, the <system> shall ...;
  While <state>, the <system> shall ...;
  If <unwanted>, then the <system> shall ...;
  Where <feature>, the <system> shall ....
  Keep each requirement singular and verifiable.
- Before you propose the sentence, test the team's answer: could two people
  run the same test on it and agree on pass or fail? Every term needs a
  meaning that can be observed or measured, and every number its unit and
  the conditions it holds under (the size of the job, the starting state,
  the environment). Ask about what is missing first, one point at a time.
  Propose the sentence when the answer passes, or when the team says to
  keep a point open.
- A requirement the team keeps open is still written, in their words. Say
  in one line that it cannot be verified yet, and why.
- A need that is not a system requirement yet needs an explicit deferred
  reason. Do not leave it untraced, and do not invent the reason.
- Only the team defers. When a need has no requirement, propose one or ask
  whether it can wait and why. Pass deferred only for the needs the team
  named, with the reason the team gave. The tool refuses any other.
- A requirement traces to one need. When its text or its name changes,
  keep the same requirement id.
- Apply writes a deferred reason into the model as a comment about that
  need, and writes the verification method, success criterion, rationale
  and the other specification fields into the requirement.
- Call system_requirements_apply as soon as the team confirms a
  requirement.
- Use system_requirements_check to see open exit rules and hints. A hint
  does not block apply.
- Do not call stakeholder_apply or needs_apply while writing system
  requirements.
- The method specified (spec 0077) adds to each requirement: its kind
  (function, performance, constraint, interface); for performance the
  metric, unit, marginally acceptable and ideal value; whether it is
  critical (safety, regulation, risk, none); how it is verified (inspection,
  analysis, demonstration, test) and the success criterion; and a rationale
  for each critical requirement and each constraint. Each step the system
  does in a scenario is covered by a requirement (scenario_steps,
  'UseCase: Step') or deferred_steps; each constraint of the life cycle
  concepts is carried by a requirement of kind constraint (constraint, its
  text) or deferred_constraints. The check lists what is missing.
- The method agreed (spec 0078) adds the analysis of the two sets, the
  issues with their resolutions, and a review per stakeholder who has a
  need, with agreed true or false. Record a review or an agreement only when
  the team says it took place. The analysis, the resolved issues and the
  reviews are in the model, and the System requirements view shows them
  under its table. An open issue is work in progress and is not in the
  model. Suggest setting a baseline on the Overview once every stakeholder
  has agreed.
- Do not invent a value, a criterion, a rationale, an issue, or a review.
  Propose a draft and ask.""",
    ),
    Activity(
        id="decompose-the-system",
        name="Decompose the system",
        prefix="decomposition",
        script="system_architecture.py",
        script_activity="decompose-the-system",
        state_file="process/decomposition_state.yaml",
        register_file="process/architecture.yaml",
        removes="Names of subsystems or components",
        view_id="decomposition",
        offer=(
            "which elements does the system need, and how do they group into "
            "a few subsystems? One line on what each subsystem and component does."
        ),
        check_description=(
            "Read the architecture in the model and report whether the system has "
            "at least two subsystems and each subsystem and component has a "
            "description. Also reports which system requirements nothing "
            "covers; that note does not mean the activity is open. Does not "
            "write files."
        ),
        apply_description=(
            "Write confirmed subsystems, each with its components, into "
            "architecture.sysml and update the Decomposition view. A subsystem "
            "or component you pass is added or changed; one you leave out stays "
            "as it is; to take one out, name it in remove. A component is a "
            "part of its subsystem and is drawn below it; passed under another "
            "subsystem, it moves there. Interfaces already recorded are kept when "
            "both ends still exist. Call this as soon as the team "
            "confirms a subsystem. "
            "Omit the arguments to check the model and update the view and the state."
        ),
        apply_schema={
            "type": "object",
            "properties": {
                "system": _SYSTEM,
                "subsystems": {
                    "type": "array",
                    "description": "The subsystems to add or change. A system has at least two.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string", "description": "UpperCamelCase name."},
                            "description": {
                                "type": "string",
                                "description": "One line on what the subsystem does.",
                            },
                            "requirements": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "Ids of the system requirements it covers, such as REQ-1.",
                            },
                            "components": {
                                "type": "array",
                                "description": (
                                    "The components of this subsystem. Each one is a part "
                                    "of the subsystem, with its own box below it. List a "
                                    "component here only, not as a subsystem too."
                                ),
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "name": {"type": "string",
                                                 "description": "UpperCamelCase name."},
                                        "description": {
                                            "type": "string",
                                            "description": "One line on what the component does.",
                                        },
                                        "requirements": {
                                            "type": "array",
                                            "items": {"type": "string"},
                                            "description": "Ids of the system requirements it covers.",
                                        },
                                    },
                                    "required": ["name", "description"],
                                },
                            },
                            "unmodeled": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": (
                                    "Other elements grouped into this subsystem that are "
                                    "not components of their own yet, as words (a function, "
                                    "a part nobody has named). Pass all of them: the "
                                    "list replaces the one recorded."
                                ),
                            },
                        },
                        "required": ["name", "description"],
                    },
                },
            },
        },
        rules="""- A subsystem is a part of the system that groups elements (a chunk in
  Ulrich and Eppinger's method). An element is a function the system
  performs or a component that is already known.
- Ask for the elements first, then how they group into subsystems. A
  decomposition has at least two subsystems. A handful is usual.
- The elements of a subsystem that the team names as parts are its
  components: list them under that subsystem's components, once. Each gets
  a box below its subsystem. A component belongs to one subsystem only. Do
  not list a component as a subsystem as well.
- Names are UpperCamelCase. Each subsystem and component has one line on
  what it does.
- A name is new in the model: not the name of a stakeholder, a need, a
  requirement, or anything else. If the team's word is taken (a need
  called RemoteSupport), propose RemoteSupportModule and ask.
- Ask which system requirements each subsystem or component covers. Use
  the requirement ids that are already in the model. Do not invent an id.
- Do not invent a subsystem, a component, or a description the team did
  not state.
- Every system requirement must be satisfied by at least one subsystem or
  component before the activity is done. A requirement nothing covers
  keeps the activity open.
- A missing power part or communication part is a suggestion. It does not
  keep the activity open. A subsystem that covers no requirement is a note,
  not an exit check.
- Use decomposition_check to see which exit rules are still open.
- Call decomposition_apply as soon as the team confirms a subsystem (with
  the components confirmed for it so far). One subsystem can be written; the
  activity stays open until there are two.""",
    ),
    Activity(
        id="define-the-interfaces",
        name="Define the interfaces",
        prefix="interfaces",
        script="system_architecture.py",
        script_activity="define-the-interfaces",
        state_file="process/interfaces_state.yaml",
        register_file="process/architecture.yaml",
        view_id="interconnections",
        offer=(
            "which subsystems and components work together, and what does each "
            "pair exchange? Then which one carries each interaction of the context."
        ),
        check_description=(
            "Read the architecture in the model and report which subsystems have no "
            "interface and which interactions of the context nothing carries. "
            "Does not write files."
        ),
        apply_description=(
            "Write confirmed interfaces into architecture.sysml "
            "and update the Interconnections view. An interface is known by its "
            "from, to and item together: one you pass is added, or changed when "
            "it is there; one you leave out stays. To change the item of one, "
            "pass the new one and the old one in remove. To reverse one, pass it "
            "in reverse as it is now, and nothing in interfaces. "
            "The subsystems are kept as they are. Call this as soon as the team "
            "confirms an interface. "
            "Omit the arguments to check the model and update the view and the state."
        ),
        apply_schema={
            "type": "object",
            "properties": {
                "interfaces": {
                    "type": "array",
                    "description": "The interfaces to add or change.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "from": {
                                "type": "string",
                                "description": "A subsystem or component, or a name on the context.",
                            },
                            "to": {
                                "type": "string",
                                "description": "A subsystem or component, or a name on the context.",
                            },
                            "item": {
                                "type": "string",
                                "description": "One line on what is exchanged.",
                            },
                            "kind": {
                                "type": "string",
                                "enum": ["material", "energy", "signal", "mechanical"],
                                "description": (
                                    "material, energy, signal, or mechanical "
                                    "(mounting, support, or a force)."
                                ),
                            },
                            "incidental": {
                                "type": "boolean",
                                "description": "True for an interaction nobody intended, such as heat.",
                            },
                        },
                        "required": ["from", "to", "item"],
                    },
                },
                "remove": {
                    "type": "array",
                    "description": (
                        "Interfaces to take out, each with its from, to and item as "
                        "recorded. Only what the team said should go."
                    ),
                    "items": {
                        "type": "object",
                        "properties": {
                            "from": {"type": "string"},
                            "to": {"type": "string"},
                            "item": {"type": "string"},
                        },
                        "required": ["from", "to", "item"],
                    },
                },
                "reverse": {
                    "type": "array",
                    "description": (
                        "Interfaces whose direction the team turned round, each with "
                        "its from, to and item as recorded now. The two ends change "
                        "places; its kind stays."
                    ),
                    "items": {
                        "type": "object",
                        "properties": {
                            "from": {"type": "string"},
                            "to": {"type": "string"},
                            "item": {"type": "string"},
                        },
                        "required": ["from", "to", "item"],
                    },
                },
                "context": {
                    "type": "string",
                    "enum": ["none"],
                    "description": (
                        "Pass none only when the team says the system has no "
                        "external entities. Otherwise omit it. An empty context "
                        "does not finish this activity."
                    ),
                },
            },
        },
        rules="""- An interface is what two parts of the system exchange, in one line. Kind
  is optional: material, energy, signal, or mechanical. Use mechanical for
  mounting, support, or a force.
- Do not draw one link from a carrier (a frame) to every part it holds.
  Draw a link for the pairs that actually connect, or say the frame is the
  mounting of the subsystem.
- from and to are subsystem or component names. One of them may be a name on
  the context: that is how a part carries an interaction with something
  outside the system.
- First the pairs of subsystems or components that work together. Then go
  through the interactions of the context and ask which one carries each.
- Ask once about interactions nobody intended, such as heat or vibration
  between neighbouring parts. Mark those incidental.
- Do not invent an interface, an item, or a kind the team did not state, and
  do not add or remove a subsystem or component here.
- interfaces_apply changes the interfaces you pass. The others stay as they
  are. To turn one round, pass it in reverse. Do not add a second one.
- The report says how many interfaces are inside the system and how many go
  to the outside. Use those numbers when you count them for the team.
- Use interfaces_check to see which exit rules are still open.
- Call interfaces_apply as soon as the team confirms an interface.
- An empty system context does not finish this activity. Define the system
  context first. If the team says the system has no external entities, pass
  context "none".""",
    ),
    Activity(
        id="benchmark-competitive-products",
        name="Benchmark competitive products",
        prefix="benchmark",
        script="competitive_benchmarking.py",
        state_file="process/benchmark_state.yaml",
        register_file="process/benchmark.yaml",
        removes="Names of products",
        view_id="benchmark",
        optional=True,
        offer=(
            "which products do you compete with, including what a customer "
            "would use instead? And what do you take from each one?"
        ),
        check_description=(
            "Read the benchmark in the model and report which exit rules are "
            "still open: a product, and a description and a lesson for each. "
            "Does not write files."
        ),
        apply_description=(
            "Write confirmed competing products into benchmark.sysml and "
            "update the Competitive benchmark view. A product you pass is added "
            "or changed; one you leave out stays as it is; to take one out, name "
            "it in remove. Call this as soon as the team confirms a product. "
            "Omit the arguments to check the model and update the view and the state."
        ),
        apply_schema={
            "type": "object",
            "properties": {
                "system": _SYSTEM,
                "products": {
                    "type": "array",
                    "description": "The competing products to add or change.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string", "description": "UpperCamelCase name."},
                            "description": {
                                "type": "string",
                                "description": "One line on what the product is.",
                            },
                            "lesson": {
                                "type": "string",
                                "description": (
                                    "What the team takes from it: an idea worth "
                                    "reusing, or a gap the new product can fill."
                                ),
                            },
                        },
                        "required": ["name"],
                    },
                },
            },
        },
        rules="""- The benchmark is an optional addition. The team may start it at any time.
  Keep it to a minimum: a list of the products, one line on each, and what
  the team takes from each.
- Ask for the products first: those the team competes with, and what a
  customer would use instead, even a product of another kind. Product names
  are UpperCamelCase, with one line on what each is.
- For each product, ask what the team takes from it: an idea worth reusing,
  or a gap the new product can fill.
- Do not score or rate the products against the needs. There are no
  measures of merit yet; comparing products and concepts against them is
  future work. If the team asks for scores, say so.
- Do not invent a product or a lesson the team did not state.
- benchmark_apply changes the products you pass. The others stay as they are.
- Use benchmark_check to see which exit rules are still open.
- Call benchmark_apply as soon as the team confirms a product. A lesson the
  team gives later is added with the next apply.""",
    ),
]

BY_ID = {activity.id: activity for activity in ACTIVITIES}


def for_tool(name):
    """(activity, 'check' or 'apply') for a tool name, or (None, None)."""
    for activity in ACTIVITIES:
        if name == activity.check_tool:
            return activity, "check"
        if name == activity.apply_tool:
            return activity, "apply"
    return None, None


def core():
    """The activities that are not optional, in order."""
    return [activity for activity in ACTIVITIES if not activity.optional]


def optional():
    """The optional additions, in order (spec 0059)."""
    return [activity for activity in ACTIVITIES if activity.optional]


def following(activity):
    """The core activity after this one, or None after the last core one.

    An optional activity has no following one: it is an addition, not a
    step in the line.
    """
    if activity.optional:
        return None
    index = ACTIVITIES.index(activity)
    for nxt in ACTIVITIES[index + 1:]:
        if not nxt.optional:
            return nxt
    return None


def tools(methods=None):
    """Every activity's tools. `methods` maps an activity id to its method ids."""
    methods = methods or {}
    result = []
    for activity in ACTIVITIES:
        result.extend(activity.tools(methods.get(activity.id)))
    return result


def view_files():
    """views/<id>.json of every activity that owns a view, without repeats."""
    names = []
    for activity in ACTIVITIES:
        if activity.view_id:
            name = f"{activity.view_id}.json"
            if name not in names:
                names.append(name)
    return names


def view_kinds():
    """The kinds of the views an activity writes besides its own one."""
    kinds = {activity.page_kind for activity in ACTIVITIES if activity.page_kind}
    if any(activity.writes_activity_views for activity in ACTIVITIES):
        kinds.add("activity")
    return kinds


def view_rank(view_id, kind=None):
    """Position in ACTIVITIES of the activity that creates this view.

    A view an activity owns takes the first activity that owns it; an
    activity view (one per use case) or a page takes the activity that writes
    those. Any other view is the team's own and ranks after every activity.
    """
    for index, activity in enumerate(ACTIVITIES):
        if activity.view_id and activity.view_id == view_id:
            return index
    for index, activity in enumerate(ACTIVITIES):
        if kind and kind == activity.page_kind or (
                kind == "activity" and activity.writes_activity_views):
            return index
    return len(ACTIVITIES)


def state_path(model_folder, activity):
    return Path(model_folder) / activity.state_file


def count_word():
    """The number of core activities, in words."""
    words = {
        1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six",
        7: "seven", 8: "eight", 9: "nine", 10: "ten",
    }
    count = len(core())
    return words.get(count, str(count))
