import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import osim, planner_policy as pp
seeds = [int(x) for x in sys.argv[1:]]
tot_b = tot_c = 0
for s in seeds:
    b = osim.play(s, pp.select_baseline); c = osim.play(s, pp.select_plan)
    tot_b += b; tot_c += c
    print(s, b, c, f"{100*(b-c)/b:.1f}%", flush=True)
print("total", tot_b, tot_c, f"{100*(tot_b-tot_c)/tot_b:.1f}%")
