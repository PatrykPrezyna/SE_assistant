# Spec 0012: Stakeholder analysis improvements

**Status:** Implemented
**Date:** 2026-11-30

Depends on the stakeholder-analysis activity in
`methodology/product-development.yaml` and
`methodology/stakeholder_analysis.py` (REQ-ASSIST-005). This change stays
out of `src/system_explorer/app.py`, `projects.py`, and `cloud.py`.

## Summary

Three small changes to the first guided activity:

1. A method step asks who uses the product, who is affected by it, who
   pays for it, who regulates it, who maintains it, and who develops it.
   `check` prints the roles that look uncovered. That list does not change
   the exit code.
2. Each stakeholder may set `interacts: true` or `false`. Stakeholders
   care about the system. Actors interact with it, and an actor need not
   be a person. The flag is written as a Boolean attribute the explorer
   already displays.
3. `check` prints light wording notes on user needs. The notes do not
   change the exit code. A need says why. It does not have to say
   "shall", give a unit, or use EARS. Those belong on system requirements
   (still FEAT-023, REQ-VAL-004).

Category tags are optional. `customer`, `internal`, and `regulatory`
still specialize the matching abstract part def. `other` and an unset
category specialize `Stakeholder` and do not leave the activity open.

## Why `interacts` is an attribute

The register field is written as:

```
attribute interacts : Boolean = true;
```

or `false`. When the key is omitted, the part def has no such line.

The explorer already parses `attribute <name> : <Type> = <value>;` inside
a part def and stores `interacts : Boolean = true` on the node's
attribute list. The viewer draws that compartment. The activity editor
already emits the same shape (`attribute yes : Boolean;`). A sentence
inside `doc` would hide a yes/no fact in the description. This needs no
parser change.

The type is unqualified `Boolean`, the same spelling the activity editor
uses. The explorer does not resolve `Boolean` and does not warn, because
the statement starts with the known keyword `attribute`. A
`ScalarValues::Boolean` import is a separate gap (FEAT-021). This change
stays in the dialect the explorer already shows.

## EARS requirements

- **REQ-ASSIST-005** (updated). The stakeholder-analysis script shall
  check a register without writing, and when `apply` runs the system
  shall write `stakeholders.sysml`, `user_needs.sysml`, and
  `process/state.yaml` for a well-formed register, shall leave the
  activity open when a stakeholder has no user need, and if the register
  is malformed then the system shall write no SysML.
- **REQ-ASSIST-008.** When the register lists at least one stakeholder,
  the system shall print each role from the who-is-missing step that
  looks uncovered, and the system shall not change the exit code because
  a role looks uncovered. Where the register has no stakeholders, the
  system shall not print that list.
- **REQ-ASSIST-009.** Where a stakeholder sets `interacts` to true or
  false, the system shall write `attribute interacts : Boolean =
  <value>;` on that stakeholder's part def. Where `interacts` is
  omitted, the system shall write no such attribute. If `interacts` is
  not a boolean, then the system shall write no SysML.
- **REQ-ASSIST-010.** When a user need has empty text, fewer than four
  words, a vague word, the word "and" or "or" with spaces around it, or
  a named component or technology, the system shall print a wording
  note, and the system shall not change the exit code because of that
  note. The system shall not require the word "shall", a unit, or EARS
  on a user need.
- **REQ-ASSIST-011.** Where a stakeholder's category is `customer`,
  `internal`, or `regulatory`, the system shall specialize the matching
  abstract part def. Where the category is `other` or unset, the system
  shall specialize `Stakeholder`, and the system shall not leave the
  activity open for that reason.

`check` and `apply` both print the two notes. Neither command stores the
notes in `process/state.yaml`. `check` still writes no files. Exit codes
stay 0 (every exit rule met), 2 (activity open), and 1 (malformed). The
exit rules are `has-stakeholder` and `each-has-need`. The old
`each-categorized` rule is not an exit rule. A methodology file that
still lists it is malformed, which is the same response the tool already
gives for an exit rule it does not check.

## Who might be missing

The method step asks the six questions. The note is a keyword check, not
a claim that the list is complete. The tool does not invent stakeholders.

A role looks covered when one stakeholder matches. Two word lists:

- **Name words** match the stakeholder's name only, after splitting
  UpperCamelCase (`NotifiedBody` → "notified body"). A word in someone
  else's description does not count. "Uses the device on a patient" does
  not cover "who is affected".
- **Text words** match that stakeholder's description, category id, and
  category label. Need text is not scanned.

The category ids `customer` and `internal` are not in any list, so
tagging someone customer does not cover "uses", "affected", or "pays".
The id `regulatory` is in the regulates list, so that tag does cover
"who regulates".

| Role line | Name words | Text words |
|---|---|---|
| who uses the product | user, users, operator, operators, clinician, clinicians | use, uses, using, operate, operates, operating, operator, user |
| who is affected by the product | patient, patients, bystander, bystanders | affected, affects |
| who pays for the product | payer, payers, buyer, buyers, purchaser, purchasers | pay, pays, paying, payer, purchase, purchases, buyer, fund, funds, funding |
| who regulates the product | regulator, regulators, notified, authority, authorities | regulate, regulates, regulating, regulation, regulatory, regulator, notified |
| who maintains the product | maintainer, maintainers, technician, technicians | maintain, maintains, maintaining, maintenance, repair, repairs |
| who develops the product | developer, developers, engineer, engineers, designer, designers | develop, develops, developing, development, developer, engineer |

Match is case-insensitive, on whole words. Uncovered roles are printed
as a bullet list under "Who might be missing (does not block done):".
When every role matches, the section says "none".

## Need wording

Notes are printed under "Need wording (does not block done):". Text is
compared after collapsing whitespace. Empty text produces only the empty
note. A need with empty text still counts toward `each-has-need`: the
exit rule is about a need being present, and the note is about how it
is written. A missing `text` key, or a `text` that is not a string, is
still a malformed register.

- **Empty.** No words left after collapsing whitespace.
- **Very short.** Fewer than four words.
- **Vague.** `user-friendly`, `user friendly`, `easy to use`, `fast`,
  `easy`, `adequate`, `flexible`, `intuitive`, `robust`, `seamless`,
  `efficient`, `simple`, `convenient`. A phrase is reported instead of
  the shorter word inside it.
- **Split.** A lowercase or mixed-case ` and ` or ` or ` (spaces
  required). "standard" does not match.
- **Design.** `sensor`, `motor`, `valve`, `microcontroller`,
  `processor`, `software`, `firmware`, `algorithm`, `bluetooth`,
  `wifi`, `wi-fi`, `battery`, `screen`, `display`, `button`,
  `database`, `pcb`, `actuator`, `server`.

The design note says a need says why and a system requirement says what.
The script never looks for "shall", for a unit, or for an EARS pattern
such as "When" / "While" / "Where".

## Categories and the example

`other` is a recognized tag and not a fourth abstract part def. The doc
line says `Category: Other.` or `Category: not set.` (spec 0071 keeps
only `Category: Other.`). The three category
part defs are unchanged.

The worked example adds `Patient`. The surgeon uses the device on a
patient, so the patient is a stakeholder with a stake in the tissue
temperature (`NEED-5`, `SafeTissueTemperature`). `Surgeon` and `Patient`
set `interacts: true` (the device is used by the surgeon and acts on
the patient). `SystemsEngineer` and `NotifiedBody` set `interacts:
false`. Existing need ids `NEED-1` through `NEED-4` stay. The example
is still done. The note lists who pays and who maintains, because the
register has nobody in those roles.

## Tests

In `tests/test_system_explorer.py`:

| Requirement | Test |
|---|---|
| REQ-ASSIST-005 | `StakeholderAnalysisTests.test_methodology_file_declares_steps_and_exit_rules`, `test_check_example_is_done_and_does_not_write`, `test_apply_reproduces_the_example`, `test_example_parses_without_warnings`, `test_missing_need_stays_open_and_still_writes_the_model`, `test_bad_category_does_not_change_the_model`, `test_duplicate_need_id_is_an_error`, `test_missing_register_check_writes_nothing_and_apply_creates_a_template` |
| REQ-ASSIST-008 | `test_uncovered_roles_do_not_change_the_exit`, `test_covered_roles_print_none`, `test_check_example_is_done_and_does_not_write`, `test_missing_register_check_writes_nothing_and_apply_creates_a_template` |
| REQ-ASSIST-009 | `test_interacts_is_a_boolean_attribute`, `test_bad_interacts_does_not_change_the_model`, `test_example_parses_without_warnings` |
| REQ-ASSIST-010 | `test_wording_hints_do_not_change_the_exit`, `test_notes_stay_when_the_activity_is_open` |
| REQ-ASSIST-011 | `test_missing_category_specializes_the_base_stakeholder`, `test_other_and_unset_are_done`, `test_example_parses_without_warnings`, `test_bad_category_does_not_change_the_model` |

There is no separate methodology test module. The activity is covered by
`StakeholderAnalysisTests` in `tests/test_system_explorer.py`.

## Non-goals

- No EARS checker, no "shall" rule, and no unit rule on user needs.
  FEAT-023 remains open for system-requirement text.
- No new stakeholder is added by the tool. The note only names roles.
- No `Other` part def.
- No change to the explorer parser, the hosted password, or Cool Spine
  editing.
