# Book notes: Chapters 1–2

Condensed study notes from *SysML v2 Masterclass* (private O'Reilly extract in
`book-text/ch1.c.txt` and `ch2.c.txt`). Private reference only.

Chapter 1 is conceptual. Chapter 2 is a Cameo Systems Modeler 2026x on-ramp
(the book’s diagram tool). SE_assistant is a different tool; take the
language and modeling-practice ideas, not Cameo click-paths.

---

## Chapter 1 — Welcome to MBSE with SysML v2

"MBSE is fundamentally just systems engineering done with models." Any
methodology has three parts: **language**, **work products**, and
**process**. In this book the work products are models and the language is
SysML v2. "SysML v2 is intentionally process-agnostic." (`ch1.c.txt` ~24–41,
opening)

Systems engineering characterizes a system in four domains (`ch1.c.txt` ~57–63):

- Functionality: what the system must do
- Structure: what the system is made of
- Behavior: how the system acts and reacts over time
- Computation: how information is transformed, processed, or controlled

Early systems engineering is technology-independent: specify what and why
before how. Discipline-specific work is called *engineering facets* /
*downstream engineering*. (`ch1.c.txt` ~81–86)

MBSE captures engineering data in models as "the authoritative source of
truth," rather than scattering it across disconnected documents.
(`ch1.c.txt` ~45–47)

The four-tier modeling stack (M0–M3) is introduced, with KerML as the
language foundation, plus metadata as a lightweight extension mechanism.
Details are in chapter 3.

### The Eightfold Way of Modeling

Eight principles (`ch1.c.txt` ~355–449):

1. **Right intention.** State purpose, objectives, scope, necessary
   precision, and means of verification *inside the model*. The author
   creates a package `Model Overview Pkg` and a general view `Model Overview`
   with comments, organization, and hyperlinks. "Every important model
   element should have a useful and meaningful description."
2. **Right representation.** "Use a definition to establish a reusable
   architectural concept. Use a usage to place that concept into a specific
   context. … If you need an exemplar, then use an individual." Do not misuse
   the language just to make pretty diagrams (e.g. color-coding instead of
   specialization).
3. **Right action.** Build semantically correct, complete-for-purpose
   models. Plan verification up front: inspection, simulation/execution,
   computation, or formal analysis.
4. **Right organization.** Follow guidelines for packages, naming, and
   language use as soon as more than one person works on the model.
   ("syntactic consistency"). Details in chapter 6.
5. **Right effort.** "The best way not to have defects is to not enter
   defects in the first place" (Law of Douglass #30). Use
   *hypothesis-driven modeling* in short *nanocycles* (10 minutes to a few
   hours): form a testable hypothesis, implement, verify, then elaborate.
6. **Right mindfulness.** Model statements must be *falsifiable* and
   *verifiable* — usually computable or executable, with verification cases
   and expected outcomes. Similar intent should be modeled in similar ways.
7. **Right focus.** Every diagram should have a singular *mission*;
   everything on it must contribute. If you have three things to show, make
   three views. Common structural missions: taxonomy, type properties,
   system context, parts, connections, data schema, service architecture,
   interfaces.
8. **Right views.** Choose the visualization that serves that mission
   (diagram, table, matrix, etc.).

These map cleanly onto SE_assistant: start-on-context, one view / one
purpose, chat that asks before adding elements, and keeping the tool simple.

### Adopting MBSE

The chapter closes with pragmatic adoption advice (treat MBSE as part of a
broader digital engineering environment). SysML v2 is the language layer,
not a process by itself.

---

## Chapter 2 — Introduction to Cameo Systems Modeler for SysML v2

"This chapter is intentionally tool-focused and language-light." It teaches
Cameo so the reader can run the book’s examples: containment tree, textual
editor, and diagrams as visualizations. (`ch2.c.txt` ~4–17)

Ideas that transfer to any SysML v2 tool, including SE_assistant:

- **Model element vs symbol.** "The model element is the authoritative
  engineering data stored in namespaces and packages, while a symbol is only
  a diagrammatic depiction of that element inside a view." (`ch2.c.txt` ~13–14)
- **Semantic edit vs presentation.** Cameo’s Specification dialog changes
  the model; Symbol Style changes diagram-only appearance. Equivalent split
  in SE_assistant: the `.sysml` text is ground truth; display options
  (keywords, edge labels, compartments) are view settings (`NOTATION.md`).
- **One diagram, one mission.** The chapter "establishes a disciplined
  approach to diagramming by emphasizing that each diagram should have an
  explicit mission and should expose only what is relevant to that purpose."
  (`ch2.c.txt` ~16–17)
- A modeling tool is not a drawing tool: change an interface once, and every
  view that shows that element updates. (`ch2.c.txt` ~28–42)
- The quick tutorial walks through: create/rename a package, imports, part
  defs and specializations, part usages with values, connections, then a
  view that selectively `expose`s parts, attributes, and relationships.

Cameo-specific UI steps, shortcuts, and `DS_Views` rendering are not
portable to SE_assistant. Standard textual views (`view def`, `expose`,
`filter`, `render`) are in chapters 3–4.

---

## Pointers

- `book-text/ch1.c.txt`, `ch2.c.txt`
- Cameo vs standard views: `notes/book-ch03-05.md` (ch3) and
  `notes/repo-reference.md`
- Organization by model size: `notes/book-ch06-10.md`
