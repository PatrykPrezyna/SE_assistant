# Spec 0125: Review form answers, and a baseline name with the time

**Status:** Implemented
**Date:** 2026-12-18

Requirements: REQ-VIEW-074, REQ-VIEW-075.

It changes two sentences of spec 0084 (Save progress closes the form;
Send and Copy may be used with nothing answered) and the suggested
name of spec 0049. The questions, the progress e-mail, and the baseline
file are unchanged.

## Problem

A reviewer filling in the Review form (specs 0081 and 0084) hit four
things:

1. **Send by e-mail** and **Copy answers** ran with none of the six
   questions answered, and the message looked like a real progress
   e-mail.
2. Each reason is one or two sentences. The box was two lines high, and
   a normal answer was cut off, with nothing to scroll.
3. After Send, Copy, or Save, the confirmation was a toast at the bottom
   of the page. The dialog's overlay sits above that toast, so the line
   shows dimmed, under the dialog, and is easy to miss.
4. The draft was one browser key, `sx-review-draft`. Opening another
   project in the same browser showed the previous project's answers.

**Set a baseline** suggested `Meeting` and the UTC date. Two baselines
on the same day started with the same name.

## Behavior

### No empty e-mail

**Send by e-mail** and **Copy answers** do nothing while none of the
six questions has yes, in part, or no. The dialog says to answer at
least one question, and that **Save progress** still keeps what is
typed. About you and Other remarks do not count as a question.

Once one question is answered, Send and Copy work as in spec 0084,
including a progress e-mail while some questions are still open.

### The reason

Each reason box is four lines high, tall enough for one or two
sentences. It grows with the text up to a limit, and then it scrolls.
The reviewer can still drag it taller. The placeholder is unchanged.

### Messages in the dialog

Save progress, Copy answers, Send by e-mail, and a refusal or a failure
write their line in the dialog footer, above the buttons. The line is
plain on success and a warning on a refusal or a failure. Nothing is
added to the page toast while the form is open.

**Save progress** still stores the draft and still updates the line
under the questions (spec 0084). It leaves the form open, so the
confirmation stays in view. **Close** is how the reviewer leaves. The
line is *Progress saved. The answers stay in this browser.* When the
browser cannot store the draft, the form stays open and the warning is
the one spec 0084 used: copy the answers before closing the page.

### One draft per project

The draft key is `sx-review-draft:<project id>`. A project that records
people, opened in a browser that already has a name (`sx-person-name`,
the same name spec 0080 stores), uses
`sx-review-draft:<project id>:<name>`. The name is trimmed, compared
without regard to case, and cut at 80 characters, as the last-visit key
does (spec 0102). An example, a single-model folder, or a browser with
no name keeps one draft for that project.

A project with no id uses `model`, as the last-visit key does. The
older key `sx-review-draft` is not read and not deleted, so a draft
from before this spec cannot appear in whichever project is opened
first. A draft stored before a name was known is not copied onto that
person's key.

### The baseline name

**Set a baseline** still asks for a name. The field starts as
`Meeting YYYY-MM-DD HH:MM` in UTC, the same clock as the time stored
on the baseline (`now_text` in `overview.py`). `Meeting 2026-12-17
21:11` is the shape. The reviewer can change it. The file is still
`<folder>/baselines/<date>-<time>-<name>.json` (spec 0049).

## Not in scope

- Requiring all six questions before an e-mail. A progress e-mail is
  still how a day ends (spec 0084).
- Changing the six questions, About you, or the e-mail's wording.
- Sending the e-mail from the server.
- Moving a draft from the old key, or from one browser to another.
- Renaming a baseline that is already stored.

## Tests

- `ReviewDomTests.test_an_empty_review_is_not_sent_or_copied`
- `ReviewDomTests.test_save_progress_says_so_in_the_dialog`
- `ReviewDomTests.test_send_and_copy_say_so_in_the_dialog`
- `ReviewDomTests.test_a_reason_fits_one_or_two_sentences`
- `ReviewDomTests.test_the_draft_stays_with_its_project_and_person`
- `BaselineNameTests.test_the_suggested_name_has_the_date_and_the_time`
- `OverviewProgressTests.test_a_meeting_name_with_the_date_and_time_is_kept`
