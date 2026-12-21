# Stage 2 objective: quarter loss (lower is better)
Policies: baseline = starting policy (`select_baseline` in stage-2/planner_policy.py, measurement only); candidate = `select_plan` (served).
One-seed command (rescore.py): `python3 evidence/stage-2/tools/one.py {seed} {policy}` -> {"value": loss, "rule_breaks": 0, "seconds": s}
Method: offline simulator evidence/stage-2/tools/osim.py mirrors world_2 truth/loss (ecosystems, yanks, freezes, slot sharing) and asserts rules 3 and 4 every day. Tuning seeds 201-212, reporting seeds 301-312. Policy: greedy over slot groups (upgrades of one non-plain package to one version share a slot), net gain per upgrade, middle-version tie-break; no knob was tuned on seeds beyond keeping the stage-1 hedge.
Largest quarter (300 deps/180 days): worst select_plan call 0.05 s.

seed baseline candidate gap-closed
201 91359615 28068769 69.3%
202 60463956 16444642 72.8%
203 69144244 17488225 74.7%
204 76793724 24524730 68.1%
205 97846832 27535674 71.9%
206 75960019 21861430 71.2%
207 94842652 20363424 78.5%
208 67784070 18935594 72.1%
209 86450605 24644535 71.5%
210 69556706 22227185 68.0%
211 109158619 32272462 70.4%
212 75557168 19873154 73.7%
301 68452074 24639407 64.0%
302 87158507 26066706 70.1%
303 67933545 17249260 74.6%
304 79078181 24244018 69.3%
305 77985830 26723022 65.7%
306 70860719 17312104 75.6%
307 77123659 21175114 72.5%
308 81802625 25473059 68.9%
309 52113962 16030370 69.2%
310 102499425 32377967 68.4%
311 77061745 23446697 69.6%
312 91903172 25741511 72.0%
total 1908891654 554719059 70.9% worst call 0.016
