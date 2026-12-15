# Spec 0076: Operational and other life cycle concepts, a second method for the scenarios

**Number:** This file and `0076-rename-and-describe-from-the-right-click-menu.md` both use 0076. They were not renamed, so existing links keep working. This file is the life-cycle method (REQ-ACTV-030). The other is rename and describe from the right-click menu (REQ-VIEW-049).

**Status:** Implemented
**Date:** 2026-12-10

Requirements: REQ-ACTV-030 (and REQ-ACTV-001, REQ-ACTV-006).

## Summary

Define operational scenarios carries out CA04 "Develop the operational and
other life cycle concepts" of the Tailored Activity Repository (rules
version 8, spec 0075; called the Reference Activity Repository until
10 December 2026). Its default method, the process flow of one use,
guides two of the entry's tasks: INCOSE-024 (scenarios) and INCOSE-026
(user interactions). The author asked for a second, more complete method
that covers all the tasks of the entry.

First, on 10 December 2026, the tasks of CA04 that fall under an exclusion
criterion were taken out of the repository. INCOSE-029, "Identify risks
associated with management, development, operations, and disposal", is
excluded by EC2: it is risk management, the work of project management.
Claude made this judgement and the author has not checked it yet. The
system requirements that relate to risks stay in CA06 (INCOSE-052). CA04
now has four tasks: INCOSE-023, -024, -026 and -028.

## The method

`life-cycle-concepts`, "Operational and other life cycle concepts",
`extends: process-flow`. Source: INCOSE handbook, 5th edition, p. 108. The
steps are the tool's own.

| Step | Task |
| --- | --- |
| The four steps of the process flow | INCOSE-024, -026 (as before) |
| Go through the life cycle stages; each gets a scenario or a reason why it does not concern the product | INCOSE-024, "across all life cycle stages" |
| For each person who does a step, note what they must know or be able to do, and what is easy to get wrong | INCOSE-026, "considering usability" |
| List the constraints on the solution and where each comes from, or say there are none | INCOSE-028 |
| Write the operational concept last: one paragraph | INCOSE-023 |

**Stages.** Transition (delivery, installation, putting into service),
operation, maintenance, and disposal. These are the four processes of the
handbook that follow verification. EC4 excludes the work of those
processes, but not the concepts of them that are developed now.
Production is not a stage here: the production system is the work of
another function (EC2 excludes PDD6-A01 and -A03).

**Exit rules.** The method adds four rules to the three of the process flow:
`each-stage-considered`, `each-person-has-usability`, `constraints-listed`
and `has-operational-concept`. A performer counts as a person unless the
context says it is the system, an external system or an environment.

## The register

`process/life_cycle_concepts.yaml` (the activity's `register`). The default
method does not read it, and a switch to the default method keeps it
(spec 0027).

```yaml
stages:
  - stage: operation
    scenarios:
      - DeliverInfusion        # use cases in the model
  - stage: disposal
    not_relevant: Returned to the maker.
usability:
  - performer: Nurse
    skills: Knows the infusion protocol.
    pitfalls: Stopping late.   # optional
constraints:
  - text: Runs on the 230 V hospital supply.
    source: Hospital           # optional
# or instead: no_constraints: <why there are none>
operational_concept: One paragraph.
```

The script refuses a register, and writes nothing, when it has an unknown
entry, an unknown or repeated stage, a stage with both scenarios and a
reason (or neither), a use case that is not in the model, a person who
does no step, a constraint without text, or both constraints and
`no_constraints`. `apply` writes the state only. The state gets
`life_cycle`, a summary of the register.

**No SysML.** The register is a working record, not a third set of
statements. The author's approach keeps two sets: the stakeholder needs
and the requirements. The team turns a constraint into a system
requirement in Define system requirements (CA06, INCOSE-051 "Define
necessary constraints"). Whether the operational concept and the stages
should also go into the model, for example as documentation on the system
and the use cases, is left open.

## The assistant

`scenarios_apply` takes `stages`, `usability`, `constraints`,
`no_constraints` and `operational_concept`, besides `method`. A part that
is passed replaces the saved part; a part that is left out is kept, so the
team can go stage by stage. With no arguments the tool records the state
as before. The rules tell the assistant to draw a scenario with
`edit_activity` before naming it in a stage, and to invent nothing.

## Repository references

The `reference` of the activity names INCOSE-023, -024, -026 and -028.
INCOSE-023 and -028 are guided only under the second method. In
`systems-engineering-task-map`, CA04 can then be recorded as
`implemented`, with that note.

## Tests

- `OperationalScenariosTests.test_second_method_extends_the_process_flow_with_the_life_cycle`
- `OperationalScenariosTests.test_second_method_is_open_until_the_register_is_complete`
- `OperationalScenariosTests.test_a_register_that_names_what_is_not_in_the_model_is_refused`
- `AssistantTests.test_the_assistant_writes_the_life_cycle_concepts_part_by_part`
- `OperationalScenariosTests.test_methodology_places_scenarios_between_context_and_needs` (the four tasks and the register)
