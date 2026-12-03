# Spec 0039: The Stakeholders view shows the classification

**Status:** Implemented
**Date:** 2026-12-02

Requirements: REQ-ACTV-019.

## Problem

`stakeholders.sysml` classifies every stakeholder. The abstract
`Stakeholder` is the root, each category of the method (Customer,
InternalStakeholder, RegulatoryStakeholder) specializes it, and each
stakeholder specializes its category, or `Stakeholder` when the category
is other or unset. The Stakeholders view showed only the stakeholders and
their needs, so the classification was in the model but on no view.

## Behavior

`stakeholder_analysis.py apply` (either activity) writes the
classification into `views/stakeholders.json`, in columns from left to
right:

1. `Stakeholders::Stakeholder`
2. one `Stakeholders::<Category>` per category of the method, including
   a category no stakeholder is in
3. the stakeholders (unchanged)
4. each stakeholder's needs (unchanged)
5. the primary needs of the five-step method (unchanged)

- The classification elements come first in the view's `elements`.
- A category is level with the first stakeholder in it. A category with
  no stakeholder goes under the last stakeholder, one row each.
  `Stakeholder` is level with the middle of the categories.
- The two new columns are left of the stakeholders, at negative x, one
  column width (440) apart. A saved view therefore keeps every position
  it had, and the new columns do not land on its nodes.
- A position saved for a classification element wins on the next apply,
  as for every other member.
- The explorer draws the specialization edges that are already in the
  model. The model is unchanged.

The example's view (`methodology/example/views/stakeholders.json`) was
regenerated: it gains the four elements and keeps its saved positions
and camera. Use **Fit view** to see the new columns.

## Tests

- `StakeholderAnalysisTests.test_stakeholder_view_shows_the_classification_left_to_right`
