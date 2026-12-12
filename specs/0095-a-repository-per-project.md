# Spec 0095: A repository per project

**Status:** Implemented
**Date:** 2026-12-12

Requirements: REQ-HOST-018, REQ-HOST-019, REQ-HOST-020, REQ-HOST-021.

## Problem

Hosted mode keeps every project under `projects/` in the one repository
`GITHUB_REPO` names (today the code repository itself). A save, an
autosave, and a baseline are commits on that repository's branch. Two
things follow:

- The owner's laptop and the server both push that branch, so one of
  them is rejected and has to pull before it can push again.
- A push to the branch the service deploys can rebuild the service.
  `render.yaml` already filters the build to `src/`, the Dockerfile, and
  `pyproject.toml`, but the branch is still shared with the code.

Render does not create repositories. The server has to call the GitHub
API itself.

## Decision

A project is either a directory in the code checkout (the layout spec
0004 and ADR 0007 already use) or its own Git repository. `ProjectStore`
is the map from a project id to that repository: owner, name, branch,
and the `GitSync` that commits it.

**Why the registry is the repository list, not an index file.** A JSON
index in a second repository is another clone to keep, and it can
disagree with the repositories that exist (the repository was created
and the index commit failed, or the other way around). GitHub is already
the record. On startup the server lists the owner's repositories and
keeps those whose names start with the configured prefix. The project
id is the rest of the name (`se-project-p20261212120000-ab12`), and
`project.json` inside the clone is the display name. Listing is
immediate; a topic search is not, so the prefix is the check and a topic
is not required. A matching name with no `project.json`, or an id that
is not the name's suffix, is not opened as a project.

The clones live **outside** the code checkout
(`PROJECTS_WORK_DIR`, default a sibling of `WORK_DIR`). A clone inside
the code checkout would show up as files of that repository.

## Behavior

- **Legacy.** `PROJECTS_STORAGE=legacy`, or a prefix that is empty, keeps
  today's layout: a new project is a folder under `projects/` and commits
  go to `GITHUB_REPO`. Projects already in that tree stay there when
  storage is `github` as well. Cool Spine stays the files at the
  workspace root. Hosted startup still creates `projects/peritasai/` in
  the code repository when it is missing (REQ-HOST-008); it is not moved.
- **New project, storage `github` (the cloud default).** `POST
  /api/projects` creates a private repository (unless
  `PROJECTS_REPO_PRIVATE` is false) named `{prefix}{id}` on
  `PROJECTS_REPO_OWNER`, or on the token's own account when that variable
  is unset. The starter SysML files and `project.json` (including a
  `git` object with owner, name, and branch) are committed and pushed
  before the response, including when autosave is on, so a restart can
  find the project. The code repository is not changed. Copying an
  example into a project does the same.
- **Startup.** The server lists the owner's repositories (the token
  user's own repositories, or the organization's), clones or pulls each
  prefix match that has a matching `project.json`, and the Projects menu
  lists them with the legacy projects. A list that fails is a warning:
  the server still serves the code checkout, and the next New project
  reports the GitHub error.
- **Saves.** A view, a layout, a model edit, an autosave, Set baseline,
  and Save version for a project that has its own repository commit and
  push to that repository. A legacy project and Cool Spine still use the
  code repository's sync. Reads pull the code checkout and, when one of
  these projects is open, that project's repository, on the same
  interval as before.
- **A refused create.** GitHub's answer is turned into one sentence the
  page shows. The token is never part of that sentence, a log line, or a
  remote URL. A 401 or 403 says the token cannot create repositories and
  names the permissions below. Nothing is registered. If the repository
  was created and the push then failed, the server deletes the
  repository; if the delete also fails, the message names
  `owner/name` so a person can remove it.
- **Where the repository is created.** The token's account uses
  `POST /user/repos`. The owner is compared to that account without
  regard to case, and the account's canonical login is what gets
  recorded. An organization (`GET /users/{owner}` reports
  `Organization`) uses `POST /orgs/{owner}/repos`. Another user's
  account is refused: a token cannot create repositories there.

## Token permissions

The same `GITHUB_TOKEN` clones the code repository and creates project
repositories. It is never printed.

- **Fine-grained personal access token.** Repository access: **All
  repositories** (a token limited to repositories that already exist
  cannot create a new one). Repository permissions: **Administration:
  Read and write** (create and delete) and **Contents: Read and write**
  (clone, commit, push). Metadata: Read is added by GitHub.
- **Classic personal access token.** The **`repo`** scope.

A GitHub App installed on the account is the later way to do this
(FEAT-049, FEAT-050). This change does not add one.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `PROJECTS_STORAGE` | `github` | `github` or `legacy` |
| `PROJECTS_REPO_OWNER` | the token's account | user or organization that owns new project repositories |
| `PROJECTS_REPO_PREFIX` | `se-project-` | start of each project repository's name; the project id follows it |
| `PROJECTS_REPO_PRIVATE` | `true` | `false` creates public repositories |
| `PROJECTS_REPO_BRANCH` | `main` | branch of each project repository |
| `PROJECTS_WORK_DIR` | sibling of `WORK_DIR` | where the clones live; must be outside the code checkout |

## Moving a project that is already in the code repository

Not done by the server. Cool Spine, PeritasAI, and any other
`projects/<id>/` keep committing to the code repository, which is the
laptop-and-server race for those projects only. To move one by hand:
create a private repository named `{prefix}{id}`, push that project's
folder (including `project.json`, whose `id` is that id), and delete
`projects/<id>/` from the code repository. The next boot clones it.
Until that delete, the folder in the code repository wins and the new
repository is left unused, so the two do not diverge in silence.

## Tests

- `ProjectRepoTests.test_a_403_names_the_permissions_and_hides_the_token`
- `ProjectRepoTests.test_user_and_org_endpoints_and_a_bad_owner`
- `ProjectRepoTests.test_startup_clones_prefix_matches_only`
- `ProjectRepoTests.test_a_failed_push_removes_the_new_repository`
- `ProjectRepoTests.test_new_project_commits_to_its_repo_not_the_code_repo`
- `ProjectRepoTests.test_baseline_and_named_save_push_the_project_repo`
- `ProjectRepoTests.test_a_legacy_project_still_commits_to_the_code_repo`
- `ProjectRepoTests.test_create_permission_error_is_shown_as_json`
- `ProjectRepoTests.test_a_project_file_is_served_until_the_project_is_locked`
- `ProjectRepoTests.test_the_page_shows_the_create_error`
- `ProjectRepoTests.test_copying_an_example_is_its_own_repository`
- `ProjectRepoTests.test_render_blueprint_sets_project_repository_vars`
- `ProjectRepoTests.test_legacy_storage_and_a_bad_prefix_are_refused_up_front`
