# Spec 0014: Context diagram activity

**Status:** Implemented
**Author:** System
**Date:** 2026-11-30

Depends on spec 0012 (stakeholder analysis) and spec 0013 (system
requirements). This activity is now the first step in
`methodology/product-development.yaml`. Stakeholder analysis is second.
System requirements is third. It carries out the start of REQ-STK-001:
the team can begin from the project context before it writes needs.

## Summary

A guided activity, **Context diagram**, names the system of interest and
lists the people, external systems, and places that interact with it.
Each one gets a short line on what crosses the boundary. The activity
does not collect user needs.

The script mirrors the other activities: a YAML register, `check`, and
`apply`. `apply` writes a SysML v2 context: a `SystemContext` part that
composes the system and the external parts, and one connection per
interaction. The interaction line is the connection's `doc`, and the
explorer draws that text on the connector.

## User stories

1. **As a systems engineer**, I want to write down who and what sits
   outside the system before I talk about needs, so the boundary is
   explicit.
2. **As a reviewer**, I want a prompt about power, place, and
   maintenance, without the tool refusing a list I already confirmed.
3. **As someone using the explorer**, I want the system in the middle
   and the outside things around it, with the interaction on the line.
4. **As someone talking to the assistant**, I want a new project to
   start here, and I want stakeholder analysis to reuse a person that
   is already on the boundary.

## Acceptance criteria

- [x] `methodology/product-development.yaml` lists Context diagram first,
      with steps, kinds (`person`, `system`, `environment`), prompts, and
      exit rules. Stakeholder analysis is order 2. System requirements
      is order 3.
- [x] `check` prints the method, the entities, the exit rules, and the
      prompts, and writes nothing. The prompts are: who or what supplies
      power, data, or material; where it is used, stored, or transported;
      who maintains or disposes of it. They do not change the exit code.
- [x] `apply` on a well-formed register writes `context.sysml`: abstract
      `ExternalEntity`, `Person`, `ExternalSystem`, and `Environment`; a
      part def for each entity that is not already defined elsewhere,
      specializing its kind; the system part def when it is not already
      defined; and `part def SystemContext` with `part system : <System>`,
      one part per entity, and one `connection` per interaction. The
      interaction line is the connection `doc`. Direction `out` connects
      the system to the entity. `in`, `both`, and an omitted direction
      connect the entity to the system.
- [x] A part def that already exists is imported and is not defined
      again. In the example, `InfusionPump`, `Surgeon`, and `Patient`
      stay in `stakeholders.sysml`. When `context.sysml` already defines
      a name, stakeholder analysis imports `Context` and does not write
      that part def. When it does not, stakeholder analysis output is
      unchanged. `SystemContext` is the boundary. `OperationalContext`
      lists who has a stake, including roles that do not cross the
      boundary.
- [x] The system is named and has a one-line purpose, at least one
      external entity is listed, every entity has a kind, and every
      entity has an interaction line, before the activity is done. A
      gap leaves the activity open and still writes the model. A
      malformed register writes no SysML.
- [x] `apply` adds or updates the **Context** view: the system in the
      middle, the entities on a circle, labelled connections. Other view
      files are not modified. A position already saved for an element
      that remains on the view is kept.
- [x] Where a connection has a `doc`, that text is the connector label.
      A connection with no `doc` keeps the name and port label.
- [x] The assistant has `context_check` and `context_apply`. A folder
      with no activity state opens on the context diagram. When the
      context diagram is finished and stakeholder analysis has not
      started, the opening names stakeholder analysis.
- [x] `methodology/example` has a context register and generated output
      for the infusion pump: surgeon, patient, nurse, power supply,
      hospital network, operating room, and a service technician.

## Design

### Method

1. Name the system of interest and write one line of purpose.
2. List everything outside it that interacts with it. Tag each as
   person, system, or environment.
3. For each, write one short line on what flows or happens across the
   boundary. Direction (`in`, `out`, or `both`) is optional.

### Exit

- `has-system` — the system is named and has a one-line purpose.
- `has-entity` — at least one external entity is listed.
- `each-has-kind` — every entity is tagged as person, system, or
  environment.
- `each-has-interaction` — every entity has an interaction line.

### Prompts

The three prompts are always printed. They are not exit rules.

### Files

| Path | Role |
| --- | --- |
| `process/context.yaml` | The register the team edits |
| `context.sysml` | Generated SysML |
| `views/context.json` | The Context view |
| `process/context_state.yaml` | Open or done, separate from `process/state.yaml` |

### View

The view lists the system part def and the entity part defs. It does
not list `SystemContext` or the usages, so the diagram shows the
type-level connectors and not the composition diamonds. The system is
at the center. Entities are placed on a circle. A saved position is
kept. The example has no `layout.json`, so the Context view is the one
that opens.

### Reconciliation

`SystemContext` and `OperationalContext` are different part defs.

- Context-first: context defines the system and the people on the
  boundary. Stakeholder analysis imports them and adds the people who
  have a stake but do not cross the boundary (for example a notified
  body).
- Stakeholder-first: stakeholder analysis defines the system and the
  stakeholders. Context imports the names it shares and defines only
  the new entities. The example is this case, so
  `stakeholders.sysml` and `user_needs.sysml` stay as they were.

The kind of a reused name is recorded in the context register. The
existing part def is not rewritten, so a stakeholder who specializes
`Customer` stays a `Customer`.

### Assistant

`context_check` and `context_apply` sit with the other activity tools.
`apply` with arguments writes `process/context.yaml` after validation,
then runs the script. Kind words such as "external system" and "place",
and directions such as "input", are accepted at the tool and stored as
the register ids. The script itself stays strict.

A node that already has a saved position is not moved when the viewer
reloads after an assistant edit, so the circle this tool writes survives
that reload.
