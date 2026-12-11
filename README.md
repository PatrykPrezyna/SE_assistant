# System Explorer

A lightweight, text-first systems-engineering tool for SysML v2 models. It
reads a folder of `.sysml` files and serves an interactive diagram in the
browser. You arrange elements by hand and curate named **Views**, SysML v2's
term for a purpose-built presentation of model content. It also validates the
model. Each View is a plain JSON file next to the model, so the model and its
diagrams are versioned in git together.

Built as an alternative to auto-layout-only viewers (the SysML v2 pilot
Jupyter implementation, SysIDE) and heavyweight commercial modelers
(Cameo/MagicDraw). It is a pip-installable Python package with no
dependencies beyond the standard library.

This is the implementation repository for my research on how systems
engineering can be democratized: specifically, how MBSE can improve product
development for small and mid-size organizations and resource-constrained
teams. Master's thesis: https://www.overleaf.com/project/6920a69cf448138c4e3fd087.
The design direction is in [ARCHITECTURE.md](ARCHITECTURE.md), and everything
the tool parses, renders, validates and serves is in [FEATURES.md](FEATURES.md).

## Project docs

- [VISION.md](VISION.md) — who the tool is for, and the thesis problems it is meant to address
- [FEATURES.md](FEATURES.md) — what the tool parses, draws, and serves
- [REQUIREMENTS.md](REQUIREMENTS.md) — EARS requirements, status, and the tests that check them
- [KNOWN_BUGS.md](KNOWN_BUGS.md) — open defects and parser gaps
- [ROADMAP.md](ROADMAP.md) — backlog
- [specs/](specs/) — feature specs
- [NOTATION.md](NOTATION.md) — graphical notation
- [ARCHITECTURE.md](ARCHITECTURE.md) — design direction
- [AGENTS.md](AGENTS.md) — rules for agents working in this repo

## Install

```
pip install "git+https://github.com/PatrykPrezyna/SE_assistant.git"
```

To upgrade later, rerun the command with `--upgrade`. To work on the tool
itself, use an editable install from a checkout: `pip install -e .`.

## Usage

```
system-explorer  <folder> [--port 8199] [--no-open]

system-explorer C:\sources\SE_assistant --workspace
system-explorer C:\sources\SE_assistant\methodology\example
```

This opens the diagram in your browser at `http://127.0.0.1:<port>/`. Every
`.sysml` file directly inside `<folder>` is merged into one model; subfolders
are ignored. Each View is saved to `<folder>/views/<id>.json`, and global
state (documentation links, the element tree panel, the active View) goes
to `<folder>/layout.json`.

The address bar is a link to what is open:
`/?project=<id>&view=<view-id>`. **Copy link**, in the header,
copies it. Opening the link selects that project and that view,
locally and on the hosted site. An unknown project or view, or a hosted
project the session is not allowed to read, opens the usual one and shows
a short notice. It does not skip sign-in or a project password.

Validate without starting the server:

```
system-explorer <folder> --check
```

This prints every validation warning (see *Validation* in
[FEATURES.md](FEATURES.md)) and exits nonzero if there are any, so it works as
a pre-commit or CI gate. `--print` dumps the parsed model as JSON.

## Example model (for testing)

The installed package includes two example models. **Projects** in the
toolbar lists both under **Examples**. The files live inside the package, so a
`pip install` of this tool carries them. Opening an example does not
modify that copy. In a workspace, the first edit saves a copy under
`projects/`.

- **Insulin pump** — stakeholders, needs, requirements, three use cases,
  and one activity. `system_explorer/examples/insulin-pump/`.
- **Infusion pump (SysML v2 Masterclass)** — the infusion-pump use case
  from Bruce Powel Douglass's companion repository (Apache License 2.0),
  `ch5/InfusionPumpExample.sysml`. The model text is the published
  example, with an attribution comment at the top. See
  `system_explorer/examples/infusion-pump/NOTICE`.

`system-explorer <folder>` still opens `<folder>` when it already contains
`.sysml` files. `system-explorer <folder> --workspace`, and a folder with
no `.sysml` files yet, is a workspace: projects live under `projects/`
and one is open at a time. Starting it creates nothing. The newest
project opens, and with none yet the page offers **New project**. Hosted
mode works the same way. The details are in [FEATURES.md](FEATURES.md)
under *Projects*.

The CoolSpine medical-device model is the large reference model:

```
git clone https://github.com/PatrykPrezyna/cool-spine-model.git
cd cool-spine-model
system-explorer .
```

That checkout is the reference model for manual testing and for the hosted
demo (`GITHUB_REPO` in [`render.yaml`](render.yaml)).

## Published Viewer (phone)

The Explorer is where an engineer edits `.sysml` (by hand or with the AI
chat) and arranges prepared Views. The Viewer is a separate, view-only site
generated from that folder: elements stay where they were placed, a tap
shows the element's `doc` text, the requirements it `satisfy`s, and its
documentation link.

```
system-explorer <folder> --publish docs
```

`<outdir>` (here `docs/`) receives `index.html`, `model.json`, `views.json`,
`docs.json`, and copies of documentation files that live inside the model
folder. Open `index.html` through any static host. Activity Views are left
out; block Views are published.

On each push of the model repository, GitHub Actions can run that command
and deploy the folder to GitHub Pages. The workflow lives in the model
repo at `.github/workflows/viewer.yml` (added in `spine-cooling`). It
installs this package from a pinned ref, so a later Explorer change does
not rebuild the site until that ref moves. An `http(s)` documentation link
opens as-is. A path outside the model folder is listed in `docs.json`
under `omitted` and is not copied.

## Setting up the validation parsers

`system-explorer --check` is a fast, dependency-free sanity check built on this
tool's own pragmatic parser. It is good for CI gates, but it is **not** a
grammar. For real validation, use one (ideally both) of the two validators
that ship with the package.

### Official SysML v2 parser (preferred, spec-grade)

The OMG **pilot implementation** is the reference parser for the SysML v2
textual notation, with the full grammar, semantic checks, and standard-library
resolution. It is Java/Xtext-based and distributed as a Jupyter kernel
(`jupyter-sysml-kernel` on conda-forge). `system_explorer.official_check`
drives that kernel headlessly, so you get a one-command file check instead of
an interactive notebook.

One-time setup (needs conda; Java is bundled by the package):

```
conda create -n sysml -c conda-forge jupyter-sysml-kernel jupyter_client
%USERPROFILE%\miniconda3\envs\sysml\python.exe -m pip install "git+https://github.com/PatrykPrezyna/SE_assistant.git"
```

If conda fails with `CERTIFICATE_VERIFY_FAILED` (typical behind antivirus
HTTPS inspection, the same AVG family as the loopback issue under
Troubleshooting), tell conda to trust the Windows certificate store instead
of its bundled CA file: prefix the command with `CONDA_SSL_VERIFY=truststore`.

Then check a model folder. The folder semantics match `system-explorer`: every
`.sysml` file directly inside it, name-sorted, in one kernel session so
cross-file references resolve. **Invoke the env's python directly**:

```
%USERPROFILE%\miniconda3\envs\sysml\python.exe -u -m system_explorer.official_check <folder>
```

The module imports nothing else from the package, so it also runs by file
path (`src/system_explorer/official_check.py`) without installing the package
into the env. To find the env's python on any machine, a *short-lived* probe
is fine: `conda run -n sysml python -c "import sys; print(sys.executable)"`.

**Do not run the check itself through `conda run`.** `conda run` never drains
the kernel JVM's console output, so the pipe fills and the whole run
deadlocks (observed as repeated 30-minute hangs). It also buffers all output
until the end even when it does work.

Every `ERROR:`/`WARNING:` line the reference parser reports is printed with
its file name (and line/column), and the check exits nonzero if there were
any. Notes:

- **The first run is slow.** Kernel startup loads the ~200-file standard
  library, which can take 10+ minutes cold (antivirus scanning each file).
  Once the OS and antivirus caches are warm it drops to seconds. `--timeout`
  (default 900 s) covers both startup and each file's evaluation.
- Files are fed to the kernel in name-sorted order. An `import` of a package
  defined in a file that sorts *later* produces resolution errors that the
  explorer (which merges everything before resolving) doesn't have.
- The explorer accepts a few non-standard constructs that the official parser
  rejects. See "Dialect notes" in [FEATURES.md](FEATURES.md).

### Fallback: JamieD sysml-v2-support parser (fast, community grammar)

When the conda env isn't available, or for a quick check after every edit
(this one is fast), use the parser bundled with the free VS Code / Cursor
extension **JamieD.sysml-v2-support** (`sysml-v2-lsp`, ANTLR-based: a
community grammar, not the reference one). It needs the extension installed
(VS Code or Cursor) and Node.js on PATH.

```
python -m system_explorer.jamied_check <folder-or-file>
```

Exit code 0 means clean; diagnostics are printed with file and line. The
module locates the extension's bundled MCP server automatically; override
that with the `SYSML_V2_LSP_MCP` environment variable. To give an AI agent the
same parser as an MCP tool, point its MCP config at
`node <extension>/node_modules/sysml-v2-lsp/dist/server/mcpServer.js` and
call the `validate` tool with `{ "code": "<file contents>" }`.

## Hosting for a team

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
[FEATURES.md](FEATURES.md) describe how it behaves. The setup below uses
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

## What the viewer simplifies vs. standard SysML notation

Diagrams in this tool follow the notation profile in
[NOTATION.md](NOTATION.md). That file is the normative list: each rule
states the textbook drawing, what the Explorer draws, what the published
Viewer draws, and whether a Display option can turn it back. The `.sysml`
files stay standard SysML v2.

## Using an LLM coding agent as a modeling assistant

To make an agent (Cursor, Claude Code, …) a reliable SysML modeling
assistant, put a scoped rules or instructions file (`AGENTS.md`, a Cursor
rule, `CLAUDE.md`) in the **model** repo. A good one states:

1. **One model, many files.** Every `*.sysml` file directly in the folder is
   one combined model; cross-file `import`, `satisfy`, typing, and
   specialization must resolve across packages.
2. **Dialect.** Spec-compliant SysML v2 textual notation, with the official
   parser as the arbiter. In particular: requirement short names
   (`requirement <'REQ-123'> Name : Base`), and **quoted** satisfy
   references (`satisfy 'REQ-123';`). The explorer accepts unquoted
   references; the official grammar does not.
3. **How to validate, in order of preference.** First the official parser
   (`python -m system_explorer.official_check`, run once after a batch of
   edits; tell the agent it is slow by design and must not be killed or
   given a short timeout). Then the JamieD parser
   (`python -m system_explorer.jamied_check`) as a fast check after every
   edit. Never substitute `system-explorer --check` for either: it's a sanity
   check, not a grammar. The exit code must be 0 before finishing.
4. **Rules of thumb.** Prefer additive edits, update all cross-references
   when renaming, and summarize files touched and remaining diagnostics.

Also point the agent at [FEATURES.md](FEATURES.md), so it knows exactly which
constructs the explorer parses and renders (and which warnings it emits)
when it edits models meant to be viewed here.

## Guided activities

Eight process steps live outside the viewer. They are declared in
[`methodology/product-development.yaml`](methodology/product-development.yaml),
in the order of the INCOSE handbook. Each has one method or more with a
named source, and a reference to the entry of the Reference Activity
Repository it carries out. A model folder holds a register per script
under `process/`. A script checks that register and writes standard
SysML v2.

| # | Activity | Command (add `check` or `apply` and the model folder) |
| --- | --- | --- |
| 1 | Identify stakeholders | `python methodology/stakeholder_analysis.py` |
| 2 | Define the system context | `python methodology/context_diagram.py` |
| 3 | Define operational scenarios | `python methodology/operational_scenarios.py` |
| 4 | Define stakeholder needs | `python methodology/stakeholder_analysis.py ... --activity needs` |
| 5 | Benchmark competitive products | `python methodology/competitive_benchmarking.py` |
| 6 | Define system requirements | `python methodology/system_requirements.py` |
| 7 | Decompose the system | `python methodology/system_architecture.py` |
| 8 | Define the interfaces | `python methodology/system_architecture.py ... --activity interfaces` |

```
python methodology/stakeholder_analysis.py check methodology/example
python methodology/stakeholder_analysis.py apply methodology/example
python -m system_explorer methodology/example
```

`check` prints the method, which exit rules are still open, and notes
that do not change the result, such as guiding questions that nobody on
the stakeholder list answers. It does not write files. `apply` writes
the SysML, the activity's view, and its state under `process/`. Exit
code 0 means the activity is done, 2 means it is still open, and 1 means
the register is malformed. `methodology/example` is a small infusion
pump taken through all eight activities. Open that folder with
`system-explorer` and choose the **Stakeholders**, **Context**,
**Competitive benchmark**, **System requirements**, **Decomposition**, or **Interconnections**
view. Drag a box to place it; the next apply keeps that position.
Details are in [FEATURES.md](FEATURES.md) under *Guided activities*.

A need was called a user need until spec 0025. A folder that still has
`user_needs.sysml` opens, and the next apply writes
`stakeholder_needs.sysml` and removes the old file.

## SE assistant (AI chat)

The SE assistant is integrated into the System Explorer viewer as a chat panel. It guides teams through eight activities, from the stakeholders to the interfaces, and generates SysML models.

**How it works:**
- Click the "Chat" button in the toolbar to open the assistant panel
- The panel slides in from the right, showing your conversation history
- When the assistant generates `.sysml` files, they appear in the viewer automatically
- In hosted mode, assistant-created files are committed and pushed to git (just like manual edits)

**Local use:**

Copy [`.env.example`](.env.example) to `.env` (gitignored) and set
`ASSISTANT_BASE_URL`, `ASSISTANT_API_KEY`, and `ASSISTANT_MODEL`. Then run System Explorer normally:

```
system-explorer <folder>
```

The explorer reads `.env` from the current directory or from this repo's
root (editable install). Real environment variables win over the file.
On start it prints `SE assistant enabled: <base url> model <model>`;
then click **Chat** in the toolbar. If the settings are missing, the
panel shows "Assistant unavailable" and the explorer continues to work
normally.

**Hosted mode (Render):**

Add these environment variables to your `system-explorer` service (the main explorer, not a separate service):

```
ASSISTANT_BASE_URL=https://api.openai.com/v1   # or your provider
ASSISTANT_API_KEY=sk-...                        # sync: false in render.yaml
ASSISTANT_MODEL=gpt-4                           # or another model
```

The assistant is then available to everyone who signs in. Files it writes are committed as the signed-in user and pushed to the repo.

**Standalone assistant (optional):**

The standalone `python -m assistant` server is still available for local testing:

```
python -m assistant
```

It runs at http://127.0.0.1:8201/ and uses the same env vars. Standalone deployment to Render is documented in `render-assistant.yaml`, but the integrated assistant (above) is recommended for most users.

Behavior details are in [FEATURES.md](FEATURES.md) under *SE assistant*.

## Troubleshooting

**PDFs download instead of opening in the tab.** The server serves
documentation with `Content-Type: application/pdf` and
`Content-Disposition: inline` (and answers HEAD probes), which is everything
a browser needs to render the PDF in the tab. If your browser downloads a
copy instead, it is a browser setting. In Edge, open
`edge://settings/content/pdfDocuments` and switch **off** "Always download
PDF files"; in Chrome, open `chrome://settings/content/pdf` and choose "Open
PDFs in Chrome". A PDF-reader browser extension (e.g. Adobe Acrobat) taking
over PDF handling can cause the same behavior.

**Large responses hang or arrive truncated.** Antivirus loopback filters
(observed with AVG Web Shield) can intercept `127.0.0.1` HTTP traffic and
nondeterministically swallow the tail of large, fast responses, even from
Python's stock `http.server`. The server therefore sends payloads in paced
~32 KB chunks (`_write_all`), which delivers reliably. If large documentation
files ever hang again, add an antivirus exception for local Python web
servers before debugging the tool.

**The page or a save answers 403.** The local explorer answers only on
`127.0.0.1` or `localhost`, and it refuses a save sent by a page from
another site (FEATURES.md, Server, *Request checks*). If you reach it
through a forwarded port under another host name, start it with that
name allowed, for example
`SYSTEM_EXPLORER_ALLOWED_HOSTS=my-workspace.example.dev`.

**A documentation link answers 404.** Locally the explorer opens a file
inside the model folder, or a file elsewhere that a documentation link
names. The link is saved a moment after you add it, so open it again if
you clicked at once. Hosted, a file inside a password-locked project
opens only after you entered that project's password.

## Development

```
src/system_explorer/
  app.py             parser, local HTTP server, and the system-explorer CLI
  projects.py        workspace projects under projects/
  model_edit.py      small structured .sysml edits (stakeholders, use cases)
  activity_edit.py   writes use-case activities as SysML (diagram and chat)
  request_guard.py   host, origin and body checks for every route
  publish.py         --publish: static view-only Viewer site
  cloud.py           hosted mode (system-explorer-cloud)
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

1. a bullet (or section) in **[FEATURES.md](FEATURES.md)**, and
2. a test in `tests/test_system_explorer.py` proving it works.

## Related tools

Other SysML v2 tools I found useful, and projects close to this one:

- JupyterLab with the OMG SysML v2 kernel (the same conda env as the
  official parser above)
- SysIDE (Sensmetry) VS Code extension
- [spec42](https://github.com/elan8/spec42)
- [PySysML2](https://github.com/DAF-Digital-Transformation-Office/PySysML2)
- [sysmod-sysmlv2-api](https://github.com/Open-MBEE/sysmod-sysmlv2-api), a
  methodology-aware (SYSMOD) API
- [sysmodeler.ai](https://sysmodeler.ai)
