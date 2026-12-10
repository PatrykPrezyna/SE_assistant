# Spec 0040: A Traceability view replaces the Default view

**Status:** Implemented
**Date:** 2026-12-02

Requirements: REQ-VIEW-001, REQ-VIEW-020.

**Superseded in part:** spec 0062 takes the part definitions of the `Architecture` package off the fourth column. Only what satisfies a requirement is there. Its rules win where this spec says otherwise.

## Problem

A folder without views got a "Default" view seeded once with every
definition the parser found. The list went stale as soon as an activity
added an element, it mixed the categories the method keeps apart, and
it showed no thread from a stakeholder to the design. Every other View
is owned by the method activity that writes it (spec 0036); the Default
view was owned by nobody.

## Behavior

- A folder with no views gets one **Traceability** view
  (`views/traceability.json`, `"kind": "traceability"`) instead of a
  Default view. Deleting the last view creates a Traceability view too.
- The explorer, not the team, keeps its members. Each time the view is
  read (`GET /api/views/traceability`, the listing's element count, and
  `--publish`), its members are worked out from the current model, in
  five columns, left to right:
  1. **Stakeholders**: what a need names with `stakeholder`, and every
     concrete part or actor definition that specializes `Stakeholder`
     (not the abstract categories, and not the system of interest).
  2. **Stakeholder needs**: requirements that name a stakeholder, and
     requirements in a package whose name contains "Need".
  3. **Requirements**: every other requirement.
  4. **Elements**: what satisfies a requirement, and the concrete part
     definitions of a package named "Architecture".
  5. **Verification**: verification definitions and cases, and whatever
     verifies a requirement.
- The requirement definitions that only type other requirements
  (`StakeholderNeed`, `SystemRequirement`) and usage nodes are left out.
- Within a column, needs follow the stakeholder they name and
  requirements follow the need they derive from, so the trace reads
  across. Everything else keeps model order.
- A member with a saved position keeps it. A new member is placed at
  the bottom of its column. A member that left the model leaves the
  view.
- Elements added with **Show related** are kept while they are in the
  model.
- The edges are the model's own: `stakeholder`, `derive`, `satisfy`,
  and `verify`. An element without a `satisfy` relation is shown in its
  column without a line.
- When the model reloads in the explorer (an activity apply, a model
  edit), an open Traceability view picks up the new members without a
  page reload.
- The Traceability view is listed after the activities' views.
- The example project (`methodology/example`) has
  `views/traceability.json` and no `views/default.json`.

## Tests

- `TraceabilityTests.test_members_fall_in_five_columns`
- `TraceabilityTests.test_saved_positions_are_kept_and_new_members_appended`
- `TraceabilityTests.test_vanished_members_leave_and_show_related_extras_stay`
- `TraceabilityTests.test_get_view_computes_members_from_the_model`
- `TraceabilityTests.test_publish_writes_the_computed_members`
- `TraceabilityTests.test_example_has_traceability_not_default`
- `ViewRenderingTests.test_bootstrap_creates_traceability_view`
