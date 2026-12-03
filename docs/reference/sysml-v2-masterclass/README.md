# SysML v2 Masterclass — private knowledge base

Working library for Patryk's SE_assistant project (a lightweight SysML v2
MBSE web tool). It holds the official companion GitHub repo for *SysML v2
Masterclass* by Bruce Powel Douglass (Packt, ISBN 9781805127192), curated
example copies, and private study notes from the book.

The book text and chapter PDFs come from the user's own O'Reilly
subscription. They are for his private reference only. Do not commit them
to the public SE_assistant repo, attach them to a PR, or redistribute them.

The book's figures are drawn in CATIA Magic / Cameo Systems Modeler 2026x.
Many companion `.sysml` files end with a Cameo view
(`DS_Views::SymbolicViews::gv`). That is a tool view, not a portable
SysML `viewpoint def`.

## Layout

```
sysml-v2-masterclass/
  README.md                 this index
  repo/                     clone of the official companion repository
  examples/                 curated, unchanged .sysml copies (Apache 2.0)
  notes/                    study notes and a syntax cheat sheet
  book-text/                cleaned chapter extracts (ch1.c.txt–ch14.c.txt)
    chunks/                 earlier chunk files for ch3–ch5 only
  book-pdfs/                chapter PDFs saved from the O'Reilly session
```

## Companion repo

- URL: https://github.com/BruceDouglass/SysML-v2-MasterClass
- Snapshot: commit `b1c28eea2a897daf1caac4655870524817b5cc12` (2026-10-30)
- License: Apache License 2.0 (`repo/LICENSE`)
- Contents: 189 `.sysml` files in `ch1/`–`ch14/`, `README.md`, and
  `appendix.pdf` (Quick Guide, v1 vs v2, exercises)

Notes from the repo (no book prose required):

- [`notes/repo-reference.md`](notes/repo-reference.md) — chapter inventory,
  syntax cheat sheet with file/line quotes, comparison with SE_assistant
  conventions
- [`notes/appendix-text.txt`](notes/appendix-text.txt) — text extract of
  `repo/appendix.pdf`
- [`examples/`](examples/) — 20 useful example files plus `LICENSE` and
  `README.md`

## Book notes (private)

Cleaned chapter text lives in `book-text/chN.c.txt`. Chapters 1, 2, and
6–14 were extracted with `pdftotext` (some code lines are re-wrapped);
chapters 3–5 were cleaned more carefully. Study notes quote key syntax and
unwrap obvious wraps, preferring the companion `.sysml` file when it is
the same example.

| Notes | Chapters | Emphasis |
|---|---|---|
| [`notes/book-ch01-02.md`](notes/book-ch01-02.md) | 1–2 | MBSE, Eightfold Way, model vs diagram; Cameo is tool-only |
| [`notes/book-ch03-05.md`](notes/book-ch03-05.md) | 3–5 | Language map; EARS and requirement rules; assume/require/assert; use-case practices, include, anti-patterns, trace directions |
| [`notes/book-ch06-10.md`](notes/book-ch06-10.md) | 6–10 | Model organization by size; parts, ports, relations; occurrences |
| [`notes/book-ch11-14.md`](notes/book-ch11-14.md) | 11–14 | Actions (`perform`, fork/join, decide/merge, flows, send/accept, swimlanes); state machines; analysis, trade studies, verification cases |

Chapter PDFs (filenames as downloaded from O'Reilly) are in
[`book-pdfs/`](book-pdfs/). `c1-x.pdf` is chapter 1; `c2-…` through
`c14-…` are chapters 2–14. The `result-*.pdf` files are extra session
dumps (likely overlapping chapter 1 / front matter). There are no separate
PDFs here for chapters 3–5 in that naming scheme; the cleaned text for
those chapters is in `book-text/`.

## Ideas for the tool

[`notes/ideas-for-se-assistant.md`](notes/ideas-for-se-assistant.md) lists
concrete patterns to consider (diagram types, example models, validation /
lint, package layout). Items 1–23 started from the companion repo; items
24–40 add book-chapter guidance. These are suggestions, not a backlog
commitment.

## SE_assistant conventions (for comparison)

Documented in the notes, not changed here:

- Stakeholders as `part def` in a context / stakeholders package
- Prefer `use case def` with `actor` usages in the current tool (the book
  prefers usages for operational scenarios — see ideas item 29)
- Actions owned by the use case
- Traces as `#derivation dependency` (the book uses `#derivation connection`
  and `#refinement dependency`)
- No `activity` keyword; `perform … by` is invalid
- Swimlanes in the tool: `perform` inside an `actor` body; in the book:
  `perform` on a **part**
