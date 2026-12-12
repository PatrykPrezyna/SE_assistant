# Spec 0096: Connections through nested parts

**Status:** Implemented
**Date:** 2026-12-12

Requirements: REQ-PARSE-020. Also exercised by REQ-ACTV-029.

Fixes BUG-053.

## Problem

On the electric-bike model the Interconnections view showed the eight
components and none of the twelve connections. The generated SysML is
valid: a connection inside the system part def names a component by its
path, `driveSubsystem.torqueSensor`. The parser kept only the first
segment, so both ends landed on the subsystem. Those subsystems are not
members of the view, so the viewer drew no line. One-level examples
(`connect pump to valve`, `pump.out to valve.in`) never reached this path.

## Behavior

- A connect path is followed through every nested part usage. Each
  segment that names a part of the current type moves into that part.
  The connector edge joins the types of the parts at the two ends, and
  a second connector joins those part usages.
- A segment that is not a part usage is the port name, as before
  (`pump.out`, and `powerSubsystem.batteryPack.out`). It stays on the
  label when the connection has no `doc`.
- A path whose first segment is not a part of the owner still produces
  no edge.
- The generator is unchanged. It already writes the dotted path, and the
  interconnections view already lists the parts that are connection ends.

## Tests

- `ConnectionParserTests.test_nested_connect_path_is_an_edge_between_the_parts`
- `ConnectionParserTests.test_three_level_connect_path_ends_on_the_innermost_part`
- `ViewRenderingTests.test_nested_connector_renders_between_the_parts_on_the_view`
- `SystemArchitectureTests.test_nested_interfaces_are_edges_between_the_components`
- `ConnectionParserTests.test_connection_surfaces_as_connector_edge_between_defs`
  (one-level path, including the port names on the label)
