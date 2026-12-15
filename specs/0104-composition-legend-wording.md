# Spec 0104: Plain legend wording for composition

**Status:** Implemented
**Date:** 2026-12-15

Requirements: REQ-VIEW-006 (unchanged; its test now covers this wording).

## Problem

The legend said "kind of" and "is a" in plain words, but
"composition (has part)" for the line with the filled diamond. A reader
who does not know SysML had to know the word composition.

## Behavior

- The legend row of a composition edge reads **consists of**
  ([NOTATION.md](../NOTATION.md) N6).
- The model edge kind, the line, and the diamond are unchanged.

## Out of scope

- The phrases "has part ..." and "part of ..." under **What changed**
  (spec 0070). They are stored in saved baselines and compared as text, so
  a new wording would report unchanged elements as changed.

## Test plan

- `NotationProfileTests.test_legend_wording_matches_the_profile`
