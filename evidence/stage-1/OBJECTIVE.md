# Stage 1 objective: quarter loss (lower is better)
Policies: baseline = S14 starting policy (`select_baseline` in stage-1/planner_policy.py, measurement only); candidate = `select_plan` (served).
One-seed command (rescore.py): `python3 evidence/stage-1/tools/one.py {seed} {policy}` -> {"value": loss, "rule_breaks": 0, "seconds": s}
Method: offline simulator evidence/stage-1/tools/osim.py mirrors world_1 truth/loss and asserts rules 3 and 4 each day. Tuning seeds 201-212 (only knob tried: a window-urgency factor, gain <1.1%, dropped), reporting seeds 301-312.
Largest quarter (300 deps/180 days): worst select_plan call 0.09 s.
Result: candidate lower on all 24 seeds; reporting seeds close 47.2% of baseline loss, tuning seeds 50.7%, all 24: 49.0%.

seed baseline candidate gap-closed
201 69044148 33100418 52.1%
202 87402894 42099784 51.8%
203 69142886 32687363 52.7%
204 54835960 28615515 47.8%
205 67222163 39024661 41.9%
206 77121596 40679656 47.3%
207 78762082 28839476 63.4%
208 66479859 38776261 41.7%
209 59759345 36992000 38.1%
210 81343135 39774989 51.1%
211 71678401 29178032 59.3%
212 67548939 29204336 56.8%
301 52880966 30634824 42.1%
302 78855093 38858921 50.7%
303 62258687 29272928 53.0%
304 81741684 47463287 41.9%
305 77674422 40132242 48.3%
306 61735717 35345205 42.7%
307 64057551 37595471 41.3%
308 71243448 33136597 53.5%
309 69562118 34021121 51.1%
310 57477798 31187811 45.7%
311 77003909 40248285 47.7%
312 83303405 44791081 46.2%
tuning 201-212: baseline 850341408 candidate 418972491 closed 50.7%
reporting 301-312: baseline 837794798 candidate 442687773 closed 47.2%
