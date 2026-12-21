# Stage 3 objective: quarter loss (lower is better)
Policies: baseline = starting policy (`select_baseline` in stage-3/planner_policy.py, measurement only); candidate = `select_plan` (served).
One-seed command (rescore.py): `python3 evidence/stage-3/tools/one.py {seed} {policy}` -> {"value": loss, "rule_breaks": 0, "seconds": s}
Method: offline simulator evidence/stage-3/tools/osim.py mirrors world_3 truth/loss (releases with requires, yanks, freezes, slot sharing, bundle profiles standard/shared/staggered by seed%3) and asserts rule 3 (requirements of and on moved packages) and rule 4 (exact search for a fitting closing set when slots are left) on every day of every quarter. Tuning seeds 401-412, reporting seeds 501-512. Policy: candidates are single upgrades or repaired sets of one deployment; best net gain per new slot, shared-slot bonus, middle-version tie-break; exact fallback before any slot is left unused. Only constants searched on the tuning seeds: narrow-search depth (3 -> 5) and node budget (80 -> 250).
Worst select_plan call on the largest quarter (300 deployments, 180 days): 0.12 s.

Reporting seeds (baseline candidate gap-closed), after the shared-slot bonus over sets and the fewest-upgrades tie-break:
501 178016537 55692790 68.7%
502 350282499 78589786 77.6%
503 359180865 87615489 75.6%
504 174092331 65252600 62.5%
505 266719163 50304498 81.1%
506 305411692 68101253 77.7%
507 261092703 94214342 63.9%
508 455065652 116834478 74.3%
509 342342280 84288735 75.4%
510 291171399 60887151 79.1%
511 288889421 79600292 72.4%
512 409700760 93953076 77.1%
total 3681965302 935334490 74.6%  (12 of 12 better)
Spec tests test_policy3 and test_plans3 (39) pass against the service at this policy; worst select_plan call 0.2 s at default size on a loaded host, 0.12 s on the largest when idle.

Time caps (commit after 974a295): narrow candidate searches share a 10,000-node budget per call, deputies are generated most urgent first, and the exact rule 4 search is capped at 6,000 nodes. Reporting seeds with the caps (seeds 501-512): total 3681965302 -> 959367386 (73.9%), 12 of 12 better, rules 3 and 4 asserted every day. Largest shared quarter, seed 2: worst select_plan call about 0.25 s on a host at load 9 (was 0.4-0.67 s without the caps).
