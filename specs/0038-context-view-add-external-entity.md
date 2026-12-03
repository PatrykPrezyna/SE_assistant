# Spec 0038: Add an external entity on the Context view

**Status:** Implemented
**Date:** 2026-12-02

Requirements: REQ-CTX-008.

## Problem

The Context view shows the system of interest and the people, systems,
and places around it. Until now the only way to add one was the chat or
`context_diagram.py` with a hand-edited register. A team drawing the
context wants to add an entity on the diagram itself.

## What SysML calls it

SysML has no "context element". In SysML v1 the outside world is
usually Actors (people) and Blocks marked «external». In SysML v2 an
`actor` is a role inside a use case or requirement, not a thing you
place on a context diagram. The context activity (spec 0014) models
each thing outside the boundary as an **external entity**:

- a `part def` that specializes `ExternalEntity` through its kind:
  `Person`, `ExternalSystem`, or `Environment`;
- a `part` usage inside `part def SystemContext`;
- a `connection` to `system` whose `doc` is the interaction line.

The diagram adds the same thing, so the action is called **Add external
entity**.

## Behavior

- In Edit mode, a context view (a block View whose name or id contains
  "context", `isContextView`) shows a bar with **Add external entity**.
  Right-clicking the canvas offers **Add external entity…** as well.
- The dialog asks for a name, a kind (Person, External system,
  Environment, or not set), an optional interaction line, and a
  direction (in, out, both, or not set). The kinds come from the method
  in use (`GET /api/context`).
- `context.sysml` and the Context view are generated from
  `process/context.yaml`, and a hand edit of `context.sysml` is
  overwritten on the next run. So the server adds the entity to the
  register and runs `context_diagram.py apply`, the same as the chat.
  The register is rewritten by the YAML writer, so its comments are not
  kept (the chat's apply does the same).
- A name such as "power supply" is stored as `PowerSupply`. A name that
  is already on the context, or that is the system, is refused. A bad
  kind, direction, or an interaction line with a comment delimiter is
  refused. A refused edit writes nothing.
- An edit that would add a parser warning is rolled back.
- When there is no register yet, one is started. Its system is the one
  the stakeholder register names, or `SystemOfInterest`.
- When `context.sysml` exists and was not written by the context tool,
  the edit is refused: the model was written by hand, and a generated
  file would define the context a second time.
- The new entity is put on the open view. From the right-click menu it
  sits where the canvas was clicked; from the bar it is placed beside
  the others. The connection to the system appears with it.
- Undo puts the register, `context.sysml`, and the state file back
  (`restore_files`, which accepts `process/*.yaml`), and restores the
  view.

## API

- `GET /api/context` → `{editable, reason, kinds: [{id, label}],
  directions, entities}`.
- `POST /api/context` with `{action: "add_entity", name, kind?,
  interaction?, direction?}` → the shape of `/api/model/edit`: `ok`,
  `message`, `changed`, `files` (`{name, before, after}`), `addedIds`,
  `showIds`. A refusal is 400 with `{ok: false, error}`.

## Tests

- `ContextEditTests.test_add_entity_goes_through_the_register`
- `ContextEditTests.test_refused_entity_writes_nothing`
- `ContextEditTests.test_hand_written_context_is_not_edited`
- `ContextEditTests.test_new_register_takes_the_system_from_the_stakeholders`
- `ContextEditTests.test_http_options_add_and_undo`
- `ContextEditDomTests.test_context_view_in_edit_mode_shows_the_bar`
- `ContextEditDomTests.test_other_view_hides_the_bar`
