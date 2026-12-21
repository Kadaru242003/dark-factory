# Optimizer notes, stage 3
- Done: stage-3/planner_policy.py select_plan(..., requires) and select_baseline; worked example (REQ-12) checked: 3 slots move api, worker, libz together; 2 slots leave it open.
- Interface: requires = {pkg: [(version_text, [(dep_pkg, range_dict)])]} for every release incl. yanked.
- Measured: see OBJECTIVE.md. Pending: rerun on the real service when the builder names a candidate.
- Rescore at 5b26b11 (factory/rescore.py, 24 fresh seeds, copy in evidence/stage-3/optimizer-rescore/): never worse than the baseline on any seed. Largest shared quarter seed 2: baseline 1,634,217,491, candidate 455.5M.
- REQ-10 holds per seed on these quarters. The tester's single small-quarter tie case (seed 11) was fixed by the fewest-upgrades tie-break (dd9c833).
