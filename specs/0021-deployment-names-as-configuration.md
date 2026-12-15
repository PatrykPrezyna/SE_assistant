# Spec 0021: Deployment names are configuration

**Status:** Proposed. Spec 0095 removed the Cool Spine listing and the
PeritasAI project this spec names, so that half no longer needs
environment variables. What remains is keeping any later deployment
name out of the package (FEAT-041). The constants named in the summary
below (`COOL_SPINE_NAME`, `PERITASAI_ID`, `cool_spine_password`, and
`ensure_hosted_projects`) are not in `src/` anymore. Comments still say
Cool Spine (BUG-063).
**Date:** 2026-12-01

Depends on spec 0011 (project passwords). Changes no behavior for the
current Render deployment once its environment is set as below.

## Summary

The package is a general tool, and it carries the names of one
deployment. "Cool Spine" and "PeritasAI" appear 41 times under `src/`:

- `projects.py`: `COOL_SPINE_NAME`, `PERITASAI_ID`, `PERITASAI_NAME`,
  `PERITASAI_PACKAGE`.
- `app.py`: `COOL_SPINE_ENV`, `PERITASAI_ENV`, `PROJECT_PASSWORD_ENV`,
  `cool_spine_password()`, and the menu name of the root model.
- `cloud.py`: `ensure_hosted_projects` creates `projects/peritasai/` in
  whatever repo the server is pointed at, and commits it.

Anyone else who hosts the tool gets a root model called "Cool Spine" and
a PeritasAI project in their repo.

Move those names to environment variables. The code keeps generic words.

Requirement: REQ-HOST-013. It replaces the deployment-specific wording
of REQ-HOST-004 and REQ-HOST-008.

## Variables

| Variable | Meaning | Default |
| --- | --- | --- |
| `ROOT_MODEL_NAME` | menu name of the `.sysml` files at the workspace root | the folder name locally, the repo name hosted |
| `ROOT_MODEL_PASSWORD` | locks the root model | unset, not locked |
| `HOSTED_PROJECTS` | projects to create at hosted startup when missing, as `id:Name:Package`, comma-separated | empty, none created |
| `PROJECT_PASSWORD_<ID>` | locks project `<ID>` (exists today) | unset |

Kept for one release so the running deployment does not break on
upgrade, each with a startup line that names the replacement:

- `COOL_SPINE_PASSWORD` is read when `ROOT_MODEL_PASSWORD` is unset.
- `PERITASAI_PASSWORD` is read when `PROJECT_PASSWORD_PERITASAI` is unset.

`render.yaml` sets, for the current deployment:

```yaml
- key: ROOT_MODEL_NAME
  value: Cool Spine
- key: HOSTED_PROJECTS
  value: peritasai:PeritasAI:PeritasAI
- key: ROOT_MODEL_PASSWORD
  sync: false
- key: PROJECT_PASSWORD_PERITASAI
  sync: false
```

## What changes in the code

- `projects.py`: `ProjectLibrary(root, root_name=None)`. The constants
  above go. `repository_entry()` uses `root_name`.
- `app.py`: `PROJECT_PASSWORD_ENV` goes. `password_env_name("repository")`
  returns `ROOT_MODEL_PASSWORD`. Error text says "the root model".
- `cloud.py`: `ensure_hosted_projects` reads `HOSTED_PROJECTS` and
  validates each id and package with the checks `ensure_project` already
  has. A malformed entry stops startup with a message that names it.
- A session that carries the old `coolSpine` flag still unlocks the root
  model. That code stays, with a comment that says why.
- Tests, `FEATURES.md`, `REQUIREMENTS.md`, `KNOWN_BUGS.md`, and
  `.env.example` use the new names. Test fixtures may keep a model
  called Cool Spine; it is then test data, not a product name.

## Acceptance criteria

- [ ] `grep -ri "peritas\|cool.spine" src/` finds only the two legacy
      variable names and the session-flag comment.
- [ ] With no new variable set, hosted startup creates no project, and
      the root model is listed under the repo name.
- [ ] With the `render.yaml` values above, the Projects menu, the two
      locks, and the PeritasAI project behave as they do today. The
      existing lock tests pass with the new variable names.
- [ ] The legacy password variables still lock, and startup prints the
      replacement name once.
