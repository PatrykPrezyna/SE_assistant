# Spec 0133: Shared hosted test fixtures

**Status:** Implemented
**Date:** 2026-12-18

Requirements: REQ-CLI-009.

Simplification review item T2-5. No new behavior.

## Problem

Hosted tests in `tests/test_system_explorer.py` each built the same
scaffolding. A local `class Sync` with `pull` and `commit_and_push`
was copied in six places, and

```python
ThreadingHTTPServer(("127.0.0.1", 0), handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
```

followed by `shutdown()` then `server_close()` was copied for every
hosted server. `ServerFixture` already does that for a local model
folder. It also writes the sample model and the default view, so a
hosted test that already has a folder and a cloud handler cannot use it.
A later edit of one copy could stop a server in a different order, or
record a commit differently, and the assertions would still look local.

## Decision

Two helpers in `tests/test_system_explorer.py`:

- `HostedServerFixture(handler)` binds `127.0.0.1` and port 0, serves on
  a daemon thread, and `close()` calls `shutdown()` then `server_close()`.
  A `with` block calls `close()` when the block ends, including when the
  test fails. Each fixture has its own port. The test still builds the
  handler (cloud context, library, assistant settings).
- `SyncStub(commits=None, committed=None, copy_paths=False)`. `pull()`
  returns None. `commit_and_push()` returns None. A list passed as
  `commits` gains one `(paths, message, user)` per call. `copy_paths`
  stores `list(paths)` instead of the paths object. A dict passed as
  `committed` receives the file names and the message of the latest call.

What a test observes stays as it was:

- The server is on `127.0.0.1` and an ephemeral port. The thread is a
  daemon. Stop is `shutdown()` then `server_close()`, and it runs when
  the test fails.
- A no-op stub still returns None from both methods.
- `ModelEditTests.test_http_edit_and_hosted_commit` still records the
  paths object the server passed.
- `EditRouteSharedAnswerTests.test_a_change_without_a_message_uses_the_default`
  still records `list(paths)`.
- `EmbeddedAssistantTests.test_hosted_chat_commits_the_requirements_register_and_view`
  still records file names and the message.
- A real `GitSync` is unchanged. `CloudFixture`, `ProjectCloudTests`,
  `ProjectRepoTests`, and `EditLeaseTests` still use it. Only the
  server start and stop go through the fixture. `CloudFixture.server`
  is still the `ThreadingHTTPServer`, so a test can still replace
  `RequestHandlerClass`.
- `EditRouteSharedAnswerTests._serve` is the fixture. The two tests in
  that class that post without a cloud context use the same method, so
  they bind and stop the same way. Their status codes and bodies are
  unchanged.
- The second server in
  `ProjectCloudTests.test_anonymous_cannot_unlock_a_locked_project`
  is its own fixture. The class server from `setUp` stays up. The
  password variable is still cleared in `finally`.

## Left as they were

These are not the same scaffolding:

- `ServerFixture`, and every local server that has no cloud context
  (the assistant's own server, the local project server, the picker,
  hardening, `_served_folder`).
- `GitSyncFlushTests.test_serve_until_stopped_flushes`. Its `Sync`
  implements `flush`, and `serve_until_stopped` runs the server while
  another thread calls `shutdown()`. The fixture would start
  `serve_forever` itself.

## Not in scope

- Production code, including YAML-to-SysML migration.
- Splitting `tests/test_system_explorer.py`.
- Loosening an assertion, or sharing a port or a temp directory
  between tests.

## Tests

No new test. The existing suite is the check that a hosted request
still gets the same status, body, and commit record. REQ-CLI-009 names
the tests that cover each recording mode and each hosted server the
fixture now starts, and the flush test that stays on its own stub.
