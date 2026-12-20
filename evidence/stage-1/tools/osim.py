"""Offline loss simulator for plan selection (mirrors world_1.World truth/loss rules, no HTTP).
usage: python osim.py SEED... ; env PLAN_POLICY=baseline|candidate"""
import sys, os, json
sys.path.insert(0, "/Users/kadaru/sf-final/starfield-buildathon-2026/challenges/exposure/test")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../stage-1"))
import world_1 as w
import importlib, planner_policy

def play(seed, select=None, **kw):
    select = select or planner_policy.select_plan
    q = w.make_quarter(seed, **kw)
    reset = q["reset"]
    dep = {d["deployment_id"]: {"criticality": d["criticality"], "windows": list(d["windows"])} for d in reset["deployments"]}
    truth = {d: dict(q["initial"].get(d, {})) for d in dep}
    releases, advs, bypkg, opened, began = {}, {}, {}, {}, {}
    loss = 0
    for day, ev in enumerate(q["days"]):
        for r in ev["releases"]:
            releases.setdefault(r["package"], []).append(r["version"])
            releases[r["package"]].sort(key=w.version)
        for a in ev["advisories"]:
            advs[a["advisory_id"]] = {"package": a["package"], "ranges": a["ranges"], "severity": a["severity"], "exploited_day": None}
            bypkg.setdefault(a["package"], []).append(a["advisory_id"])
        for a in ev["exploited"]:
            advs[a]["exploited_day"] = day
        for c in ev.get("changes", ()):
            dep[c["deployment_id"]].update({k: v for k, v in c.items() if k != "deployment_id"})
        for c in ev["deploys"]:
            for p, v in c["packages"].items():
                if v is None: truth[c["deployment_id"]].pop(p, None)
                else: truth[c["deployment_id"]][p] = v
        # exposures as the service knows them now
        exps = []
        for d, run in truth.items():
            for p, v in run.items():
                for a in bypkg.get(p, ()):
                    if w.inside(v, advs[a]["ranges"]):
                        o = began.get((d, a), day)
                        began.setdefault((d, a), o)
                        exps.append({"deployment_id": d, "advisory_id": a, "package": p, "version": v,
                                     "opened_day": o, "fix_by": w.fix_by(o, advs[a]["severity"])})
        depv = {d: {**dep[d], "packages": dict(truth[d])} for d in dep}
        plan = select(day, ev["slots"], depv, advs, releases, exposures=exps)
        # rule checks
        seen = set()
        assert len(plan) <= ev["slots"]
        for d, p, v in plan:
            assert day % 7 in dep[d]["windows"] and p in truth[d] and v in releases[p] and w.version(v) > w.version(truth[d][p]) and (d, p) not in seen
            seen.add((d, p))
        for d, p, v in plan: truth[d][p] = v
        if len(plan) < ev["slots"]:
            for e in exps:
                d, p = e["deployment_id"], e["package"]
                if (d, p) in seen or day % 7 not in dep[d]["windows"]: continue
                if any(w.version(v) > w.version(e["version"]) and not w.inside(v, advs[e["advisory_id"]]["ranges"]) for v in releases[p]):
                    raise AssertionError(f"rule4 day {day}")
        held = {}
        for d, run in truth.items():
            for p, v in run.items():
                for a in bypkg.get(p, ()):
                    if w.inside(v, advs[a]["ranges"]): held[(d, a)] = 1
        began = {k: began.get(k, day) for k in held}
        for (d, a) in held:
            ad = advs[a]
            loss += w.weight(dep[d]["criticality"], ad["severity"], ad["exploited_day"], day, w.fix_by(began[(d, a)], ad["severity"]))
    return loss

if __name__ == "__main__":
    for s in sys.argv[1:]:
        print(s, play(int(s)))
