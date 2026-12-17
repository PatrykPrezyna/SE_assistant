# Spec 0123: The chat and the diagrams keep to the record

**Status:** Implemented
**Date:** 2026-12-17

Requirements: REQ-ACT-013 to REQ-ACT-015, REQ-ASSIST-032 to REQ-ASSIST-037,
REQ-ACTV-043 (changed), REQ-ACTV-045, REQ-VIEW-069 to REQ-VIEW-071,
REQ-HOST-026.

## Problem

A test of a whole project through the chat and the diagrams found 17
defects. Most have one of two causes.

- **The record and the picture differ.** An edit of a scenario in its
  diagram did not record the new status of the activity, so the Overview
  stayed open. The assistant then said that everything was done.
- **An edit was repeated or done another way.** The assistant sent the same
  decision again and the order got a second one. A rename became a new,
  empty element. A reversed interface became two interfaces.

The other defects are in the page: a linked view that was lost, boxes that
overlapped, labels that could not be read, and reply buttons that did not
come back after a reload.

## Decision

### Steps of a use case

1. After each edit of a use case, the explorer runs Define operational
   scenarios again and records its status. Undo puts the status back too.
2. The same edit twice changes nothing. The tool says "No change".
3. A step that already has a next step gets a second one only through a
   decision or a fork. A path back to an earlier step goes through a merge.
   A link out of the end, into the start, or from a step to itself is
   refused.
4. A delete joins the step before to the step after. A decision, merge,
   fork or join that is left with one path goes too.
5. The tool returns the order after the edit, the steps that are not
   connected, and the scenario checks that are still open.
6. A new operation, `disconnect`, removes one arrow. A step with no arrow
   stays on the diagram, so that it can be connected.
7. Start, end and bars have a row of their own.

### The assistant

1. `rename_element` renames an element the way the Edit dialog does.
2. A reply may call an activity done only when the project records it as
   done. Otherwise it goes back to the model once. If it says so again, the
   reply ends with a note that names what is left.
3. A reply that says something was renamed needs a rename in that turn.
4. Only the team defers a need. The tool refuses a need the team did not
   name.
5. `interfaces_apply` takes `reverse`. An interface that is already there the
   other way round is not added. `remove` finds an interface by its two ends
   when its item is written in other words.
6. Each note is shown once, with a count. Text of the tool instructions is
   removed from a reply.
7. Undo takes back what a chat turn wrote. The reply buttons are kept over a
   reload. A turn that changes a finished activity on the side leaves the
   header on the activity that is open.

### The page

1. A link with `?view=` opens that view after the name screen, the password
   screen and the project list too.
2. Auto-arrange moves a box only when it overlaps another, to the nearest
   free place. It says "Nothing overlaps" only when that is true.
3. The Traceability view still leaves out a part that satisfies no
   requirement (spec 0062). It now has a note that names these parts.
4. Lane headers and dialogs show a name in words. The views panel breaks a
   long name between words.
5. A connector label does not say the type again, and labels of two
   connectors do not cover each other.
6. Standard mode hides an attribute with no value and wraps a long one.
7. The local tool answers `/auth/me` with an empty name.

## Not in scope

- An edit of a file outside the explorer records no status. The check tool
  says that the status is not recorded.
- BUG-082: an edit of a use case empties its sub-activities.
- A rename of the system of interest in the chat reloads the page, so Undo
  does not take it back.

## Tests

`StepOrderTests`, `ChatKeepsToTheRecordTests`, `LocalSignInTests`,
`ReportedViewerBugsDomTests`, `ChatReloadDomTests`.
