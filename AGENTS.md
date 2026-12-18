# SE_assistant

These instructions apply to any coding agent working in this repository.

The **System Explorer** (`system-explorer`) Python package: an interactive
SysML v2 model explorer (manual element placement, curated Views) plus
model validation. This repo contains only the tool. Models live in their own repos and use it after
`pip install`; the reference example is the CoolSpine model,
https://github.com/PatrykPrezyna/cool-spine-model.

Layout: `pyproject.toml` at the root; the package is in
`src/system_explorer/` (`app.py` = parser + local server + CLI, `cloud.py` =
hosted mode, `request_guard.py` = host, origin and body checks every
route goes through, `viewer.html` = the whole UI, `official_check.py` /
`jamied_check.py` = external-parser validators run with `python -m`,
`background_check.py` = runs the official one after a named save); tests
are in `tests/test_system_explorer.py`. Dev install: `pip install -e .`, then
`system-explorer <folder>`. Without installing: `python -m system_explorer
<folder>` from `src/`.

**Rule: every new feature added to this tool must, in the same change:**
1. be documented in `FEATURES.md` (the feature reference; `README.md`
   covers getting started; setup details, hosting and developer workflow are
   in `docs/`), and
2. get a test in `tests/test_system_explorer.py`
   (plain unittest; parser tests, HTTP tests via `ServerFixture`,
   headless-Edge DOM tests for viewer behavior — these auto-skip without Edge).

**Rule: spec-driven workflow.** Every pull request must:

1. Start from or update a spec in `specs/` (write the spec before the
   code when the change adds behavior).
2. Add or update requirement ids in `REQUIREMENTS.md`. Each requirement
   names the test that verifies it, or `none` when nothing asserts it yet.
3. Update `FEATURES.md`, `KNOWN_BUGS.md`, and `ROADMAP.md` when the change
   affects behavior, a defect, or the backlog.
4. Raise the version in **every commit** (`src/system_explorer/version.py`):
   the third number for any commit (0.3.0 to 0.3.1), the second for a
   major feature (0.3.4 to 0.4.0), the first only when the owner decides to
   release. Add a `## [X.Y.Z] - YYYY-MM-DD` section at the top of
   `CHANGELOG.md` saying what the commit changed (`docs/development.md`,
   *Versions*).

The feature rule above still applies: a new feature gets a test in the
same change. The pull-request template under `.github/` repeats this
checklist.

Run the suite before reporting a feature done:

```
python tests/test_system_explorer.py -v
```

Gotchas:

- When testing the server via a background task, stopping the task can
  orphan the python child still holding the port — kill python processes
  whose command line matches `system_explorer` (module invocation or the
  installed `system-explorer` entry point) explicitly.
- The user often runs an explorer from an editable install of this
  checkout. While it runs, renaming directories under `src/` can fail with
  "Permission denied" (move files individually), and moving package files
  breaks that server's page reload until it is restarted.
- If headless Edge cannot render a page in the current environment (e.g. a
  sandboxed agent shell), the suite prints a warning at the start and skips
  the DOM tests. That is not a viewer bug; run the suite in a normal
  terminal before reporting a viewer change done.
