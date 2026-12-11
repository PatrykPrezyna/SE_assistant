# Spec 0090: Remove a stakeholder lane; no Hide connection

**Status:** Implemented
**Date:** 2026-12-11

Requirements: REQ-ACT-008, REQ-VIEW-054.

## Problem

An activity's lanes could be added (**Add stakeholder**) but not taken
away: a lane added by mistake stayed in the diagram and in the file.
Separately, the right-click **Hide connection** entry let a line vanish
from a View without changing the model, which confused reviewers who
then could not find a relationship that was in the `.sysml` text.

## Behavior

- In an activity diagram, a click on a lane's header (the band with the
  stakeholder's name) opens a menu with **Remove stakeholder "<name>"**.
  Right-clicking the header opens the same menu. A click below the
  header still adds a step to that lane. The unassigned lane has no menu.
- When the lane has no step, choosing the entry posts
  `{"op": "remove-lane", "owner", "name"}` to `POST /api/activity`. The
  server drops that lane's `actor` statement from the use case or action
  def. The stakeholder's `part def` stays in the model. It is one Undo
  step, like any other activity edit.
- When the lane has a step, the page posts nothing and the activity bar
  hint shows, as a warning: "Can remove a stakeholder only when no
  activity is assigned to it". The server refuses the same op with
  "A stakeholder can be removed only when no activity is assigned to it.
  Move or delete its steps first." and leaves the file unchanged.
- A connection's right-click menu no longer offers **Hide connection**.
  It shows **Delete connection** where that applies and opens no menu
  otherwise. **Unhide connections** stays (background menu and
  **More ▾**) so a View saved with hidden lines can still show them.

## Tests

- `ActivityDirectEditTests.test_remove_lane_drops_an_empty_stakeholder`
- `ActivityDirectEditTests.test_remove_lane_refuses_a_lane_with_a_step`
- `LaneHeaderMenuTests` (header hit band, removal post, warning, no Hide
  connection)
