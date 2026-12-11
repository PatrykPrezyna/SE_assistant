# Spec 0062: No logical components on the traceability view

**Status:** Implemented
**Date:** 2026-12-09

Requirements: REQ-VIEW-020.

Supersedes in part spec 0040: the fourth column no longer takes the part
definitions of the `Architecture` package.

**Followed by:** spec 0088. Decompose the system now writes a `satisfy`
for each requirement a part covers, so those parts are traced again.

## Problem

The Traceability view put every concrete part definition of the
`Architecture` package in its fourth column (spec 0040). Those are the
logical components: the chunks Decompose the system writes, and the
`<System>Architecture` definition that holds them. The activity records
what a chunk covers only in its text, so no `satisfy` line reached them.
They stood in the column without a thread to a requirement, and the
Decomposition view already shows them.

## Behavior

- A logical component is a part definition in a package named
  `Architecture`. The Traceability view leaves it out unless it is the
  source of a `satisfy` relation.
- The fourth column, **Elements**, holds only what satisfies a
  requirement. With no `satisfy` relation in the model the column is
  empty and the view has four columns in use. The column positions do
  not change.
- A logical component a saved view still lists is dropped on the next
  read, with its position. One added with **Show related** is dropped
  the same way.
- A logical component that satisfies a requirement is on the trace as
  before, with its line.
- The Overview counts do not change: they never counted the fourth
  column.
- The Decomposition and Interconnections views and the model are
  unchanged.
- The example project's saved `views/traceability.json` no longer lists
  its chunks.

## Tests

- `TraceabilityTests.test_logical_components_are_left_out`
- `TraceabilityTests.test_members_fall_in_five_columns`
- `TraceabilityTests.test_get_view_computes_members_from_the_model`
- `TraceabilityTests.test_publish_writes_the_computed_members`
- `TraceabilityTests.test_example_has_traceability_not_default`
