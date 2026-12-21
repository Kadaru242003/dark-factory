"""Stage-3 helpers: releases with requires, as_of reads, and a reference model of rules 3 and 4 (used only to
judge plans the service returns, never to produce expected answers for the service)."""
import itertools
from common import *
from oracle import cmp


def R(pkg, i=None, f=None):
    return {"package": pkg, "range": {"introduced": i, "fixed": f}}


def rel3(pkg, ver, day=0, requires=None, eco=None, key=AUTO, token=FEED):
    b = {"package": pkg, "version": ver, "day": day}
    if eco is not None:
        b["ecosystem"] = eco
    if requires is not None:
        b["requires"] = requires
    return call("POST", "/releases", b, token, key)


def get_exposures(q="", token=OPS):
    s, b = call("GET", "/exposures" + q, None, token)
    return s, b


def exp_list(q="", token=OPS):
    s, b = get_exposures(q, token)
    assert s == 200, (s, b)
    return b["exposures"]


def key_of(e):
    return (e["deployment_id"], e["advisory_id"])


def via_of(dep, adv, q=""):
    for e in exp_list("?deployment_id=%s%s" % (dep, q)):
        if e["advisory_id"] == adv:
            return e["via"]
    raise AssertionError("no exposure %s/%s" % (dep, adv))


def dep_get(dep, q="", token=OPS):
    return call("GET", "/deployments/%s%s" % (dep, q), None, token)


def summ(q="", token=OPS):
    return call("GET", "/summary" + q, None, token)


def inside(eco, v, rs):
    for i, f in rs:
        if (i is None or cmp(eco, v, i) >= 0) and (f is None or cmp(eco, v, f) < 0):
            return True
    return False


class W3:
    """a small world: releases (with requires), what each deployment runs, advisories, yanks, freezes"""

    def __init__(self, deps=None):
        self.deps = deps or {}          # id -> {"crit", "windows"}
        self.rel = {}                   # (eco,pkg) -> {version text: [(pkg, intro, fixed)]}
        self.run = {}                   # dep -> {(eco,pkg): version text}
        self.adv = []                   # {"id","key","ranges","sev","pub","exp"}
        self.yanked = set()             # (eco,pkg,ver)
        self.frozen = {}                # dep -> set(days)

    # ----- reference rules
    def req_holds(self, post, eco, r):
        k = (eco, r[0])
        return k in post and inside(eco, post[k], [(r[1], r[2])])

    def rule3_ok(self, dep, ups):
        post = dict(self.run[dep])
        post.update(ups)
        for k, v in ups.items():
            for r in self.rel[k][v]:
                if not self.req_holds(post, k[0], r):
                    return False
        for k, v in post.items():
            for r in self.rel[k][v]:
                if (k[0], r[0]) in ups and not self.req_holds(post, k[0], r):
                    return False
        return True

    @staticmethod
    def cost(allups):
        """allups: {(dep, eco, pkg): ver}"""
        plain, groups = 0, set()
        for (d, e, p), v in allups.items():
            if e == "plain":
                plain += 1
            else:
                groups.add((e, p, v))
        return plain + len(groups)

    def can_upgrade_day(self, dep, day):
        return day % 7 in self.deps[dep]["windows"] and day not in self.frozen.get(dep, ())

    def open_exposures(self, day):
        out = []
        for dep, pk in self.run.items():
            for a in self.adv:
                if a["pub"] <= day and a["key"] in pk and inside(a["key"][0], pk[a["key"]], a["ranges"]):
                    out.append((dep, a))
        return out

    def versions_newer(self, dep, k):
        eco, pkg = k
        cur = self.run[dep][k]
        return [v for v in self.rel.get(k, {}) if cmp(eco, v, cur) > 0 and (eco, pkg, v) not in self.yanked]

    # ----- service plumbing
    def load(self, day=0, adv=True):
        reset({"teams": [{"team_id": "t1", "token": T1}, {"team_id": "t2", "token": T2}],
               "deployments": [{"deployment_id": d, "team_id": "t1", "criticality": x["crit"], "windows": x["windows"]}
                               for d, x in sorted(self.deps.items())],
               "feed_token": FEED, "scanner_token": SCAN, "ops_token": OPS})
        for (e, p), vs in sorted(self.rel.items()):
            for v, reqs in vs.items():
                s, b = rel3(p, v, day, [R(*r) for r in reqs] if reqs else None, eco=e)
                assert s == 201, (s, b, e, p, v)
        for d, pk in sorted(self.run.items()):
            s, b = scan(d, [(k[0], k[1], v) for k, v in sorted(pk.items())], day)
            assert s == 200, (s, b)
        for a in (self.adv if adv else []):
            s, b = advisory(a["id"], a["key"][1], [rng(i, f) for i, f in a["ranges"]], a["sev"], 100, day, eco=a["key"][0])
            assert s == 201, (s, b)
            if a.get("exp") is not None:
                assert call("POST", "/advisories/%s/exploited" % a["id"], {"day": day}, FEED)[0] == 200

    # ----- judging a plan
    def check_plan(self, tc, plan_, day, slots, rule4=True):
        tc.assertEqual((plan_["day"], plan_["slots"]), (day, slots))
        ups = plan_["upgrades"]
        per, seen, allups = {}, set(), {}
        for u in ups:
            tc.assertEqual(set(u), {"deployment_id", "ecosystem", "package", "version"}, u)
            d, e, p, v = u["deployment_id"], u["ecosystem"], u["package"], u["version"]
            tc.assertNotIn((d, e, p), seen, "two upgrades for one deployment and package")
            seen.add((d, e, p))
            tc.assertTrue(self.can_upgrade_day(d, day), "window or freeze: %s" % (u,))
            tc.assertIn((e, p), self.run[d], u)
            tc.assertIn(v, self.rel[(e, p)], "version not as released: %s" % (u,))
            tc.assertNotIn((e, p, v), self.yanked, u)
            tc.assertGreater(cmp(e, v, self.run[d][(e, p)]), 0, u)
            per.setdefault(d, {})[(e, p)] = v
            allups[(d, e, p)] = v
        for d, up in per.items():
            tc.assertTrue(self.rule3_ok(d, up), "rule 3 (requirements after the set is carried out) broken on %s: %s" % (d, up))
        used = self.cost(allups)
        tc.assertLessEqual(used, slots)
        if rule4 and used < slots:
            self.assert_no_closing_set(tc, per, allups, used, day, slots)
        return used

    def assert_no_closing_set(self, tc, per, allups, used, day, slots):
        opens = self.open_exposures(day)
        for d in self.run:
            if not self.can_upgrade_day(d, day):
                continue
            U = per.get(d, {})
            keys = [k for k in self.run[d] if k not in U]
            cands = {k: self.versions_newer(d, k) for k in keys}
            keys = [k for k in keys if cands[k]]
            mine = [a for (dd, a) in opens if dd == d]
            # an exposure not already closed by U
            still = [a for a in mine if not (a["key"] in U and not inside(a["key"][0], U[a["key"]], a["ranges"]))]
            if not still:
                continue
            for choice in itertools.product(*[[None] + cands[k] for k in keys]):
                S = {k: v for k, v in zip(keys, choice) if v is not None}
                if not S:
                    continue
                merged = dict(allups)
                for k, v in S.items():
                    merged[(d, k[0], k[1])] = v
                if self.cost(merged) > slots:
                    continue
                full = dict(U)
                full.update(S)
                if not self.rule3_ok(d, full):
                    continue
                for a in still:
                    if a["key"] in S and not inside(a["key"][0], S[a["key"]], a["ranges"]):
                        tc.fail("rule 4: plan takes %d of %d slots, yet %s could also be carried out on %s and would close %s"
                                % (used, slots, S, d, a["id"]))

    # ----- the starting policy of the specification (with rule 3 as in stage 3)
    def baseline(self, day, slots, crit_of, opened, fix_of):
        """returns {(dep, eco, pkg): ver}. opened/fix_of map (dep, adv id) -> opened day / fix_by."""
        def weight(dep, a):
            fb = fix_of[(dep, a["id"])]
            return crit_of[dep] * a["sev"] * (10 if a["exp"] is not None and a["exp"] <= day else 1) * (5 if day > fb else 1)
        lst = []
        for dep, a in self.open_exposures(day):
            if not self.can_upgrade_day(dep, day):
                continue
            k = a["key"]
            if any(not inside(k[0], v, a["ranges"]) for v in self.versions_newer(dep, k)):
                lst.append((-weight(dep, a), dep, a["id"], a))
        lst.sort(key=lambda x: x[:3])
        ups = {}

        def dep_ups(dep):
            return {(e, p): v for (d, e, p), v in ups.items() if d == dep}

        def closing(dep, a):
            k = a["key"]
            vs = [v for v in self.versions_newer(dep, k) if not inside(k[0], v, a["ranges"])]
            from functools import cmp_to_key
            return sorted(vs, key=cmp_to_key(lambda x, y: cmp(k[0], x, y)))
        while True:
            added = False
            for _, dep, aid, a in lst:
                k = a["key"]
                if (dep, k[0], k[1]) in ups:
                    continue
                for v in closing(dep, a):
                    trial = dict(ups)
                    trial[(dep, k[0], k[1])] = v
                    full = dep_ups(dep)
                    full[k] = v
                    if self.rule3_ok(dep, full) and self.cost(trial) <= slots:
                        ups = trial
                        added = True
                        break
            if added:
                continue
            found = None
            for _, dep, aid, a in lst:
                k = a["key"]
                if (dep, k[0], k[1]) in ups:
                    continue
                U = dep_ups(dep)
                others = [kk for kk in self.run[dep] if kk not in U and kk != k]
                cands = {kk: self.versions_newer(dep, kk) for kk in others}
                others = [kk for kk in others if cands[kk]]
                best = None
                for v in closing(dep, a):
                    for choice in itertools.product(*[[None] + cands[kk] for kk in others]):
                        S = {kk: vv for kk, vv in zip(others, choice) if vv is not None}
                        S[k] = v
                        trial = dict(ups)
                        for kk, vv in S.items():
                            trial[(dep, kk[0], kk[1])] = vv
                        full = dict(U)
                        full.update(S)
                        if self.cost(trial) <= slots and self.rule3_ok(dep, full):
                            if best is None or len(S) < len(best):
                                best = S
                if best:
                    found = (dep, best)
                    break
            if not found:
                return ups
            for kk, vv in found[1].items():
                ups[(found[0], kk[0], kk[1])] = vv


def sev_add(sev):
    return 7 if sev >= 90 else 30 if sev >= 70 else 90 if sev >= 40 else 180


def risk_after(w, ups, day, opened=None):
    """sum of weights on `day` of the exposures that hold once `ups` {(dep,eco,pkg): ver} is carried out;
    opened maps (dep, adv) -> opened day (default 0)"""
    run = {d: dict(pk) for d, pk in w.run.items()}
    for (d, e, p), v in ups.items():
        run[d][(e, p)] = v
    tot = 0
    for d, pk in run.items():
        for a in w.adv:
            if a["pub"] <= day and a["key"] in pk and inside(a["key"][0], pk[a["key"]], a["ranges"]):
                op = (opened or {}).get((d, a["id"]), 0)
                wt = w.deps[d]["crit"] * a["sev"]
                if a["exp"] is not None and a["exp"] <= day:
                    wt *= 10
                if day > op + sev_add(a["sev"]):
                    wt *= 5
                tot += wt
    return tot


def plan_ups(b):
    return {(u["deployment_id"], u["ecosystem"], u["package"]): u["version"] for u in b["plan"]["upgrades"]}


def one_day(tc, w, slots, day=0):
    """risk after the starting policy's plan and after the service's plan, both carried out"""
    crit = {d: x["crit"] for d, x in w.deps.items()}
    A = {a["id"]: a for a in w.adv}
    opened = {(d, a["id"]): 0 for d, a in w.open_exposures(day)}
    fix = {k: sev_add(A[k[1]]["sev"]) for k in opened}
    base = w.baseline(day, slots, crit, opened, fix)
    w.load()
    s, b = plan(day, slots)
    tc.assertEqual(s, 201, b)
    w.check_plan(tc, b["plan"], day, slots)
    return risk_after(w, base, day), risk_after(w, plan_ups(b), day), risk_after(w, {}, day)
