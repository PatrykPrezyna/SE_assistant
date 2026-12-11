# Spec 0092: A logical component's text is its description

**Status:** Implemented
**Date:** 2026-12-11

Requirements: REQ-ACTV-035.

Changes spec 0088 ("The doc keeps its 'Covers:' sentence").

## Problem

Decompose the system and Define the interfaces wrote into the `doc` of
each subsystem and component, after its description, the requirements
it covers ("Covers: REQ-3, REQ-4, REQ-5.") and its interfaces to things
outside the system ("Outside the system: to Classroom: Visual/sensor
scanning of environment (signal)."). Since spec 0088 the part also has
one `satisfy` per covered requirement, and the interfaces are in the
register. The detail card and the tooltip showed that list a second
time next to the description, which made the text hard to read.

## Behavior

- The `doc` of a subsystem or component is its description.
- A requirement the part covers is named in the text ("Covers: ...")
  only when no `satisfy` is written for it: when
  `system_requirements.sysml` does not exist, or the id is not one it
  defines. That way, nothing the team entered is lost.
- "Components not modeled yet: ..." stays, because those components are
  not in the model.
- An interface to something outside the system is no longer written
  into the text. It stays in `process/architecture.yaml` and is listed
  by the activity's report. The comment at the top of
  `architecture.sysml` says so.
- The example's `architecture.sysml` is regenerated.

## Known limit

An interface to something outside the system is now in no `.sysml` file
(BUG-031). Fixing that means drawing it as a connection, which needs a
definition in which a subsystem and a context entity are both parts.

## Tests

- `SystemArchitectureTests.test_example_parses_with_parts_and_labelled_connections`
- `SystemArchitectureTests.test_apply_reproduces_the_example`
- `SystemArchitectureTests.test_covered_requirements_are_satisfied_and_traced` (the "Covers:" fallback)
- `AssistantTests.test_chunks_and_interfaces_are_two_tools_on_one_register`
- `EndToEndFlowTests` (its `_assert_architecture`)
