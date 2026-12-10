# Spec 0037: Edit stakeholders and needs on the Stakeholders view

**Status:** Implemented
**Date:** 2026-12-02

Requirements: REQ-ACTV-017, REQ-ACTV-018.

## Problem

The Stakeholders view shows each stakeholder and the needs they stated.
The only way to change it was the chat, or editing
`process/stakeholders.yaml` and running `stakeholder_analysis.py` again.
The diagram could not add a stakeholder or a need, and could not change
which stakeholder a need belongs to.

`stakeholders.sysml` and `stakeholder_needs.sysml` are generated from the
register. A hand edit of either file is overwritten on the next run, so
the diagram must edit the register, not the SysML.

## Behavior

With Edit on, on the view whose id is `stakeholders`, a bar at the bottom
offers:

- **Add stakeholder**: name, optional short description, category
  (from the methodology, or Other, or not set), and relation (from the
  methodology, or not set). "the anesthetist" is stored as
  `TheAnesthetist`.
- **Add need**: the stakeholder who states it (the selected stakeholder
  by default), the need as a sentence, and an optional short name. With
  no short name, one is made from the words after "needs". The id is the
  next free `NEED-<n>`.
- **Connect**: select a stakeholder or a need, press Connect, then click
  the other end. A stakeholder must meet a need. Escape cancels.
- **Delete connection**: select a stakeholder line and press the button,
  or right-click the line and choose Delete connection.

Every edit changes the register and runs the stakeholder tool:
Identify stakeholders always, and Define stakeholder needs when its
state file exists or the edit is about needs. The view keeps its saved
positions. A new stakeholder goes under the others, a new need beside
its stakeholder. Undo puts the register, the SysML, and the state files
back.

## Register: a need with more than one stakeholder

In SysML v2 a requirement may have several stakeholder parameters. The
register lists each need under one stakeholder. A need may add
`also_stated_by`, a list of other stakeholder names:

```yaml
- id: NEED-2
  name: StableTemperature
  text: The surgeon needs the temperature to remain stable.
  also_stated_by:
    - Nurse
```

The tool writes one `stakeholder <role> : <Name>;` line for each, and
the doc said "Stakeholders: Surgeon (Customer), Nurse (Customer)." (spec
0071 drops that sentence: the `stakeholder` lines say it). A name
that is not on the list is a register error. A stakeholder who only
shares a need counts as having one for the exit rule "each stakeholder
has a need".

- **Connect** adds the stakeholder to `also_stated_by`.
- **Delete connection** removes a name from `also_stated_by`. When the
  line is to the stakeholder the need is listed under, the need moves to
  the first name in `also_stated_by`.
- The last connection of a need is refused: "StableTemperature has no
  other stakeholder." A need is always stated by someone. To move a need,
  connect the new stakeholder, then delete the old line.

The chat keeps the field: a needs apply carries `also_stated_by` over,
and a stakeholder apply that removes a person drops that name from every
`also_stated_by`.

## When the view cannot edit

A project whose `stakeholders.sysml` or `stakeholder_needs.sysml` was
written by hand (no generated header) and has no register is not edited.
The bar says why and its buttons are off. An empty project starts a
register with the first stakeholder.

If the tool refuses the register, or the regenerated model adds a parser
warning, every file is put back and the bar shows the reason.

## Server

- `GET /api/stakeholders`: `{editable, reason, stakeholders, needs,
  nextNeedId, categories, relations}`.
- `POST /api/stakeholders`: `{action: add_stakeholder | add_need |
  connect | disconnect, ...}`. The result has the shape of
  `/api/model/edit`: `ok`, `message`, `changed`, `files` (before and
  after, for undo), `addedIds`, `showIds`. Hosted mode commits the
  changed files as the signed-in user.
- `restore_files` on `/api/model/edit` also takes `process/*.yaml`, so
  undo can put the register and state files back. Other paths are still
  refused.

## Out of scope

Renaming or deleting a stakeholder or a need from the diagram. The chat
and the register still do that.

## Tests

- `StakeholderViewEditTests` (add, connect, disconnect, undo, hand-written
  model, empty project, `also_stated_by` in the tool, the chat prune, the
  HTTP routes)
- `StakeholderBarDomTests.test_connect_click_sends_one_stakeholder_and_one_need`
