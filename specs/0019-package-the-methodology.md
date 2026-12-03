# Spec 0019: Ship the methodology inside the package

**Status:** Proposed
**Date:** 2026-12-01

Fixes BUG-024. Depends on spec 0018 (CI), so the install test below runs
on every pull request.

## Summary

`methodology/` sits next to `src/`, so `pip install` leaves it behind.
The assistant then finds its methodology file only in three places: a
checkout above the package, `/app` in the Docker image, or the current
directory. Installed from git, as the README recommends, the chat panel
reports "Methodology file not found" and no activity tool can run.

Move the methodology into the `assistant` package, so it is installed
with it and found the same way everywhere.

Requirement: REQ-ASSIST-016.

## Where things move

| Today | After |
| --- | --- |
| `methodology/product-development.yaml` | `src/assistant/methodology/product-development.yaml` |
| `methodology/stakeholder_analysis.py` | `src/assistant/methodology/stakeholder_analysis.py` |
| `methodology/system_requirements.py` | `src/assistant/methodology/system_requirements.py` |
| `methodology/context_diagram.py` | `src/assistant/methodology/context_diagram.py` |
| `methodology/example/` | `src/assistant/methodology/example/` |

`src/assistant/methodology/__init__.py` makes it a package. The YAML
file and the example folder are listed under
`[tool.setuptools.package-data]`.

## What changes in the code

- `assistant/tools.py` imports the three modules normally
  (`from .methodology import stakeholder_analysis`). The three
  `importlib.util.spec_from_file_location` loaders go.
- `assistant/config.py`: `default_methodology()` returns the file next
  to the package (`Path(__file__).parent / "methodology" / …`).
  `repo_root()` and the `/app` fallback go. `.env` is read from the
  current directory only.
- `assistant/server.py`: `seed_model_folder` copies the packaged example.
- The scripts keep their command line. They are run as
  `python -m assistant.methodology.stakeholder_analysis check <folder>`.
  How the scripts find each other today (`_sa()` in
  `context_diagram.py`, and the like) becomes a relative import.
- `Dockerfile`: drop `COPY methodology ./methodology`.
- `.dockerignore`: drop `!methodology/`.
- `render.yaml`: the build filter already covers `src/**`, so a
  methodology change redeploys again.
- `README.md` and `FEATURES.md`: update the paths and the commands.
- Tests: `_load_stakeholder_tool()` and its siblings import the package
  module. The path-based loader goes.

`ASSISTANT_METHODOLOGY` still overrides the file, for a team that keeps
its own methodology.

## Decision for the author

A thin `methodology/` folder at the root could stay, holding only a
README that points at the new place. The alternative is to remove it.
This spec removes it. Say so if the folder should stay as a signpost.

## Acceptance criteria

- [ ] In a clean virtual environment, after `pip install .` and from a
      directory outside the checkout,
      `explorer_settings(folder, "", 8199, environ=…).configuration_error()`
      is `None`, and `stakeholder_check` runs.
- [ ] A test builds that situation without a network: copy the two
      packages to a temp directory, put it on `PYTHONPATH`, run from
      another directory.
- [ ] `python -m assistant` seeds an empty `SE_DATA_DIR` with the example.
- [ ] The Docker image builds and the chat works with no `COPY methodology`.
- [ ] `KNOWN_BUGS.md` moves BUG-024 to Fixed.
