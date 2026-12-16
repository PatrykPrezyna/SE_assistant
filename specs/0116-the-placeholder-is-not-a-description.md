# Spec 0116: The placeholder is not a description

**Status:** Implemented
**Date:** 2026-12-15

## Problem

A project created with no system part started with the package doc
"A new project. Say what the system is, in a sentence or two." That
sentence stayed, and it could be treated as the description. Describe
the project wrote `overview.json` when `project.json` named no system,
even when a state file already named the system part.

## Decision

- A new project file does not contain that sentence. Describe the project
  asks what the system is.
- These docs are not a description. The activity stays open:
  - "A new project. Say what the system is, in a sentence or two."
  - "System of interest named in the stakeholder register. Later activities add its structure."
  - "The system of interest. Later activities add its structure."
- The Overview warns while one of them remains in a `.sysml` file.
- On apply, Describe the project writes the doc of the system part def.
  When `project.json` has no system, the name is taken from a
  `system:` line in `process/*_state.yaml`, then recorded in
  `project.json`. The new-project placeholder doc is removed.
- This does not rewrite a project on its own. It runs when Describe the
  project is applied.
