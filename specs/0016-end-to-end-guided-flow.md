# Spec 0016: End-to-end guided flow

**Status:** Implemented
**Author:** System
**Date:** 2026-12-01

Depends on specs 0012, 0013, 0014, and 0015. The three guided activities
already exist. This spec is the path from an empty project through them
in order, with the diagram updating as the assistant writes.

## Summary

A person starts with an empty project. The assistant chat walks three
activities, in order:

1. **Context diagram.** People, external systems, and places that
   interact with the system. No needs yet.
2. **Stakeholder analysis.** Who has a stake, and at least one need each.
3. **System requirements.** Shall-statements derived from those needs.

Each confirmed list writes the `.sysml` files, the process state, and a
view. The explorer shows that view without a manual reload. When the
current activity's exit rules are met, the assistant offers the next
one. A worked conversation is
[`docs/examples/e2e-walkthrough.md`](../docs/examples/e2e-walkthrough.md)
for a small greenhouse box, which is not the insulin-pump example.

## User stories

1. **As someone with an empty project**, I want the chat to start on the
   context diagram, including after I switch from a project that was
   already further along.
2. **As someone confirming a list**, I want the matching diagram to
   appear and to update when the model changes, without clicking Reload.
3. **As someone who has finished an activity**, I want the assistant to
   offer the next one in that same conversation.

## Acceptance criteria

1. Creating an empty project and replaying the greenhouse conversation
   through `POST /api/chat` (the model is stubbed) writes, in order:
   - `context.sysml`, `views/context.json`, `process/context.yaml`,
     `process/context_state.yaml`
   - `stakeholders.sysml`, `user_needs.sysml`, `views/stakeholders.json`,
     `process/stakeholders.yaml`, `process/state.yaml`
   - `system_requirements.sysml`, `views/system-requirements.json`,
     `process/system_requirements.yaml`,
     `process/system_requirements_state.yaml`
2. After each apply, `GET /api/model` parses with no warnings and
   contains the new elements and edges, and `GET /api/views/<id>` lists
   those elements. The chat payload's `view` is `context`, then
   `stakeholders`, then `system-requirements`.
3. When an apply reports `Status: done` and the next activity is not
   already done, the assistant reply names that next activity. An apply
   that leaves the activity open does not add that offer.
4. `stakeholder_apply` writes `views/stakeholders.json`: each stakeholder
   and that stakeholder's needs. A name already defined in
   `context.sysml` is shown under the `Context` package. Other view
   files are left unchanged. A saved position is kept.
5. After a chat turn that names a view, the page reloads that view from
   disk and does not write the previous diagram over the file. A change
   that adds no new definition (a new connection, a new membership)
   still shows up.
6. Switching to a project that has no stored transcript loads that
   project's opening message. An empty project therefore starts with
   the context diagram even when the previous project did not.
7. Where a headless browser is available, opening the page on the
   context view after the context turn shows the system and the
   external entities. The test skips when no browser is installed.
   A new context view has no camera, so the explorer fits the circle
   instead of leaving the top entity under the toolbar.

## Out of scope

Tradespace, risk, verification, and architecture. A packaged Example
menu entry for the greenhouse. The quality of an unstubbed model. The
thesis end-to-end medical-device project (FEAT-011) is a different
example.

## Files

- `methodology/product-development.yaml` declares
  `views/stakeholders.json` as an output of stakeholder analysis.
- `methodology/stakeholder_analysis.py` writes that view.
- `src/assistant/agent.py` names the view and appends the next-activity
  offer when the model did not.
- `src/assistant/server.py` returns `view` on the chat payload.
- `src/system_explorer/assistant_panel.js` passes that id to the viewer
  and reloads the opening message per project.
- `src/system_explorer/viewer.html` reloads the named view from disk.
- `src/system_explorer/app.py` commits `views/stakeholders.json` in
  hosted mode, with the other activity views.
- `docs/examples/e2e-walkthrough.md` is the conversation to type.
- `tests/test_system_explorer.py` covers the flow.
