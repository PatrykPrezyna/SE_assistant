# Spec 0071: No relationships in the doc text

**Status:** Implemented
**Date:** 2026-12-09

Requirements: REQ-ASSIST-026.

## Problem

The stakeholder script wrote facts into the `doc` comments that the
model already holds as relationships. A need said "Stakeholder: Teacher
(not set)." above its own `stakeholder teacher : Teacher;` line. A
stakeholder said "Category: Internal stakeholder." while it specializes
`InternalStakeholder`. A need under a primary need said "Primary need:
…" beside its `#refinement dependency`, and the primary need listed
"Groups NEED-1, NEED-2." In the explorer the description repeated what
the edges already show, and the user asked to read only the text there.

## Behavior

A generated `doc` holds only what the model does not hold as a
relationship.

- **Stakeholder.** No "Category: …" sentence when the category is
  customer, internal, or regulatory (the specialization says it), and
  none when the category is not set (the stakeholder specializes
  `Stakeholder`). Category `other` still writes "Category: Other.",
  because nothing else in the model says it. "Relation: …" stays: the
  relation is not a relationship in the model.
- **Need.** No "Stakeholder: …" or "Stakeholders: …" sentence (the
  `stakeholder` usages say it), and no "Primary need: …" sentence (the
  `#refinement dependency` says it). "Importance: N of 5." and "In
  their words: …" stay.
- **Primary need.** The doc is "Primary need: <phrase>." without the
  "Groups …" list.
- When nothing is left for the doc, the element has no `doc` line.
- The system requirements already wrote only the requirement text; the
  need is in the `#derivation connection`. Unchanged.

The model, the edges, the views, and the process state are unchanged.
`methodology/example` is regenerated. The dry run under
`docs/examples/infusion-pump-dry-run` is a record of a past run and is
not.

## Tests

- `StakeholderAnalysisTests.test_doc_text_leaves_out_what_the_relationships_say`
- The tests that asserted the removed sentences now assert they are gone.
