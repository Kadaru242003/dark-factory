# Stage 3 objective: quarter loss (lower is better)
Policies: baseline = starting policy (`select_baseline` in stage-3/planner_policy.py, measurement only); candidate = `select_plan` (served).
One-seed command (rescore.py): `python3 evidence/stage-3/tools/one.py {seed} {policy}` -> {"value": loss, "rule_breaks": 0, "seconds": s}
Method: offline simulator evidence/stage-3/tools/osim.py mirrors world_3 truth/loss (releases with requires, yanks, freezes, slot sharing, bundle profiles standard/shared/staggered by seed%3) and asserts rule 3 (requirements of and on moved packages) and rule 4 (exact search for a fitting closing set when slots are left) on every day of every quarter. Tuning seeds 401-412, reporting seeds 501-512. Policy: candidates are single upgrades or repaired sets of one deployment; best net gain per new slot, shared-slot bonus, middle-version tie-break; exact fallback before any slot is left unused. Only constants searched on the tuning seeds: narrow-search depth (3 -> 5) and node budget (80 -> 250).
Worst select_plan call on the largest quarter (300 deployments, 180 days): 0.12 s.

Reporting seeds (baseline candidate gap-closed):
501 178016537 57215305 67.9%
502 350282499 90718868 74.1%
503 359180865 96734494 73.1%
504 174092331 66864569 61.6%
505 266719163 69557581 73.9%
506 305411692 75306575 75.3%
507 261092703 94143861 63.9%
508 455065652 121209198 73.4%
509 342342280 88096279 74.3%
510 291171399 64318998 77.9%
511 288889421 87230081 69.8%
512 409700760 102598658 75.0%
total 3681965302 1013994467 72.5%

Tuning seeds: total 3610588350 -> 1134586326 (68.6%), 12 of 12 better.
