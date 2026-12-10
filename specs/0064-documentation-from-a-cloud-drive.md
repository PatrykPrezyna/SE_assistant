# Spec 0064: Documentation from a cloud drive

**Status:** Implemented
**Date:** 2026-12-09

Requirements: REQ-VIEW-044.

Extends the documentation link (REQ-VIEW-008).

## Problem

The **Add documentation link** dialog asked for a file path or a URL,
and its only helper was **Browse folder…**, which lists the model folder.
A team's specifications, datasheets and test reports usually live in
Google Drive, SharePoint (or OneDrive) or Dropbox, not next to the model.
To link one, the user had to know to open the drive, find the share
command and paste the link into a field that said "e.g. a PDF". The
dialog did not say any of that.

## Behavior

- The dialog first offers three cloud drives: **Google Drive**,
  **SharePoint / OneDrive** and **Dropbox**. Linking a local file
  (**Browse folder…**, or typing a path) is still there, below them.
- Clicking a drive opens that drive's web page in a new browser tab,
  where the user signs in with their own account the usual way. The
  explorer never sees the password or a token, and needs no app
  registration with the provider.
- The dialog then shows the steps for that drive: sign in in the new
  tab, find the file, use the drive's **Share → Copy link** command
  (with the access the team needs), and paste the link into the field.
- While the user types or pastes, a line under the field says what the
  value is: a link of one of the three drives (named), another web link,
  or a file path resolved from the model folder.
- The link is stored as before, as an https URL in `layout.docs`.
- For a link of a known drive, the context menu reads **Open
  documentation (Google Drive)** (or the drive's name) instead of the
  last segment of the URL, which for a share link is noise such as
  `view?usp=sharing`. The detail sheet's link reads the same way.

Out of scope: an embedded file picker (Google Picker, Microsoft File
Picker, Dropbox Chooser). Each needs an app registered with the provider
and its keys on the server; this spec needs none.

## Tests

- `DocCloudLinkTests.test_provider_is_recognized_from_the_link`
- `DocCloudLinkTests.test_menu_label_names_the_drive`
- `DocCloudLinkTests.test_dialog_offers_the_drives_and_their_steps`
- `ServerTests.test_root_serves_doc_link_file_browser`
