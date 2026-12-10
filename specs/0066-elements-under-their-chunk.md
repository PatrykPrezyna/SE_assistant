# Spec 0066: An element that is a chunk sits under its chunk

**Status:** Implemented
**Date:** 2026-12-09

Requirements: REQ-ACTV-026.

## Problem

In the Vaccum Cleaner project the team asked to see the elements on the
Decomposition view. The assistant listed VacuumMotor, BrushAssembly and
DustBin as `elements` of CleaningMechanism and also as chunks of their
own. `system_architecture.py` made all 17 chunks direct parts of
`DayCareVacuumCleanerArchitecture`: the grouping was only text in the
chunk's doc. On the view the four old chunks kept their saved positions
and the new ones were placed by list index on one row, so boxes landed
on top of each other.

## Behavior

- An element of a chunk that is also the name of a chunk makes that
  chunk a part of the listing chunk: `part def CleaningMechanism { part
  vacuumMotor : VacuumMotor; }`. The architecture definition holds only
  the chunks no other chunk lists. The chunk's doc lists only its
  elements that are not chunks.
- An element in two chunks, or a chunk inside itself (directly or
  through others), is a malformed register: no SysML is written.
- A connection to a nested chunk names its path from the whole:
  `connect cleaningMechanism.vacuumMotor to dustBin`.
- The Decomposition view is laid out as a tree: the whole on top, the
  top-level chunks below it, and the parts of each chunk below that
  chunk, centred over them.
- A saved position is kept. A new box whose default place overlaps a
  kept one moves right until it is free.
- The assistant's decomposition tool says that listing a chunk among the
  elements of another nests it.

The Vaccum Cleaner project was regenerated from its register with the
old positions cleared.

## Tests

- `SystemArchitectureTests.test_an_element_that_is_a_chunk_is_a_part_of_its_chunk`
