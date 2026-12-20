# Stage 1 objective: quarter loss (lower is better)
Policies: baseline = S14 starting policy (`select_baseline` in stage-1/planner_policy.py, measurement only); candidate = `select_plan` (served).
One-seed command (rescore.py): `python3 evidence/stage-1/tools/one.py {seed} {policy}` -> {"value": loss, "rule_breaks": 0, "seconds": s}
Method: offline simulator evidence/stage-1/tools/osim.py mirrors world_1 truth/loss and asserts rules 3 and 4 each day. Tuning seeds 201-212 (knobs tried: window-urgency factor, gain ~1%, dropped; tie-break among equal-net versions: newest/oldest/middle, middle chosen as a hedge against unpublished advisories, costs 0.6 pt), reporting seeds 301-312.
Largest quarter (300 deps/180 days): worst select_plan call 0.09 s.
Result: candidate lower on all 24 seeds; reporting seeds close 46.9% of baseline loss, tuning 50.3%, all 24: 48.6%.

seed baseline candidate gap-closed
201 69044148 33127779 52.0%
202 87402894 42928439 50.9%
203 69142886 32973664 52.3%
204 54835960 28093962 48.8%
205 67222163 39180618 41.7%
206 77121596 42270830 45.2%
207 78762082 29472153 62.6%
208 66479859 38937517 41.4%
209 59759345 37047832 38.0%
210 81343135 40116423 50.7%
211 71678401 29379142 59.0%
212 67548939 29268574 56.7%
301 52880966 31443747 40.5%
302 78855093 39142952 50.4%
303 62258687 29256616 53.0%
304 81741684 47160897 42.3%
305 77674422 40095562 48.4%
306 61735717 35347616 42.7%
307 64057551 38017573 40.7%
308 71243448 33383585 53.1%
309 69562118 34333541 50.6%
310 57477798 31427003 45.3%
311 77003909 40741827 47.1%
312 83303405 44836586 46.2%
total 1688136206 867984438 48.6%
