## Summary

## Spec-driven checklist

- [ ] Starts from or updates a spec in `specs/`
- [ ] Adds or updates requirement ids in `REQUIREMENTS.md`, each with the test that verifies it (`none` if there is no test yet)
- [ ] Updates `FEATURES.md` when behavior changes
- [ ] Updates `KNOWN_BUGS.md` when a defect is fixed or found
- [ ] Updates `ROADMAP.md` when a backlog item changes
- [ ] Every commit raises the version in `src/system_explorer/version.py` (third number; second for a major feature) and adds its `## [X.Y.Z] - date` section to `CHANGELOG.md`
- [ ] Adds a test in `tests/test_system_explorer.py` for a new feature
- [ ] `python tests/test_system_explorer.py -v` was run

## Notes
