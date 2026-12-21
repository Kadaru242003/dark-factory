"""Offline loss simulator for stage-2 plan selection (mirrors world_2 truth/loss, no HTTP).
usage: python osim.py SEED..."""
import sys, os
CH = "/Users/kadaru/sf-final/starfield-buildathon-2026/challenges/exposure/test"
sys.path.insert(0, CH)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../stage-2"))
import world_2 as w
import planner_policy

def split(key):
    e, p = key.split("/")
    return (e, p)

def play(seed, select=None, check=True, **kw):
    select = select or planner_policy.select_plan
    q = w.make_quarter(seed, **kw)
    dep = {d["deployment_id"]: {"criticality": d["criticality"], "windows": list(d["windows"])} for d in q["reset"]["deployments"]}
    truth = {d: {split(k): v for k, v in q["initial"].get(d, {}).items()} for d in dep}
    releases, advs, bypkg, began = {}, {}, {}, {}
    yanked = set(); frozen = {}
    loss = 0; worst = 0.0
    import time
    for day, ev in enumerate(q["days"]):
        for r in ev["releases"]:
            pk = (r.get("ecosystem", "plain"), r["package"])
            releases.setdefault(pk, []).append(r["version"])
        for a in ev["advisories"]:
            pk = (a.get("ecosystem", "plain"), a["package"])
            advs[a["advisory_id"]] = {"pkg": pk, "ranges": a["ranges"], "severity": a["severity"], "exploited_day": None}
            bypkg.setdefault(pk, []).append(a["advisory_id"])
        for a in ev["exploited"]:
            advs[a]["exploited_day"] = day
        for c in ev.get("changes", ()):
            dep[c["deployment_id"]].update({k: v for k, v in c.items() if k != "deployment_id"})
        for c in ev["deploys"]:
            for p, v in c["packages"].items():
                p = split(p)
                if v is None: truth[c["deployment_id"]].pop(p, None)
                else: truth[c["deployment_id"]][p] = v
        for y in ev.get("yanks", ()):
            pk = (y.get("ecosystem", "plain"), y["package"])
            yanked.add((pk, w.order(pk[0], y["version"])))
        for f in ev.get("freezes", ()):
            frozen.setdefault(f["deployment_id"], []).append((f["from"], f["until"]))
        exps = []
        for d, run in truth.items():
            for p, v in run.items():
                for a in bypkg.get(p, ()):
                    if w.inside(p[0], v, advs[a]["ranges"]):
                        o = began.get((d, a), day)
                        began.setdefault((d, a), o)
                        exps.append({"deployment_id": d, "advisory_id": a, "pkg": p, "version": v,
                                     "opened_day": o, "fix_by": w.fix_by(o, advs[a]["severity"])})
        depv = {d: {**dep[d], "packages": dict(truth[d])} for d in dep}
        rel = {p: [v for v in vs if (p, w.order(p[0], v)) not in yanked] for p, vs in releases.items()}
        fz = {d for d, l in frozen.items() if any(a <= day <= b for a, b in l)}
        t = time.time()
        plan = select(day, ev["slots"], depv, advs, rel, exps, fz, w.order)
        worst = max(worst, time.time() - t)
        seen = set(); cost = set(); plain = 0
        for d, p, v in plan:
            if check:
                assert day % 7 in dep[d]["windows"] and d not in fz and p in truth[d] and (d, p) not in seen
                assert w.order(p[0], v) > w.order(p[0], truth[d][p]) and v in rel[p]
            seen.add((d, p))
            if p[0] == "plain": plain += 1
            else: cost.add((p, w.order(p[0], v)))
        used = plain + len(cost)
        assert used <= ev["slots"], (day, used, ev["slots"])
        for d, p, v in plan: truth[d][p] = v
        if check and used < ev["slots"]:
            for e in exps:
                d, p = e["deployment_id"], e["pkg"]
                if (d, p) in seen or day % 7 not in dep[d]["windows"] or d in fz: continue
                if any(w.order(p[0], v) > w.order(p[0], e["version"]) and not w.inside(p[0], v, advs[e["advisory_id"]]["ranges"]) for v in rel[p]):
                    raise AssertionError(f"rule4 day {day}")
        held = {}
        for d, run in truth.items():
            for p, v in run.items():
                for a in bypkg.get(p, ()):
                    if w.inside(p[0], v, advs[a]["ranges"]): held[(d, a)] = 1
        began = {k: began.get(k, day) for k in held}
        for (d, a) in held:
            ad = advs[a]
            loss += w.weight(dep[d]["criticality"], ad["severity"], ad["exploited_day"], day, w.fix_by(began[(d, a)], ad["severity"]))
    play.worst = worst
    return loss

if __name__ == "__main__":
    for s in sys.argv[1:]:
        print(s, play(int(s)))
