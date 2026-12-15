# Spec 0111: Use cases and who takes part

**Status:** Implemented
**Date:** 2026-12-15

Requirements: REQ-ACTV-038, REQ-ACTV-039, REQ-ACT-011, REQ-ASSIST-031
(new); REQ-VIEW-011 (changed).

## Problem

A stakeholder connected to a use case and a swimlane in its activity are
the same `actor` line in the SysML text. The tool does not help the team
use that:

- Define operational scenarios goes straight to the steps of one use. The
  team never sees the list of use cases with the stakeholders of each, so
  a missing use case is not noticed. In the bread maker project three
  stakeholders interact with the product and are in no use case.
- A stakeholder connected to a use case who does nothing in it is not
  reported.
- **Add stakeholder** in an activity is a text field. A typing mistake
  defines a new person in the model.
- On a use-case view, **Connect actor** offers the parts of the context
  package and leaves out the stakeholders, and **Add stakeholder** writes
  past the stakeholder register.

## Decision

This is the first part of Define operational scenarios, not a new guided
activity. Both parts come from TP02-A02, the method already began with
"name one use and who takes part", and both write the same `actor` lines.
A separate activity would ask the team for the same people twice.

## Behavior

**Steps.** The default method gets a first step: list the uses of the
product and who takes part in each. The exit rules do not change, so an
activity that is done stays done.

**Use cases view.** `apply` writes `views/use-cases.json`, named "Use
cases": every use case, everyone connected to one, and every stakeholder
who interacts with the product (`interacts: true`, not internal) and is in
none yet. The system is left out: every use case is about it, and the
connections of the context would join everyone to it, so a person in no
use case would not stand out. On a later run the view keeps its positions, its name and what
the team added; new elements are added, and elements that are no longer in
the model are taken out. When nothing changes the file is not written. The
view is listed before the activity views.

**Notes that do not block.** `check` and `apply` list, and the state file
keeps under `hints`:

- each stakeholder connected to a use case who does no step in it or in
  its sub-activities, once that use case has steps;
- each stakeholder who interacts with the product and is in no use case.

Nothing is removed automatically: a team often connects someone first and
adds their steps later.

**Add stakeholder in an activity.** The form is a list of the stakeholders
and external systems in the model that have no lane yet, with **Someone
new…** at the end. A name is typed only after choosing that. Internal
stakeholders are not listed. **Decision**, **Fork** and **New activity**
refuse a name that is not in the model and say to use **Add stakeholder**.

**Use-case view.** **Connect actor** offers the same list. **Add
stakeholder** adds to the stakeholder register when the project has one.

**Assistant.** It starts with the uses and who takes part, then takes one
use and its steps. In a project with a stakeholder or context register,
`edit_activity` does not write a lane for someone who is not in the model
unless `newPerson` is true, which the assistant sets after the team says
the person is new. After a step is edited the chat opens that activity.

## Not in scope

- Removing an empty lane automatically.
- A drawn use case diagram with ellipses and stick figures (NOTATION.md N8).

## Tests

- `OperationalScenariosTests.test_use_cases_view_*`
- `OperationalScenariosTests.test_notes_*`
- `UseCaseParticipantTests`
