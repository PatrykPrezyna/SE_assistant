# Spec 0127: Shared helpers in the methodology scripts

**Status:** Implemented
**Date:** 2026-12-18

Requirements: REQ-ACTV-046.

## Problem

The same small helpers were copied in the activity scripts:
`_point`, `_relative_path`, `_reject_doc`, `Result`, `_ancestors`, and
`_top_left`. A fix in one copy could miss the others. The scripts are
loaded by file path (`assistant/tools.py`, `methodology_module`), and each
one loads stakeholder analysis under its own module name.

## Decision

- `methodology/model_record.py` holds `Result`, `relative_path`,
  `reject_doc`, `point`, and `top_left`. `methodology/sysml_text.py` holds
  `ancestors`. Every script already imports those two modules after adding
  its folder to `sys.path`.
- A script keeps the name it already called (`Result`, `_relative_path`,
  `_reject_doc`, `_point`, `_ancestors`, `_top_left`) and passes its own
  box size and its own methodology error. The error is the
  `MethodologyError` of the stakeholder-analysis module that script loaded.
- `Result` carries `code`, `report`, `files`, and `removed`. Describe the
  project keeps its own result, with `code`, `report`, and `files`.
- The traceability view in `src/system_explorer/traceability.py` keeps its
  own `_point`, so the explorer package does not import `methodology/`.

## Left in each script

These were compared and are not the same function, so they stay:

- `_sa()` and the other loaders of stakeholder analysis. The module name
  differs (`stakeholder_analysis_for_context`,
  `stakeholder_analysis_for_architecture`, and the rest), and each copy has
  its own `MethodologyError`.
- `_context_tool()`. Operational scenarios load `context_for_scenarios`;
  the architecture loads `context_for_architecture`.
- `load_methodology()`. Each script checks a different activity.

`check`, `apply`, `--keep`, the report text, and the result fields stay as
they are. The move of a register into the model (`settle`, `keep`) is
untouched.

## Tests

- `SharedMethodologyHelperTests`
- The activity suites (`StakeholderAnalysisTests`, `ContextDiagramTests`,
  `OperationalScenariosTests`, `SystemRequirementsTests`,
  `SystemArchitectureTests`, `SingleSourceTests`) and a diff of `check`
  on the projects in `projects/`.
