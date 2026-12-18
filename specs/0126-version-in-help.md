# Spec 0126: The version in Help

**Status:** Implemented
**Date:** 2026-12-17

Requirements: REQ-CLI-005 (changed).

## Problem

Spec 0109 gave the package a version that `--version` prints and
`/api/model` reports, but the page did not show it. A person using the
hosted site could not see which version it runs without the command line
or the browser's network tools.

## Decision

- The **Help** popup reads **System Explorer X.Y.Z** at the bottom left,
  beside **Close** (`#helpVersion`). The header stays without a version
  label.
- `viewer.html` carries `<meta name="explorer-version" content="">`. When
  the server serves `/`, it writes `__version__` into that tag
  (`viewer_page()` in `app.py`). The hosted mode serves the page through the
  same handler, so the site shows it too, and so does the project list,
  where no model is loaded yet.
- When the tag is empty (the file opened without the server), Help shows no
  version line.

## Not in scope

- A version label in the header.
- Comparing the page's version with the server's after an update.

## Tests

- `ServerTests.test_page_carries_the_version_for_help`
- `SaveWarningAndHelpTests.test_help_explains_the_functions_and_the_keys`
