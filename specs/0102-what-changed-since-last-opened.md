# Spec 0102: What changed, in one or two sentences

**Number:** This file and `0102-warn-on-non-standard-dialect.md` both use 0102. They were not renamed, so existing links keep working. This file is the Overview sentence (REQ-VIEW-060). The page shows one sentence; the title says one or two because that sentence can carry a count, a field change, and a connection. The other file is the dialect warning (REQ-PARSE-011), written later (2026-12-14).

**Status:** Implemented
**Date:** 2026-12-12

Requirements: REQ-VIEW-060.

REQ-VIEW-060 stayed free after spec 0101 (the edit lease, REQ-HOST-023
to REQ-HOST-025). This spec adds no activity, parse, host, or project
requirement. Spec 0101 is the edit lease; this file was renumbered when
that spec landed on main.

## Problem

The Overview already lists what was added, changed, and removed since
the last visit or a baseline (specs 0049, 0070, and 0099). A reader who
does not know SysML still has to scan that list to learn what moved.
FEAT-001 asks for a short briefing of what changed since this person
last opened the project.

## How "last opened" is remembered

There was no per-person marker. **Since my last visit** is one snapshot
in this browser, `localStorage` key `sx-seen:<project id>` (spec 0049).
A visit ends after 30 minutes away. The `people` list in `project.json`
records a name and a time when a project link asks who is opening it
(spec 0080). It does not record what the model looked like.

The marker does not write the project. The edit lease (spec 0101)
refuses a write, including a baseline, from someone who does not hold
it. `GET /api/overview` is not a write, so a view-only reader still
receives the snapshot and the sentence is built in the browser. While
the view-only banner is showing, the Overview starts below that banner
so the sentence is not covered. The key:

- When the open project records people (a workspace project; an example
  and a single-model folder do not) and this browser has a name
  (`sx-person-name`, the name from the link screen), the snapshot is
  stored at `sx-seen:<project id>:<name>`. The name is trimmed, lower
  case, and at most 80 characters. Two people on the same browser each
  keep their own last open.
- Otherwise the key stays `sx-seen:<project id>`, as before.

The snapshot still lives in this browser. It does not follow a person
to another computer. The summary uses that same snapshot, or the
baseline the list is already comparing with. It does not diff again.

The first open under a new key has nothing earlier, so the list keeps
the first-visit sentence and the summary is hidden. The next open after
30 minutes away is the first one with a summary.

## The sentence

Above the list, one sentence, `#ovChangeBrief`:

- Last open: "Since you last opened the project on 10 Dec, …"
- A baseline: "Since the baseline Kickoff on 10 Dec, …"
- The day is UTC, `10 Dec`, and includes the year when it is not the
  current year. No day when the time cannot be read.

The words come from the diff the list already shows (`change_brief` in
`overview.py`, `changeBrief` in `viewer.html`):

- How many were added, and how many were removed, in plain kinds
  ("2 requirements", "a part"). At most two kinds, then "N other
  elements". Requirements, then parts, then the rest.
- One field change, the most important: a short id's verification
  ("REQ-3's verification changed"), else its success criterion, its
  text, or that it was renamed. A short id is shown as the id.
- One new connection: "Torque sensor gained a connection to Frame."
  A connection that was lost is not this clause.

That is at most two of the count or field clauses, then the connection
after a semicolon. Removals are named when there is still room (no
field change, or nothing was added). When something changed and none of
those clauses apply, the sentence says "1 element was edited" (or "N
elements were edited").

Names that are not a short id are the words the open mode already uses
(spec 0100): Standard mode says "Torque sensor", Expert mode says
`TorqueSensor`.

Nothing changed: the sentence stays, and says so. "Nothing has changed
since you last opened the project on 10 Dec." It is not hidden.

A first visit hides the sentence. The list still says this is the first
visit from this browser.

The assistant is not asked to rephrase the sentence. The template is
the summary, so the overview stays instant, works with no model
configured, and cannot drift from the list.

View membership and an arbitrary git commit are not in the sentence.
The list's references are still the last open and a baseline.

## Tests

- `OverviewProgressTests.test_the_change_brief_is_one_sentence`
- `OverviewProgressPageTests.test_the_sentence_matches_and_uses_the_open_modes_names`
- `OverviewProgressPageTests.test_sections_render_for_a_new_project` (the summary stays hidden on a first visit)
- `EditLeaseTests.test_a_view_only_reader_can_read_the_overview`
- `EditLeaseBannerTests.test_the_overview_starts_below_the_view_only_banner`
