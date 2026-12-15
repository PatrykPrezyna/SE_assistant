# Spec 0095: A repository per project

**Number:** This file and `0095-guided-activities-name-their-sources-directly.md` both use 0095. They were not renamed, so existing links keep working. This file is one GitHub repository per hosted project. The other is how a guided activity names its sources.

**Status:** Implemented
**Date:** 2026-12-12

Requirements: REQ-PROJ-003, REQ-HOST-004, REQ-HOST-007, REQ-HOST-008, REQ-HOST-018, REQ-HOST-019, REQ-HOST-020, REQ-HOST-021.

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
keeps those whose names start with the configured prefix and whose
`<model>/project.json` holds a usable project id. Listing is immediate;
a topic search is not, so the prefix is the check and a topic is not
required. A matching name with no such file, or an id that is not a
project id, is not opened as a project. The repository name is not the
id.

The clones live **outside** the code checkout
(`PROJECTS_WORK_DIR`, default a sibling of `WORK_DIR`). A clone inside
the code checkout would show up as files of that repository.

## Behavior

- **Nothing is built in.** Hosted startup creates no project. The
  workspace root is not a project, even when it contains `.sysml` files.
  An empty list shows the project picker, with **New project**. A
  project that is already a folder under `projects/` stays there and
  still commits the code repository.
- **Legacy.** `PROJECTS_STORAGE=legacy`, or a prefix that is empty, keeps
  today's layout: a new project is a folder under `projects/` and commits
  go to `GITHUB_REPO`.
- **One folder inside the project repository.** Everything the app reads
  and writes lives in one folder, `PROJECTS_MODEL_DIR` (default `model`):
  `*.sysml`, `process/`, `views/`, `layout.json`, `project.json`, and
  `baselines/`. The rest of the repository (a `README.md`, `docs/`,
  `src/`) is for a person editing in their own tools. The server stages
  and commits only paths inside that folder. It never runs `git add -A`
  on the whole repository. The README is written once, on the first
  commit, and says that `model/` is managed by System Explorer. A later
  save does not stage it.
- **The repository name is a slug, chosen once.** The name is the prefix
  plus a slug of the display name: lower case, `a-z`, `0-9` and hyphens,
  at most 60 characters for the whole name. `Electric Bike` becomes
  `se-project-electric-bike`. A name already taken gets `-2`, then `-3`.
  The project id (`p` + time + four hex digits) is stored in
  `project.json` and does not change when the display name changes. The
  repository name is not renamed either. `project.json` records
  `git.owner`, `git.name`, `git.branch`, and `git.dir` (the model folder).
- **New project, storage `github` (the cloud default).** `POST
  /api/projects` creates a private repository (unless
  `PROJECTS_REPO_PRIVATE` is false) with that name on
  `PROJECTS_REPO_OWNER`, or on the token's own account when that variable
  is unset. The starter files under `model/` and the README are committed
  and pushed before the response, including when autosave is on, so a
  restart can find the project. The code repository is not changed.
  Copying an example into a project does the same.
- **Startup.** The server lists the owner's repositories (the token
  user's own repositories, or the organization's), clones or pulls each
  prefix match, and opens it when `<model>/project.json` has a usable id.
  The Projects menu lists those with the legacy projects. A list that
  fails is a warning: the server still serves the code checkout, and the
  next New project reports the GitHub error.
- **Saves.** A view, a layout, a model edit, an autosave, Set baseline,
  and Save version for a project that has its own repository commit only
  the model folder and push that repository. Before the push the server
  fetches and rebases onto the remote branch, so a commit a person made
  elsewhere in the repository (software, docs) is kept and the push is
  not rejected for being behind. A legacy project under `projects/` still
  uses the code repository's sync. Reads pull the code checkout and, when
  one of these projects is open, that project's repository, on the same
  interval as before. A documentation link may open a file inside the
  model folder. A link to the README, to `src/`, or to `.git` is refused.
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
| `PROJECTS_REPO_PREFIX` | `se-project-` | start of each project repository's name; a slug of the display name follows it |
| `PROJECTS_REPO_PRIVATE` | `true` | `false` creates public repositories |
| `PROJECTS_REPO_BRANCH` | `main` | branch of each project repository |
| `PROJECTS_WORK_DIR` | sibling of `WORK_DIR` | where the clones live; must be outside the code checkout |
| `PROJECTS_MODEL_DIR` | `model` | the one folder inside each project repository that the app reads and writes. One path segment, not `.` or `.git` |

A project is locked by `PROJECT_PASSWORD_<ID>` only (`<ID>` is the
project id in uppercase, hyphens as underscores). The value is set in
the host's dashboard and is never committed.

## Moving a project that is already in the code repository

Not done by the server. A folder already under `projects/` keeps
committing to the code repository. To move one by hand:

1. Create a private repository named `{prefix}` plus a slug of the
   display name (`se-project-electric-bike`).
2. Put the project's files in `model/`, including `project.json`. Keep
   its `id`. Add a short README that says `model/` is managed by System
   Explorer. Other folders in that repository can hold docs or software.
3. Delete `projects/<id>/` from the code repository and push that
   delete. Until that delete, the folder in the code repository wins and
   the new repository is left unused.

The next boot lists prefix matches, reads `model/project.json`, and
opens the project under the id stored there. The password variable does
not change, because the id did not change.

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
- `ProjectRepoTests.test_a_second_project_with_the_same_name_gets_a_suffix`
- `ProjectRepoTests.test_renaming_keeps_the_repository_and_the_id`
- `ProjectRepoTests.test_a_save_leaves_files_outside_the_model_folder`
- `ProjectLibraryTests.test_list_is_newest_first_and_the_root_is_not_a_project`
- `ProjectCloudTests.test_startup_creates_no_built_in_project`
- `ProjectCloudTests.test_sign_in_creates_no_project_and_opens_none`
- `ProjectPickerDomTests.test_picker_offers_new_project_in_an_empty_workspace`
