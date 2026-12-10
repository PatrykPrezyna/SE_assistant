# Spec 0081: Review form, sent by e-mail

**Status:** Implemented
**Date:** 2026-12-10

Requirements: REQ-VIEW-051.

## Problem

The reviewers of the expert review (thesis, Chapter 7, instruction in
Appendix B) answer six questions with *yes*, *in part*, or *no* and a
reason, add a few facts about themselves, and send the answers by
e-mail. They write that e-mail by hand, from the one-page instruction.
Answers come back in different shapes, and a question can be missed.

## Behavior

- The server takes the address the answers go to from `REVIEW_EMAIL`
  (environment, hosted and local) or `--review-email` (local CLI). An
  address without `@`, or with white space, is ignored with a warning.
- With an address set, the toolbar shows **Review**, before **Chat**.
  Without one, there is no Review button.
- **Review** opens a dialog with:
  - the line from Appendix B: answer each question with yes, in part,
    or no, and give the reason in one or two sentences; a no is as
    useful as a yes;
  - the six questions, each with the three answers as radio buttons and
    a field for the reason;
  - **About you**: role, industry, years of experience in product
    development, and experience with systems engineering (none, have
    used it, have introduced it);
  - **Other remarks**.
- The questions and the fields are in `review.py` and are served by
  `GET /api/review`. Their text is Appendix B's. Question 6 is still
  open in the thesis (alternative A or B). The form shows alternative A
  until the author decides.
- What the reviewer types is kept in this browser (`localStorage`) as
  it is typed, so closing the dialog or the page loses nothing.
- **Send by e-mail** posts the answers to `POST /api/review/mail`, which
  returns the subject, the body, and a `mailto:` link, and the page
  opens that link: the reviewer's e-mail program opens a new message to
  the review address with the answers in it. The reviewer checks it and
  sends it. The server sends nothing and stores nothing.
- **Copy answers** puts the subject and the body on the clipboard, for a
  reviewer whose browser has no e-mail program set up. The dialog says
  so, with the address.
- The body names the project and its link, and the name given on the
  link (spec 0080), then each question with its answer and reason
  ("not answered" when left open), then About you and Other remarks.
  Each field is cut to 2000 characters.

## Not in scope

- The answers are not saved on the server or committed to the model
  repository. Appendix B promises that the answers are reported without
  the reviewer's name, and a hosted repository may be public.

## Tests

- `ReviewTests.test_compose_lists_every_question_and_answer`
- `ReviewTests.test_review_address_is_checked`
- `ReviewTests.test_review_api_is_off_without_an_address`
- `ReviewTests.test_review_api_serves_questions_and_composes_mail`
- `ReviewDomTests.test_review_button_opens_the_six_questions`
