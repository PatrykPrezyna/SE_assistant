# Spec 0013: System requirements activity

**Status:** Implemented
**Author:** System
**Date:** 2026-11-30

Depends on stakeholder analysis and on the derive edge in
REQ-PARSE-004. Spec 0014 places the context diagram first, so this
activity is now third in `methodology/product-development.yaml`.
This is a step of FEAT-005 / REQ-ASSIST-007.
It carries out REQ-STK-005 for user needs: the needs file is the input
to a later activity.

## Summary

A second guided activity, **System requirements**, follows stakeholder
analysis. The team picks a stakeholder need and writes what the system
shall do. A need says why. A system requirement says an observable
property. The design, later, says how.

The script mirrors stakeholder analysis: a YAML register, `check`, and
`apply`. `apply` writes standard SysML the explorer can draw and edit,
including the book-form derivation connection. BUG-008 is the gap that
stopped that form from drawing.

## User stories

1. **As a systems engineer**, I want to turn each stakeholder need into
   one or more system requirements, so the model says what the system
   shall do and traces it back to the need.
2. **As a reviewer**, I want a hint when a statement is vague, compound,
   or not in an EARS shape, without the tool refusing to write the
   requirement I already confirmed.
3. **As someone using the explorer**, I want those requirements on a
   view next to the needs they come from, so I can read the trace and
   move the boxes.
4. **As someone talking to the assistant**, I want it to know this
   activity the same way it knows stakeholder analysis, so the chat can
   start it after the needs exist.

## Acceptance criteria

- [x] `methodology/product-development.yaml` lists System requirements
      after Stakeholder analysis, with steps, EARS patterns, and exit
      rules.
- [x] `check` prints the method, the exit rules, and non-blocking hints,
      and writes nothing. Hints cover a missing `shall`, a vague word,
      an `and/or` compound, a text that matches no EARS pattern, and a
      need with neither a requirement nor a deferred reason.
- [x] `apply` on a well-formed register writes `system_requirements.sysml`:
      a `SystemRequirement` definition, one requirement usage per
      requirement, `subject` the system, the text in `doc`, and
      `#derivation connection { end #original ::> need; end #derive ::> req; }`.
- [x] Every need from `user_needs.sysml` has at least one system
      requirement or an explicit deferred reason before the activity is
      done. A gap leaves the activity open and still writes the valid
      requirements. A malformed register writes no SysML.
- [x] `apply` adds or updates the **System requirements** view (needs
      beside the requirements derived from them) and does not modify
      other view files. A position already saved for an element that
      remains on the view is kept.
- [x] The parser reads that derivation connection and draws a derive
      edge from the requirement to the need. It also reads
      `#refinement dependency` and `#trace dependency` (`from` / `to`).
      BUG-008 is fixed.
- [x] The assistant has `system_requirements_check` and
      `system_requirements_apply`. When stakeholder analysis is finished
      and system requirements has not started, the opening names System
      requirements and asks which need to start with.
- [x] `methodology/example` has a register and generated output for the
      needs in that folder, including Patient's NEED-5. The tool reads
      whatever `user_needs.sysml` lists.

## Design

### Method

1. Pick a stakeholder need from `user_needs.sysml`.
2. Write one or more system requirements. The subject is the system.
   The text is `The <system> shall ...`, using an EARS pattern as a
   guide: ubiquitous; event-driven `When ...`; state-driven `While ...`;
   unwanted `If ..., then ...`; optional `Where ...`. Singular,
   verifiable, and not a design prescription.
3. Record the derive trace back to the need.

Exit: stakeholder needs are available, and every need has at least one
system requirement or a deferred reason.

### Register

`process/system_requirements.yaml`. `system` is the UpperCamelCase
system of interest. Each requirement has `id` (`REQ-1`), `name`, `need`
(a need id), and `text`. `deferred` is a list of `{need, reason}`.

The need ids and names are read from `user_needs.sysml`, not invented.
Progress is stored in `process/system_requirements_state.yaml` so a
re-run of stakeholder analysis can keep writing `process/state.yaml`.

### SysML and the view

The generated file is ordinary requirement usages. The explorer shows
the doc, draws the derive edge, and lists the elements on the System
requirements view. Edit mode moves those boxes. The next `apply` keeps
a saved position and rewrites the SysML from the register, the same
contract as stakeholder analysis.

The view is two columns: each need on the left, the requirements
derived from it on the right. Other files in `views/` are not written.

### Parser

`#derivation connection` may be named. The `#original` end is the need
(the source). The `#derive` end is the requirement (the client). The
edge is the same derive edge as `#derivation dependency from <req> to
<need>`. Quoted short names and declared names both resolve.

`#refinement dependency` and `#trace dependency` use the same
`from` / `to` direction. They become refine and trace edges. An end
that does not resolve is dropped with a warning.

### Assistant

The methodology file is already in the prompt, so the new activity is
part of that context. The opening is the start-here guidance: continue
an open system-requirements activity, or, when only stakeholder
analysis is finished, offer System requirements. The suggestion chips
follow that opening. After apply, the viewer opens the System
requirements view when new requirement usages appeared. In hosted
mode the chat commit also includes `process/*.yaml` and
`views/system-requirements.json`, so the register and the table
survive a restart.

## Non-goals

- Requirements quality scoring, tradespace, risk, or verification
  (the rest of FEAT-005).
- A general check that every method output is consumed.
- Editing requirement sentences by typing on the diagram. The text is
  changed in the register, then `apply` rewrites the SysML. Positions
  and the other views stay.
- Rewriting stakeholder analysis or its section of the activities file.
