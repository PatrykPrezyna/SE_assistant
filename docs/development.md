# Development

```
src/system_explorer/
  app.py             parser, local HTTP server, and the system-explorer CLI
  projects.py        workspace projects under projects/
  model_edit.py      small structured .sysml edits (stakeholders, use cases)
  activity_edit.py   writes use-case activities as SysML (diagram and chat)
  request_guard.py   host, origin and body checks for every route
  cloud.py           hosted mode (system-explorer-cloud)
  viewer.html        the Explorer UI
  assistant_panel.js/.css  the chat panel
  official_check.py  OMG pilot-parser validator (python -m system_explorer.official_check)
  background_check.py  runs official_check after a baseline or a saved version
  jamied_check.py    JamieD parser validator (python -m system_explorer.jamied_check)
src/assistant/       SE assistant: settings, prompt, tools, provider client,
                     standalone server (python -m assistant / se-assistant)
methodology/         guided-activity scripts and product-development.yaml
tests/test_system_explorer.py
FEATURES.md          feature reference
NOTATION.md          graphical notation profile
CHANGELOG.md         what each version changed
```

Set up with `pip install -e .`. To run the current checkout without
installing, run `python -m system_explorer <folder>` from `src/`. Run the
tests with:

```
python tests/test_system_explorer.py -v
```

The tests are plain `unittest` with no dependencies. They cover the parser
(nodes, attributes, parts structure, edges, requirements/docs, validation
warnings), the HTTP API (model serving, layout and View round-trips), the
validator modules, and, when Microsoft Edge is available, end-to-end
rendering: the page is loaded headless and the DOM is checked. Hosted mode is
covered with a local bare git repo standing in for GitHub and stubbed OAuth
calls (skipped when `git` isn't on PATH). The official parser has an
end-to-end test too, but it's **opt-in** (`SYSML_OFFICIAL_CHECK_TEST=1` plus
the `sysml` conda env) because kernel startup can take 10+ minutes.

Every new feature gets, in the same change:

1. a bullet (or section) in **[FEATURES.md](../FEATURES.md)**, and
2. a test in `tests/test_system_explorer.py` proving it works.

## Versions

The version is `__version__` in `src/system_explorer/version.py`, and nowhere
else. It follows [semantic versioning](https://semver.org/),
`MAJOR.MINOR.PATCH`.

A change is **breaking** when something that worked before stops working
without the user doing anything: a command-line option, an environment
variable of the hosted mode, an HTTP route, or a project folder (`.sysml`,
`layout.json`, `views/`, `overview.json`) that the older version could open.

| Change since the last release | Before 1.0.0 | From 1.0.0 |
|---|---|---|
| Breaking | minor: 0.2.0 to 0.3.0 | major: 1.2.0 to 2.0.0 |
| New feature | minor: 0.2.0 to 0.3.0 | minor: 1.2.0 to 1.3.0 |
| Only fixes | patch: 0.2.0 to 0.2.1 | patch: 1.2.0 to 1.2.1 |

To release:

1. Raise `__version__`.
2. In `CHANGELOG.md`, rename **Unreleased** to `[X.Y.Z] - YYYY-MM-DD` and
   start a new empty **Unreleased** above it. A test fails when the newest
   entry is not `__version__`.
3. Run the tests and commit.
4. Tag that commit and push the tag:

   ```
   git tag -a vX.Y.Z -m "System Explorer X.Y.Z"
   git push origin vX.Y.Z
   ```
