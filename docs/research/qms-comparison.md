# Open quality systems, and what they mean for System Explorer

Read on 2 December 2026. This note compares two public medical-device
quality systems with System Explorer. It is background for the roadmap
item "Regulated-use readiness". It does not change the tool.

A quality management system (QMS) is the organisation's rulebook and its
filing cabinet. It says who may approve a change, how a complaint is
handled, which copy of a procedure is the current one, and what evidence
an auditor can ask to see. System Explorer is a model of a product:
needs, requirements, structure, and the links between them. The two meet
on design controls, risk, and change. They do not do the same job.

The practical lesson from both systems is the same. Keep the QMS outside
the model. Use the model to produce a few records the QMS can file:
stable requirement ids, a trace from need to requirement to check, a
named baseline, and a risk line that points at the requirement which
controls it.

## Tidepool qmsOS

Tidepool is a US nonprofit that builds diabetes software. Its public
quality system is a set of Google documents, plus the tools the company
already works in. The April 2025 announcement calls this system
**qmsOS**. The controlled documents themselves use "Tidepool Quality
Management System" and a document index, DOC-9001.

### How it is built

The announcement says the system is built on Google Workspace, Jira,
Confluence, and Slack, and is meant to fit agile development. The design
procedure that is actually in force (SOP-0005, revision 17, effective
8 July 2026) names the design tools as Jira, Google Docs and Drive,
GitHub, and Figma. Slack is a channel for telling people a release went
out. Confluence can hold some process pages, maintained by a subject
expert and approved like any other controlled document (SOP-0001).
Source code lives at [github.com/tidepool-org](https://github.com/tidepool-org).
The procedures live as Google documents. Product source code is a separate GitHub organisation.

Document control is SOP-0001 (revision 15, effective 20 December 2024).
A new document starts as a copy marked `[DRAFT]`, sits in a draft folder,
and moves to a controlled folder only after approval. Folders prefixed
`01 -` through `99 -` are controlled. Folders prefixed `900 -` through
`999 -` are not. The public index, DOC-9001, says of itself that it is a
convenience list and is not under change control.

Approval is a comment in the tool, from an account that has a unique
email, a password, and two-factor authentication, over an encrypted
connection. A finished review ends with the words "Review Complete". An
approval reads `Approved. /s/ Full Name, YYYY-MM-DD`. SOP-0001 says
Google Apps, Jira, Confluence, and GitHub meet that rule. The index's
mapping table (DOC-0042) also names a record, "2020-01-17 Tidepool FDA
Electronic Signature Certification", on the document-control row. That
record was not opened for this note.

Jira is the working record for product work. A requirement is a Jira
issue with its own URL. The issue links to the user need it satisfies,
to the implementation work, and to a test of that implementation. Risk
analysis is written on the issue before it moves to testing. Code that
will ship is reviewed by someone other than the author, as a GitHub pull
request. A production deploy needs a vice-president or the CEO, recorded
on the Jira ticket. GitHub tags name the exact build.

Tidepool calls the combination of Jira, Figma (or a similar design tool),
Google Docs, and GitHub the design and development file. The older US
name was the design history file. A script builds that file from Jira on
a schedule. The work instruction TWI-0021 points at
[release.tidepool.org](https://release.tidepool.org/) for release notes
and at
[github.com/tidepool-org/reports/releases](https://github.com/tidepool-org/reports/releases)
for the generated files. Those release pages were not opened for this
note. DOC-0043 says the organisation still uses the old names (design
history file, device master record) and treats them as the same records
as the ISO names (design and development file, medical device file).

Most of the quality-system documents are under a Creative Commons
Attribution 4.0 licence. The quality manual asks for a credit such as
"This was adapted from the Tidepool Quality System, see tidepool.org/qms."
The software products are a separate matter. The public "how we work"
page says the product code is under a permissive licence such as BSD or
MIT.

### What it covers

The quality manual (DOC-0003, revision 17, effective 2 February 2026)
sets the system against:

- ISO 13485:2016
- US FDA 21 CFR Part 820, which the manual calls the Quality Management
  System Regulation and describes as incorporating ISO 13485:2016 by
  reference, plus FDA-specific requirements
- 21 CFR Part 7 (recalls), Part 803 (medical device reporting), and
  Part 806 (corrections and removals)
- Canadian Medical Devices Regulations
- Australian therapeutic goods requirements

The design procedure also cites IEC 62304:2006 with its 2015 amendment,
AAMI TIR45:2012 (agile practices for medical-device software), and FDA's
software-validation guidance. Risk management is SOP-0006 (revision 15,
effective 23 April 2026). It cites ISO 14971:2019 and ISO/TR 24971:2020.
Each new product has a risk-management plan. Hazards are scored for
severity (1 negligible through 5 catastrophic) and probability. For
glucose-related harm the score can come from Tidepool's own tool (DKAI
and LBGI). The two scores multiply into a colour. Green may ship, and
further reduction is still required where it is technically feasible.
Yellow may ship after the risk has been reduced as far as possible and
senior management has approved it. Red has to come down, or senior
management records a benefit-risk decision. Controls follow the ISO 14971
order: design the hazard out, then add a protection, then warn the user.
The control is verified. A risk-management report is written for a new
product launch.

DOC-0042 (revision 2, effective 11 May 2025) maps the IMDRF SaMD
quality-system document N23 onto ISO 13485:2016 and the US rules the
document lists: 21 CFR 820, 801, 803, 806, 807, 7, and 830. The same
document says EU MDR is not in that map yet.

SOP-0034 (revision 3, effective 17 June 2026) is the risk-based check of
software used to run the quality system, to produce the product, or to
monitor it. It cites ISO 13485 clauses 4.1.6, 7.5.6, and 7.6, and
21 CFR 11.10(a), the Part 11 rule about validating systems that create
electronic records. It does not apply to Tidepool's own product software.
That software follows the design procedure. The index does not show a
separate Part 11 procedure. Part 11, in the documents opened here, is
this tool-validation clause plus the signature convention in SOP-0001.

EU MDR is unfinished in the public index. SOP-0025, "EU MDR Clinical
Evaluation Requirements", is marked "to be written", as are the CE-marking
strategy documents. The public Confluence page, updated 28 October 2025,
says Tidepool is not marketed outside the United States and that the apps
do not have a CE mark.

The index is a full company system. Design control is one part of it.
Beside design, risk, and document control it lists training, CAPA,
complaints, vigilance, recalls, post-market surveillance, purchasing,
supplier control, management review, internal audit, labelling,
cybersecurity, human factors, and clinical investigations. Several of
those entries are marked internal or still to be written.

### How it was certified

Two Tidepool statements describe the certificates. They name different
bodies for the ISO certificate, and this note did not open the
certificate PDFs. The TÜV SÜD certificate search page linked from the
blog rendered as an empty shell.

- The blog of 18 April 2025, and the Business Wire release the same day,
  say qmsOS received ISO 13485:2016 certification from TÜV SÜD America.
  The path was a quotation, an application, and a two-stage audit. Stage 1
  was a readiness review. Stage 2 ran for three days and walked the
  chapters of the standard: management, people, device registration,
  measurement and improvement, post-market surveillance, medical-device
  reporting, corrective and preventive action, design and development,
  production and service, and purchasing. The blog's certificate link
  searches for **QS6 126129 0002 Rev. 00**.
- DOC-0043 (revision 1, effective 2 February 2026) is more specific. It
  says the ISO 13485:2016 certificate is **Q5 126129 0001 Rev. 00**, from
  TÜV SÜD Product Service GmbH, and that a separate MDSAP certificate,
  **QS6 126129 0002 Rev. 00**, from TÜV SÜD America Inc., covers Australia,
  Canada, and the United States rules it lists. One sentence in that
  document writes "21 CFR Part 802". The public Confluence disclosure
  lists Part 803, Part 806, Part 807 Subparts A to D, and Part 820. Those
  two wordings were not reconciled with a certificate.
- DOC-0043 also says FDA's revised Part 820, the Quality Management
  System Regulation, took effect on 2 February 2026, and that Tidepool
  treats its ISO 13485 system as the base for that regulation.

Tidepool Loop's 510(k) clearance (received 23 January 2023, on the
documents page) is a product decision. It is earlier than, and separate
from, the 2025 quality-system announcement.

## GSTT QMS template

[GSTT-CSC/QMS-Template](https://github.com/GSTT-CSC/QMS-Template) is an
empty copy of the quality system used by the Clinical Scientific
Computing team at Guy's and St Thomas' NHS Foundation Trust in London.
The public repo was read at commit `e03bd2c` (12 August 2025), the latest
commit on the default branch on the day of this note. The quality manual
points at a live repository, `GSTT-CSC/CSC-QMS`. That repository was not
readable from here, so the filled-in records and the certificate file
were not checked.

The README says the system has been through 18 internal audits and
3 external ISO 13485 audits by two UK notified bodies. The quality manual
points at a certificate file, `records/certification/MD 796362.pdf`. That
file is not in the public template. Treat the audit counts and the
certificate as the project's own statement.

The README is also direct about what a clone is worth. Copying the
repository does not give you a working QMS. The policies have to be
rewritten for the local team, and then used.

### How it is built

The system is a GitHub repository of Markdown policies, procedures,
templates, and a few records. The licence file is Apache-2.0. Many
procedures still carry the OpenRegulatory template copyright and ask
that the notice be kept. The README credits Innolitics `rdm` for
generating technical documents in project repositories. The templates
in this repo are written with placeholders (`{{device.name}}`, a loop
over requirements, a loop over hazards), which is what a generator would
fill. The `rdm` tool itself was not reviewed.

Document control is CSC-PR-013. A document on `main` is a released
document. Work starts as a GitHub issue, then a branch named
`#ISSUE_SHORT_DESCRIPTION`. A pull request is reviewed by someone other
than the author. For a QMS document the reviewer is the quality
management officer or a quality representative. That person merges.
Permission to merge is held by the quality officer. Versions follow
semantic versioning. Old copies stay available as GitHub releases.
Retention is at least ten years. Records can also live in GitHub issues
and pull requests, SharePoint, or the team website.

A backup is a zip copied by hand to a Teams folder. The only GitHub
Action in the template (`.github/workflows/monthly_backup_issue.yml`)
opens a reminder issue on the first of the month. It does not make the
backup. The README's roadmap still lists self-audit automation, trend
reports, and audit-report generation as future work. One roadmap line
names "ISO 62034:2006" next to ISO 13485. That number does not appear in
the quality manual's standards table or in the procedures read for this
note.

`.github/CODEOWNERS` names four GitHub users as the default reviewers.
Issue templates cover a CAPA, an incident, an audit suggestion, a bug,
and a general issue. The pull-request template asks for the linked
issue, a version bump, and a short risk note: what risk the change
introduces or closes.

### What it covers

The quality manual's standards table lists:

- UK Medical Devices Regulations 2002
- ISO 13485:2016
- ISO 14971:2019
- IEC 62304:2006
- IEC 62366-1:2015 (usability)

The risk procedure also cites the NHS clinical-risk standards DCB0129
and DCB0160. The quality objectives add those NHS standards to the list
the team says it will meet.

The manual says the system applies to standalone software the team
develops and deploys inside the Trust. It says several ISO 13485 clauses
do not apply because there is no hardware, no sterile product, and no
servicing in the hardware sense: contamination control, cleanliness,
servicing, sterile devices, sterilisation, implantables, and control of
monitoring equipment. It also says in-house devices put into service
inside the Trust are exempt from the full UK regulation, and that the
QMS is how the team meets the conditions of that exemption. That is the
manual's statement of the legal position.

The procedure list is the rest of a QMS: design and development,
clinical risk, verification and validation, labelling, surveillance,
feedback, machine-learning operations, third-party software, nonconforming
product, management review, deployment, document control, incidents,
training, CAPA, pull-request review, purchasing, onboarding, change
management, clinical investigation, sensitive data, release, and internal
audit. A code search of the default branch found no "Part 11", "21 CFR",
or "electronic signature". FDA device rules and EU MDR are not in the
standards table. The design procedure does ask the team to record a
class under MEDDEV 2.4/1 (I, IIa, IIb, or III) and an IEC 62304 class
(A, B, or C).

### Design, risk, trace, and release

Design and development (CSC-PR-001) is the procedure closest to the
explorer. Before build, the team writes a proposal, a literature note,
and a classification. Requirements get ids of the form `SRS_001`. Each
change of a requirement is dated and approved. The clinical lead approves
the requirements specification on GitHub. Design-specification items have
their own ids and point at the requirement, or the risk control, they
satisfy. Verification and validation plans are approved before
development. Reviews happen at agreed milestones and are logged as GitHub
issues. The procedure says the team has not written a separate "design
transfer to manufacturing" step. Their reason is that, for this software,
building the software is the manufacturing.

Risk (CSC-PR-002) follows the ISO 14971 loop: plan, hazard log, safety
case, report. Workshops identify hazards. The hazard-log template has a
row per hazard: cause, effect, harm, severity, likelihood, initial risk,
controls, residual likelihood, residual risk. Controls that are not
already requirements get added to the requirements specification. A
clinical safety officer runs this. The officer has to be a registered
clinician with risk training.

Verification (CSC-PR-003) is "did we build it right": unit tests against
the design specification and the risk controls, reviewed by someone who
did not write the tests. The quality manual's target for that procedure
is more than 90 percent code coverage. Validation is "did we build the
right thing": a test for each user requirement that a unit test cannot
cover, plus an install on the hardware the users named.

Change (CSC-PR-021) starts as an issue. The requirements specification
gains a dated line. The hazard log is updated if the change adds risk.
New requirements and new controls need their own checks. Significant
changes, including a move to class III software or a change that makes a
previously excluded ISO clause apply, go to the notified body on an
MDF4900 form, which is in the repo. The procedure's reference table cites
BS EN 62304:2006. One sentence in the same procedure says
"BS EN 62304:2016". Both wordings are in the file.

Release (CSC-PR-025) is a pair of branches, `release-staging/X.X.X` and
`release/X.X.X`. Documents are updated so their scope names that version.
The clinical safety officer signs off by commenting `approved` on the
pull request. Reviewed documents are signed and dated. The merge is
tagged as a GitHub release. The author and approval lines in the template
files are blank. In the procedures that were read, the signature is the
review plus that comment. A Part 11 signature block does not appear in
those files.

The README's purpose includes software and AI as a medical device. That
is product AI: training-data records, bias checks, an MLOps procedure.
It is a different thing from an assistant that drafts the model.

## What System Explorer is

System Explorer is a small SysML v2 browser for a folder of `.sysml`
files. A person places elements by hand and saves named views as JSON
next to the model, so the text and the pictures share one git history.
It checks the model. It is the implementation behind a master's thesis on
making systems engineering usable for a small team. The current guided
activities are a context diagram, stakeholder needs, and system
requirements derived from those needs. The packaged examples are an
insulin pump and a Masterclass infusion pump. Cool Spine is the large
reference model, in its own repository.

The model already has the raw material of a design trace:

- requirement short names such as `<'REQ-123'>`
- derive, satisfy, verify, refine, and trace links, including a
  derivation from a stakeholder need to a system requirement
- a traceability view that highlights one thread
- `verify` on a verification case, read as a check of a requirement

Hosted mode stores projects in a git repository and commits as the
signed-in user. There is no controlled-document procedure, no approval
role, no baseline, no hazard log, and no generated pack an auditor could
take away. Risk, verification, and architecture are still unguided
(roadmap FEAT-005). Change impact and a baseline are still open
(FEAT-008). The README and the vision call the tool open source and say
no MBSE licence is required. `pyproject.toml` does not name an SPDX
licence, and the repository root has no `LICENSE` file.

The assistant can draft SysML and, in hosted mode, those files are
committed as the signed-in user. The vision already says judgment stays
with the team. Nothing in the tool records that a second person accepted
an assistant draft.

## Where they overlap

Design control is the shared ground.

| Design-control idea | In a QMS | In the explorer today |
|---|---|---|
| Design inputs | User needs and requirements, reviewed and approved | Stakeholder needs and system requirements in the model |
| Design outputs | Design specification, architecture, the software | The SysML model and its views |
| Trace | Requirement id to design id to test id to risk control | Derive, satisfy, verify, refine, trace |
| Verification and validation | Plans, results, a person who did not write the test | A `verify` link, and `--check` on the model text |
| Design review | A meeting or a pull request, with a record | A git commit. No review record |
| Design history | A file for one product version | The git history of the model. No named baseline |
| Risk | Hazard log, controls written back as requirements | Not guided yet |
| Change | Impact on requirements and risk, then a new version | A later commit. No impact view |

Everything else in both quality systems sits outside a product model:
training and who is allowed to do the work, management review, internal
audit, CAPA, complaints, vigilance, recalls, purchasing, suppliers,
labelling, post-market surveillance, and the legal decision about what
class the device is. Tidepool and GSTT both keep those as procedures and
records. Neither asks a modelling tool to host them.

## Comparison

| | System Explorer | Tidepool qmsOS | GSTT template |
|---|---|---|---|
| Purpose | Model the product and walk a small team through a few systems-engineering activities | Run a company's medical-device quality system, and publish the procedures so others can adapt them | A starting copy of one NHS team's quality system for in-house software and AI devices |
| Platform | Python package, browser, git. Hosted mode commits back to a repository | Google Docs and Drive, Jira, GitHub, Figma. Confluence and Slack for some pages and messages | One GitHub repository of Markdown. Records can also sit in issues, SharePoint, or a website |
| Standards named | None. It is not written against a device regulation | ISO 13485, ISO 14971, IEC 62304, FDA Part 820 as the QMSR, FDA reporting and recalls, Canada, Australia. EU MDR procedures are still marked to be written. Part 11 appears as a tool-validation citation and a signature convention | UK MDR 2002, ISO 13485, ISO 14971, IEC 62304, IEC 62366-1, NHS DCB0129 and DCB0160. No FDA Part 820 or Part 11 text found |
| Audit or certificate | None | ISO 13485 and MDSAP certificates, numbers in DOC-0043. See the certification section for the two wordings. Product 510(k) is separate | README: 18 internal and 3 external ISO 13485 audits. Certificate file cited, not present in the public template |
| Document control | Files in git. No released-versus-draft state | Draft folder, then an approved copy in a numbered Drive folder. The index lists every public document | `main` is the released copy. Issue, branch, pull request, merge by a quality role. Semantic versions. GitHub releases keep old copies |
| Change control | A later commit. Impact and baselines are open roadmap work | Every design change stays in Jira, Figma, GitHub, or Google Docs. After release, a regulatory check decides whether FDA must be told | An issue, a dated requirements change, a hazard-log update, new tests, a version bump. Large changes go to the notified body |
| Traceability | Short ids and derive / satisfy / verify links, drawn in a view | Jira links from need to requirement to implementation to test. Risk written on the issue | `SRS_001` and design ids that point back. Risk controls copied into the requirements. Hazard-log rows |
| Risk | Not a guided activity | ISO 14971 procedure. Severity 1–5. A risk note on every issue before test. A report at launch | ISO 14971 plus NHS clinical-risk standards. Hazard log, safety case, clinical safety officer |
| Verification and validation | Model checks, and a `verify` link. No test plans or results | Black-box tests in Jira, automated tests that must pass before merge, human-factors and clinical work for validation | Unit tests against design and risk controls. A separate validation test where a unit test cannot decide. Coverage target above 90 percent |
| Approvals | The signed-in user's commit, in hosted mode | A timestamped comment from a two-factor account: "Review Complete" or `Approved. /s/ Name, date`. A vice-president or the CEO approves production | Reviewer is not the author. Release sign-off is the safety officer commenting `approved`. Template signature lines are blank |
| Audit trail | Git history, if the project is in git | Revision history kept in perpetuity in Jira, GitHub, Figma, and Google Drive, plus a generated design-history file | Git history, pull-request review, and release tags. A hand-made zip backup, with a monthly reminder |
| AI | An assistant can draft the model. A person is supposed to judge it. That acceptance is not a separate record | No generative assistant in the procedures that were opened. Risk scoring uses a diabetes-specific calculator | Procedures for building an AI device (data, bias, MLOps). The QMS itself is documents and reviews |
| Cost and licence | No MBSE licence. Described as open source. No SPDX licence in `pyproject.toml`. Hosting and assistant cost are still a roadmap item | Quality documents: CC BY 4.0 with a credit line. The tools around them are ordinary paid services | Apache-2.0 repository. The standards themselves have to be bought. GitHub Team is recommended |

## What to take from them

Ranked by value against effort. The first items use machinery the
explorer already has.

1. **Stay a design record, and point at a QMS.** Highest value, lowest
   effort. Both public systems are large because a company has to train
   people, review the system, buy things, handle complaints, and watch
   the device after release. Copying that into the explorer would make a
   second, weaker QMS. A one-page statement in the project, with a link
   to wherever the team keeps procedures, matches what both examples
   actually do: Tidepool files the design record across Jira and git;
   GSTT keeps procedures in one repository and the device's technical
   file in the device's own repository.

2. **Stable ids and a generated trace table.** High value, low effort.
   Short names and derive / satisfy / verify links already parse. GSTT's
   whole trace is "this id cites that id". Tidepool's whole trace is
   "this issue links to that issue". A table exported from the model,
   need to system requirement to verification, is the record a design
   review can read without opening the diagram. Requirement text that
   changes should keep its id. That is FEAT-008, narrowed to a table.

3. **A named baseline that exports a thin design history.** High value,
   moderate effort. GSTT updates every document's scope to the release
   version and tags git. Tidepool generates a design-history file from
   the issues that shipped. A baseline here is a git tag plus a generated
   pack: the needs, the requirements, the trace table, the views, and the
   commit id. The pack is evidence for one version. The next edit starts
   the next version. This is the other half of FEAT-008.

4. **Write down the review rule, and use it on assistant drafts.** High
   value, low effort. GSTT's document control is a pull request whose
   reviewer is not the author. Tidepool's signature is a comment from a
   two-factor account. Hosted mode already commits as the signed-in user.
   The missing sentence is the policy: a baseline is cut only after a
   second person has accepted the model, and an assistant draft is
   accepted by a person before that. Part 11, with its rules on
   electronic records, is a later question and only matters if a real
   quality system decides to keep those records inside the tool. Tidepool
   spent a procedure on it (SOP-0001 and SOP-0034). It is a poor first
   build.

5. **A small hazard log whose controls are requirements.** Medium value,
   moderate effort. The ISO 14971 shape, in both systems, is a table:
   hazard, harm, severity, likelihood, control, what is left, and a
   pointer from the control to a requirement id. GSTT then copies the
   control into the requirements list. Tidepool writes the risk on the
   same ticket as the requirement, before test. The explorer's roadmap
   already lists risk as the next unguided activity (FEAT-005). A table
   plus a link is enough. A full risk-management file, a safety case, and
   a clinical safety officer are the surrounding QMS, not the model.

Two further items are real and should wait.

**Change impact.** Both procedures require a look at requirements and
risk before a change is approved. That is useful once ids, the trace
table, and the hazard log exist, because those are the things a change
would touch. It is the impact half of FEAT-008.

**Validation of the tool.** If a team ever used the explorer to hold
design-control records, their QMS would have to validate the explorer, the
way Tidepool validates QMS software under SOP-0034 and the way GSTT
requires a validation record for third-party software such as GitHub.
That validation belongs to the team that adopts the tool. Shipping a
short intended-use statement and a list of what the tool does not check
would help them. It does not make the explorer certified, and it does not
make an assistant draft into a reviewed record.

Regulatory classification of an example device (FEAT-016) is a different
task. It tells a team which duties apply. This note is about the records
those duties ask for.

## What this note did not check

- The TÜV certificate PDFs. The numbers Q5 126129 0001 and QS6 126129 0002
  are from Tidepool DOC-0043. The April 2025 blog attributes the ISO
  certificate to TÜV SÜD America and links a search for the QS6 number,
  which DOC-0043 calls the MDSAP certificate.
- DOC-0043's single mention of "21 CFR Part 802", set against the
  Confluence page's list, which includes Part 803.
- The generated design-history files at `tidepool-org/reports`, and the
  release notes at release.tidepool.org. TWI-0021 points at both.
- DOC-0001, the design-process overview. The export request was refused.
  SOP-0005 is the procedure that was read.
- Every Tidepool document in the index. Internal documents are listed and
  were not opened. EU MDR entries are marked "to be written".
- GSTT's audit counts, and the certificate file named in the quality
  manual. The file is not in the public template. The live `CSC-QMS`
  repository was not readable.
- GSTT procedures that are outside design, risk, verification, change,
  release, document control, and pull-request review. The standards list
  is from the quality manual. The "no Part 11 text" finding is a code
  search of the default branch plus the files that were read.
- Whether "ISO 62034:2006" and "BS EN 62304:2016" in the GSTT text are
  typos. They are reported as written.
- A licence for System Explorer beyond the words "open source" in the
  README and the vision. No SPDX field and no root `LICENSE` file were
  found.

## Sources

Tidepool, read 2 December 2026:

- [qmsOS certification announcement, 18 April 2025](https://www.tidepool.org/blog/tidepools-open-source-qms-gets-iso-13485-certified)
- [Business Wire release, 18 April 2025](https://www.businesswire.com/news/home/20250418072247/en/Tidepool-Achieves-ISO-13485-Certification-for-Open-Source-Quality-Management-System)
- [How we work, with links to the public procedures](https://www.tidepool.org/open)
- [Documents and disclosures, including the Loop 510(k) and the quality-system index](https://www.tidepool.org/documents)
- [DOC-9001 Quality System Index](https://docs.google.com/document/d/1gzzib1GIKDbA0FDlEXZ6jAbEi11VMQb5o0WNo3lPeZ0/edit)
- [DOC-0003 Quality Manual, revision 17, effective 2 February 2026](https://docs.google.com/document/d/1Mw3ZYejaCVTqOW0eWC27hYiTcrTdc0LRmQ-S5khna30/edit)
- [SOP-0001 Control of Documents, revision 15, effective 20 December 2024](https://docs.google.com/document/d/10EC5B4FWYvhCOsxM3cRXgy1Up77ulc_XwITCt0VjWZw/edit)
- [SOP-0005 Design, Development and Release, revision 17, effective 8 July 2026](https://docs.google.com/document/d/19vWtyDNesVyxE5gKXwppgRGWvn-EXrttCLJH5nRys1U/edit)
- [SOP-0006 Risk Management, revision 15, effective 23 April 2026](https://docs.google.com/document/d/17mb--4AeFVAgNJLEIE6obXIVjeu0ST7i2cYAsziu8Vc/edit)
- [SOP-0034 Validation of Software Tools and Services, revision 3, effective 17 June 2026](https://docs.google.com/document/d/17dXOEH4BcHZPcFhHX_zJSr3Pzwpbteu1gU7tG7zJvgM/edit)
- [DOC-0042 IMDRF, ISO 13485, and US FDA mapping, revision 2, effective 11 May 2025](https://docs.google.com/document/d/1uBocIBHONkTCOBQtXVR0aOUgbEE_kvv0/edit)
- [DOC-0043 QMSR implementation, revision 1, effective 2 February 2026](https://docs.google.com/document/d/1qehkbtwSX7wTPr9TuqCW-0y3KKEHqv78OSOjI1nkR84/edit)
- [TWI-0021 Design and development files, revision 2, effective 11 November 2024](https://docs.google.com/document/d/1PCOqvAl5G3mOr0MyB2--gq_jyxpqmOmcvHB84Y_w72w/edit)
- [Regulatory disclosures on Confluence, updated 28 October 2025](https://tidepool.atlassian.net/wiki/spaces/PUBSEC/pages/862128425/Regulatory+disclosures)
- Certificate search linked from the blog, which did not render a certificate: [TÜV SÜD certificate explorer for QS6 126129 0002 Rev. 00](https://www.tuvsud.com/en-us/services/product-certification/ps-cert/?q=QS6+126129+0002+Rev.+00)

GSTT, public template at commit [`e03bd2c`](https://github.com/GSTT-CSC/QMS-Template/commit/e03bd2c8f4cd22939db506c965d5d2b0c9b07918) (12 August 2025):

- [README](https://github.com/GSTT-CSC/QMS-Template/blob/e03bd2c8f4cd22939db506c965d5d2b0c9b07918/README.md)
- [Work instruction](https://github.com/GSTT-CSC/QMS-Template/blob/e03bd2c8f4cd22939db506c965d5d2b0c9b07918/Work-Instruction.md)
- [CSC-PL-001 Quality Manual](https://github.com/GSTT-CSC/QMS-Template/blob/e03bd2c8f4cd22939db506c965d5d2b0c9b07918/CSC-PL-001-Quality-Manual.md)
- [CSC-PR-013 Document and Record Control](https://github.com/GSTT-CSC/QMS-Template/blob/e03bd2c8f4cd22939db506c965d5d2b0c9b07918/CSC-PR-013-Document-Record-Control.md)
- [CSC-PR-001 Design and Development](https://github.com/GSTT-CSC/QMS-Template/blob/e03bd2c8f4cd22939db506c965d5d2b0c9b07918/CSC-PR-001-Design-and-Development.md)
- [CSC-PR-002 Clinical Risk Management](https://github.com/GSTT-CSC/QMS-Template/blob/e03bd2c8f4cd22939db506c965d5d2b0c9b07918/CSC-PR-002-Clinical-Risk-Management-System.md)
- [CSC-PR-003 Verification and Validation](https://github.com/GSTT-CSC/QMS-Template/blob/e03bd2c8f4cd22939db506c965d5d2b0c9b07918/CSC-PR-003-Verification-and-Validation.md)
- [CSC-PR-017 Reviewing GitHub pull requests](https://github.com/GSTT-CSC/QMS-Template/blob/e03bd2c8f4cd22939db506c965d5d2b0c9b07918/CSC-PR-017-Reviewing-GitHub-Pull-Requests.md)
- [CSC-PR-021 Change Management](https://github.com/GSTT-CSC/QMS-Template/blob/e03bd2c8f4cd22939db506c965d5d2b0c9b07918/CSC-PR-021-Change-Management.md)
- [CSC-PR-025 Software Release Guidelines](https://github.com/GSTT-CSC/QMS-Template/blob/e03bd2c8f4cd22939db506c965d5d2b0c9b07918/CSC-PR-025-Software-Release-Guidelines.md)
- [CSC-F-010 System requirements template](https://github.com/GSTT-CSC/QMS-Template/blob/e03bd2c8f4cd22939db506c965d5d2b0c9b07918/CSC-F-010-System-Requirements-Template.md)
- [CSC-F-013 Hazard log template](https://github.com/GSTT-CSC/QMS-Template/blob/e03bd2c8f4cd22939db506c965d5d2b0c9b07918/CSC-F-013-Hazard-Log-Template.md)
- [Pull-request template, issue templates, CODEOWNERS, and the monthly backup workflow](https://github.com/GSTT-CSC/QMS-Template/tree/e03bd2c8f4cd22939db506c965d5d2b0c9b07918/.github)

System Explorer, this repository: [README.md](../../README.md),
[VISION.md](../../VISION.md), [FEATURES.md](../../FEATURES.md),
[ROADMAP.md](../../ROADMAP.md),
[docs/adr/0007-git-backed-projects.md](../adr/0007-git-backed-projects.md).
