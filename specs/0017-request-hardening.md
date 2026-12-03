# Spec 0017: Refuse requests the server should not answer

**Status:** Implemented
**Date:** 2026-12-01

Depends on hosted mode (`cloud.py`), project passwords (spec 0011), and
the embedded assistant (spec 0001). No new feature is added. Five
defects found in a review are fixed.

## Summary

1. A signed-in hosted user could read a password-locked project without
   the password, through the documentation route.
2. The local explorer answered any caller. A web page open in the same
   browser could write to the model, and the documentation route served
   any file on the disk.
3. A chat reply could add an HTML attribute to the page.
4. One test failed on Windows.
5. A write with a body that was not JSON dropped the connection, and a
   body had no size limit (BUG-003).

Requirements: REQ-HOST-010, REQ-CLI-002, REQ-CLI-003, REQ-CLI-004,
REQ-ASSIST-014, REQ-ASSIST-015.

## 1. A lock follows the file

`GET /api/doc?path=` resolved a relative path against the open project
and then accepted any file inside the git clone. A user who stayed in
their own project could ask for `../../CoolSpine.sysml` and get it,
while `GET /api/model` on that locked project returned 403. `.git/config`
was readable the same way.

A documentation link may still point at a file elsewhere in the clone.
That is existing behavior (REQ-VIEW-008) and stays. The check moves from
the open project to the file:

- A path under `projects/<id>/` belongs to project `<id>`. Any other path
  inside the workspace root belongs to the root model.
- If that project has a password and this session has not entered it,
  the file is refused with 404.
- A path with a `.git` segment is refused, locked or not.

`GET /api/browse` applies the same two rules. It does not list `.git`,
and it does not open a folder inside a locked project.

The chat had the same reach. While the root model is open, the model
folder is the workspace root, and the assistant read every `.md`,
`.txt`, and `.csv` under it, including other projects. The explorer now
tells the assistant to skip `projects/` while the root model is open.
A chat about one project does not see another project's files.

## 2. The local server checks who is asking

The local explorer listens on 127.0.0.1 and has no sign-in. That address
is reachable from any page in the same browser, and a DNS name can be
pointed at it. Two header checks are added, for the local explorer and
for `python -m assistant` while it is bound to a loopback address:

- **Host.** A request whose `Host` is not `127.0.0.1`, `localhost`, or
  `::1` is refused with 403. A name that was re-pointed at the machine
  fails this check.
- **Origin.** A `POST`, `PUT`, or `DELETE` that carries an `Origin` is
  refused with 403 unless that origin is the address the request was
  sent to. A browser sends `Origin` on every such request from another
  site. A script or a test sends none and is let through.

A `GET` from another site is not refused on `Origin`. The other site
cannot read the answer, and a link to the explorer from another page
must still open it.

`SYSTEM_EXPLORER_ALLOWED_HOSTS` is a comma-separated list of extra host
names, for a port that is forwarded from a remote workspace.

Hosted mode is unchanged. Its session cookie is `SameSite=Lax`, so a
page on another site cannot send a write with the session.

The documentation route no longer serves every path. Locally it serves:

- a file inside the open model folder, and
- a file outside it that a documentation link in `layout.json` names.

A link to a data sheet elsewhere on the disk still opens. A path nobody
linked returns 404. The link is saved about 400 ms after it is added, so
a link opened in that window can return 404 once.

## 3. A chat reply is untrusted text

The reply is model output, and the model reads text files from the model
folder. The panel escaped `<`, `>`, and `&`, and then built a link with
the target placed inside `href="…"`. A target with a quote in it closed
the attribute and added another:

```
[notes](x" onmouseover="location=name)
```

The panel now escapes `"` and `'` as well. A link is rendered only when
its target starts with `http://` or `https://`. Any other target is
shown as text, `label (target)`. A rendered link has
`rel="noopener noreferrer"`.

## 4. The Windows test

`AssistantTests.test_se_data_dir_overrides_model_folder` compared
`str(Path("/data/models"))` with `"/data/models"`. On Windows that string
is `\data\models`. The test compares paths. The product code was right.

## 5. One body reader

Every write route reads its body through one function
(`request_guard.read_json_body`):

- a body that is not JSON is 400,
- a list or a string where the route needs an object is 400
  (`POST /api/layout`, `POST /api/views`, `PUT /api/views/<id>`),
- a body longer than 32 MB is 413, before it is read.

The body is checked before anything is written. The first write to a
packaged example copies it into a project, and a refused request no
longer makes that copy.

`POST /api/chat` now answers 400 for a body that is not JSON. It used to
answer 200 with an `error` field.

## Not in this change

- Hosted mode does not check `Origin`. `PUBLIC_URL` and the proxy's
  `Host` would have to agree first.
- The unlock route has no rate limit, and a session cannot be revoked
  before it expires.
- Basic Auth for the standalone assistant still compares with `==`.

## Acceptance criteria

- [x] From a project that never unlocked Cool Spine, `/api/doc` returns
      404 for a Cool Spine file, by relative and by absolute path. With
      no password set, the same link returns the file.
- [x] `.git` is not served and not listed in hosted mode.
- [x] While the root model is open, a file in a locked project is not
      served and its folder is not listed.
- [x] While the root model is open, the chat prompt contains no file
      from `projects/`.
- [x] A local request with another `Host` is 403. A local write with
      another `Origin` is 403 and writes nothing. The explorer's own
      page still saves.
- [x] The local documentation route returns 404 for a file outside the
      model folder, and 200 once a documentation link names it.
- [x] A chat reply cannot add an event-handler attribute, and only
      `http(s)` targets become links.
- [x] Bad JSON on every write route is 400 and writes no file. An
      oversize body is 413. A refused body does not copy the example.
- [x] The suite passes on Windows.
