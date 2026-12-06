# Spec 0031: Activity diagrams have no item flows

**Status:** Implemented
**Date:** 2026-12-02

**Superseded in part:** spec 0043 moves the repository references to rules version 6 of the Reference Activity Repository (CA11 is now CA05).

Requirements: REQ-ACT-001, REQ-ACT-005.

Supersedes the item-flow parts of specs 0002, 0006 and 0026.

## Problem

An activity diagram could show what one step hands to the next: a
dashed arrow from `flow source.item to target.item`, with `out item` /
`in item` on the two actions. The method asked the team to "mark what
is handed from one step to the next". For the team of a small company
this is one notion too many. The order of the steps and who does each
is what they need from a scenario, and the item flows made the diagram
and the method harder to follow.

The item flows did not come from the combined activity map
(`systems-engineering-task-map`, CA11). Its tasks (INCOSE-024, define
the operational scenarios; INCOSE-026, identify the user interactions)
say nothing about items handed between steps. The wording was this
repository's own reading of the process flow diagram.

## Behavior

- The activity diagram does not draw item flows. The dashed arrow and
  its item label are gone.
- The activity bar has no **Item flow** button. `POST /api/activity`
  refuses `op: "add-flow"` as an unknown operation, and the assistant's
  `edit_activity` tool no longer offers it.
- A model that already has `flow` lines and `out item` / `in item` pins
  still loads with no warning. The editor keeps those lines when it
  rewrites the activity, and renames and deletes still update them, so
  nothing in a model is lost silently. They are not drawn.
- Define operational scenarios (method `process-flow`) no longer asks
  what is handed over. The summary and the `arrange` step say only the
  order and who does each step. The state file has no `handovers` count.
- The assistant's rules for the activity no longer mention handovers.
- The example model (`methodology/example/scenarios.sysml`) has no item
  flows.

## Tests

- `ActivityRenderingTests.test_item_flows_are_not_drawn`
- `ActivityDirectEditTests.test_add_flow_is_refused`
- `ActivityDirectEditTests.test_viewer_keeps_the_activity_bar_and_offers_direct_edits`
  (no Item flow button)
- `ActivityDirectEditTests.test_rename_updates_successions_performs_and_flows`
  (existing flow lines are kept and renamed)
- `OperationalScenariosTests.test_apply_reproduces_the_example_state_and_leaves_the_model`
  (no `handovers` in the state)
