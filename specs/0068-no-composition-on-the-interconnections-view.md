# Spec 0068: No composition on the interconnections view

**Status:** Implemented
**Date:** 2026-12-09

Requirements: REQ-VIEW-046.

## Problem

Since spec 0066 a chunk can hold other chunks as parts. The
Interconnections view lists every chunk, nested ones included, so the
explorer drew a composition edge from each chunk to each of its parts.
In the Vaccum Cleaner project those lines crossed the connections
between the chunks, and the view was hard to read. The composition is
already shown on the decomposition view.

## Behavior

- On an interconnections view, composition edges are not drawn.
  Connector edges and every other edge kind stay.
- An interconnections view is a block View (not an activity View) whose
  name or id contains "interconnection", ignoring case
  (`isInterconnectionsView` in `viewer.html`; the same text test in
  `publish_viewer.html`).
- As on the decomposition view (spec 0035), the edges are not added to
  the View's `hiddenEdges`, so **Unhide connections** does not bring
  them back.
- The decomposition view and every other View are unchanged; the model
  is unchanged.

## Tests

- `ViewRenderingTests.test_interconnections_view_draws_no_composition`
- `ViewRenderingTests.test_published_interconnections_view_draws_no_composition`
