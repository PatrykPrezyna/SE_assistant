# Spec 0010: Shareable links to a project and a view

**Status:** Implemented
**Date:** 2026-11-30

Depends on spec 0004 (projects) and spec 0007 (the Cool Spine lock).
Spec 0095 removed that lock; a deep link to a locked project now means
any project whose `PROJECT_PASSWORD_<ID>` is set. The
published viewer already puts the open view in the query string
(`publish_viewer.html`, `?v=` and `?e=`). This spec does the same job for
the main explorer.

Spec 0011 uses this same rule for every password-locked project: a deep
link does not bind it, and does not return its files, until that
project's own session flag is set.

## Summary

The explorer remembers the open project in the `sx_project` cookie and the
open view in `layout.json`. Neither is a link you can send. After this
change the address bar is `/?project=<id>&view=<view-id>`. Opening that
URL selects the project and the view. Changing either in the page updates
the address without reloading. **Copy link**, next to the view dropdown,
copies it.

A project or view the server will not open does not change what is on
screen except for a short notice. A deep link never unlocks Cool Spine and
never skips sign-in.

## Why a query string

The query string is the simplest option that the server can see.

- `publish_viewer.html` already reads `URLSearchParams(location.search)`
  and writes it back with `history.pushState` / `replaceState`. The
  explorer uses that same pair of calls.
- The browser sends the query on the first request. The server can bind
  the project before any model bytes are written, including when the
  cookie still names a different project. A hash is not sent to the
  server, so the first response would follow the cookie and a locked
  model would depend on the page refusing to ask for it.
- The same path works locally (`system-explorer`) and on Render. Nothing
  about the host has to be in the link.
- Back and forward are history entries. The first load uses
  `replaceState`, so a bare `/` becomes the canonical link without an
  extra step. Switching project or view uses `pushState`. A bad id is
  corrected with `replaceState`, so Back does not return to it.

The undo stack in the page is also named `history`. Link updates go
through `window.history` so they do not touch that stack.

## User stories

1. **As someone sharing a diagram**, I want a link to one project and one
   view, so a teammate opens that diagram and not whatever they had open
   last.
2. **As someone moving between views**, I want the address to follow the
   dropdown, and Back to return to the previous view.
3. **As someone who receives a stale link**, I want the usual project and
   a short notice, so a missing id does not look like an empty model.
4. **As the person who hosts Cool Spine**, I want a link to that project
   to keep the password, so the URL is not a way around the lock.

## Acceptance criteria

- [x] The open project and view are `/?project=<id>&view=<view-id>`.
      Either parameter may be omitted. The id is the project folder id
      (`example`, `infusion`, and `repository` included). A single folder
      that is not a workspace uses `model`.
- [x] Opening that URL binds the project on the server (the `sx_project`
      cookie follows) and the page selects the view. The page does not
      reload when the user then changes project or view.
- [x] **Copy link** sits beside the view dropdown, stays available while
      Edit is off, and copies the current URL.
- [x] An unknown project id, a project id that is not a safe token, or a
      view id that is not in the open project leaves the usual project
      and view in place and shows a non-blocking notice. The address is
      rewritten to the project and view that actually opened.
- [x] While `COOL_SPINE_PASSWORD` is set, `?project=repository` does not
      bind Cool Spine and does not return its model, views, layout, or
      documentation unless the signed session is already unlocked. Local
      `system-explorer` still does not ask for the password.
- [x] A hosted page request with no session still redirects to sign-in.
      The return after sign-in is only `/?project=<id>&view=<id>` built
      from those two parameters. Any other path, host, or parameter is
      dropped.

## Design

### Server

`_bind_model` reads `project` from the query. A token that resolves to a
project the request may read is bound, and the cookie is set when it
names a different project than the cookie. The HTML file is unchanged;
later `/api/*` calls send the cookie.

The token must match `^[a-z0-9][a-z0-9-]{0,80}$`. Anything else, and any
id `ProjectLibrary.resolve` does not know, is ignored. The cookie or the
usual default stays.

Cool Spine is not bound from the query while the lock is on and the
session has not unlocked it. The request falls through to the cookie or
the default. Opening Cool Spine from the Projects menu is unchanged: that
still sets the cookie and shows the password screen, and the model stays
withheld until the password matches.

### Page

On load the page compares the query with the project `/api/projects`
reports. A mismatch means the server refused the id. The notice is
"That project is not available." The view parameter is not applied in
that case, so a view id from the missing project cannot select a
same-named view in the fallback project.

When the project is accepted, a `view` id that is in `/api/views` is
opened instead of `layout.activeView`. A missing view id opens the usual
view and the notice is "That view is not in this project."

The notice is a bar under the toolbar (`role="status"`). It is not a
dialog. Changing to a real view or project clears it.

Switching projects still posts `/api/projects/open`, drops the undo
stack, and reads the new project in place. It does not reload the
document. Unsaved edits ask before that switch. After an example is
copied on the first write, `switchedProject` still drops the undo stack
and the address is replaced with the copy's id.

### Sign-in

An unsigned `GET /` stores the sanitized return path in `sx_next` and
redirects to `/auth/login`. The callback redirects there and clears the
cookie. The stored value is percent-encoded. On the way out it is
checked again, so a forged cookie cannot send the browser off the site.
