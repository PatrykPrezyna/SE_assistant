# Hosting for a team

The same explorer can run in the cloud, so teammates just open a URL and
sign in with GitHub, with nothing to install. The blueprint serves **this
repository**: the container clones it at startup. **New project** creates
a **new private GitHub repository** for that project (spec 0095) and
stores the SysML model there, so a save does not push this repository and
does not rebuild the service. Projects already under `projects/` in this
repository, Cool Spine, and PeritasAI stay in this repository and keep
being committed here. See [Moving a project](#moving-a-project-that-is-already-here).

Saves of a new project are autosaved to that project's `main` every 5
minutes (`AUTOSAVE_MINUTES`); **Set baseline** and **Save version** commit
there at once with a name, and the page reminds you after 5 minutes of
unnamed changes (`REMIND_MINUTES`). Set `AUTOSAVE_MINUTES=0` to commit
every save instead. Signing in creates nothing: it opens the project that
browser last had open, or shows the project list, where **New project**
starts one. Files already in the repo root (none in this repository; the
spine-cooling model in `cool-spine-model`) stay reachable as **Cool
Spine**. If `projects/peritasai/` is missing, the first boot creates that
project in this repository and commits it. *Hosted mode* and *Projects*
in [FEATURES.md](../FEATURES.md) describe how it behaves. The setup below
uses [Render](https://render.com) via the blueprint in `render.yaml`. Any
platform that runs a Dockerfile works the same way (Fly.io, Azure
Container Apps, Cloud Run) with the same environment variables.

1. **Push the code.** Render builds the image from this repo, so
   `Dockerfile`, `render.yaml`, and `src/` must be on `main`.
2. **Create a token the server uses to pull, push, and create repositories.**
   GitHub → Settings → Developer settings → Personal access tokens →
   *Fine-grained tokens* → Generate.

   - Repository access: **All repositories**. A token limited to
     repositories that already exist cannot create a new one, and each
     new project is a new repository.
   - Repository permissions: **Administration: Read and write** (create
     and, if a push fails, delete the empty repository) and **Contents:
     Read and write** (clone, commit, push). Metadata: Read is added
     automatically.

   A classic token with the **`repo`** scope can do the same job. Copy
   the token and note its expiry date, because the server stops syncing
   when it expires. The token is never written to a log or a repository.

   A GitHub App installed on the account is the later way to do this
   (see the roadmap: guided setup, and each user's own account). This
   version uses the token above. The repositories are created on the
   token's own account unless `PROJECTS_REPO_OWNER` names an organization
   the token can administer. They are private
   (`PROJECTS_REPO_PRIVATE=true`) and named `se-project-` plus the
   project id (`PROJECTS_REPO_PREFIX`).
3. **Create the sign-in app.** GitHub → Settings → Developer settings →
   *OAuth Apps* → New OAuth App:
   - Homepage URL: `https://system-explorer.onrender.com`
   - Authorization callback URL: `https://system-explorer.onrender.com/auth/callback`

   Register it, then *Generate a new client secret*. Copy the Client ID and
   the secret. If Render gives the service a different URL in step 4, come
   back and change both URLs.
4. **Create the service.** Sign in to Render with GitHub → **New →
   Blueprint** → pick this repo. Render reads `render.yaml` and asks for the
   secret values:
   - `PUBLIC_URL`: `https://system-explorer.onrender.com`, the same URL as in
     step 3, with no trailing slash
   - `GITHUB_TOKEN`: the token from step 2
   - `GITHUB_CLIENT_ID` / `GITHUB_CLIENT_SECRET`: from step 3
   - `ALLOWED_USERS`: leave empty to let in every collaborator on the model
     repo, or list GitHub logins (`alice,bob`)
   - `GUEST_SIGN_IN`: leave unset to let anyone with the URL sign in as a
     guest by typing a name; their saves are committed as
     `<name> (guest)`. Set `0` to allow GitHub collaborators only.
   - `COOL_SPINE_PASSWORD`: optional. When set, Cool Spine (the
     spine-cooling files at the workspace root) asks for this password
     before it can be opened, viewed, or edited, including over the API
     and including a `?project=repository` link. A successful unlock is
     remembered on the signed session, for that project only. Leave it
     unset to keep Cool Spine readable and editable. Do not commit the
     password.
   - `PERITASAI_PASSWORD`: optional, same rules for the PeritasAI project
     (`projects/peritasai/`). Leave it unset to leave that project
     unlocked. Do not commit the password. To lock another project
     later, add `PROJECT_PASSWORD_<ID>` in the dashboard the same way
     (`<ID>` is the project id in uppercase, hyphens written as
     underscores). A friendlier variable name is a row in
     `PROJECT_PASSWORD_ENV` in `src/system_explorer/app.py`.

   Anonymous mode (`ALLOW_ANONYMOUS=1`) has no session cookie, so it
   cannot unlock a project while its password is set.

   `SESSION_SECRET` is generated for you. `GITHUB_REPO` (this repo,
   `PatrykPrezyna/SE_assistant`), `MODEL_PATH` (`.`, the repo root),
   `GITHUB_BRANCH`, `AUTOSAVE_MINUTES`, `REMIND_MINUTES`,
   `PROJECTS_STORAGE` (`github`), `PROJECTS_REPO_PREFIX` (`se-project-`)
   and `PROJECTS_REPO_PRIVATE` (`true`) are set in `render.yaml`.
   `PROJECTS_REPO_OWNER` is asked for: leave it empty to create project
   repositories on the account that owns `GITHUB_TOKEN` (Patryk's
   account, for this deployment), or set an organization login to create
   them there. Click **Apply**. A service created before this change
   keeps the values in its dashboard: change `GITHUB_REPO` there, add
   the two `*_MINUTES` variables, and add the `PROJECTS_*` variables.
   Set `PROJECTS_STORAGE` to `legacy` only if new projects should keep
   landing in this repository's `projects/` folder.
5. **Check it.** The deploy log ends with `Serving
   PatrykPrezyna/SE_assistant:. on port 8080`. Open the URL: the
   sign-in page asks for a name (guest) or offers **Sign in with GitHub**,
   and then you land on the explorer's home page.
6. **Invite teammates.** This repository → Settings → Collaborators →
   *Add people*. Once they accept, they can sign in. If you set
   `ALLOWED_USERS`, add their logins there instead. Sign-in is still
   decided by this repository (or `ALLOWED_USERS`). The server's token
   is what creates and pushes the project repositories; a teammate does
   not need to be a collaborator on each of those to use the site.

Living with it:

- **New projects do not push this repository.** A save, a baseline, and
  Save version go to that project's repository (`se-project-<id>`), so
  they do not collide with a push from your laptop to this repo, and they
  do not rebuild the service. Clone that repository if you want the model
  on your machine.
- **Pull before editing a legacy project locally.** Cool Spine, PeritasAI,
  and anything still under `projects/` are commits on `main` of this
  repo, so run `git pull` before you edit those or push from your own
  machine.
- **Changing the model needs no redeploy.** The hosted explorer picks up
  a push to a project repository on the next refresh. Only changes to the
  explorer itself (`src/`, `Dockerfile`, `pyproject.toml`) trigger a rebuild.
- **Concurrent edits.** If two people edit the same View at the same time,
  the last save wins.
- **Free plan.** The service sleeps after 15 min idle, and the next visitor
  waits about a minute for it to wake. Render's *Starter* plan keeps it
  awake. Before it sleeps, Render stops the server, which autosaves and
  pushes what is pending, so nothing is lost.
- **Several models.** Create one service per model, each with its own
  `GITHUB_REPO`/`MODEL_PATH`, URL, and OAuth app.

## Moving a project that is already here

The server does not move Cool Spine, PeritasAI, or any other folder
under `projects/`. They keep working, and they keep committing to this
repository. To give one its own repository:

1. On GitHub, create a **private** repository named `se-project-<id>`,
   where `<id>` is the folder name (`peritasai`, or `p2026…-ab12`).
   Do not add a README; the folder already has the files.
2. From a clone of this repository, push that folder as the whole
   repository. `project.json` must contain `"id": "<id>"` (it already
   does). The branch should be `main`.
3. Delete `projects/<id>/` from this repository and push that delete.
   Until you do, the copy in this repository wins and the new repository
   is left unused, so the two cannot quietly diverge.
4. Restart the service (or wait for the next deploy). Startup lists
   repositories named `se-project-*`, clones the one you pushed, and the
   project opens as before. Its password variable does not change,
   because the id did not change.

Cool Spine is the files at the root of this checkout, not a folder under
`projects/`, so this recipe does not apply to it. It stays in this
repository.

Try the container locally before deploying:

```
docker build -t system-explorer .
docker run --rm -p 8080:8080 -e GITHUB_REPO=PatrykPrezyna/SE_assistant \
  -e MODEL_PATH=. -e GITHUB_TOKEN=<token> -e ALLOW_ANONYMOUS=1 system-explorer
```

`ALLOW_ANONYMOUS=1` turns sign-in off for this local test. With
`PROJECTS_STORAGE` left at `github`, **New project** creates a real
private repository on the token's account. Set `PROJECTS_STORAGE=legacy`
to keep the experiment inside `GITHUB_REPO`, and set `GITHUB_BRANCH` to
a scratch branch so legacy saves do not land on `main`.
