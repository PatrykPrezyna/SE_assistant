# Spec 0100: Review count, mechanical interfaces, the project link, and readable names

**Status:** Implemented
**Date:** 2026-12-12

Requirements: REQ-VIEW-058, REQ-VIEW-059, REQ-ACTV-037, REQ-HOST-022, REQ-PROJ-015.

These ids are the next free numbers in each group on `main` at
`f40608f`, after specs 0096–0099. REQ-VIEW-056 and REQ-VIEW-057 belong
to specs 0098 and 0099. REQ-ACTV-036 belongs to spec 0097. REQ-PARSE-020
and REQ-PARSE-021 are those specs as well; this spec adds no parse
requirement. REQ-HOST-022 and REQ-PROJ-015 were still free.

## Problem

Four things a reviewer of the thesis hits in the explorer:

1. The review form has six questions (spec 0081). A laptop window
   (about 1366×640) shows about two and a half of them at a time, so a
   tester counted five. The questions themselves are the thesis text.
   Question 6 stays alternative A until the author decides.
2. An interface kind is only material, energy, or signal. A mount, a
   support, or a force has no kind. The assistant also drew one link
   from a frame to every part the frame holds.
3. The address bar gains `?project=` only after the model has loaded
   and a view is chosen. A link copied before that, or from a project
   whose file does not parse, names no project. Creating a project
   already wrote the id into the address before the page reloaded it;
   a cold open of `/` did not.
4. A view shows an element's CamelCase identifier (`MotorCutOffAt25KmH`).
   That is jargon when Expert mode is off.
5. A new project's files are named after the starter package
   `NewProject`: `NewProject.sysml` and `NewProjectContext.sysml`, even
   when the display name is "Review test e-bike". Renaming the project
   must not rename those files. The package name is imported across
   files and stored in view ids, so it stays put too. The display name
   lives in `project.json`.

## Behavior

- **Six questions, counted in the title.** The form's introduction
  starts with "There are six questions." The dialog title shows
  `N of 6 answered` and updates as the reviewer answers. The line
  under the questions stays `N of 6 questions answered.` (spec 0084).
  The six question texts are unchanged. Question 6 is still "Could a
  colleague with less experience than you create a comparable model of
  the same system by following the guided Activities?"
- **A fourth kind, mechanical.** The architecture register, the
  Define the interfaces tool, and the activity step accept `mechanical`
  beside material, energy, and signal. The kind is written into the
  connection's `doc`, so the interconnections view labels the line
  with it (for example `Mounts the motor (mechanical).`). The legend
  stays the legend of arrow styles. The assistant is told not to draw
  one link from a carrier such as a frame to every part it holds: a
  link is for a pair that actually connects, or the frame is named as
  the mounting of the subsystem.
- **The address names the project as soon as the id is known.** After
  the project list returns, and again when a parse error stops the
  load, the page sets `project` on the current query and keeps a
  `view` the link already has. The last step of loading still sets the
  canonical address for the view that is open. **New project** writes
  `?project=<id>` before the page reloads that project.
- **Words in Standard mode.** With Expert mode off, a CamelCase
  identifier is shown as words: `MotorCutOffAt25KmH` reads "Motor cut
  off at 25 km/h". A short acronym stays (`DisplayHMI`, `USBPort`),
  and a unit stays a unit (`km/h`). The first word is capitalized. A
  name that is one word, or that already contains a space, is left as
  written. Expert mode shows the identifier. The same words are used
  on the diagram, in the requirements table, on the detail card, on
  the card's links, and in What changed. The element tree keeps the
  identifier. The edit dialog still writes the identifier. The
  published page still shows the identifier.
- **Stable file and package names.** A new project is `Project.sysml`
  (`package Project`) and `ProjectContext.sysml`
  (`package ProjectContext`), whatever the display name is. The context
  activity still writes `context.sysml` (`package Context`) later; the
  starter is not named `Context.sysml`, so the two files stay distinct
  on a case-insensitive disk. Renaming the project changes `name` in
  `project.json` and, when the project has a system part def, that
  part def (spec 0063). It does not rename the files or the packages.
  A project that already has `NewProject.sysml` and
  `NewProjectContext.sysml` keeps those names and still opens. Nothing
  rewrites an existing project onto the new names.

## Not in scope

- Changing any review question, including question 6.
- A "hide mechanical" switch on a view.
- A new legend row for interface kinds. The kind is already the
  connection's label.
- Writing names with spaces into the SysML text. A quoted name such as
  `part def 'Hub motor'` or `requirement <'REQ-1'> 'Motor cuts off'`
  matches neither declaration and is dropped with no warning
  (BUG-059). The file keeps UpperCamelCase identifiers.
- The published viewer's labels.
