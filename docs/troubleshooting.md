# Troubleshooting

**PDFs download instead of opening in the tab.** The server serves
documentation with `Content-Type: application/pdf` and
`Content-Disposition: inline` (and answers HEAD probes), which is everything
a browser needs to render the PDF in the tab. If your browser downloads a
copy instead, it is a browser setting. In Edge, open
`edge://settings/content/pdfDocuments` and switch **off** "Always download
PDF files"; in Chrome, open `chrome://settings/content/pdf` and choose "Open
PDFs in Chrome". A PDF-reader browser extension (e.g. Adobe Acrobat) taking
over PDF handling can cause the same behavior.

**Large responses hang or arrive truncated.** Antivirus loopback filters
(observed with AVG Web Shield) can intercept `127.0.0.1` HTTP traffic and
nondeterministically swallow the tail of large, fast responses, even from
Python's stock `http.server`. The server therefore sends payloads in paced
~32 KB chunks (`_write_all`), which delivers reliably. If large documentation
files ever hang again, add an antivirus exception for local Python web
servers before debugging the tool.

**The page or a save answers 403.** The local explorer answers only on
`127.0.0.1` or `localhost`, and it refuses a save sent by a page from
another site (FEATURES.md, Server, *Request checks*). If you reach it
through a forwarded port under another host name, start it with that
name allowed, for example
`SYSTEM_EXPLORER_ALLOWED_HOSTS=my-workspace.example.dev`.

**A documentation link answers 404.** Locally the explorer opens a file
inside the model folder, or a file elsewhere that a documentation link
names. The link is saved a moment after you add it, so open it again if
you clicked at once. Hosted, a file inside a password-locked project
opens only after you entered that project's password.
