# Spec 0088: Logical components satisfy the requirements they cover

**Status:** Implemented
**Date:** 2026-12-11

Requirements: REQ-ACTV-034, REQ-VIEW-020.

Builds on spec 0062: the Traceability view still leaves out a logical
component that satisfies nothing. This spec makes the components the
register links to a requirement satisfy it, so they are traced.

## Problem

The architecture register lists, for each subsystem and component, the
system requirements it covers. Decompose the system wrote that list
only into the part's text ("Covers: REQ-1, REQ-2."). No `satisfy`
relation reached the part, so the Traceability view (spec 0062) left
every logical component out, and its Elements column stayed empty even
though the team had linked each part to its requirements.

## Behavior

- `architecture.sysml` gets one `satisfy '<REQ-id>';` in the part def
  of each subsystem and component, for every requirement its register
  entry covers.
- A satisfy is written only for a requirement id that
  `system_requirements.sysml` defines. When that file does not exist,
  no satisfy is written and the text still says what the part covers.
- When at least one satisfy is written, the Architecture package
  imports the package of `system_requirements.sysml`, so the reference
  resolves for the explorer and the official SysML v2 parser.
- The doc keeps its "Covers:" sentence. (Changed by spec 0092: the
  sentence names only requirements that no satisfy is written for.)
- The Traceability view lists every subsystem and component that covers
  a requirement in its Elements column, with a «satisfy» line to each
  requirement. A component that covers none, and the
  `<System>Architecture` definition, stay off (spec 0062).
- The example's `architecture.sysml` is regenerated.

## Tests

- `SystemArchitectureTests.test_covered_requirements_are_satisfied_and_traced`
- `SystemArchitectureTests.test_apply_reproduces_the_example`
- `SystemArchitectureTests.test_example_parses_with_parts_and_labelled_connections`
- `TraceabilityTests.test_example_has_traceability_not_default`
