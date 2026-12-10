# Spec 0063: The project is its system

**Status:** Implemented
**Date:** 2026-12-09

Requirements: REQ-PROJ-002 (changed), REQ-PROJ-010, REQ-PROJ-011, REQ-PROJ-012.

## Problem

A new project was a display name in `project.json` and an empty package
`NewProject`. The system of interest appeared later, under whatever name
the first activity chose (`DayCareVacuumCleaner` in a project called
"Vaccum Cleaner"), defined in a generated file. The overview's
description was separate text in `overview.json`, not part of the model.
The team wants one thing: the project's name is the system's SysML name,
and the description is the doc of that part def. Changing either, in the
popup, through a rename, or in the chat, changes the SysML.

## Behavior

- **New project.** The display name becomes a SysML name: its words,
  each capitalized, joined ("Vaccum Cleaner" -> `VaccumCleaner`). A name
  that starts with a digit gets `System` in front; a name that is empty
  as SysML is `SystemOfInterest`. A name a package or an activity's own
  defs already uses (`NewProject`, `Context`, `Stakeholders`,
  `OperationalContext`, and the like) gets `System` after it, so the
  default "New project" is `NewProjectSystem`. `NewProject.sysml` holds
  `part def <Name> { }`, and `project.json` records `"system": "<Name>"`.
- **Description.** The overview shows the doc of that part def as the
  description, and the facts line starts with `system <Name>`. **Add a
  description** / **Edit description** writes `doc /* … */` into the
  part def in the project's own file; an empty text removes the doc.
  The text is at most 400 characters on one line and cannot contain
  `/*` or `*/`. Nothing is written to `overview.json`. There is no AI
  button in the popup: the person types the description.
- **Rename.** Renaming the project renames the part def. Every `.sysml`
  file of the project changes its identifiers: the def, the usage the
  generators derive from it (`vaccumCleaner`), and the architecture def
  (`VaccumCleanerArchitecture`). Text in docs and comments is left as it
  is. The registers change their `system:` lines; the views and
  `layout.json` change the ids that name it. If the new SysML name is
  already used in the model, the rename gets `System` after it; a name
  that still clashes is refused and nothing is written. The page reloads
  after such a rename, because view ids changed. In hosted mode the
  renamed files are committed with `project.json`.
- **Activities.** The stakeholder, context, and architecture activities
  reuse the part def from the project's file and import its package;
  they no longer define a second system. Registers default `system` to
  the project's system. An apply that names another system is refused
  and points at `edit_system`.
- **Chat.** The assistant is told the system's name and that its doc is
  the description. A new tool, `edit_system {name?, description?}`,
  renames the system (and with it the project, as words: `RoboVac` ->
  "Robo Vac") and/or sets its doc, through the same code as the popup
  and the rename. After the chat renames the system, the page reloads.
- **Older projects.** A project without `system` in `project.json` (a
  copied example, a project made before this spec) keeps its behavior:
  rename changes only the display name, and the description stays in
  `overview.json`. So does a project whose system part def is no longer
  in the model.

## Tests

- `ProjectSystemTests.test_the_name_becomes_a_sysml_name`
- `ProjectSystemTests.test_the_description_is_the_doc_in_the_project_file`
- `ProjectSystemTests.test_rename_changes_identifiers_and_ids_not_prose`
- `ProjectSystemTests.test_a_copied_example_keeps_its_model_on_rename`
- `ProjectSystemTests.test_the_overview_reads_and_writes_the_system_doc`
- `ProjectSystemTests.test_the_chat_edits_the_system_and_keeps_to_it`
- `ProjectLibraryTests.test_empty_project_is_a_package_and_a_context_file`,
  `ProjectLibraryTests.test_create_stores_a_display_name_and_refuses_a_blank_one`,
  `ProjectServerTests.test_new_project_uses_the_posted_name`,
  `ProjectServerTests.test_rename_persists_and_rejects_a_bad_name`,
  `ProjectCloudTests.test_named_create_and_rename_are_committed`,
  `EndToEndFlowTests.test_empty_project_walks_the_eight_activities`
  (updated)
