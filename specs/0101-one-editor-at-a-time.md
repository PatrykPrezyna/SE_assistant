# Spec 0101: One editor at a time

**Status:** Implemented
**Date:** 2026-12-12

Requirements: REQ-HOST-023, REQ-HOST-024, REQ-HOST-025.

REQ-HOST-023 is the next free hosted requirement after spec 0100 (the
highest hosted requirement there is REQ-HOST-022).

## Problem

On the hosted explorer, two people can edit the same project at once.
Each save writes its own copy. A push that loses is retried after a
rebase, and the last save of a view wins. There is no shared database
and no CRDT. The service runs as one process.

## Decision

One edit lease per project, kept in the memory of that process. The
first signed-in person to open a real project holds it. Everyone else
sees the project read-only until the lease is free, or until they take
it over. A save also names the model revision it was based on, and a
stale revision is refused.

No CRDT. No database. The lease is not written to disk.

## Behavior

- **Who.** Hosted mode, with a signed-in user (a GitHub login, or a
  guest's `guest:<name>`). The banner shows the display name. Two tabs
  of the same login share the lease. Local `system-explorer`, a folder
  opened with no signed-in user, an example, and the read-only repository
  model are not leased: the page gets `{enforced: false, editing: true}`
  and shows no banner. Anonymous mode has no named person, so it is not
  leased either.
- **Acquire.** `POST /api/projects/lease` with `{"action": "acquire"}`
  takes a free lease, or refreshes the caller's own. The page does this
  when the project has loaded (after the password, and after the name
  prompt). A write to a free lease takes it too, so a client that never
  called acquire still saves when nobody else is editing.
- **Heartbeat.** The page posts `{"action": "heartbeat"}` about every
  12 seconds, and again when the tab becomes visible. A heartbeat does
  not take a free lease. It only refreshes the holder's clock.
  `LEASE_TTL_SECONDS` (default 60) is how long the holder may go without
  a heartbeat. A blank, zero, or non-numeric value keeps the default.
- **Idle.** `LEASE_IDLE_SECONDS` (default 900) is how long the holder
  may go without a change to the model. Heartbeats do not count as a
  change. A save does. Idle wins over a missed heartbeat when both have
  run out.
- **Release.** Leaving the page posts `{"action": "release", "project":
  "<id>"}` with `sendBeacon`. The id is in the body because the project
  cookie may already name the next project. Release drops the lease only
  when the caller holds it. A reader leaving does not drop the editor.
- **Expiry notice.** The next heartbeat of the person who held it
  returns `lost: true` and a short notice, once. The page switches them
  to view only.
- **Others.** A person who does not hold the lease sees a banner,
  `Name is editing — view only`, and the editing controls and the chat
  composer stay disabled. The same read-only gates the overview edit
  already uses apply, plus a `view-only` class on the page. When the
  lease is free, the banner offers **Start editing** without a reload.
  **Take over** asks for confirmation, then takes the lease. The
  previous editor's next heartbeat returns `lost` and the notice
  `Name took over editing.`
- **Password first.** A project locked by `PROJECT_PASSWORD_<ID>`
  answers the lease, and every write, with 403 until this session has
  unlocked it. The lease is acquired after the unlock reloads the page.
- **Writes.** A save, a layout write, a view write, a model edit, an
  activity edit, a stakeholder edit, a context edit, an overview write
  (including a baseline), a rename, Save version, and `POST /api/chat`
  require the lease when a lease applies. Without it the response is
  409 and a sentence that names who is editing. The chat is refused as
  a whole turn, because a turn can write the model. The model is not
  changed.
- **Revision.** The model revision is a short hash of the files under
  the model folder, except `project.json` (who opened the project) and
  `.git`. `GET /api/model` and a successful write return it. A write
  that sends `modelRevision` for an older hash is 409, and the files
  stay as they are. The page does not adopt that newer hash, so a retry
  cannot overwrite. A write that omits `modelRevision` is not checked,
  so an older client still saves. The per-view merge (spec 0065) still
  runs when the request does not carry a model revision.

## Not in scope

- Sharing the lease across processes, or keeping it across a restart.
- Merging two editors' SysML. Take over replaces the holder; it does
  not merge.
- Refusing a chat question that would not have written. The turn is
  refused whole.

## Tests

- `EditLeaseTests.test_the_first_person_acquires_and_a_second_is_told_who`
- `EditLeaseTests.test_heartbeat_keeps_the_lease_and_silence_expires_it`
- `EditLeaseTests.test_an_idle_editor_loses_the_lease_while_the_page_is_open`
- `EditLeaseTests.test_leaving_releases_the_lease_and_a_reader_does_not`
- `EditLeaseTests.test_takeover_moves_the_lease_and_the_editor_hears_on_heartbeat`
- `EditLeaseTests.test_a_write_without_the_lease_is_refused`
- `EditLeaseTests.test_a_stale_model_revision_cannot_overwrite`
- `EditLeaseTests.test_a_password_is_checked_before_the_lease`
- `EditLeaseTests.test_a_guest_name_is_the_name_on_the_lease`
- `EditLeasePageTests.test_a_local_server_does_not_enforce_a_lease`
- `EditLeasePageTests.test_the_page_ships_the_editing_banner`
- `EditLeaseBannerTests.test_the_banner_names_the_editor_and_offers_take_over`

## Limitation

The lease lives in one process. A restart drops it. A second instance
would grant its own. Background-tab timer throttling can look like a
missed heartbeat and drop the lease after `LEASE_TTL_SECONDS`. A save
still in flight as the page closes can take a just-released lease again
until that timeout, because no further heartbeat arrives.
