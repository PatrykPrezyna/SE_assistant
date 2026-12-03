# Spec 0028: The local explorer reads the assistant settings from `.env`

**Status:** Implemented
**Date:** 2026-12-02

Requirements: REQ-ASSIST-020.

## Problem

The README told users to copy `.env.example` to `.env` and then run
`system-explorer <folder>`. Only the standalone `python -m assistant`
server read `.env`. The explorer read the real environment only, so the
chat panel said "Assistant unavailable" for anyone who followed the
README.

## Behavior

- `system-explorer <folder>` reads `.env` from the tool's repo root (an
  editable install) and from the current directory. The current
  directory's file wins over the repo file, as for the standalone server.
- A real environment variable that is set and not blank wins over both
  files.
- Hosted mode (`system-explorer-cloud`) does not read `.env`. Its
  settings come from the platform's environment only.
- When the repo root cannot be found (a plain `pip install`), only the
  current directory's `.env` is read.
- `.env` is still never put into the prompt.

## Tests

- `EmbeddedAssistantTests.test_local_explorer_reads_assistant_settings_from_env_file`
- `EmbeddedAssistantTests.test_env_file_lookup_survives_a_missing_repo_root`
