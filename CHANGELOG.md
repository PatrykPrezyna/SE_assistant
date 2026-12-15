# Changelog

What each version of System Explorer changed, newest first. The numbers
follow [semantic versioning](https://semver.org/). Before 1.0.0 a new minor
number can contain a breaking change; those are marked **Breaking**. How to
release is in [docs/development.md](docs/development.md), *Versions*.

## [Unreleased]

### Added

- A **Use cases** view, written by Define operational scenarios: every use
  case and who takes part in it, with the stakeholders who are in none yet.
- Notes on a stakeholder who is connected to a use case and does nothing in
  it, and on one who interacts with the product and is in no use case.
- **Set baseline** and **Save version** check the model with the official
  SysML v2 parser in the background. The result is beside the warning
  counter; it reads "not checked" when the parser is not installed.

### Changed

- Define operational scenarios starts with the list of uses and who takes
  part in each, before the steps of one use.
- **Add stakeholder** in an activity is a list of the people in the model,
  with **Someone new…** at the end. The chat asks before it adds a person
  who is not in the model.
- A stakeholder on the diagram reads `interacts: yes` or `interacts: no`
  instead of `interacts : Boolean = true`. Expert mode keeps the SysML text.

### Fixed

- On a use-case view, **Connect actor** offers the stakeholders (it listed
  only the context package), and **Add stakeholder** adds to the
  stakeholder register.
- The warnings list opens above the Overview. It was hidden behind it.

## [0.2.0] - 2026-12-15

The first version with a changelog. It covers specs 0001 to 0109; the main
changes are below, and [specs/](specs/) has the detail.

### Added

- The SE assistant: a chat beside the diagram that writes the SysML model
  through eight guided activities, from the stakeholders to the interfaces.
- Activity diagrams for use cases, edited on the diagram.
- Editing on the diagram: rename, describe, add and delete, with undo and
  redo, in a Standard mode and an Expert mode.
- Projects: create, name, open and lock them with a password, one open at a
  time (`--workspace`).
- A project overview with progress, what changed, baselines and connected
  models.
- Hosted mode: guest sign-in, a repository per project, deferred commits with
  **Save version**, one editor at a time, and links to a project and view.
- A requirements table, a traceability view and highlighting of a trace.
- An expert review form whose answers are e-mailed (`--review-email`).
- `system-explorer --version`.

### Changed

- A single part usage is hidden only when it repeats its part def, and the
  legend says "has type" for typing.
- The validation warns about SysML that the official parser rejects.
- The server refuses requests from other hosts and sites, and bodies that are
  too large or not valid JSON.

### Removed

- **Breaking:** `--publish` and the static page it wrote. Use the hosted
  explorer instead. A workflow that runs `--publish` has to be removed or
  pinned to an earlier commit.

## [0.1.0] - 2026-11-16

The package under its present name, `system-explorer` (before:
`sysml-explorer`): the SysML v2 viewer with saved views, validation with
`--check`, and a first hosted mode.
