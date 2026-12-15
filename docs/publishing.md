# Published Viewer (phone)

The Explorer is where an engineer edits `.sysml` (by hand or with the AI
chat) and arranges prepared Views. The Viewer is a separate, view-only site
generated from that folder: elements stay where they were placed, a tap
shows the element's `doc` text, the requirements it `satisfy`s, and its
documentation link.

```
system-explorer <folder> --publish docs
```

`<outdir>` (here `docs/`) receives `index.html`, `model.json`, `views.json`,
`docs.json`, and copies of documentation files that live inside the model
folder. Open `index.html` through any static host. Activity Views are left
out; block Views are published.

On each push of a model repository, GitHub Actions can run that command
and deploy the folder to GitHub Pages. This repository has no
`.github/workflows/viewer.yml`. The workflow lives in the model
repository. `PatrykPrezyna/spine-cooling-model` has one at
`.github/workflows/viewer.yml`. It installs this package from a pinned
ref, so a later Explorer change does not rebuild the site until that
ref moves. An `http(s)` documentation link
opens as-is. A path outside the model folder is listed in `docs.json`
under `omitted` and is not copied.
