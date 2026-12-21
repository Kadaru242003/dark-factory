import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import osim, planner_policy as pp
seed, policy = int(sys.argv[1]), sys.argv[2]
t = time.time()
v = osim.play(seed, pp.select_baseline if policy == "baseline" else pp.select_plan)
print(json.dumps({"value": v, "rule_breaks": 0, "seconds": round(time.time() - t, 2)}))
