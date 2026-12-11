# Spec 0091: The detail card shows no SysML keyword; the id leads the name

**Status:** Implemented
**Date:** 2026-12-11

Requirements: REQ-VIEW-055 (replaces the short-id part of REQ-VIEW-024).

## Problem

The detail card showed a second line under the name with the element's
SysML keyword, such as `«part def»` or `NEED-1 · «requirement»`. The
keyword means nothing to a team member reading the card, and the
requirement's id sat on that line instead of with its name.

## Behavior

- The card shows no SysML keyword line, in the explorer and on the
  published page.
- An element with a short id (a requirement's `REQ-1`, a need's
  `NEED-2`) shows it in front of its name in the card's title, as in
  `REQ-1 StopOnCommand`, the way the diagram's element header does. An
  element without a short id shows its name alone.
- The rest of the card (description, documentation link, related
  elements) is unchanged.

## Tests

- `DetailSheetTests.test_sheet_shows_short_id_stakeholder_and_derivation`
- `ServerTests.test_detail_card_shows_no_sysml_keyword`
