# System Explorer

A lightweight tool for building and exploring **SysML v2** system models in
your browser. Point it at a folder of `.sysml` files and you get diagrams you
can arrange by hand, a built-in check of the model, and an optional AI
assistant that helps you write it.

Everything stays plain text in your folder: the model is `.sysml`, and each
diagram (a **View**) is a small JSON file next to it. You can keep the model
and its diagrams in git together.

![The System Explorer user interface, with each part numbered](src/system_explorer/user-interface.png)

<details>
<summary>What each numbered part does</summary>

| # | Part | What it does |
|---|------|--------------|
| 1 | Project name | Click to rename the project. |
| 2 | Projects | Open another project or one of the examples. |
| 3 | Undo / Redo | Undo and redo edits (Ctrl+Z, Ctrl+Shift+Z). |
| 4 | Review | Answer the review questions and send them by e-mail. |
| 5 | Help | What each function does, how to share a view, and the keyboard shortcuts. |
| 6 | Chat | Open or close the SE Assistant (15). |
| 7 | Expert | Switch to Expert mode, which adds the element tree, Save and Revert, Display and More. |
| 8 | Overview | The project page: the guided activities, what needs attention, recent changes and connected models. |
| 9 | Views | Every View of the project. Click one to open it. |
| 10 | Edit bar | Adds elements for this kind of View. In a use-case View: stakeholders, use cases and actors. |
| 11 | Diagram canvas | Drag elements to place them, right-click for actions, drag the background to pan, scroll to zoom. |
| 12 | Zoom controls | Zoom in and out, 100 %, **Fit** the whole diagram. |
| 13 | Legend | What the line styles in this View mean. |
| 14 | Detail sheet | The selected element: its description and related requirements. **Edit** changes its name and description. |
| 15 | SE Assistant | A chat that asks questions, then edits the model. The line at its top says which guided activity you are in, or that it is a free conversation. |

Saving is automatic. The header shows **Changes not saved** only when a
save failed.

The picture shows Standard mode, the mode the page always opens in.

</details>

## Get started in 3 steps

You need **Python 3.9 or newer**. Nothing else: the tool has no other
dependencies.

**1. Install**

```
pip install "git+https://github.com/PatrykPrezyna/SE_assistant.git"
```

**2. Start a project.** Start the explorer on an empty folder:

```
mkdir my-models
system-explorer my-models
```

Your browser opens at `http://127.0.0.1:8199/`. Click **Projects**, then
**New project**, and give it a name.

**3. Open your own model.** Point the explorer at any folder with `.sysml`
files:

```
system-explorer path/to/my-model
```

Every `.sysml` file directly in that folder is read as one model
(subfolders are ignored). Stop the explorer with **Ctrl+C** in the terminal.

## Working with the explorer

- **Pick a View** in the list on the left. Each View is one diagram of the
  model, such as the context, the needs, or the use cases.
- **Drag boxes** to arrange the diagram. Your layout is saved on its own,
  to `views/<view>.json` in the model folder.
- **Click an element** to read its description and see what it is linked
  to. **Right-click** for more actions.
- **Add things** with the bar at the top of the canvas, or ask the
  **Chat** assistant to do it for you (see [Optional extras](#optional-extras)).
- **Share a view**: open it, then copy the address from the browser.
- **Help**, in the header, explains each function.
- Need more control? Press **Expert** for the element tree, display
  options, and view management.

## Command line at a glance

| Command | What it does |
|---|---|
| `system-explorer <folder>` | Open the model in your browser. |
| `system-explorer <folder> --port 8300` | Use another port (default 8199). |
| `system-explorer <folder> --no-open` | Start without opening the browser. |
| `system-explorer <folder> --workspace` | Treat the folder as a workspace with several projects under `projects/`. |
| `system-explorer <folder> --check` | Check the model and list any problems. Exits nonzero if there are problems, so it works in CI. |
| `system-explorer --version` | Print the installed version. |

To update the tool later, run the install command again with `--upgrade`.

## Optional extras

| I want to… | Read |
|---|---|
| Use the AI assistant (Chat) | [docs/assistant.md](docs/assistant.md) |
| Run it online for my team, with GitHub sign-in | [docs/hosting.md](docs/hosting.md) |

On the hosted site, a **new project is its own private GitHub repository**,
named from the project's display name (`se-project-electric-bike`). The
model lives in that repository's `model/` folder; docs and software beside
it are left alone. The site starts with no project and offers **New
project**. A folder already under `projects/` stays where it is. The token
permissions, the environment variables, and how to move an existing
project are in [docs/hosting.md](docs/hosting.md).
| Check the model with the official SysML v2 parser | [docs/validation.md](docs/validation.md) |
| Follow the guided systems-engineering activities | [docs/guided-activities.md](docs/guided-activities.md) |
| Fix a problem | [docs/troubleshooting.md](docs/troubleshooting.md) |

A bigger example model to explore is
[CoolSpine](https://github.com/PatrykPrezyna/cool-spine-model):

```
git clone https://github.com/PatrykPrezyna/cool-spine-model.git
system-explorer cool-spine-model
```

## Learn more

- [FEATURES.md](FEATURES.md): everything the tool reads, draws, checks and serves
- [NOTATION.md](NOTATION.md): how the diagrams draw SysML, and where they simplify it
- [VISION.md](VISION.md): who the tool is for
- [ARCHITECTURE.md](ARCHITECTURE.md): design direction
- [ROADMAP.md](ROADMAP.md) and [KNOWN_BUGS.md](KNOWN_BUGS.md): what is planned and what is broken
- [CHANGELOG.md](CHANGELOG.md): what each version changed

### Contributing

Set up a development copy with `pip install -e .` and run the tests with
`python tests/test_system_explorer.py -v`. The code layout and test notes
are in [docs/development.md](docs/development.md). Rules for changes
(specs, requirements, tests) are in [AGENTS.md](AGENTS.md); requirements
are in [REQUIREMENTS.md](REQUIREMENTS.md) and specs in [specs/](specs/).

### License

SE Assistant, including System Explorer, will be released under the
[GNU Affero General Public License 3.0](https://www.gnu.org/licenses/agpl-3.0.html)
(AGPL-3.0). **The license is not in effect yet:** it applies from the
release that adds a `LICENSE` file to this repository.

In short, once it applies:

- You may use, change and share the tool, also commercially.
- If you pass on a changed version, or let others use one over a network,
  you must offer them its source code under the same license.
- The license is not meant to cover the models you create with the tool.

### About

System Explorer is the implementation for my master's research on making
systems engineering practical for small and mid-size teams: how MBSE can
improve product development when resources are tight.
Thesis: https://www.overleaf.com/project/6920a69cf448138c4e3fd087.

It was built as an alternative to auto-layout-only viewers (the SysML v2
pilot Jupyter implementation, SysIDE) and heavyweight commercial modelers
(Cameo/MagicDraw). Other SysML v2 tools worth a look:

- JupyterLab with the OMG SysML v2 kernel (setup in [docs/validation.md](docs/validation.md))
- SysIDE (Sensmetry) VS Code extension
- [spec42](https://github.com/elan8/spec42)
- [PySysML2](https://github.com/DAF-Digital-Transformation-Office/PySysML2)
- [sysmod-sysmlv2-api](https://github.com/Open-MBEE/sysmod-sysmlv2-api), a
  methodology-aware (SYSMOD) API
- [sysmodeler.ai](https://sysmodeler.ai)

system-explorer C:\sources\SE_assistant --workspace