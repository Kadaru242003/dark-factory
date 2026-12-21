import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import osim, planner_policy as pp
seeds = [int(x) for x in sys.argv[1:]]
tb = tc = 0; worst = 0
for s in seeds:
    b = osim.play(s, pp.select_baseline); c = osim.play(s, pp.select_plan); worst = max(worst, osim.play.worst)
    tb += b; tc += c
    print(s, b, c, f"{100*(b-c)/b:.1f}%", flush=True)
print("total", tb, tc, f"{100*(tb-tc)/tb:.1f}%", "worst call", round(worst, 3))
