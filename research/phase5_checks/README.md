# Phase 5 Part 2 checks (removed from the package in 0.5.0)

`scope.py` (scope_check), `conflicts.py` (conflict_check) and `evidence.py` (grade_evidence) were off in every
profile: each failed its own acceptance test (docs/phase5_part2_step1_results.md, step2, step3). In 0.5.0 they left
`src/redstring/` (docs/v0.5.0_design.md E). Their unit tests still run here:

    python -m pytest research/phase5_checks

The tests of their wiring into `ask` are skipped: `ask` no longer calls them. The setting names are accepted,
ignored and warned about in 0.5.x (`redstring.profiles.REMOVED`), and unknown from 0.6.0. To reproduce the Phase 5
Part 2 runs (`research/phase5_grade.py`, the scope and conflict runs of `research/northstar.py`), use v0.4.1.
