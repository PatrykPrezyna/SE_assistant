# Changelog

What each version of System Explorer changed, newest first. The numbers
follow [semantic versioning](https://semver.org/). Before 1.0.0 a new minor
number can contain a breaking change; those are marked **Breaking**. Since
0.3.0 every commit raises the third number (a major feature the second) and
adds its section here; see
[docs/development.md](docs/development.md), *Versions*.

## [0.3.8] - 2026-12-18

### Changed

- Hosted tests share one server fixture and one git-sync stub. A hosted
  request still gets the same status, body, and commit record (spec 0134).

## [0.3.7] - 2026-12-18

### Changed

- The Stakeholders view and the Context view share one way to check an
  edit, read the list, take a short text, and write the result. A
  refusal still puts the files back, a new parser warning is still
  refused, a `views/` file is still left out of the answer, and "No
  change." is still the answer when nothing else was written. The
  context edit still looks the new id up by name (spec 0133).

## [0.3.6] - 2026-12-18

### Changed

- The page posts a model edit, a stakeholder edit, and a context edit
  through one helper. The request still carries the model revision, a
  good answer still notes the new revision, and a refusal still uses the
  same sentence. A refused stakeholder or context edit is now reported
  before a project switch, as a refused model edit already was. Saving
  the diagram still adds the revision inside `save()` (spec 0132).

## [0.3.5] - 2026-12-18

### Changed

- A refused edit from the model, the stakeholders, an element, or the
  context uses one error helper. A requirement's text in a snapshot is
  cut with the same rule as other shown text, at 300 characters. The
  tests load the stakeholder script through the shared methodology
  loader. What a person sees is unchanged (spec 0131).

## [0.3.4] - 2026-12-18

### Removed

- Unused code that nothing in the tool called: `packagePathsOf` in the
  viewer, `state_path`, `overview.DECLARED`, `overview.REPORT_NAMES`,
  `traceability.VIEW_ID`, the unused `LINE` color in the progress deck,
  and an unused `os` import in the assistant server. What the page draws
  and what the server answers are unchanged (spec 0130).

## [0.3.3] - 2026-12-18

### Changed

- The activity scripts share one definition of the helpers that each file
  had copied: the check result, a path that stays inside the model folder,
  a doc without a comment delimiter, a saved view position, the top-left of
  a view box, and the supertypes of a definition. Describe the project's
  result keeps code, report, and files. A check report is the same text.

## [0.3.2] - 2026-12-18

### Changed

- `POST /api/model/edit`, `POST /api/stakeholders`, and `POST /api/context`
  share one answer path. Status codes, the fixed error sentences, the
  default commit messages, and a body that is not JSON are unchanged
  (spec 0128).

## [0.3.1] - 2026-12-18

### Changed

- **Save version** in the header sets a baseline. It opens the dialog of
  **Set a baseline**, with the suggested name `Meeting YYYY-MM-DD HH:MM`,
  and no longer asks for a commit message. The reminder after five
  minutes of unnamed changes opens the same dialog.
- On the hosted site a project is autosaved once its changes have been
  uncommitted for `AUTOSAVE_MINUTES` (5), not on a fixed clock. A change
  made a moment ago is no longer committed with the next tick.

## [0.3.0] - 2026-12-17

### Added

- **Help** shows the version of System Explorer at the bottom left.
- A **Use cases** view, written by Define operational scenarios: every use
  case and who takes part in it, with the stakeholders who are in none yet.
- Notes on a stakeholder who is connected to a use case and does nothing in
  it, and on one who interacts with the product and is in no use case.
- **Set baseline** and **Save version** check the model with the official
  SysML v2 parser in the background. The result is beside the warning
  counter; it reads "not checked" when the parser is not installed.
- **n not shown** in the header: how many statements of the model no view
  shows, with a list by file. `--check` prints the same list; its exit code
  does not change.
- A warning for every name that breaks a naming rule, with a name that
  follows it. Nothing is renamed. `--check` now fails on such a name.
- A warning with the standard spelling for each further spelling the
  official parser rejects: an unquoted hyphen in a `verify`, `#derivation`,
  `#refinement` or `#trace` reference, a reserved word as a name, and the
  others in FEATURES.md, *Dialect notes*. `--check` now fails on them.

- A **Life cycle** view, written by Define operational scenarios when the
  team uses the method with the life cycle concepts. One page shows the
  operational concept, the four stages with their scenarios, what each
  person must know, and the constraints on the solution.
- A section **Review** below the table of the System requirements view: the
  analysis, the resolved issues, and who agreed and when.
- `--keep register|model` on every activity script, for a project whose
  register and model disagree.
- The parser reads a named `doc`, a usage with several types, the word
  `specializes`, and connections between inherited parts.
- The assistant can rename an element, turn an interface round, and take one
  arrow out of an activity.
- A note on the Traceability view names the parts that satisfy no
  requirement.
- Undo takes back what a chat turn wrote.

### Changed

- **Breaking:** the `.sysml` files are the only record of the system (spec
  0113). The registers in `process/` (`stakeholders.yaml`, `context.yaml`,
  `life_cycle_concepts.yaml`, `system_requirements.yaml`,
  `architecture.yaml`, `benchmark.yaml`) are gone. The first apply or edit
  in an older project moves them into the model and deletes them. When a
  register and the model disagree, nothing is written until the team says
  which one is right. Commit or copy a project before you open it with this
  version.
- An activity changes the model in place. Comments, order and text written
  by hand stay; a change that would lose such text is refused.
- In the chat, an apply changes only the entries it is given. An entry goes
  only when `remove` names it.
- The life cycle concepts are in `life_cycle.sysml`, and an interface to
  something outside the system is a connection in the model.
- The analysis and the stakeholders' reviews of the requirements are in
  `system_requirements.sysml`, like the resolved issues. Only the open
  issues are in `process/system_requirements_review.yaml`. The first apply
  in an older project moves the analysis and the reviews into the model.
- A rename in the explorer goes to every file, view and review that names
  the element.
- Define operational scenarios starts with the list of uses and who takes
  part in each, before the steps of one use.
- **Add stakeholder** in an activity is a list of the people in the model,
  with **Someone new…** at the end. The chat asks before it adds a person
  who is not in the model.
- A stakeholder on the diagram reads `interacts: yes` or `interacts: no`
  instead of `interacts : Boolean = true`. Expert mode keeps the SysML text.
- A new use case has the system as its `subject`, before the actors, and the
  official parser accepts it. When the model does not say which element the
  system is, the page and the chat ask. An edit of an older use case adds
  the missing subject.
- A use case and a new person get an UpperCamelCase name, whatever was typed.
- A new context names the part of the system after its definition
  (`part heatPump : HeatPump`) instead of `part system`.

### Fixed

- The Review form does not send or copy an empty form. Each reason fits
  one or two sentences. Save, copy, send, and a warning show in the
  dialog, and a draft stays with its project.
- **Set a baseline** suggests `Meeting YYYY-MM-DD HH:MM` (UTC).

- The assistant no longer says it changed the model when no tool wrote.
  A second claim says that nothing was changed, and does not show the
  check. Removing an activity arrow accepts the words of the step
  ("Clean UV lamp" is `CleanUVLamp`).
- The prompt lists each requirement and need id with its name. A context
  direction is from the system.
- Auto-arrange is on the Decomposition view and moves only overlapping
  boxes.
- `?view=overview` opens the Overview. The views panel spells an activity
  in words in Expert mode.
- A reply that was only "Updated the model: …" is one sentence from the
  tool report. A yes-or-no question gets Yes and No, change it when the
  replies line is missing.

- An activity is done only when its exit checks pass. Asking to complete
  an open activity is refused, and the failing checks are named on the
  Overview and on the activity. Every system requirement must be satisfied
  by a subsystem or component. A stakeholder with no category is not
  treated as internal.
- A need is shown once. The same sentence is not stored as both the doc
  and `statement`.
- A new project no longer starts with "A new project. Say what the system
  is…". That sentence does not count as a description, and the Overview
  warns while it remains.
- **Auto-arrange** on the Stakeholders, Context and Competitive benchmark
  views separates overlapping boxes. A new element is placed in free space.
  Saved positions stay until Auto-arrange is clicked.
- A reply that says an element is now in the model, or that an activity is
  done, is kept to what the tool report of that turn actually says.

- The System requirements view stays a table after it is renamed. It was
  drawn as a diagram when the new name had no "requirement" in it.
- On a use-case view, **Connect actor** offers the stakeholders (it listed
  only the context package), and **Add stakeholder** adds to the
  stakeholder list.
- The warnings list opens above the Overview. It was hidden behind it.
- The edit bar of a view and the chat panel no longer cover the warnings list.
- An element with a short id without quotes (`part <L1> lamp : Lamp;`) is
  drawn. It disappeared without a message.
- The lanes of a sub-activity are written as `ref part`. The official parser
  rejects an `actor` there.
- A refused save answers with the reason. On Windows the connection was
  sometimes dropped instead.
- On Windows, a project with its own repository can be saved, baselined and
  renamed again, and a project whose first push failed leaves no checkout
  behind.
- An edit of an activity diagram updates the progress on the Overview. It
  stayed open after the last step was connected.
- The assistant no longer breaks the order of a scenario when it sends an
  edit again, adds a new element instead of a rename, or adds a second
  interface instead of turning one round.
- The assistant does not call an open activity done, and defers only the
  needs the team named.
- The chat shows each note once. The reply buttons come back after a reload.
- A link to a view opens that view after the name screen and the project list
  too.
- **Auto-arrange** finds every overlap and moves only the boxes that overlap.
- The end of an activity is no longer under a step, and a step with no arrow
  is drawn.
- Lane headers, long view names, connector labels and benchmark attributes
  are easier to read.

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
