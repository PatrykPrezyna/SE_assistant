# Spec 0107: No published page

**Status:** Implemented
**Date:** 2026-12-15

Requirements: REQ-PUB-001, REQ-PUB-002 (withdrawn); REQ-STK-006,
REQ-VIEW-010, REQ-VIEW-015, REQ-VIEW-018, REQ-VIEW-020, REQ-VIEW-026,
REQ-VIEW-046, REQ-CLI-001 (the page and its tests taken out of the text).

## Problem

`system-explorer <folder> --publish <outdir>` wrote a static, view-only site
for people who could not run the explorer. The explorer is now online
(REQ-HOST-001), and a link opens one project and view (spec 0010). The site
had its own drawing code, so every notation rule had to be written twice, and
the two had drifted apart: the site drew stakeholder, derive, refine and
trace lines with no label and no legend row.

## Decision

- `--publish` is gone. The command line refuses it as an unknown argument.
- `publish.py`, `publish_viewer.html` and the `publish_site` function are
  gone, and the package no longer ships the page.
- [NOTATION.md](../NOTATION.md) describes one page, the Explorer.
- The entries about the page are taken out of the earlier specs, so they name
  no file or test that does not exist.

## Not in scope

- What the explorer draws does not change.
- A model repository whose workflow runs `--publish` from `main` fails at its
  next run. That workflow has to be removed in that repository, or pinned to
  an earlier commit.

## Tests

- `CliFolderTests.test_publish_is_not_an_option`
