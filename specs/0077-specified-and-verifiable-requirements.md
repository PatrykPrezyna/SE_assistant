# Spec 0077: Specified and verifiable requirements, the second method of the system requirements

**Status:** Implemented
**Date:** 2026-12-10

Requirements: REQ-ACTV-031 (and REQ-ACTV-001, REQ-SYSREQ).

## Summary

Define system requirements carries out CA06 "Define system requirements and
product specifications" of the Tailored Activity Repository (rules version
8). On 10 December 2026 the author excluded seven of its tasks, the work of
the handbook's technical management processes (EC2) and the validation
criteria (EC4). This leaves 18 tasks. The default method, `ears`, guides
five of them:
- INCOSE-049: the needs it starts from (since this spec, the pick step also
  names the scenarios and the life cycle concepts);
- INCOSE-050: functions with their performance;
- INCOSE-054: capture with attributes;
- INCOSE-042 and -061: the derive traces.

The author chose two further methods, one built on the other (option B of
10 December 2026). This spec is the first; spec 0078 is the second.

## The method

`specified`, "Specified and verifiable requirements", `extends: ears`.
Sources:
- INCOSE handbook pp. 113-114 (INCOSE-048, -050 to -054, -060);
- Ulrich and Eppinger pp. 95-103, PDD6-M11 steps 1 and 3 (the metrics, and
  the marginally acceptable and ideal values).

Step 2 of PDD6-M11 is the benchmark (spec 0042), and step 4 is a
reflection. The steps are the tool's own.

| Step | Task |
| --- | --- |
| Cover each step the system does in a scenario, or defer it | INCOSE-048, functional boundary |
| Turn each constraint of the life cycle concepts (spec 0076) into a requirement of kind constraint, or defer it | INCOSE-051 |
| Give each requirement its kind: function, performance, constraint, interface | INCOSE-050, -051 |
| For performance: metric, unit, marginally acceptable and ideal value | INCOSE-050; PDD6-M11 steps 1, 3 |
| Mark it critical (safety, regulation, risk) or none | INCOSE-052 |
| Verification method (inspection, analysis, demonstration, test) and success criterion | INCOSE-053 |
| Rationale of each critical requirement and each constraint | INCOSE-060 |

## The register

The same file, `process/system_requirements.yaml`. Each requirement may
carry these fields:
- `kind`, `critical`, `verification` (from the vocabularies of the
  methodology file);
- `metric`, `unit`, `marginal`, `ideal`, `criterion`, `rationale`;
- `scenario_steps`, a list of `UseCase: Step`;
- `constraint`, the text of a constraint in `process/life_cycle_concepts.yaml`.

Two new parts of the register: `deferred_steps` (`step`, `reason`) and
`deferred_constraints` (`constraint`, `reason`). A value outside a
vocabulary, a step that is not in a scenario, or a constraint that is not
in the life cycle register is an error, and nothing is written. The steps of
the system are those in its lane: the performer is the system of the
register.

**Exit rules added:**
- `each-system-step-covered`
- `each-constraint-carried`
- `each-requirement-has-kind`
- `each-performance-has-target`
- `each-requirement-has-criticality`
- `each-requirement-has-verification`
- `each-critical-has-rationale`

Without scenarios or a life cycle register, the first two have nothing to
check and are met.

**SysML.** It is unchanged: the attributes stay in the register, the state
(kind, criticality and verification for each requirement) and the report.
The text of a requirement still says its value. Writing the attributes into
the model is left open.

## The assistant

`system_requirements_apply` takes the attributes on each requirement and
the two new parts. A part of the register that the call omits is now kept
as saved. Before, a call without `requirements` emptied the list. The rules
tell the assistant to invent no value, criterion or rationale.

## Tests

- `SystemRequirementsTests.test_three_methods_from_ears_to_agreed`
- `SystemRequirementsTests.test_specified_is_open_until_every_requirement_is_specified`
- `SystemRequirementsTests.test_a_register_naming_what_is_not_there_is_refused`
- `AssistantTests.test_a_review_alone_keeps_the_saved_requirements`
- `AssistantTests.test_tools_offer_method_only_where_there_is_a_choice`
