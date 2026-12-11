# Spec 0084: Review progress, and an e-mail at the end of the day

**Status:** Implemented
**Date:** 2026-12-10

Requirements: REQ-VIEW-051 (changed).

## Problem

A reviewer works through the Review form (spec 0081) over more than one
sitting. The answers were already kept in the browser as they were
typed, but the form did not say so, and an e-mail sent before every
question was answered looked the same as the final one. The reviewer
wants to save the progress at any time and, when done for the day, send
an e-mail with what is there so far.

## Behavior

- Under the questions, the form shows a status line: *Saved in this
  browser at HH:MM. N of 6 questions answered.* It is updated on every
  change. Before the first change it shows the count only.
- **Save progress** saves the answers in this browser, closes the form,
  and says *Progress saved. Open Review to go on.*
- **Send by e-mail** and **Copy answers** may be used at any time. While
  a question is not answered, the e-mail is a progress e-mail:
  - the subject ends with `(progress: N of 6 answered)`;
  - the body starts, after the project lines, with *Progress: N of 6
    questions answered. More answers will follow.*;
  - the page says the answers stay in the form, so the reviewer can go
    on and send again.
- With all six answered, the subject and body are as in spec 0081.
- `POST /api/review/mail` returns `answered` and `total` with the mail.
- The review address is `patryk78@mit.edu` (`DEFAULT_ADDRESS` in
  `review.py`) unless `REVIEW_EMAIL` or `--review-email` names another;
  `off` hides the form. The server still sends no e-mail itself.
- The answers are still kept in this browser only. Another browser or
  device does not see them, and the server stores nothing (spec 0081).

## Tests

- `ReviewTests.test_compose_lists_every_question_and_answer`
- `ReviewTests.test_progress_mail_names_how_many_are_answered`
- `ReviewTests.test_unset_address_falls_back_to_the_default_and_off_hides`
- `ReviewDomTests.test_review_button_opens_the_six_questions`
