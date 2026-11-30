# Spec 0015: Keep the chat, and do not lose edits

**Status:** Implemented
**Date:** 2026-11-30

Depends on spec 0001 (the embedded assistant) and on hosted mode
(`cloud.py`). Specs 0011–0014 are not this change.

## Summary

Two reports from people using the explorer, locally and on Render:

1. Reloading the page forgets the conversation with the assistant.
2. Closing or reloading the page can drop diagram edits, and a Render
   restart can drop a commit that has not been pushed yet.

The chat is stored in the browser. Edits that only marked the page dirty
are written on their own. A hosted shutdown pushes a commit that is still
waiting. Pan, zoom, and fit are not a commit on every move.

Requirements: REQ-ASSIST-012, REQ-ASSIST-013, REQ-VIEW-014, REQ-HOST-009.

## Where the chat is stored

The transcript lives in `localStorage`, under the key
`sx-chat:<login>:<project id>`.

A file in the project folder (`process/chat.jsonl`) was the other
candidate. It is the wrong place here:

- Render's disk is ephemeral. A file that is not in git disappears on
  deploy, restart, and spin-down. The report is a reload and a browser
  restart, including coming back after the free instance has slept.
- Hosted mode is multi-user. The transcript is one person's conversation
  with the assistant, scoped per signed-in login. Committing it so
  teammates can read it would put that conversation in the model history
  for everyone with repo access, and it would add a commit on every
  message. A shared file would mix two people into one thread.
- The API key never goes to the browser. The stored value is a list of
  `{role, content}` for user, assistant, and the short tool notes the
  panel already shows. No other field is written.
- `process/state.yaml` is already on disk for the methodology. The model
  still receives the folder and that file on each turn. The missing piece
  was the transcript.

`localStorage` survives a reload and a browser restart, and it is still
there after Render sleeps, because it is on that person's machine. The
login in the key keeps two people on one browser apart. Local
`system-explorer` has no login, so the key uses an empty login. Switching
projects loads that project's transcript. **New conversation** clears the
key and shows the opening message again.

The panel keeps at most 80 stored messages. The request to the model is
only the last 40 user and assistant turns. A tool note is folded into the
assistant turn it follows, when that still fits in the 8000-character
message limit. The server trims to the same 40 if a client sends more.
The key is not a field on those messages.

## Edits that must hit disk

These already write inside the request, then the hosted server commits:

- rename a view, rename a project
- quick-add (stakeholder, use case, actor link) and undo of a file edit
- activity edits, including an inline rename, insert, or drag of a step
- assistant tools that write `.sysml`

These used to set a dirty flag and wait for **Save**, a view switch, or
Ctrl+S. They now schedule a write about 400 ms after the last change, and
a finished element drag writes immediately:

- moving an element, membership (tree, show related, remove from view)
- display options, hidden connections, documentation link
- Edit and the tree panel

Panning the packaged example does not write. A write is what copies that
example into a project, and looking around is not an edit. An actual edit
of the example still saves, which copies it, as **Save** already did.

## Camera changes are not a commit each

Pan, wheel, pinch, the zoom buttons, and **Fit** change the camera. In
hosted mode every save of the view is a git commit. Writing on the same
400 ms timer as a diagram edit would commit once per gesture.

The camera is stored in `localStorage` immediately, under
`sx-camera:<project id>:<view id>` as `{tx, ty, s}`. A reload applies
that value and does not commit it. The Context view file stores the
same camera as `{x, y, k}`. Opening that view reads it as pan and zoom.
A pan then starts from those numbers, so the later write is a real
camera and not an empty transform. It is written to the view file, and
therefore committed in hosted mode, only in one of these cases:

- the next real diagram edit (that save already includes the camera)
- the page is hidden or left (one keepalive write)
- the user only moves the camera, and at least 30 seconds have passed
  since the previous camera-only write. The first write in a quiet
  period waits 1.5 seconds and is not reset by the next wheel tick, so
  a burst is one write of the latest camera

A camera-only change does not mark the page dirty and does not warn on
close. The copy in `localStorage` is what a reload uses until a write
lands, and that write removes the key. The same rule applies locally, so
the two modes do not diverge. Looking around the packaged example still
does not write.

Hiding the tab (`visibilitychange`) or leaving the page (`pagehide`)
flushes a pending write with `fetch` and `keepalive: true`, including a
camera change that has not been written yet. `sendBeacon` only POSTs, and
the view is stored with PUT, so one keepalive fetch per file uses the
same two routes as **Save**. The toolbar shows **Unsaved** until a
diagram write starts, **Saving…** while it is in flight, and **All
changes saved** when it has landed. **Error** is unchanged. If a diagram
edit is still dirty, `beforeunload` warns. A camera-only change does not.

Switching project or following a project link saves first. It no longer
asks to discard.

## Hosted push on shutdown

`GitSync` waits about a second and then pushes, so a burst of saves is
one push. The commit is only in the container until that push. Render
sends SIGTERM on restart and the disk goes away with the process, so the
commit would be lost.

On SIGTERM, SIGINT, and any other way `serve_forever` returns, the server
cancels the timer and pushes immediately. A push that has already started
is waited on, not started a second time.

## Acceptance criteria

- [x] Reload and a new browser session show the same user messages,
      assistant messages, and tool notes for that project. Hosted mode
      keys them by the signed-in login. The API key is not in the stored
      JSON.
- [x] **New conversation** clears that transcript and shows the opening
      message. Another project has its own transcript.
- [x] The model is given at most the last 40 user and assistant messages.
- [x] A diagram edit listed above is written without a separate **Save**
      click. Leaving the page flushes a write that is still waiting.
- [x] A burst of pan, zoom, or fit is not a commit per event. The camera
      is in `localStorage` immediately, and a hosted commit happens with
      the next diagram edit, on leave, or at most once per 30 seconds.
- [x] The toolbar reads **Saving…** and then **All changes saved**. A
      dirty page warns on close.
- [x] Stopping the hosted server pushes a commit that was still waiting.
