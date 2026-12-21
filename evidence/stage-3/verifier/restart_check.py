# Stage 3 restart check (earlier-stage kill -9 requirement, plus history after restart):
# state, as_of reads of the past and idempotent repeats survive docker kill -s KILL + start.
# Usage: restart_check.py SPEC_DIR CONTAINER PORT
import os, sys, json, subprocess, time
spec, C, port = sys.argv[1], sys.argv[2], sys.argv[3]
os.environ["BASE_URL"] = "http://127.0.0.1:" + port
sys.path.insert(0, spec)
from common import *
from h3 import rel3, R


def up():
    for _ in range(300):
        try:
            if call("GET", "/health")[0] in (200, 204):
                return
        except Exception:
            pass
        time.sleep(0.1)
    raise SystemExit("service did not come back")


def reads():
    out = {"live_exp": exposures(), "live_sum": call("GET", "/summary", None, OPS),
           "dep": call("GET", "/deployments/d1", None, OPS)}
    for d in (0, 1, 2):
        out["exp_as_of_%d" % d] = exposures(q="?as_of=%d" % d)
        out["sum_as_of_%d" % d] = call("GET", "/summary?as_of=%d" % d, None, OPS)
        out["dep_as_of_%d" % d] = call("GET", "/deployments/d1?as_of=%d" % d, None, OPS)
    return out


up(); reset()
s = {}
s["rel_libz_1.0.0"] = rel3("libz", "1.0.0", key="k-r1")
s["rel_libz_1.1.0"] = rel3("libz", "1.1.0", key="k-r2")
s["rel_api_1.0.0"] = rel3("api", "1.0.0", requires=[R("libz", "1.0.0", "1.1.0")], key="k-r3")
s["rel_api_1.1.0"] = rel3("api", "1.1.0", requires=[R("libz", "1.1.0", None)], key="k-r4")
s["scan_d1"] = scan("d1", [("api", "1.0.0"), ("libz", "1.0.0")], key="k-scan-1")
s["adv"] = advisory("ADV-1", "libz", [rng("1.0.0", "1.1.0")], sev=95, day=1, key="k-adv-1")
s["freeze"] = freeze("d2", 5, 6, day=1, key="k-frz-1")
s["plan_day2"] = plan(2, 2, key="k-plan-1")
s["scan_d1_day2"] = scan("d1", [("api", "1.1.0"), ("libz", "1.1.0")], day=2, key="k-scan-2")
before = reads(); exp_before = call("GET", "/_test/export")
print("first responses", {k: v[0] for k, v in s.items()})
subprocess.run(["docker", "kill", "-s", "KILL", C], check=True, capture_output=True)
subprocess.run(["docker", "start", C], check=True, capture_output=True); up()
after = reads(); exp_after = call("GET", "/_test/export")
again = {
    "rel_libz_1.0.0": rel3("libz", "1.0.0", key="k-r1"),
    "rel_libz_1.1.0": rel3("libz", "1.1.0", key="k-r2"),
    "rel_api_1.0.0": rel3("api", "1.0.0", requires=[R("libz", "1.0.0", "1.1.0")], key="k-r3"),
    "rel_api_1.1.0": rel3("api", "1.1.0", requires=[R("libz", "1.1.0", None)], key="k-r4"),
    "scan_d1": scan("d1", [("api", "1.0.0"), ("libz", "1.0.0")], key="k-scan-1"),
    "adv": advisory("ADV-1", "libz", [rng("1.0.0", "1.1.0")], sev=95, day=1, key="k-adv-1"),
    "freeze": freeze("d2", 5, 6, day=1, key="k-frz-1"),
    "plan_day2": plan(2, 2, key="k-plan-1"),
    "scan_d1_day2": scan("d1", [("api", "1.1.0"), ("libz", "1.1.0")], day=2, key="k-scan-2"),
}
checks = {"writes accepted": all(v[0] in (200, 201) for v in s.values()),
          "release records carry requires": s["rel_api_1.0.0"][1]["release"].get("requires") ==
          [R("libz", "1.0.0", "1.1.0")],
          "exposure open on day 1 (as_of=1)": len((before["exp_as_of_1"][1] or {}).get("exposures", [])) >= 1,
          "exposure closed by day-2 scan (live)": not (before["live_exp"][1] or {}).get("exposures"),
          "live and as_of reads equal after kill -9": before == after,
          "export equal after kill -9": exp_before == exp_after}
for k in s:
    checks["repeat same response: " + k] = again[k] == s[k]
for k, v in checks.items():
    print(("ok   " if v else "FAIL ") + k)
print("as_of=1 exposures", json.dumps(before["exp_as_of_1"])[:300])
print("plan", json.dumps(s["plan_day2"])[:300])
print("RESTART", "PASS" if all(checks.values()) else "FAIL")
