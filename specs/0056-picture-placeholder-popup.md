# Spec 0056: Add the picture from its placeholder

**Status:** Implemented
**Date:** 2026-12-09

Requirements: REQ-VIEW-042.
It changes the product card of spec 0048 and the drop of spec 0051.

## Problem

The product card had three picture buttons (**Choose a picture** /
**Change picture**, **Remove picture**) and an "or drop a picture here"
hint. **Choose a picture** browsed the project folder, while the picture
a person wants to add is usually somewhere else on the computer. The
picture was also small.

## Behavior

- The card no longer has the picture buttons or the drop hint.
- The picture's place is 50% bigger (258 × 192 px instead of 172 × 128).
- While the project can be edited and has no picture, the place shows a
  "+" on a dashed outline. Clicking it (or Enter / Space on it) opens a
  popup: a drop zone and **Browse your computer…**, which opens the
  system's own file dialog, starting where the system starts it, not in
  the project folder. A dropped or chosen file is checked and sent as in
  spec 0051, and the popup closes.
- While a picture is shown, clicking it opens the same popup to change it.
- Dropping a picture on the product card still works as in spec 0051.
- A read-only project shows the picture, or the initials, and nothing
  opens.

## Out of scope

- Removing the picture from the page (edit `overview.json` instead).

## Tests

- `OverviewPageTests.test_a_picture_can_be_dropped_on_the_product_card`:
  the "+" placeholder, no picture buttons, and the page's check of a file.
