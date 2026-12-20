import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import osim, planner_policy as pp
seeds = range(201, 213)
base = {s: osim.play(s, pp.select_baseline) for s in seeds}
for u in [0, 0.1, 0.25, 0.5, 1.0]:
    pp.URGENCY = u
    t = sum(osim.play(s, pp.select_candidate) for s in seeds)
    print(u, t, f"{100*(sum(base.values())-t)/sum(base.values()):.2f}%", flush=True)
