# Spec 0070: What changed, in context and in full

**Status:** Implemented
**Date:** 2026-12-09

Requirements: REQ-VIEW-036 (amended).

## Problem

The "What changed" list on the Overview page (spec 0049) named each
element with a sign and a kind: `+ VacuumMotor  part def`. A reader
could not tell where the new part sits or whom a new need is for, and
a changed element said nothing about what changed. Past twelve rows the
list ended in "and N more", which could not be opened.

## Behavior

- **Context on every row.** Beside the name, in muted text:
  - an added or removed element shows up to two short phrases that
    place it, most telling first: `need of Teacher`, `derived from
    QuickCleanup`, `satisfies Noise`, `verifies Noise`, `part of
    CleaningMechanism`, `specializes Stakeholder`, `involves Nurse`,
    `connected to ControlSystem`, `has part dustBin`;
  - a changed element shows the links it gained and lost: `now has part
    vacuumMotor`, `no longer derived from Mass`. More than three becomes
    two and "N more link changes". When no link moved, it says `details
    edited` (the doc, an attribute, or a link the phrases do not name).
- **The whole list.** "and N more" is a button. It opens every row; the
  last row is then **Show fewer**. Picking another reference or another
  project closes the list again.

## Data

A snapshot entry is `[name, kind, hash, facts]`: `facts` is the list of
phrases for that element (at most eight, each at most 80 characters).
The hash is unchanged, so an element is changed exactly when it was
before. A baseline or a stored visit written before this spec has
entries of three; compared with one, a changed element shows its
current phrases instead of the links gained and lost, and an added or
removed element is placed as above when its side has phrases.

`overview.diff` and the viewer's `diffSnapshots` agree: each row has a
`context` string.
