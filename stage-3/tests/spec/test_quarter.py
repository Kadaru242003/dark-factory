import random
from common import *

PKGS = ["pa", "pb", "pc", "pd", "pe", "pf"]
VERS = ["1.%d.0" % i for i in range(6)]


def vt(v):
    return tuple(int(x) for x in v.split("."))


def inside(v, rs):
    for i, f in rs:
        if (i is None or vt(v) >= vt(i)) and (f is None or vt(v) < vt(f)):
            return True
    return False


def build(seed):
    r = random.Random(seed)
    deps = []
    for i in range(12):
        deps.append({"deployment_id": "q%02d" % i, "team_id": "t1" if i % 2 else "t2",
                     "criticality": r.randint(1, 5), "windows": sorted(r.sample(range(7), r.randint(1, 4)))})
    running = {}
    for d in deps:
        k = r.randint(2, 5)
        running[d["deployment_id"]] = {p: r.choice(VERS[:4]) for p in r.sample(PKGS, k)}
    advs = []
    for a in range(14):
        p = r.choice(PKGS)
        lo = r.randint(0, 3)
        hi = r.randint(lo + 1, 5)
        rs = [(VERS[lo] if r.random() < .8 else None, VERS[hi] if r.random() < .9 else None)]
        if r.random() < .3:
            rs.append((VERS[5], None))
        advs.append({"id": "AD%02d" % a, "pkg": p, "ranges": rs, "sev": r.choice([10, 30, 45, 60, 75, 85, 95, 100]),
                     "pub": r.randint(0, 8), "exp": r.choice([None, None, r.randint(0, 14)])})
    return deps, running, advs


DAYS = 21
SLOTS = 3


def policy_sim(deps, running0, advs):
    crit = {d["deployment_id"]: d["criticality"] for d in deps}
    win = {d["deployment_id"]: set(d["windows"]) for d in deps}
    run = {k: dict(v) for k, v in running0.items()}
    opened = {}
    loss = 0
    for day in range(DAYS):
        def refresh():
            cur = set()
            for dep, pk in run.items():
                for a in advs:
                    if a["pub"] <= day and a["pkg"] in pk and inside(pk[a["pkg"]], a["ranges"]):
                        cur.add((dep, a["id"]))
                        opened.setdefault((dep, a["id"]), day)
            for k in list(opened):
                if k not in cur:
                    del opened[k]
            return cur
        refresh()
        A = {a["id"]: a for a in advs}

        def weight(k):
            a = A[k[1]]
            fb = opened[k] + (7 if a["sev"] >= 90 else 30 if a["sev"] >= 70 else 90 if a["sev"] >= 40 else 180)
            return crit[k[0]] * a["sev"] * (10 if a["exp"] is not None and a["exp"] <= day else 1) * (5 if day > fb else 1)
        cands = []
        for k in opened:
            dep, aid = k
            if day % 7 not in win[dep]:
                continue
            a = A[aid]
            cur = run[dep][a["pkg"]]
            ok = [v for v in VERS if vt(v) > vt(cur) and not inside(v, a["ranges"])]
            if ok:
                cands.append((-weight(k), dep, aid, ok[0]))
        cands.sort()
        ups = {}
        for _, dep, aid, v in cands:
            if len(ups) >= SLOTS:
                break
            key = (dep, A[aid]["pkg"])
            if key not in ups:
                ups[key] = v
        for (dep, p), v in ups.items():
            run[dep][p] = v
        refresh()
        loss += sum(weight(k) for k in opened)
    return loss


def service_sim(deps, running0, advs):
    reset({"teams": [{"team_id": "t1", "token": T1}, {"team_id": "t2", "token": T2}], "deployments": deps,
           "feed_token": FEED, "scanner_token": SCAN, "ops_token": OPS})
    for p in PKGS:
        for v in VERS:
            assert release(p, v, 0)[0] == 201
    run = {k: dict(v) for k, v in running0.items()}
    for dep, pk in run.items():
        assert scan(dep, sorted(pk.items()), 0)[0] == 200
    loss = 0
    for day in range(DAYS):
        for a in advs:
            if a["pub"] == day:
                s, b = advisory(a["id"], a["pkg"], [rng(i, f) for i, f in a["ranges"]], a["sev"], 100, day)
                assert s == 201, (s, b)
        for a in advs:
            if a["exp"] == day and a["pub"] <= day:
                assert call("POST", "/advisories/%s/exploited" % a["id"], {"day": day}, FEED)[0] == 200
            # exploitation before publication is simulated at publication
        for a in advs:
            if a["exp"] is not None and a["exp"] < a["pub"] and a["pub"] == day:
                assert call("POST", "/advisories/%s/exploited" % a["id"], {"day": day}, FEED)[0] == 200
        s, b = plan(day, SLOTS)
        assert s == 201, (s, b)
        ups = b["plan"]["upgrades"]
        touched = set()
        for u in ups:
            run[u["deployment_id"]][u["package"]] = u["version"]
            touched.add(u["deployment_id"])
        for dep in sorted(touched):
            assert scan(dep, sorted(run[dep].items()), day)[0] == 200
        loss += summary()["risk"]
    return loss


class Quarter(Base):
    # Spec 14: a service that plans better than the starting policy ends the same quarter with a
    # lower loss. Advisories not yet published make a per-seed guarantee impossible, so the
    # assertion is on the total loss over many seeds.
    def test_req_21_s1_33_service_not_worse_than_starting_policy(self):
        tot_s = tot_p = 0
        rows = []
        for seed in range(12):
            deps, run, advs = build(seed)
            for a in advs:
                if a["exp"] is not None and a["exp"] < a["pub"]:
                    a["exp"] = a["pub"]
            pol = policy_sim(deps, run, advs)
            svc = service_sim(deps, run, advs)
            tot_s += svc
            tot_p += pol
            rows.append((seed, svc, pol))
        self.assertLessEqual(tot_s, tot_p, "total loss service vs S14 policy; rows (seed, service, policy): %s" % rows)
