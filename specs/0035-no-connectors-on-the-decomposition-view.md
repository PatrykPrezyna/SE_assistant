# Spec 0035: No connectors on the decomposition view

**Status:** Implemented
**Date:** 2026-12-02

Requirements: REQ-VIEW-018.

## Problem

The decomposition view shows the architecture definition above its
chunks. The architecture definition also holds one `connection` per
interface between two chunks, and the explorer drew each one as a
connector between the chunk part defs. The decomposition view then showed
the same lines as the interconnections view, crossing the composition
tree.

## Behavior

- On a decomposition view, connector edges are not drawn. Composition
  edges (the system and its chunks) and every other edge kind stay.
- A decomposition view is a block View (not an activity View) whose name
  or id contains "decomposition", ignoring case (`isDecompositionView` in
  `viewer.html`; the same test in `publish_viewer.html`).
- The connectors are not added to the View's `hiddenEdges`, so
  **Unhide connections** does not bring them back.
- The interconnections view and every other View are unchanged.
- The model is unchanged: the connections stay in `architecture.sysml`.

## Tests

- `ViewRenderingTests.test_decomposition_view_draws_no_connector`
- `ViewRenderingTests.test_published_decomposition_view_draws_no_connector`
