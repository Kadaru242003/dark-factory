import os, sys, json, subprocess, time
os.environ["BASE_URL"] = "http://127.0.0.1:18392"
sys.path.insert(0, "/Users/kadaru/sf-final/band-work/runs/verifier-s1/clone/stage-1/tests/spec")
from common import *
C = "vf-s1-r9"
def up():
    for _ in range(100):
        try:
            if call("GET", "/health")[0] in (200, 204): return
        except Exception: pass
        time.sleep(0.1)
    raise SystemExit("service did not come back")
def state():
    return {"exp": exposures(), "dep": call("GET", "/deployments/d1", None, OPS), "plan_repeat": None}
up(); reset()
print("release", release("libz", "1.0.0")[0], release("libz", "1.2.0")[0])
s_adv = advisory("ADV-1", "libz", [rng("1.0.0", "1.2.0")], sev=95, key="k-adv-1")
s_scan = scan("d1", [("libz", "1.0.0")], key="k-scan-1")
s_plan = plan(0, 2, key="k-plan-1")
before = state(); exp_before = call("GET", "/_test/export")
print("before", s_adv[0], s_scan[0], s_plan[0], json.dumps(before["exp"])[:200])
subprocess.run(["docker", "kill", "-s", "KILL", C], check=True, capture_output=True)
subprocess.run(["docker", "start", C], check=True, capture_output=True); up()
after = state(); exp_after = call("GET", "/_test/export")
r_adv = advisory("ADV-1", "libz", [rng("1.0.0", "1.2.0")], sev=95, key="k-adv-1")
r_scan = scan("d1", [("libz", "1.0.0")], key="k-scan-1")
r_plan = plan(0, 2, key="k-plan-1")
checks = {
 "state equal after kill -9": before["exp"] == after["exp"] and before["dep"] == after["dep"],
 "export equal after kill -9": exp_before == exp_after,
 "advisory repeat same response": r_adv == s_adv,
 "scan repeat same response": r_scan == s_scan,
 "plan repeat same response": r_plan == s_plan,
 "plan non-empty": bool(s_plan[1]),
}
for k, v in checks.items(): print(("ok   " if v else "FAIL ") + k)
print("plan", json.dumps(s_plan)[:300])
print("R9", "PASS" if all(checks.values()) else "FAIL")
