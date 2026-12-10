# Spec 0048: Project overview

**Status:** Implemented
**Date:** 2026-12-08

Requirements: REQ-VIEW-033, REQ-VIEW-034, REQ-LINK-002. It moves
REQ-STK-013 forward (still partial: the model holds no test result) and
prepares FEAT-003 (the CAD connector itself is still open, REQ-LINK-001).

Spec 0050 later moved the list of views and the **Overview** button
into a panel on the left that every page has, and removed the header
view dropdown.

## Problem

A project opened straight onto the view that was open last. Someone
responsible for the product, or a teammate from another discipline, got
a diagram and no answer to the first questions: what is this project,
how far is it, what needs attention, and where are the other models of
the same product (the code, the CAD model)?

## Behavior

### The page

The explorer opens on an **Overview** page. A link that names a view
(`?view=`) still opens that view, so a shared link and a reload keep
their place. The **Overview** button at the left of the header
(`#overviewBtn`, `aria-pressed`) opens and closes the page; picking a
view in the list on the page, or in the header dropdown, closes it and
shows the view. While the page is open the address carries no `view`,
so **Copy link** copies a link to the overview.

The page covers the canvas; the diagram underneath is kept as it is.

The header's view list loses its "view" caption: the Overview button
beside it says what the list is for, and the header stays on one row at
1400 pixels in Expert mode. The list keeps its name for a screen reader
(`aria-label="View"`).

### What it shows

- **Views**, on the left: every view of the project by name, with its
  kind (diagram, activity, traceability). The view that was open last
  is marked.
- **The product**, in the middle: a picture or logo, the project name,
  a short description, and facts (elements, views, model files, when
  the model text last changed). The picture is a file in the project
  folder (PNG, JPEG, GIF or WebP), chosen with the same file browser a
  documentation link uses. Without one, the page shows the project's
  initials.
- **Status tiles**, worked out from the model on every read, with the
  same grouping as the Traceability view (spec 0040):
  stakeholders with a need, needs with a requirement derived from them,
  requirements satisfied by an element, requirements verified, and the
  number of model warnings.
- **Connected models**: one card per discipline-specific model of the
  same product (code, CAD, electronics, simulation). A card shows the
  name, the tool, the discipline, a link that opens the model in its
  tool, and the synchronization state.
- **Needs attention**: the model warnings, and each connected model
  that is behind the model text.

### Connected models

A card's name, tool, discipline, and link are typed by a person (**Add
connected model**, **Edit**, **Remove**). The synchronization state is
never typed: it is what a connector last reported.

- No report yet: *Not synchronized yet*.
- A report: *Connected via MCP* (the reported way), the time of the
  last synchronization, and how many artifacts were exchanged.
- The model text changed after the last report: *Model changed since
  the last synchronization*, and the card is listed under Needs
  attention.

A connector reports with `POST /api/overview`
`{"op": "sync", "id": "<card id>", "via": "MCP", "artifacts": 12}`. The
time is the server's unless the report carries `at` (ISO 8601). A tool
that works on the files may write the same fields into `overview.json`.

When the explorer serves a folder on the same machine (not hosted), the
page adds a card it works out itself: **Model text**, with a link that
opens the project folder in VS Code (`vscode://file/<folder>`). It
reads *Same files*, because the editor and the explorer read the same
`.sysml` files, with the file count and the last change.

A link may be `http(s)://`, an application link such as `vscode://` or
`fusion360://`, or a file in the project folder. `javascript:`, `data:`,
`vbscript:`, `blob:` and `about:` links are refused, by the server and
again by the page.

### Storage

`<folder>/overview.json`, beside `layout.json`:

```json
{
  "version": 1,
  "image": "product.png",
  "summary": "A wearable pump that doses insulin.",
  "connections": [
    {"id": "housing", "name": "Pump housing", "tool": "Fusion 360",
     "discipline": "Mechanical", "url": "https://a360.co/abc",
     "via": "MCP", "lastSync": "2026-12-01T10:00:00Z", "artifacts": 12}
  ]
}
```

`GET /api/overview` returns the file's content, the status counts, the
model-file facts, and (local only) the folder. `POST /api/overview`
takes one operation: `describe` (summary, image), `connect` (add or
change a card; the reported fields are kept), `disconnect`, `sync`.
Each operation changes only its own fields, so a connector's report and
a person's edit do not overwrite each other. A read-only project
refuses the write like any other.

## Out of scope

- The connector itself (FEAT-003): nothing here talks to a CAD tool.
- Uploading a picture through the browser. The picture is a file that
  is already in the project folder. (Spec 0051 later added dropping a
  picture on the card.)
- Test results, baselines, a change feed, and the other ideas noted in
  ROADMAP.md under FEAT-009.
- The published static viewer.

## Tests

- `OverviewDataTests` (server side, no browser): the status counts, the
  operations, the refused links, the API round trip, read-only refusal.
- `OverviewPageTests` (headless Edge): the page opens first, a view
  link skips it, the cards and tiles render, the button and the address.
