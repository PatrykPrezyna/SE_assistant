# Spec 0054: Guest sign-in with a name

**Status:** Implemented
**Date:** 2026-12-09

Requirements: REQ-HOST-001, REQ-HOST-014.

## Problem

The hosted explorer admits only people with a GitHub account who are
collaborators on the model repo. A workshop participant, a stakeholder,
or a student without that access could not open it at all. Each saved
change is a commit, and that commit should still say who made it.

## Behavior

- Guest sign-in is on by default in hosted mode. `GUEST_SIGN_IN=0` turns
  it off, and sign-in works as before: `/auth/login` goes straight to
  GitHub, and `/auth/guest` answers 404.
- With guests on, `/auth/login` is a page. It asks for a name and offers
  **Continue as guest**. It also links **Sign in with GitHub**
  (`/auth/github`), which is the existing GitHub flow for collaborators.
- The name is required. Control characters, `<`, `>` and `"` are
  removed, runs of white space become one space, and it is cut to 60
  characters. A name with nothing left shows the page again with status
  400 and signs no one in.
- `POST /auth/guest` with a name signs the browser in for 7 days, the
  same as a GitHub session. The session holds the name, the login
  `guest:<name in lowercase, spaces as hyphens>`, and `guest: true`. A
  `:` cannot occur in a GitHub login, so a guest never takes a GitHub
  user's login. It returns to the saved deep link like the GitHub
  callback does (spec 0010).
- The name is also kept in a separate cookie for a year, so the page
  fills it in next time. The server logs each guest sign-in with the
  name.
- A guest may do what a signed-in collaborator may do: open projects,
  edit, and use the assistant. A project password still applies, and an
  unlock keeps the session a guest session.
- A guest's save is committed with the author
  `<name> (guest) <guest@system-explorer.invalid>`. The address is under
  the reserved `.invalid` domain, so GitHub links the commit to no
  account. The committer and the push stay the server's, as for every
  hosted save; no GitHub account is needed per guest.
- A sign-in form posted from another site is refused with 403 when it
  carries an `Origin` other than `PUBLIC_URL`.
- `/auth/me` adds `guest: true` for a guest session.

## Out of scope

- Proving who a guest is. A guest can type any name. Turn guests off
  where the commit author must be verified.
- A read-only guest. Guests edit like collaborators.
- A list of guests kept by the server beyond its log and the git
  history.

## Tests

- `CloudSessionTests.test_guest_name_is_cleaned`
- `CloudSessionTests.test_unlock_keeps_a_guest_session_a_guest`
- `CloudGuestTests.test_login_page_offers_guest_and_github`
- `CloudGuestTests.test_guest_signs_in_and_commits_under_the_name`
- `CloudGuestTests.test_guest_without_a_name_is_refused`
- `CloudGuestTests.test_guest_form_from_another_site_is_refused`
- `CloudGuestTests.test_guest_sign_in_can_be_turned_off`
