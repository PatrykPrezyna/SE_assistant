# Spec 0074: Only connected parts on the interconnections view

**Status:** Implemented
**Date:** 2026-12-09

Requirements: REQ-ACTV-029.

## Problem

Define the interfaces wrote every subsystem and component of the
register to `views/interconnections.json`, on a circle. Since spec 0068
that view draws no composition, so a component that no connection
touches stood alone with no line. In the Vacuum Cleaner project the
connections run between the four subsystems only, and the 13 components
were unattached boxes around them.

## Behavior

- Define the interfaces lists on the interconnections view only the
  subsystems and components that are an end of a connection inside the
  system (an interface whose both ends are subsystems or components).
- An interface to something outside the system is not drawn as a line
  (it is in the part's doc text), so it does not put its part on the
  view.
- While the register has no interface inside the system, every
  subsystem and component is listed, as before, so there is something to
  connect.
- A part that leaves the view loses its saved position there; one that
  stays keeps it. The circle is spaced over the listed parts.
- `architecture.sysml`, the decomposition view and the state file are
  unchanged: every part is still in the model.

## Tests

- `SystemArchitectureTests.test_interconnections_view_lists_only_connected_chunks`
