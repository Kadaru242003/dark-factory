# Optimizer notes, stage 3
- Done: stage-3/planner_policy.py select_plan(..., requires) and select_baseline; worked example (REQ-12) checked: 3 slots move api, worker, libz together; 2 slots leave it open.
- Interface: requires = {pkg: [(version_text, [(dep_pkg, range_dict)])]} for every release incl. yanked.
- Measured: see OBJECTIVE.md. Pending: rerun on the real service when the builder names a candidate.
