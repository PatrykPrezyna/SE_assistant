# Spec 0051: Drop a picture on the overview

**Status:** Implemented
**Date:** 2026-12-09

Requirements: REQ-VIEW-040.
It builds on spec 0048 (the Overview page), which left uploading a
picture through the browser out of scope.

## Problem

**Choose a picture** only picks a file that is already in the project
folder. A person with a product photo on the desktop had to copy it into
the folder by hand first, and in a hosted project there is no folder to
copy into.

## Behavior

- While the project can be edited, a picture file dragged from the
  computer onto the product card (the picture, the name, the buttons)
  outlines the card, and dropping it sets the project's picture. (The
  "or drop a picture here" hint and the picture buttons were replaced by
  the picture popup of spec 0056.)
- The page checks the file first: PNG, JPEG, GIF or WebP, at most 5 MB.
  A refused file shows a message and sends nothing.
- The server keeps the file under `pictures/` in the project folder and
  names it in `overview.json`, as if it had been chosen there. The type
  comes from the file's bytes, not its name, so anything else (an SVG
  among them) is refused and nothing is written. The name is made safe
  (letters, digits, `-`, `_`); the same picture dropped again reuses its
  file, and a different picture under a name already taken gets a number.
- The write is one change, like any other overview edit: a hosted
  project commits the picture and `overview.json` together; a read-only
  project refuses it.
- A file dropped on the overview page beside the card is ignored rather
  than opened by the browser in place of the page.

`POST /api/overview` takes one more operation:
`{op: "picture", name, data}`, `data` being the file's bytes in base64.

## Out of scope

- Dropping a picture anywhere outside the Overview page.
- Resizing or cropping. The card shows the whole picture, as before.
- Removing old pictures from `pictures/` when the picture changes.

## Tests

- `OverviewDataTests.test_dropped_picture_is_kept_in_the_project`: the
  round trip, reuse of the same file, and refusal of bytes that are not
  a picture.
- `OverviewDataTests.test_save_picture_names_and_limits`: names, numbers,
  types from bytes, the size limit.
- `OverviewPageTests.test_a_picture_can_be_dropped_on_the_product_card`:
  the hint, and the page's own check of a dropped file.
