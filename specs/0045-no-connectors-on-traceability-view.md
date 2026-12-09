# Spec 0045: No connectors on the traceability view

**Status:** Implemented
**Date:** 2026-12-06

Requirements: REQ-VIEW-026.

## Problem

The traceability view shows the thread from stakeholders through needs
and requirements to the architecture elements that satisfy them (spec
0040). Its fourth column holds the Architecture package, so the
`connection`s between chunks were drawn there as connector edges. Those
lines are the interconnections view's content and cut across the
trace thread.

## Behavior

- On a traceability view, connector edges are not drawn. Satisfy,
  derive, verify, stakeholder, composition and every other edge kind
  stay.
- A traceability view is a block View whose name or id contains
  "trace", ignoring case (`isTraceView` in `viewer.html`; the same text
  test in `publish_viewer.html`).
- As on the decomposition view (spec 0035), the connectors are not added
  to the View's `hiddenEdges`, so **Unhide connections** does not bring
  them back.
- The interconnections view and every other View are unchanged; the
  model is unchanged.

## Tests

- `ViewRenderingTests.test_traceability_view_draws_no_connector`
- `ViewRenderingTests.test_published_traceability_view_draws_no_connector`
