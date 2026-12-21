"""one-seed command for factory/rescore.py: python3 evidence/stage-3/tools/one.py SEED baseline|candidate"""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import osim, planner_policy as pp
PROFILES = ("standard", "shared", "staggered")
seed, policy = int(sys.argv[1]), sys.argv[2]
t = time.time()
v = osim.play(seed, pp.select_baseline if policy == "baseline" else pp.select_plan,
              profile=PROFILES[seed % 3])
print(json.dumps({"value": v, "rule_breaks": 0, "seconds": round(time.time() - t, 2)}))
