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
waiting.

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
a finished drag writes immediately:

- moving an element, membership (tree, show related, remove from view)
- display options, hidden connections, documentation link
- Edit and the tree panel
- pan, wheel, pinch, the zoom buttons, and **Fit**, on a project that is
  not read-only

Panning the packaged example does not mark it dirty. A write is what
copies that example into a project, and looking around is not an edit.
An actual edit of the example still saves, which copies it, as **Save**
already did.

Hiding the tab (`visibilitychange`) or leaving the page (`pagehide`)
flushes a pending write with `fetch` and `keepalive: true`. `sendBeacon`
only POSTs, and the view is stored with PUT, so one keepalive fetch per
file uses the same two routes as **Save**. The toolbar shows **Unsaved**
until that write starts, **Saving…** while it is in flight, and **All
changes saved** when it has landed. **Error** is unchanged. If the page
is still dirty, `beforeunload` warns.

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
- [x] The toolbar reads **Saving…** and then **All changes saved**. A
      dirty page warns on close.
- [x] Stopping the hosted server pushes a commit that was still waiting.
