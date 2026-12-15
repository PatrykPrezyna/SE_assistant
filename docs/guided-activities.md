# Guided activities

Eight process steps live outside the viewer. They are declared in
[`methodology/product-development.yaml`](../methodology/product-development.yaml),
in the order of the INCOSE handbook. Each has one method or more with a
named source, and a reference to the source activities, tasks and method
steps it carries out, by their ids in the two source extractions (spec
0095). Each script reads its list from the `.sysml` files of the model
folder, in standard SysML v2, and changes it there in place. You can edit
the same files by hand (spec 0113). `process/` holds only the state of the
work.

| # | Activity | Command (add `check` or `apply` and the model folder) |
| --- | --- | --- |
| 1 | Identify stakeholders | `python methodology/stakeholder_analysis.py` |
| 2 | Define the system context | `python methodology/context_diagram.py` |
| 3 | Define operational scenarios | `python methodology/operational_scenarios.py` |
| 4 | Define stakeholder needs | `python methodology/stakeholder_analysis.py ... --activity needs` |
| 5 | Benchmark competitive products | `python methodology/competitive_benchmarking.py` |
| 6 | Define system requirements | `python methodology/system_requirements.py` |
| 7 | Decompose the system | `python methodology/system_architecture.py` |
| 8 | Define the interfaces | `python methodology/system_architecture.py ... --activity interfaces` |

```
python methodology/stakeholder_analysis.py check methodology/example
python methodology/stakeholder_analysis.py apply methodology/example
python -m system_explorer methodology/example
```

`check` prints the method, which exit rules are still open, and notes
that do not change the result, such as guiding questions that nobody on
the stakeholder list answers. It does not write files. `apply` writes
what changed in the SysML, the activity's view, and its state under `process/`. Exit
code 0 means the activity is done, 2 means it is still open, and 1 means
the list is malformed or cannot be changed safely. `methodology/example` is a small infusion
pump taken through all eight activities. Open that folder with
`system-explorer` and choose the **Stakeholders**, **Context**,
**Competitive benchmark**, **System requirements**, **Decomposition**, or **Interconnections**
view. Drag a box to place it; the next apply keeps that position.
Details are in [FEATURES.md](../FEATURES.md) under *Guided activities*.

A project from before spec 0113 has its lists in `process/*.yaml` too. The
first `apply` moves them into the model and deletes them. When the two
disagree, the report lists the differences; apply again with
`--keep register` or `--keep model`.

A need was called a user need until spec 0025. A folder that still has
`user_needs.sysml` opens, and the next apply writes
`stakeholder_needs.sysml` and removes the old file.
