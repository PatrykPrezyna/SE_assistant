# Spec 0049: Progress on the overview

**Status:** Implemented
**Date:** 2026-12-09
**Updated:** 2026-12-18 (spec 0125). The name field starts as
`Meeting YYYY-MM-DD HH:MM` in UTC.

Requirements: REQ-VIEW-035, REQ-VIEW-036, REQ-VIEW-037, REQ-LINK-003.
It builds on spec 0048 (the Overview page) and takes four of the ideas
that spec left open.

## Problem

The Overview page said where the project stands. It did not say where
the method stands, what moved since the reader last looked, what each
connected model exchanged over time, or give anything to take into a
meeting.

## Behavior

### Method progress

A section lists the guided activities in their order, each **Done**,
**In progress** (with how many of its exit rules are met), **Next**, or
**Not started**. The first activity that is not done carries **Continue
in Chat**, which opens the chat; the assistant's first message already
continues or offers that activity. An activity that fills a view opens
that view when its name is clicked.

The states are read from the activity state files under `process/`.
Nothing is written. Where the assistant package is not installed the
section is not shown.

### What changed

A section lists the elements added (`+`), changed (`~`) and removed
(`−`) since a reference, with the counts that moved ("Needs with a
requirement: 4 of 5 (was 0 of 5)"). An element counts as changed when
its parsed content changed or a link that leaves it was added or
removed. The list shows twelve rows and then "and N more". (Spec 0070 makes
"and N more" open the whole list and adds context to each row.)

The reference is chosen in a list:

- **Since my last visit** (the default). The browser keeps, per
  project, what the model looked like at the end of the visit before
  this one (`localStorage`, `sx-seen:<project id>`). A visit ends when
  the page has been away for 30 minutes, so a reload does not empty the
  list. The reader's own edits count. The first visit from a browser
  has nothing to compare with and says so.
- **Since <baseline>**. A baseline is the state of the model at a
  meeting or a review, kept for everyone. **Set a baseline** asks for a
  name. The field starts as `Meeting YYYY-MM-DD HH:MM` in UTC (spec
  0125). It writes `<folder>/baselines/<date>-<time>-<name>.json` (the
  name, the time, the status counts, and a fingerprint of every
  element). A project keeps at most 60. The page does not delete one;
  removing the file does.

### A connected model's history

Every report a connector makes (spec 0048, `op: sync`) is kept, not
only the last one. A report may carry a `message` saying what was
exchanged. A card shows **History · N reports**; opened, it lists the
reports newest first the way a commit log reads: a seven-character id,
the message (or "Synchronized"), and how, how many artifacts, and when.

The log holds the newest 50 reports of each model. The card's state is
what its newest report said, so a late report of an earlier
synchronization joins the log without changing the state. A file from
before the log existed reads as one report.

### Progress report

**Progress report (PowerPoint)** downloads a six-slide deck: the title,
the trace counts now and at the baseline, what changed in the model,
method progress, the connected models with their reports in the period,
and what needs attention. It compares with the baseline chosen in the
list, or the newest one. With no baseline the button reads **Status
report (PowerPoint)** and the deck tells the state without a
comparison.

`GET /api/overview/report.pptx?since=<baseline id>` builds the file on
each request. It is written with the standard library (a `.pptx` is a
zip of XML parts), so the explorer keeps no dependency.

A meeting is a baseline: set one at the meeting, and the next report
tells the progress since then.

### API

`GET /api/overview` adds `snapshot`, `baselines`, `changes` (against
`?since=<baseline id>`, or the newest), and `method`. `POST
/api/overview` adds `{"op": "baseline", "name": …}`, and `sync` takes
`message`.

## Out of scope

- Deleting or renaming a baseline from the page.
- A last visit that follows a person across browsers.
- Choosing the slides, a company template, or pictures of the diagrams
  in the deck.
- Asking the assistant a prepared question from the method list.

## Tests

- `OverviewProgressTests` (server side): the log, the snapshot and its
  comparison, baselines, method progress, the deck, the API.
- `OverviewProgressPageTests` (headless Edge): the comparison and the
  visit record in the page, the rows, and the sections in the DOM.
