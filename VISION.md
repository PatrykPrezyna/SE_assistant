# Vision

An AI-enabled systems engineering assistant for small teams. A team
deploys the thesis's SE activities one at a time and uses them to improve
its product-development process. This page is the product intent. What
the build does today is in [FEATURES.md](FEATURES.md) and
[REQUIREMENTS.md](REQUIREMENTS.md).

Citations are plain text. The thesis draft named sections with labels
such as `sec:research-objectives`; those names are written out here.
Sub-objectives use the thesis numbering of 30 November 2026 (SO1–SO7):
SO5 is the model-based implementation, SO6 the medical-device example,
and SO7 the expert review.

## Problem

Small and mid-size enterprises, and product teams in larger organizations
with no central function to structure development, build complex products
and meet the same problems: incomplete requirements, late expensive
change, painful integration, knowledge silos, undocumented change, missed
plans, and results that depend on individuals (Thesis Ch. 1, development
problems, DP1–DP7). Interviews added selling a solution before it is
developed, configuration complexity, and too little concept selection
(Thesis Ch. 2, new problems, DP8–DP10).

SE and MBSE can address those problems and are hard for a small team to
adopt: too little SE expertise, too few spare people, standards written
for large organizations, few lightweight examples, and no clear business
case (Thesis Ch. 1, SE adoption barriers, AB1–AB5). Interviews added tools
that do not stay connected, models that fall behind the design, models
that reach only a few people, and adoption that costs more than the
organization can carry (Thesis Ch. 2, new barriers, AB6–AB9).

## Who it is for

SME product teams, and small product teams inside larger companies that
decide for themselves how much SE to apply (Thesis Ch. 1, product
complexity). The reader is an engineer trained in one discipline, not
necessarily in SE or SysML (R3, R7; Thesis Ch. 2, interview requirements).

## What this product is

The thesis objective is to lower the barriers for SMEs to apply SE and
MBSE to their development problems (Thesis Ch. 1, research objectives).
The approach starts from a concrete problem and adds the relevant
practices step by step (Thesis Ch. 1, research approach). Product
development is a set of independent Activities and Methods a team can
deploy one at a time (R1, R2; Thesis Ch. 2, interview implications;
Thesis Ch. 3–4).

In this repository that framework is the lightweight MBSE toolkit. SysML
v2 is the system model. System Explorer is the browser for purpose-built
views, and it can edit the model. The AI assistant is embedded in that
page. It helps edit the model, and it guides a team through seven
Activities, from the stakeholder list to the interfaces
([FEATURES.md](FEATURES.md)). The list is provisional until the
selection in thesis Chapter 4 is made. Help with further Activities,
and continuous links to other engineering tools, are the next layer. The
thesis treats AI assistance for the Activities and continuous
integration as future work (Thesis Ch. 1, research approach, SO5).

## Principles

1. **One activity at a time.** Inputs come from the project or from an activity already introduced (R1). Each development problem names at least one starting activity (R2). The team does not tailor a large-organization standard (AB3).
2. **Simple enough to start.** No MBSE license is required. The software is open source, and hosting and assistant costs are estimated (R8, AB9). A team member opens the model in a browser (R6, AB8). A reader who does not know SysML can follow the views (R7).
3. **AI where it removes effort.** The assistant helps edit the model and guides seven Activities. Further Activities come later. Judgment stays with the team (Thesis Ch. 1, research approach). An output is used in later work or in the project (R5, AB2, AB5).
4. **SysML v2 is the shared model.** Methods are model-based. Views and documentation links sit beside the text. Over time the model stays consistent with notes, email, CAD, and other artifacts (Thesis Ch. 1, research approach; a single source of truth for DP4). Connecting those tools is future work (AB6, AB7).

## How the tool is meant to help

| Concern | Intent |
|---|---|
| DP1, DP5 | Requirements, satisfy and verify traces, and a traceability view. |
| DP4 | One shared model and shared views across disciplines. |
| AB1–AB3, R1–R3 | Guided activities, one at a time, from a development problem. |
| AB4, R4 | Editable worked examples a team can copy. |
| AB8, R6, R7 | Browser views. Expert mode off by default. |
| AB9, R8 | Open source. Git-backed hosting. No commercial MBSE license to start. |
| AB6, AB7 | What changed since the project was last opened is one sentence on the Overview (spec 0101). Later: compare the model with email or wiki notes; connect CAD through MCP and check that the model is used there. |

The thesis does not claim that the tool, by itself, improves development
outcomes in the field. That evaluation is future work (Thesis Ch. 1,
objectives SO6–SO7). Success is that inexperienced practitioners can apply
the approach on their own projects, and that the approach meets R1–R8.
