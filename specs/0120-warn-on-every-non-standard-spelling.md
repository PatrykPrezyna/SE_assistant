# Spec 0120: Warn on every non-standard spelling

**Status:** Implemented
**Date:** 2026-12-16

Requirements: REQ-VAL-013, REQ-PARSE-011. Closes the second half of BUG-062.

## Problem

Spec 0102 gives a warning for `actor def` and for an unquoted hyphen in
`satisfy`. The parser reads more spellings that the reference parser rejects,
and says nothing about them. A team sees a clean check and a drawn model, and
the text is not SysML v2.

## How the spellings were found

Every pattern the parser accepts was sent to the pilot parser in a small
model of its own (conda env `sysml`, 2026-12-16, about 440 models):

- each declaration pattern (`RE_PACKAGE`, `RE_PART_DEF`, `RE_USAGE`,
  `RE_ATTR`, `RE_DIRECTED_ATTR`, `RE_REFERENCE_USAGE`, `RE_STAKEHOLDER`,
  `RE_USE_CASE_USAGE`) with each optional part: short id, redefinition,
  several types, multiplicity, default and value;
- each reference pattern (`RE_SATISFY`, `RE_VERIFY`, `RE_DERIVE`,
  `RE_CONNECTION_END`, `RE_BOOK_DEPENDENCY`) with a plain, quoted, hyphenated
  and qualified name at each end;
- the connection forms, the state machine forms, and every activity form,
  with the guards of a decision after each kind of statement;
- comments, docs, strings, imports and statement ends;
- each of 170 candidate words as a name;
- the matrix of these statements in each body the parser reads: 56
  statements in 27 bodies, 1,512 models.

The pilot parser rejects 326 models of the matrix. Each of them has a dialect
warning, or its statement is in the list of statements that are not shown, or
the reason is one of the meanings listed below. No accepted model has a
dialect warning.

## The spellings that warn

Each keeps drawing as before. Each warning has the file, the line and the
standard spelling, and contains `DIALECT_MARK`.

| Read | Standard spelling |
|---|---|
| `actor def X` | `part def X` and `actor x : X;` |
| an unquoted hyphen in a reference, at either end and in any segment of a qualified name: `satisfy`, `verify`, `#derivation dependency`, an end of a `#derivation connection`, `#refinement dependency`, `#trace dependency`, the type of a usage, `:>` | quotes: `'REQ-1'`, `Reqs::'REQ-1'` |
| a reserved word as a name (`part filter : Filter;`) | `part 'filter' : Filter;` |
| a name that starts with a digit or has a letter outside A to Z | quotes |
| `verify` outside the `objective` of a verification def, and `verify ... by` | `objective { verify X; }` |
| `satisfy X`, `verify X`, or a derivation connection, where X is a requirement **definition** | `satisfy requirement : X;` |
| `actor` or `subject` in an action | `ref part x : X;` |
| `stakeholder` outside a requirement | in the requirement |
| an `actor`, `stakeholder` or parameter with no `subject` before it | `subject` first |
| a second `subject` in a use case or a requirement | one subject |
| a usage in a port that is not a port, an attribute or a direction | `ref` before it |
| a comma at the end of a list (`part def X :> A, ;`) | no comma |
| `connection c : a to b;` | `connection c connect a to b;` |
| `if` or `else` that does not stand right after its `decide` | right after it |
| a guard or value of several words without quotes or operator | a quoted text or name |
| a succession to a `fork`, `join`, `merge` or `decide` without a name | give it a name |
| `flow a to b;` without the item | `flow a.item to b.item;` |
| `part :>> <'x'> y` | `part <'x'> :>> y` |
| a statement without `;`, and a `;` that ends nothing | |
| `import X::*;` without `private` or `public` | `private import X::*;` |

A statement that the explorer does not read gives no dialect warning, for
example an `actor` in a part def or a `transition` in a use case. It is in the
list of spec 0119. An item flow is read and not drawn, so it can be in both.

## What the parser now also reads

A warning must not name a spelling that makes the element disappear. So these
standard spellings are read now:

- a name in quotes that needs none or is a reserved word: `part 'filter' : Filter;`
- a qualified reference with quoted segments: `satisfy Reqs::'REQ-1';`
- `satisfy requirement : X;` and `verify requirement : X;`
- a package with a quoted name, and `library package`.

A quoted name with a space is still not drawn (BUG-059).

## What the tool writes

- A sub-activity wrote its lanes as `actor`. It writes `ref part`.
- A step, role, part or connection whose name is a reserved word is written
  in quotes, by the activity editor and by the Activity tools.
- A guard of several words is written as one name: "battery low" becomes
  `batteryLow`, declared as a `Boolean`.

## What still gives no warning

These are not spellings. The check would need the meaning of names:

- a name used without an `import` of its package (the explorer looks in all
  files);
- `#derivation`, `#refinement` or `#trace` without the library import or the
  metadata definition;
- a name in a guard or a value that nothing declares;
- a type of the wrong kind (a port typed by a part);
- a name that an element inherits and declares again;
- a statement the explorer does not read (spec 0119 lists those), which
  includes a connection named with a reserved word such as `'connect'`.

The reference parser is still the check that decides (REQ-VAL-003).

## Tests

`DialectSpellingTests`, and `DialectWarningTests` of spec 0102.
