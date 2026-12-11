# Hosting for a team

The same explorer can run in the cloud, so teammates just open a URL and
sign in with GitHub, with nothing to install. The blueprint serves **this
repository**: the container clones it at startup, so every project under
`projects/` is on the site, and pulls new pushes about every 30 s. Saves
are autosaved to `main` every 5 minutes (`AUTOSAVE_MINUTES`); **Set
baseline** and **Save version** commit at once with a name, and the page
reminds you to save a version after 5 minutes of unnamed changes
(`REMIND_MINUTES`). Set `AUTOSAVE_MINUTES=0` to commit every save instead. Signing in
creates nothing: it opens the project that browser last had open, or
shows the list of projects under `projects/` in that repo, where **New
project** starts one. Files already in the
repo root (none in this repository; the spine-cooling model in
`cool-spine-model`) stay reachable as **Cool Spine**, and a save there is committed like any other project.
If `projects/peritasai/` is missing, the first boot creates that project
and commits it. *Hosted mode* and
*Projects* in
[FEATURES.md](../FEATURES.md) describe how it behaves. The setup below uses
[Render](https://render.com) via the blueprint in `render.yaml`. Any platform
that runs a Dockerfile works the same way (Fly.io, Azure Container Apps,
Cloud Run) with the same environment variables.

1. **Push the code.** Render builds the image from this repo, so
   `Dockerfile`, `render.yaml`, and `src/` must be on `main`.
2. **Create a token the server uses to pull and push the model repo.**
   GitHub → Settings → Developer settings → Personal access tokens →
   *Fine-grained tokens* → Generate. Repository access: *Only select
   repositories* → the repo `GITHUB_REPO` names (this repo, `SE_assistant`).
   Permissions → Repository → **Contents: Read and write** (Metadata: read
   is added automatically). Copy the token and note its expiry date, because
   the server stops syncing when it expires.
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
   `GITHUB_BRANCH`, `AUTOSAVE_MINUTES` and `REMIND_MINUTES` are set in
   `render.yaml`. Click **Apply**. A service created before this change
   keeps the values in its dashboard: change `GITHUB_REPO` there and add
   the two `*_MINUTES` variables.
5. **Check it.** The deploy log ends with `Serving
   PatrykPrezyna/SE_assistant:. on port 8080`. Open the URL: the
   sign-in page asks for a name (guest) or offers **Sign in with GitHub**,
   and then you land on the explorer's home page.
6. **Invite teammates.** Model repo → Settings → Collaborators → *Add
   people*. Once they accept, they can sign in. If you set `ALLOWED_USERS`,
   add their logins there instead.

Living with it:

- **Pull before editing locally.** The hosted explorer pushes to `main`
  of this repo (autosaves, baselines, Save version), so run `git pull`
  before you edit projects or push from your own machine.
- **Changing the model needs no redeploy.** Push `.sysml` edits as usual; the
  hosted explorer picks them up on the next refresh. Only changes to the
  explorer itself (`src/`, `Dockerfile`, `pyproject.toml`) trigger a rebuild.
- **Concurrent edits.** If two people edit the same View at the same time,
  the last save wins.
- **Free plan.** The service sleeps after 15 min idle, and the next visitor
  waits about a minute for it to wake. Render's *Starter* plan keeps it
  awake. Before it sleeps, Render stops the server, which autosaves and
  pushes what is pending, so nothing is lost.
- **Several models.** Create one service per model, each with its own
  `GITHUB_REPO`/`MODEL_PATH`, URL, and OAuth app.

Try the container locally before deploying:

```
docker build -t system-explorer .
docker run --rm -p 8080:8080 -e GITHUB_REPO=PatrykPrezyna/SE_assistant \
  -e MODEL_PATH=. -e GITHUB_TOKEN=<token> -e ALLOW_ANONYMOUS=1 system-explorer
```

`ALLOW_ANONYMOUS=1` turns sign-in off for this local test. Saves still go to
the real `main` branch, so set `GITHUB_BRANCH` to a scratch branch if you
want to experiment.
