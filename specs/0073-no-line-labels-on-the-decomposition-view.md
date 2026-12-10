# Spec 0073: No line labels on the decomposition view

**Status:** Implemented
**Date:** 2026-12-09

Requirements: REQ-VIEW-048.

## Problem

The decomposition view is a tree: the system on top, its subsystems
below it, and each subsystem's components below that. Every line is a
composition edge, and the explorer wrote the role name on it
(`cleaningMechanism` on the line to the `CleaningMechanism` box). The
box at the far end already names the part, so the label repeated it. In
the Vacuum Cleaner project the 17 labels sat on top of the lines and of
each other and made the tree harder to read.

## Behavior

- On a decomposition view, no line carries a label, whatever the
  **edge labels** Display option says. The lines themselves, with their
  composition diamond, are unchanged.
- A decomposition view is a block View (not an activity View) whose name
  or id contains "decomposition", ignoring case (`isDecompositionView`
  in `viewer.html`, as in spec 0035).
- The View's saved `options.edgeLabels` value is kept as it is; it has
  no effect while the View is a decomposition view.
- The published Viewer already draws composition edges without a label
  (NOTATION.md, N5), so it is unchanged.
- Every other View and the model are unchanged.

## Tests

- `ViewRenderingTests.test_decomposition_view_lines_have_no_label`
