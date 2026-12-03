# Spec 0023: The chat and quick-add add elements the same way

**Status:** Proposed
**Date:** 2026-12-01

Fixes BUG-027. Depends on spec 0003 (quick-add) and spec 0001 (the chat).

## Summary

Two pieces of code add a stakeholder or a use case to the model:

| | Quick-add (`system_explorer/model_edit.py`) | Chat (`assistant/tools.py` `_add_model_element`) |
| --- | --- | --- |
| Stakeholder goes to | the `*Context.sysml` file, or `SystemContext.sysml` | the same |
| Use case goes to | the use-case file, or `UseCases.sysml` | `ModelElements.sysml` |
| Name | "the nurse" becomes `TheNurse` | refused unless already UpperCamelCase |
| Insert point | inside the named package | before the last `}` in the file |
| Parser check | rolls back a write that adds warnings | none |
| Undo | returns before and after text | none |

The chat tool also describes its `name` argument with the example
`REQ-123`, which its own check refuses.

The chat should call the quick-add functions. One route, one set of
rules, and the chat gets the parser check.

Requirement: REQ-ASSIST-017. REQ-ASSIST-003 and REQ-VIEW-011 keep their
tests.

## What changes in the code

- `assistant/tools.py` `_add_model_element` calls
  `model_edit.add_stakeholder` or `model_edit.add_use_case` and turns
  the result into the text the model reads. The file picking, the
  regular expressions, and `_doc_body` in `tools.py` go.
- `model_edit.py` gains `add_part` and `add_requirement` only if the
  chat needs them. Today the tool offers `part` and `requirement` as
  element types. Check the transcripts and tests first: if nobody uses
  them, remove both from the tool's `enum` instead of adding two writers.
- The tool description drops `REQ-123`. A requirement name is
  UpperCamelCase, and its id is the short name (`<'REQ-123'>`). If
  `add_requirement` is kept, it takes `id` and `name` separately.
- The tool result includes the element id, so the panel can add the new
  element to the open view the way quick-add does.

## What must not change

- `EmbeddedAssistantTests.test_chat_round_trip_adds_nurse_part_def`: a
  nurse added by chat is a `part def` in the context file, with the
  description as a doc comment.
- The doc-comment formatting that `_doc_body` fixed (no double period).
  Move that test to `model_edit` if its formatting differs.

## Acceptance criteria

- [ ] A use case added by chat and one added by quick-add land in the
      same file, in the same shape.
- [ ] A chat add that would introduce a parser warning is rolled back,
      and the model is told why.
- [ ] `assistant/tools.py` writes no `.sysml` text of its own.
- [ ] The tool schema has no example name that the tool refuses.
- [ ] `KNOWN_BUGS.md` moves BUG-027 to Fixed.
