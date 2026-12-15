# Spec 0020: One place to register an activity

**Status:** Proposed. `assistant/activities.py` is now the list the
assistant builds its tools, opening, and hand-off from. The acceptance
checkboxes below were not ticked, and this documentation pass did not
verify them, so FEAT-040 stays open.
**Date:** 2026-12-01

Depends on spec 0019 (the methodology is a package). Do this before the
next guided activity (FEAT-005: tradespace, risk, verification,
architecture).

## Summary

`ARCHITECTURE.md` says each new row in `product-development.yaml` brings
one tool and the same loop. In the code, a new activity is edited into
eight places:

| Place | What is hard-coded |
| --- | --- |
| `assistant/agent.py` `TOOLS` | the check and apply schemas |
| `assistant/agent.py` `_NOTES` | the short note per tool |
| `assistant/agent.py` `_VIEW_BY_TOOL` | which view to open |
| `assistant/agent.py` `_HANDOFF` | the next activity and its sentence |
| `assistant/agent.py` `opening_text` | the order of the three state files |
| `assistant/agent.py` `system_message` | three state files and about 80 rule lines for all activities at once |
| `assistant/tools.py` `run_tool` | one branch pair per activity, plus a register writer each |
| `system_explorer/app.py` chat route | the three view files to commit |

The agent also learns what a tool did by searching its text report for
`Status: done`, `views/<id>.json`, and `was not written`.

Describe each activity once, and have the tools return a result the
agent can read without searching text.

Requirement: REQ-ASSIST-007 (already partial; this is what lets the
later steps follow "one tool per step").

## The registry

New module `assistant/activities.py`. One entry per activity:

```python
Activity(
    id="context-diagram",
    order=1,
    tool_prefix="context",              # context_check, context_apply
    module=context_diagram,             # execute(), validate_register()
    state_file="process/context_state.yaml",
    register_file="process/context.yaml",
    view_id="context",
    apply_schema={...},                 # JSON schema of the apply arguments
    clean_arguments=_clean_context,     # today's _clean_* helpers
    rules="...",                        # this activity's prompt rules
    done_offer="Context diagram is complete. Next is stakeholder analysis: ...",
)
```

Everything in the table above is then derived from the list:

- `TOOLS`, `_NOTES`, `_VIEW_BY_TOOL`, and `_HANDOFF` are built from it.
  `add_model_element` and `edit_activity` stay as they are.
- `opening_text` walks the list in order: continue the first open
  activity, otherwise offer the first one that has not started.
- `system_message` includes each activity's state, and the rules of the
  current activity and the next one. The other activities contribute one
  line each. The prompt stops growing with every activity.
- `run_tool` finds the activity by tool name. One generic function
  validates, writes the register, and runs `execute`.
- The chat route commits `activity.view_file` for every registered
  activity, in place of the three literal names.

Rename `process/state.yaml` to `process/stakeholders_state.yaml`, so the
three state files are named alike. Read the old name when the new one is
missing, so existing project folders keep working.

## A result the agent can read

`Result` in the methodology scripts gains fields beside `report`:

```python
Result(code, report, files, status="open" | "done" | "refused", view=None)
```

`_focus_and_handoff` reads `status` and `view`. The text report is for
the model and the team only.

## What must not change

- The transcript the team sees for the three existing activities. The
  end-to-end test (`EndToEndFlowTests`, spec 0016) is the guard, with
  the scripted provider it already uses.
- The files each activity writes.
- The tool names the model calls.

## Acceptance criteria

- [ ] A test registers a fourth, fake activity in one place and gets its
      two tools, its opening offer, its handoff, and its view commit,
      with no other edit.
- [ ] `agent.py` has no literal `"Status: done"` and no literal view id.
- [ ] `EndToEndFlowTests` passes unchanged.
- [ ] A project folder that has only `process/state.yaml` still opens on
      stakeholder analysis.
- [ ] `ARCHITECTURE.md` describes the registry under "Implementation plan".
