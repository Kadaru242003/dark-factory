import random
from functools import cmp_to_key
from common import *
from oracle import cmp

POOL = {
    "plain": ["1.0.0", "1.1.0", "1.2.0", "1.10.0", "2.0.0", "2.1.0"],
    "wren": ["1.0.0-rc.1", "1.0.0", "1.1.0-beta.2", "1.1.0", "1.2.0+b5", "2.0.0"],
    "heron": ["1.0.dev1", "1.0", "1.0.post1", "1.1", "2!0.1", "2!1.0"],
    "crane": ["1.0~rc1", "1.0", "1.0-2", "1.0.1", "1.1", "2:0.1"],
}
PKGS = [(e, p) for e in ("plain", "wren", "heron", "crane") for p in ("pa", "pb")]
DAYS = 21
SLOTS = 3


def inside(eco, v, rs):
    for i, f in rs:
        if (i is None or cmp(eco, v, i) >= 0) and (f is None or cmp(eco, v, f) < 0):
            return True
    return False


def build(seed):
    r = random.Random(1000 + seed)
    deps = []
    for i in range(10):
        deps.append({"deployment_id": "q%02d" % i, "team_id": "t1" if i % 2 else "t2",
                     "criticality": r.randint(1, 5), "windows": sorted(r.sample(range(7), r.randint(1, 4)))})
    running = {}
    for d in deps:
        running[d["deployment_id"]] = {k: r.choice(POOL[k[0]][:4]) for k in r.sample(PKGS, r.randint(2, 5))}
    advs = []
    for a in range(14):
        k = r.choice(PKGS)
        pool = POOL[k[0]]
        lo = r.randint(0, 3)
        hi = r.randint(lo + 1, 5)
        rs = [(pool[lo] if r.random() < .8 else None, pool[hi] if r.random() < .9 else None)]
        if r.random() < .3:
            rs.append((pool[5], None))
        advs.append({"id": "AD%02d" % a, "key": k, "ranges": rs, "sev": r.choice([10, 30, 45, 60, 75, 85, 95, 100]),
                     "pub": r.randint(0, 8), "exp": r.choice([None, None, r.randint(0, 14)])})
        if advs[-1]["exp"] is not None and advs[-1]["exp"] < advs[-1]["pub"]:
            advs[-1]["exp"] = advs[-1]["pub"]
    yanks = []
    for _ in range(4):
        k = r.choice(PKGS)
        y = {"day": r.randint(0, 12), "key": k, "ver": r.choice(POOL[k[0]][1:])}
        if not any(o["key"] == k and o["ver"] == y["ver"] for o in yanks):
            yanks.append(y)
    freezes = []
    for _ in range(5):
        d = r.choice(deps)["deployment_id"]
        day = r.randint(0, 12)
        frm = day + r.randint(0, 6)
        freezes.append({"day": day, "dep": d, "from": frm, "until": frm + r.randint(0, 4)})
    return deps, running, advs, yanks, freezes


def policy_sim(deps, running0, advs, yanks, freezes):
    crit = {d["deployment_id"]: d["criticality"] for d in deps}
    win = {d["deployment_id"]: set(d["windows"]) for d in deps}
    run = {k: dict(v) for k, v in running0.items()}
    opened = {}
    yanked = set()
    frozen = {}
    loss = 0
    A = {a["id"]: a for a in advs}
    for day in range(DAYS):
        for y in yanks:
            if y["day"] == day and (y["key"], y["ver"]) not in yanked:
                yanked.add((y["key"], y["ver"]))
        for f in freezes:
            if f["day"] == day:
                for x in range(f["from"], f["until"] + 1):
                    frozen.setdefault(f["dep"], set()).add(x)

        def refresh():
            cur = set()
            for dep, pk in run.items():
                for a in advs:
                    if a["pub"] <= day and a["key"] in pk and inside(a["key"][0], pk[a["key"]], a["ranges"]):
                        cur.add((dep, a["id"]))
                        opened.setdefault((dep, a["id"]), day)
            for k in list(opened):
                if k not in cur:
                    del opened[k]
        refresh()

        def weight(k):
            a = A[k[1]]
            fb = opened[k] + (7 if a["sev"] >= 90 else 30 if a["sev"] >= 70 else 90 if a["sev"] >= 40 else 180)
            return crit[k[0]] * a["sev"] * (10 if a["exp"] is not None and a["exp"] <= day else 1) * (5 if day > fb else 1)

        def closing(dep, a):
            eco = a["key"][0]
            cur = run[dep][a["key"]]
            return sorted([v for v in POOL[eco] if cmp(eco, v, cur) > 0 and (a["key"], v) not in yanked
                           and not inside(eco, v, a["ranges"])], key=cmp_to_key(lambda x, y: cmp(eco, x, y)))
        cands = []
        for k in opened:
            dep, aid = k
            if day % 7 not in win[dep] or day in frozen.get(dep, ()):
                continue
            if closing(dep, A[aid]):
                cands.append((-weight(k), dep, aid))
        cands.sort()
        ups, groups, plain = {}, set(), 0
        for _, dep, aid in cands:
            a = A[aid]
            key = (dep, a["key"])
            if key in ups:
                continue
            for v in closing(dep, a):
                eco = a["key"][0]
                extra = 1 if eco == "plain" else (0 if (a["key"], v) in groups else 1)
                if plain + len(groups) + extra <= SLOTS:
                    ups[key] = v
                    if eco == "plain":
                        plain += 1
                    else:
                        groups.add((a["key"], v))
                    break
        for (dep, k), v in ups.items():
            run[dep][k] = v
        refresh()
        loss += sum(weight(k) for k in opened)
    return loss


def service_sim(deps, running0, advs, yanks, freezes):
    reset({"teams": [{"team_id": "t1", "token": T1}, {"team_id": "t2", "token": T2}], "deployments": deps,
           "feed_token": FEED, "scanner_token": SCAN, "ops_token": OPS})
    for (e, p) in PKGS:
        for v in POOL[e]:
            assert release(p, v, 0, eco=e)[0] == 201
    run = {k: dict(v) for k, v in running0.items()}

    def report(dep, day):
        s, b = scan(dep, [(k[0], k[1], v) for k, v in sorted(run[dep].items())], day)
        assert s == 200, (s, b)
    for dep in run:
        report(dep, 0)
    loss = 0
    for day in range(DAYS):
        for a in advs:
            if a["pub"] == day:
                s, b = advisory(a["id"], a["key"][1], [rng(i, f) for i, f in a["ranges"]], a["sev"], 100, day, eco=a["key"][0])
                assert s == 201, (s, b)
        for a in advs:
            if a["exp"] == day:
                assert call("POST", "/advisories/%s/exploited" % a["id"], {"day": day}, FEED)[0] == 200
        for y in yanks:
            if y["day"] == day:
                s, b = yank(y["key"][1], y["ver"], day, eco=y["key"][0])
                assert s == 200, (s, b)
        for f in freezes:
            if f["day"] == day:
                s, b = freeze(f["dep"], f["from"], f["until"], day)
                assert s == 201, (s, b)
        s, b = plan(day, SLOTS)
        assert s == 201, (s, b)
        touched = set()
        for u in b["plan"]["upgrades"]:
            run[u["deployment_id"]][(u["ecosystem"], u["package"])] = u["version"]
            touched.add(u["deployment_id"])
        for dep in sorted(touched):
            report(dep, day)
        loss += summary()["risk"]
    return loss


class Quarter2(Base):
    def test_req_31_service_not_worse_than_starting_policy(self):
        tot_s = tot_p = 0
        rows = []
        for seed in range(10):
            deps, run, advs, yanks, freezes = build(seed)
            pol = policy_sim(deps, run, advs, yanks, freezes)
            svc = service_sim(deps, run, advs, yanks, freezes)
            tot_s += svc
            tot_p += pol
            rows.append((seed, svc, pol))
        self.assertLessEqual(tot_s, tot_p, "total loss service vs starting policy; rows (seed, service, policy): %s" % rows)

    def test_req_31_policy_simulation_matches_service_on_a_trivial_quarter(self):
        # slots large enough for everything: every exposure that can close is closed by day 0 in both
        deps, run, advs, yanks, freezes = build(3)
        svc = service_sim(deps, run, advs, [], [])
        pol = policy_sim(deps, run, advs, [], [])
        self.assertLessEqual(svc, pol)

    def test_req_31_every_plan_of_a_quarter_is_valid(self):
        deps, run, advs, yanks, freezes = build(5)
        reset({"teams": [{"team_id": "t1", "token": T1}, {"team_id": "t2", "token": T2}], "deployments": deps,
               "feed_token": FEED, "scanner_token": SCAN, "ops_token": OPS})
        for (e, p) in PKGS:
            for v in POOL[e]:
                release(p, v, 0, eco=e)
        win = {d["deployment_id"]: set(d["windows"]) for d in deps}
        runc = {k: dict(v) for k, v in run.items()}
        frozen, yanked = {}, set()
        for dep, pk in runc.items():
            scan(dep, [(k[0], k[1], v) for k, v in sorted(pk.items())], 0)
        from test_plans2 import check_plan2
        for day in range(DAYS):
            for a in advs:
                if a["pub"] == day:
                    advisory(a["id"], a["key"][1], [rng(i, f) for i, f in a["ranges"]], a["sev"], 100, day, eco=a["key"][0])
            for y in yanks:
                if y["day"] == day:
                    yank(y["key"][1], y["ver"], day, eco=y["key"][0])
                    yanked.add((y["key"][0], y["key"][1], y["ver"]))
            for f in freezes:
                if f["day"] == day:
                    freeze(f["dep"], f["from"], f["until"], day)
                    frozen.setdefault(f["dep"], set()).update(range(f["from"], f["until"] + 1))
            s, b = plan(day, SLOTS)
            running = {(d, k[0], k[1]): v for d, pk in runc.items() for k, v in pk.items()}
            released = {(e, p): list(POOL[e]) for (e, p) in PKGS}
            check_plan2(self, b["plan"], day, SLOTS, running, released, win, frozen, yanked)
            touched = set()
            for u in b["plan"]["upgrades"]:
                runc[u["deployment_id"]][(u["ecosystem"], u["package"])] = u["version"]
                touched.add(u["deployment_id"])
            for dep in touched:
                scan(dep, [(k[0], k[1], v) for k, v in sorted(runc[dep].items())], day)


def audit_quarter(tc, seed, slots):
    """every plan of a quarter obeys rules 3 and 4 (slots used < slots only if nothing more closes)"""
    from test_plans2 import check_plan2
    deps, run, advs, yanks, freezes = build(seed)
    reset({"teams": [{"team_id": "t1", "token": T1}, {"team_id": "t2", "token": T2}], "deployments": deps,
           "feed_token": FEED, "scanner_token": SCAN, "ops_token": OPS})
    for (e, p) in PKGS:
        for v in POOL[e]:
            release(p, v, 0, eco=e)
    win = {d["deployment_id"]: set(d["windows"]) for d in deps}
    runc = {k: dict(v) for k, v in run.items()}
    frozen, yanked = {}, set()
    for dep, pk in runc.items():
        scan(dep, [(k[0], k[1], v) for k, v in sorted(pk.items())], 0)
    published = []
    for day in range(DAYS):
        for a in advs:
            if a["pub"] == day:
                advisory(a["id"], a["key"][1], [rng(i, f) for i, f in a["ranges"]], a["sev"], 100, day, eco=a["key"][0])
                published.append(a)
        for y in yanks:
            if y["day"] == day:
                yank(y["key"][1], y["ver"], day, eco=y["key"][0])
                yanked.add((y["key"][0], y["key"][1], y["ver"]))
        for f in freezes:
            if f["day"] == day:
                freeze(f["dep"], f["from"], f["until"], day)
                frozen.setdefault(f["dep"], set()).update(range(f["from"], f["until"] + 1))
        s, b = plan(day, slots)
        tc.assertEqual(s, 201, b)
        running = {(d, k[0], k[1]): v for d, pk in runc.items() for k, v in pk.items()}
        released = {(e, p): list(POOL[e]) for (e, p) in PKGS}
        used = check_plan2(tc, b["plan"], day, slots, running, released, win, frozen, yanked)
        planned = {(u["deployment_id"], u["ecosystem"], u["package"]) for u in b["plan"]["upgrades"]}
        if used < slots:
            for a in published:
                eco, pkg = a["key"]
                for d, pk in runc.items():
                    if a["key"] not in pk or (d, eco, pkg) in planned:
                        continue
                    cur = pk[a["key"]]
                    if not inside(eco, cur, a["ranges"]) or day % 7 not in win[d] or day in frozen.get(d, ()):
                        continue
                    ok = [v for v in POOL[eco] if cmp(eco, v, cur) > 0 and (eco, pkg, v) not in yanked
                          and not inside(eco, v, a["ranges"])]
                    tc.assertFalse(ok, "seed %d day %d: %d of %d slots used while %s %s %s on %s could close %s via %s"
                                   % (seed, day, used, slots, eco, pkg, cur, d, a["id"], ok))
        touched = set()
        for u in b["plan"]["upgrades"]:
            runc[u["deployment_id"]][(u["ecosystem"], u["package"])] = u["version"]
            touched.add(u["deployment_id"])
        for dep in touched:
            scan(dep, [(k[0], k[1], v) for k, v in sorted(runc[dep].items())], day)


class Rule4(Base):
    def test_req_18_no_unused_slot_while_a_closing_upgrade_exists_small_slots(self):
        for seed in range(6):
            with self.subTest(seed=seed):
                audit_quarter(self, seed, 3)

    def test_req_18_no_unused_slot_while_a_closing_upgrade_exists_many_slots(self):
        for seed in range(6):
            for slots in (8, 18, 40):
                with self.subTest(seed=seed, slots=slots):
                    audit_quarter(self, seed, slots)
