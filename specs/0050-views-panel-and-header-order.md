# Spec 0050: Views panel and header order

**Status:** Implemented
**Date:** 2026-12-08

Requirements: REQ-VIEW-038, REQ-VIEW-039. It rewords REQ-VIEW-003 and
REQ-VIEW-033.
It builds on spec 0048 (the Overview page) and replaces two things that
spec put in the header: the **Overview** button and the "Overview" entry
of the view dropdown.

## Problem

The list of views was on the left of the Overview page only. With a view
open the list was gone, and the way to another view was a dropdown in
the header. The same list had two forms in two places, and the reader
lost the list the moment a view opened.

The header mixed its controls: the project and its history sat on the
right next to **Chat** and **Expert**, the view controls on the left.

## Behavior

### The panel on the left

A panel on the left edge of the page is there whenever a project is
open, on the Overview page and with any view open. It holds:

- **Overview**, which opens the Overview page. It is marked while the
  page is open. Clicking it on the page does nothing: a view is how one
  leaves the page.
- **Views**, the views of the project in the order of the folder, each
  with its kind (Diagram, Activity, Traceability). The open view is marked
  (`aria-current="page"`). On the Overview page no view is open, so none
  is marked that way; the view that was open last keeps a quiet mark.

Clicking a view opens it, as the dropdown did: an unsaved layout is
saved first, and the address follows.

The canvas and everything on it (the element tree, the legend, the bars
of the guided views, the quick-add box, the warnings, the empty-view
hint) start to the right of the panel. The Overview page fills the same
space.

The panel is not shown where no project is open (the project list) or
where the page is locked.

### On a phone

At 760 px and narrower the panel would take the canvas. It is closed
there, and a button at the left end of the header (☰, "Overview and
views") slides it in over the page. Choosing an entry or pressing Escape
closes it.

### The view dropdown

The header dropdown is removed. The panel is the one list of views.

### Header order

The header reads, from the left: the project name, **Projects**,
**Example**, **Copy link**, undo, redo, the save status, and in Expert
mode **Tree**, **+**, **Save**, **Revert**, **Display** and **More**.
The warnings button follows them when there are warnings.

**Chat** and **Expert** are alone on the right.

## Not changed

- Which views exist, how one is created, renamed or deleted (**+** and
  **More**, Expert mode).
- The Overview page's own content (specs 0048 and 0049).
- Links: `?view=` opens that view; no `view` opens the Overview page.
- The published read-only viewer (`publish_viewer.html`) keeps its own
  header.

## Verification

`ViewsPanelTests` in `tests/test_system_explorer.py`:

- the panel lists the views with a view open and marks the open one;
- on the Overview page it marks Overview and no view as current;
- the page has no view dropdown;
- the header puts Chat and Expert after the spacer and everything else
  before it;
- the phone button is in the header and the panel's entries are buttons.
