# Spec 0022: One project at a time, and none created unasked

**Status:** Implemented
**Date:** 2026-12-01

Replaces the sign-in rule of spec 0004. Depends on spec 0011 (project
passwords), spec 0015 (a transcript per project), and spec 0017 (the
chat does not read other projects' files).

## The decision

Spec 0004 said: "Each successful GitHub login creates one new project
and opens it." The author's decision on 2026-12-01: that was a mistake.

- The tool does not create a project on its own. A project exists
  because someone made it: with **New project**, or in the repository.
- A person has one project open at a time, and chooses which.
- The assistant thinks in terms of that one project. It does not show a
  suggestion, a name, or a file that comes from another project.

Requirements: REQ-PROJ-001 (reworded), REQ-PROJ-008, REQ-ASSIST-018,
REQ-ASSIST-019.

## Why spec 0004 was wrong

- A hosted session lasts 7 days. Every person added at least one empty
  "New project" a week, each one a commit in the model repo.
- Locally, every start of a workspace created another project folder.
- The project a person was working in moved down the list each time.

## Which project opens

The open project is the `sx_project` cookie, as before. What changed is
what happens without it.

| Situation | Before | Now |
| --- | --- | --- |
| Hosted sign-in | a new project is created, committed, and opened | nothing is created; the cookie the browser already has is kept |
| Hosted request with no project cookie | a new project is created | no project is open; the page shows the project list |
| Local workspace start | a new project is created | the newest project opens; with none, the page shows the list |
| **New project** in the menu or the list | creates one | the same |
| First edit of a packaged example | copies it into a project | the same; that is a person's edit |
| Hosted startup with `projects/peritasai/` missing | creates it | the same; that is the deployment's project (spec 0021) |

A project the session has not unlocked still opens on its password
prompt. Nothing skips a lock.

## The project list on the page

With no project open, the page shows **Open a project** in place of the
diagram: the saved projects (newest first, a lock on a protected one),
the workspace-root model when it has `.sysml` files, **New project**,
and the packaged examples. The tree, the zoom bar, and quick-add are
hidden. Picking an entry opens that project in place.

While that list is shown:

- `GET /api/projects` answers with `current.id` null. It sets no cookie.
- `GET /api/model`, and every write, answer 409 "no project".
- `GET /api/session` says the assistant needs an open project. It
  returns no opening message, no suggestions, and no folder. The chat
  never falls back to the workspace root.

## The assistant and one project

Four things tie the chat to the open project.

1. **The prompt names it.** The system message starts with the project's
   name and one rule: work on this project only; do not bring in a
   system, a stakeholder, a need, a requirement, or a step from any
   other project. The names in the instructions and the tool
   descriptions (Nurse, Patient, Assess Patient) show the form of an
   answer. They are not to be suggested unless they are in this project
   or the team said them.
2. **Suggestions come from this project.** The lines offered under the
   opening message used to be fixed in the page and came from three
   different projects ("Add a nurse to the context", "The gardener
   needs the seedlings…", "…temperature-controlled fluid during a
   procedure"). The server now builds at most three from the open
   project's own state files:

   | State of the open project | First suggestion |
   | --- | --- |
   | nothing started, or the context diagram is open | "Who or what is outside the system?" |
   | stakeholder analysis is open, and a stakeholder has no need | "What does `<that stakeholder>` need?" |
   | system requirements is next or open, and a need is untraced | "Write a system requirement for `<that need id>`" |
   | all three are done | "Review the requirements of `<system>`" |

   A name appears only when it is in that project's state. The page
   keeps three lines that name nothing, for when the server sends none.
   Switching project drops the previous project's lines at once.
3. **Files.** The chat reads the open project's folder. While the root
   model is open it skips `projects/` (spec 0017).
4. **A turn for another project is refused.** The open project is a
   browser cookie, so a second tab can change it. The panel sends the id
   of the project it shows with each message. If that is not the open
   project, the server answers 409 before any tool runs, and the panel
   shows "Reload the page". The check runs before a packaged example is
   copied, so the first chat on an example still works.

The transcript was already kept per project (spec 0015).

## Known limit

Only the chat is guarded against a second tab. A diagram save from a tab
that still shows another project is written to the project that is open
now. That is BUG-028. Fixing it means every request from the page names
its project, including the saves that copy an example mid-request.

## What changed in the code

- `cloud.py`: the sign-in hook that created a project is gone.
- `app.py`: `_bind_model` no longer creates a project; `main()` opens the
  newest one. The session route answers for "no project". The chat
  route checks the project id it was sent.
- `projects.py`: `ProjectLibrary.latest()`.
- `viewer.html`: the project list (`#projectPicker`).
- `assistant/agent.py`: `suggestions()` and the one-project rule.
  `assistant/server.py`: `suggestions` in the session, and
  `no_project_payload()`.
- `assistant_panel.js`: no fixed suggestions from a project; it sends
  `project` with each turn and re-reads the session on a project switch.

## Acceptance criteria

- [x] A sign-in creates no project and adds no commit. With no project
      cookie, no project is open and the page offers the list.
- [x] Signing in again in the same browser opens the same project.
- [x] A project is created only by **New project**, by the first edit
      of an example, or by the deployment's startup list.
- [x] A local workspace start creates no folder. It opens the newest
      project, and a second start changes nothing.
- [x] With no project open, the model, the writes, and the chat are
      refused, and the session leaks no file from the workspace root.
- [x] The prompt names the open project and carries the one-project rule
      before the methodology text.
- [x] Suggestions are built from the open project's state, and name
      nothing from another project. The page has no fixed suggestion
      from a particular project.
- [x] A chat turn sent for a project that is not open is refused with
      409 and runs no tool. A chat on a packaged example still copies it.
- [x] Spec 0004 points here.
