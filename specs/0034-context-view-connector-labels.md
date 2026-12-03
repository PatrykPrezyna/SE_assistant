# Spec 0034: No connector labels on the context view

**Status:** Implemented
**Date:** 2026-12-02

Requirements: REQ-CTX-007.

## Problem

The context view shows the system in the middle and the people, systems,
and places around it. Each connection's `doc` (the interaction line, for
example "supplies power (in).") was drawn on its line. Connector labels
are exempt from the edge-labels Display toggle, so they could not be
turned off, and with seven or more entities they cluttered the diagram.

## Behavior

- On a context view, connector edges are drawn without a label. The line
  and its end markers stay.
- A context view is a block View (not an activity View) whose name or id
  contains "context", ignoring case (`isContextView` in `viewer.html`).
- The edge-labels toggle does not bring the label back on that View.
- Other Views are unchanged: connector labels still show there, whatever
  the toggle says.
- The model is unchanged. The connection's `doc` is still the connector's
  label in the model JSON (REQ-CTX-006), and the interaction text stays in
  `context.sysml`.

## Tests

- `ViewRenderingTests.test_context_view_connector_has_no_label`
