# Spec 0006: Direct editing on the activity diagram

**Status:** Implemented
**Author:** System
**Date:** 2026-11-28

**Superseded in part:** spec 0031 removes item flows (`flow`, the dashed arrow, the Item flow button, `add-flow`). Its rules win where this spec says otherwise.

Spec 0002 is the swimlane activity diagram. Spec 0003 is undo and the
save-status word. Spec 0005 (open in parallel) is project naming. This
spec does not change the activity toolbar, the project menu, or how a
view is saved.

## Summary

During a stakeholder interview the activity diagram has to be editable
by pointing at it. With Edit on, clicking a step renames it, dragging
it sideways changes who does it, dragging it up or down changes where
it sits in the flow, and clicking an arrow inserts a step or a
decision. The activity bar (Add stakeholder, New activity, Rename,
Delete, Connect, Decision, Fork, Item flow) stays as it is.

Every edit is `POST /api/activity`, the same call the bar already
makes. The file is written locally and, in hosted mode, committed as
the signed-in user. One gesture is one undo step (Ctrl+Z, Ctrl+Shift+Z,
or the toolbar buttons). Undo restores the `.sysml` text through the
existing `restore_files` action.

## User stories

1. **As a facilitator**, I want to click a step and type a new name, so
   a correction during the interview does not go through a dialog.
2. **As a facilitator**, I want to drag a step into another person's
   lane, so "the nurse does that" updates who performs it without
   redrawing the arrows.
3. **As a facilitator**, I want to drag a step up or down, so the order
   of the story matches what was just said.
4. **As a facilitator**, I want to click an arrow and insert a step or
   a decision there, so a missing moment lands between the two steps
   that were already connected.

## Acceptance criteria

- [x] Clicking an action opens an inline field on the node. Enter
      commits, Esc cancels. The checks are the ones **Rename** already
      uses: an empty name is ignored, and a name that is already a step
      or a control node is refused. Successions, item flows, and
      `perform` lines all use the new name.
- [x] Dragging an action horizontally into another lane moves its
      `perform 'Step';` into that actor. Successions are not rewritten.
      The old lane stays, including when it has no steps left. A ghost
      follows the pointer and the target lane is highlighted.
- [x] Dragging an action vertically reorders it in the control flow, as
      defined under Reorder below. An insertion line shows the arrow it
      will join.
- [x] A reorder that would break a decision or a fork is refused with
      "That move would break the branch structure." The file is unchanged.
- [x] Clicking a succession arrow (not an item flow) opens a popover
      with **Insert activity** and **Insert decision**. The arrow has a
      wide hit area and turns blue while the pointer is over it.
- [x] Insert activity asks for a name inline and splices the new action
      between the arrow's ends. The lane is the source step's lane, or
      the target step's lane when the source is not an action. A guard
      on that arrow stays on the first hop.
- [x] Insert decision splices a `decide` with a yes guard and an else,
      two actions named Yes and No, and a `merge` back to the original
      target. That is the same shape the Decision tool writes. A guarded
      arrow is refused.
- [x] The written text is standard SysML v2 for this tool: no `activity`
      keyword, actions owned by the use case, `perform` inside actor
      usages, `first`/`then` successions, `decide`/`merge` with
      `if`/`else`. `system-explorer --check` reports no warnings.
- [x] Each of rename, lane move, reorder, insert activity, and insert
      decision is undone by one Undo, including in hosted mode, because
      both the edit and the undo go through the existing save path.

## Reorder

The flow is the `first … then …` chain. A vertical drop chooses one
existing succession arrow (the one whose midpoint is nearest the
pointer). The step is spliced out of its old place and inserted on
that arrow:

- old predecessor `then` old successor
- new predecessor `then` step `then` new successor

Dropping the step on an arrow that already touches it does nothing.

A step can be moved only when it has exactly one incoming succession
and one outgoing succession, both unguarded. It cannot be moved when
it sits inside a decision or a fork. An arrow cannot be the drop
target when it sits inside one of those regions. Inside means: walk
from each `decide` until the matching `merge` (a nested decision
counts), and from each `fork` until the matching `join`. Every step
reached, and every arrow on that walk including the arrow into the
merge or join, is inside. A step on the main line before a decision,
or after the merge, can move to another main-line arrow, including
across the decision, and the decision's own arrows stay as they were.

Refusing is how a branch stays valid. Splicing a step off a guarded
arrow, or off the arrow into a merge or a join, would drop the guard
or leave the bar with the wrong number of paths.

## Design

### Gestures

Edit has to be on. These gestures are not a second activity bar; the
bar's buttons are unchanged.

- A movement of a few pixels is still a click, and opens the rename
  field. A larger movement is a drag. The axis with the greater
  distance wins: horizontal is a lane change, vertical is a reorder.
- The real node stays where the layout put it. A faded copy (the ghost)
  follows the pointer. On a lane change the column under the pointer is
  outlined. On a reorder a blue line is drawn across the gap. Releasing
  the pointer sends one `POST /api/activity` and the diagram reloads.
- The succession popover is two buttons. Insert activity then shows the
  same inline field the lane click uses. Insert decision does not ask;
  Yes, No, and the guard `yes` are the defaults, and either step can be
  renamed with a click afterwards.
- Control nodes (start, done, diamonds, bars) are not renamed or
  reordered by these gestures.

### SysML v2

Written with the same renderer as the activity bar:

- Rename replaces the action name, every `first`/`then` end that used
  it, every `perform`, and every item `flow` end.
- Lane move only changes which actor usage contains `perform`.
- Reorder only rewrites unguarded `first`/`then` lines.
- Insert activity adds `action 'Name';`, `perform 'Name';` in the
  lane, and replaces one succession with two.
- Insert decision adds `decide`, `merge`, `attribute yes : Boolean;`,
  `if yes then Yes;`, `else No;`, and the successions that rejoin at
  the original target.

### Save and undo

`op` is `rename`, `move-lane`, `reorder`, `insert-action`, or
`insert-decision`. The handler is the existing `/api/activity` route,
so hosted mode commits through `_saved` like any other activity edit.
The response includes the before/after text. The viewer pushes one
history entry. Undo posts `restore_files`, which is spec 0003.

## Non-goals

- No change to the activity bar's labels, order, or dialogs.
- No change to project naming, the Projects menu, or quick-add.
- Item-flow arrows are not insertion points.
- Reorder does not try to repair a branch. It refuses.
- The published phone viewer is unchanged.

## Risks

- A diagram whose arrows were added with Connect, so a step has two
  outgoing successions, cannot be reordered. The refusal is the safe
  outcome; Delete and the bar are still available.
- Undo history is still per browser tab. A reload clears it. The last
  save remains in the file and, when hosted, in git.
