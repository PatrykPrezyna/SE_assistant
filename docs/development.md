# Development

```
src/system_explorer/
  app.py             parser, local HTTP server, and the system-explorer CLI
  projects.py        workspace projects under projects/
  model_edit.py      small structured .sysml edits (stakeholders, use cases)
  activity_edit.py   writes use-case activities as SysML (diagram and chat)
  request_guard.py   host, origin and body checks for every route
  publish.py         --publish: static view-only Viewer site
  cloud.py           hosted mode (system-explorer-cloud); binds 0.0.0.0:$PORT
  edit_lease.py      one editor at a time on a hosted project
  overview.py        the Overview page, what changed, and the one-sentence brief
  project_store.py   one GitHub repository per hosted project
  local_git.py       local baseline commits
  review.py          the Review form
  viewer.html        the Explorer UI
  assistant_panel.js/.css  the chat panel
  publish_viewer.html  the view-only Viewer page (--publish fills it in)
  official_check.py  OMG pilot-parser validator (python -m system_explorer.official_check)
  jamied_check.py    JamieD parser validator (python -m system_explorer.jamied_check)
src/assistant/       SE assistant: settings, prompt, tools, provider client,
                     standalone server (python -m assistant / se-assistant)
methodology/         guided-activity scripts and product-development.yaml
tests/test_system_explorer.py
FEATURES.md          feature reference
NOTATION.md          graphical notation profile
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
