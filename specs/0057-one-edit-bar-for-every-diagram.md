# Spec 0057: One edit bar for every diagram

**Status:** Implemented
**Date:** 2026-12-09

Requirements: REQ-VIEW-043.
It changes the activity bar (spec 0031 and earlier), the stakeholder bar
(spec 0037) and the context bar (spec 0038).

## Problem

Each diagram had its own bar for editing, and each one worked a little
differently. The activity and context bars sat at the bottom left, where
they pushed the legend up. The stakeholder bar sat at the top centre.
The bars mixed buttons that add something with buttons that need a
selection. The context bar had no hint until something went wrong, and
only the stakeholder and context bars showed errors in red.

## Behavior

Every edit bar (Activity, Stakeholders, Context) is the same toolbar:

- **Place:** at the top centre of the canvas, under the header, centred in
  the space the chat panel leaves free.
- **Look:** one style (class `editbar`) with the same buttons, border and
  shadow. It has `role="toolbar"` and an `aria-label` that names the
  diagram ("Edit activity", "Edit stakeholders", "Edit context").
- **Order:** first the buttons that add something, then a thin divider,
  then the buttons that act on the selection. A button that needs a
  selection stays disabled until there is one.
  - Activity: **Add stakeholder**, **New activity** | **Connect**,
    **Decision**, **Fork**, **Rename**, **Delete**.
  - Stakeholders: **Add stakeholder**, **Add need** | **Connect**,
    **Delete connection**.
  - Context: **Add external entity** (it has no selection actions).
- **Hint:** the bar always ends with a hint (`role="status"`, class
  `editbar-hint`) that says what to do next. While Connect waits for its
  second click the hint is shown in the accent color. An error is shown in
  red (class `bad`) in every bar.
  - Context idle hint: "Right-click the canvas to add an entity there".

The legend no longer moves up for an edit bar, because no edit bar is at
the bottom any more.

## Out of scope

- The Interview view's quick-add forms (Stakeholder, Use case, Actor):
  they are forms, not a toolbar.
- New editing actions on any diagram.

## Tests

- `EditBarTests.test_every_edit_bar_is_the_same_toolbar`: the three bars
  share the class, role, label, divider and hint, and the CSS places them
  at the top centre.
- `test_edit_bars_and_banner_sit_right_of_the_tree` (updated): the legend
  is not lifted for an edit bar.
