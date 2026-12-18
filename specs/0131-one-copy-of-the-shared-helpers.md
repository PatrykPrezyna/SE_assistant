# Spec 0131: One copy of the shared helpers

**Status:** Implemented
**Date:** 2026-12-18

Requirements: REQ-CLI-008.

Simplification review items T1-4, T1-5, and T1-7. No new behavior.

## Problem

Three small helpers were copied, so a later edit of one copy could
disagree with the others.

- `model_edit.py`, `stakeholder_edit.py`, `element_edit.py`, and
  `context_edit.py` each defined `_err(message)` as
  `{"ok": False, "error": message}`.
- `overview._cap_doc` was `overview._show` with the limit fixed at
  `DOC_CAP` (300).
- The test helper `_load_stakeholder_tool` was
  `_load_methodology_tool("stakeholder_analysis.py")`. Both load the
  file under the module name `stakeholder_analysis` and neither stores
  the module in `sys.modules`.

## Decision

- `_err` stays defined in `model_edit.py`. The other three modules
  import that function. `model_edit` still imports them only inside a
  function, so the import does not cycle. A refused edit is the same
  dict as before.
- A snapshot stores a requirement's text with `_show(doc, DOC_CAP)`.
  `_cap_doc` is deleted. Whitespace is still collapsed, and a longer
  text is still cut to 300 characters with `…`.
- Every test that loaded the stakeholder script calls
  `_load_methodology_tool("stakeholder_analysis.py")`.
  `_load_stakeholder_tool` is deleted. The module name stays
  `stakeholder_analysis`. A second load is a new module, as it was:
  no test reads a cached `stakeholder_analysis`.

## Not in scope

- Moving a yaml register into `.sysml` (spec 0113). That behavior is
  unchanged.
- The loaders inside the activity scripts. Each of those still loads
  stakeholder analysis under its own module name (spec 0129).
- `methodology/competitive_benchmarking.py`'s `_error`, and
  `methodology/model_record.py`'s `_show`. Those are different functions.

## Tests

- `SharedEditHelperTests.test_the_edit_modules_share_one_error_object`
- `SharedEditHelperTests.test_a_requirement_doc_is_capped_with_show`
- `SharedEditHelperTests.test_the_stakeholder_script_loads_by_file_name_without_a_cache`
- The suites that already cover the results:
  `ModelEditTests`, `StakeholderViewEditTests`, `ElementEditTests`,
  `ContextEditTests`, `OverviewProgressTests`, `StakeholderAnalysisTests`.
