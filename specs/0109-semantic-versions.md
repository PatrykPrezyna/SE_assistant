# Spec 0109: Semantic versions

**Status:** Implemented
**Date:** 2026-12-15

Requirements: REQ-CLI-005 (new).

## Problem

The package had a version number, 0.1.0, set on 2026-11-16 and never raised
while more than 100 specs were built. No rule said when to raise it, nothing
listed what a version contained, and the command line could not print it. A
model repository could not say which version it needs.

## Decision

- The number follows semantic versioning. It stays below 1.0.0 while the
  command line and the project files may still change; a breaking change then
  raises the minor number. The rules are in
  [docs/development.md](../docs/development.md), *Versions*.
- The current state is 0.2.0. `--publish` is gone (spec 0107), and features
  were added since 0.1.0.
- [CHANGELOG.md](../CHANGELOG.md) lists each version, newest first, with an
  **Unreleased** section on top that a pull request adds to.
- `system-explorer --version` prints the number.
- A release is tagged `vX.Y.Z`.

**Changed 2026-12-17:** every commit now raises the patch number, a major
feature raises the minor number, and the major number is raised only when
the owner decides to release. Each commit adds its own section to the
changelog; there is no **Unreleased** section. 0.3.0 is the first version
under this rule.

## Not in scope

- Showing the version in the page. The header carries no version label, as
  before. (Spec 0126 later put it in the Help popup.)
- The `version` field of `layout.json`, the views and `overview.json`. It is
  a file-format number.
- Publishing to PyPI, and raising the number automatically.

## Tests

- `CliFolderTests.test_version_option_prints_the_version`
- `ServerTests.test_version_has_a_single_source`
- `ServerTests.test_changelog_leads_with_the_current_version`
