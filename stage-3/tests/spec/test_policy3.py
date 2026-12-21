import copy, random
from h3 import *
from test_plans3 import random_world

DAYS = 14


def quarter_world(seed):
    w = random_world(seed, n_dep=6)
    r = random.Random(900 + seed)
    for a in w.adv:
        a["pub"] = r.randint(0, 6)
        a["exp"] = r.choice([None, None, r.randint(a["pub"], 10)])
        a["sev"] = r.choice([20, 45, 75, 95, 100])
    for d in w.deps.values():
        d["windows"] = sorted(r.sample(range(7), r.randint(2, 4)))
    return w


def baseline_loss(w0, slots, days=DAYS):
    w = copy.deepcopy(w0)
    opened = {}
    loss = 0
    crit = {d: x["crit"] for d, x in w.deps.items()}
    A = {a["id"]: a for a in w.adv}
    for day in range(days):
        def refresh():
            cur = set()
            for dep, a in w.open_exposures(day):
                cur.add((dep, a["id"]))
                opened.setdefault((dep, a["id"]), day)
            for k in list(opened):
                if k not in cur:
                    del opened[k]
        refresh()
        fix = {k: o + sev_add(A[k[1]]["sev"]) for k, o in opened.items()}
        ups = w.baseline(day, slots, crit, opened, fix)
        for (d, e, p), v in ups.items():
            w.run[d][(e, p)] = v
        refresh()
        for (d, aid), o in opened.items():
            a = A[aid]
            fb = o + sev_add(a["sev"])
            x = crit[d] * a["sev"] * (10 if a["exp"] is not None and a["exp"] <= day else 1) * (5 if day > fb else 1)
            loss += x
    return loss


def service_loss(w0, slots, days=DAYS):
    w = copy.deepcopy(w0)
    w.load(0, adv=False)
    loss = 0
    for day in range(days):
        for a in w.adv:
            if a["pub"] == day:
                s, b = advisory(a["id"], a["key"][1], [rng(i, f) for i, f in a["ranges"]], a["sev"], 100, day, eco=a["key"][0])
                assert s == 201, (s, b)
        for a in w.adv:
            if a["exp"] == day:
                assert call("POST", "/advisories/%s/exploited" % a["id"], {"day": day}, FEED)[0] == 200
        s, b = plan(day, slots)
        assert s == 201, (s, b)
        touched = set()
        for u in b["plan"]["upgrades"]:
            w.run[u["deployment_id"]][(u["ecosystem"], u["package"])] = u["version"]
            touched.add(u["deployment_id"])
        for d in sorted(touched):
            s, b2 = scan(d, [(k[0], k[1], v) for k, v in sorted(w.run[d].items())], day)
            assert s == 200, (s, b2)
        loss += summary()["risk"]
    return loss


class Policy(Base):
    # ---------------------------------------------------------------- REQ-10
    def test_req_10_quarter_loss_is_not_worse_than_the_starting_policy(self):
        tot_s = tot_p = 0
        rows = []
        for seed in range(24):
            w = quarter_world(seed)
            p = baseline_loss(w, 3)
            s = service_loss(w, 3)
            tot_s += s
            tot_p += p
            rows.append((seed, s, p))
        self.assertLessEqual(tot_s, tot_p, "total loss (service, starting policy) over 24 seeds; rows (seed, service, policy): %s" % rows)

    def test_req_10_quarter_loss_with_few_and_many_slots(self):
        for slots in (1, 2, 8):
            tot_s = tot_p = 0
            for seed in range(100, 112):
                w = quarter_world(seed)
                tot_p += baseline_loss(w, slots)
                tot_s += service_loss(w, slots)
            self.assertLessEqual(tot_s, tot_p, "slots %d: service %d starting policy %d" % (slots, tot_s, tot_p))

    def test_req_10_quarter_plans_are_valid_under_rules_3_and_4(self):
        for seed in range(4):
            for slots in (2, 4):
                with self.subTest(seed=seed, slots=slots):
                    w = quarter_world(seed)
                    w.load(0, adv=False)
                    for day in range(DAYS):
                        for a in w.adv:
                            if a["pub"] == day:
                                advisory(a["id"], a["key"][1], [rng(i, f) for i, f in a["ranges"]], a["sev"], 100, day, eco=a["key"][0])
                        s, b = plan(day, slots)
                        self.assertEqual(s, 201, b)
                        pub = copy.copy(w)
                        pub.adv = [a for a in w.adv if a["pub"] <= day]
                        pub.check_plan(self, b["plan"], day, slots)
                        touched = set()
                        for u in b["plan"]["upgrades"]:
                            w.run[u["deployment_id"]][(u["ecosystem"], u["package"])] = u["version"]
                            touched.add(u["deployment_id"])
                        for d in sorted(touched):
                            scan(d, [(k[0], k[1], v) for k, v in sorted(w.run[d].items())], day)

    def test_req_10_the_loss_of_the_quarter_counts_after_the_plan_is_carried_out(self):
        # one exposure, one slot: the quarter's loss is the weight on every day it stays open, after that day's plan
        w = W3({"d1": {"crit": 2, "windows": [0, 3]}})
        w.rel = {("plain", "libz"): {"1.0.0": [], "1.1.0": []}}
        w.run = {"d1": {("plain", "libz"): "1.0.0"}}
        w.adv = [{"id": "A1", "key": ("plain", "libz"), "ranges": [(None, "1.1.0")], "sev": 50, "pub": 0, "exp": None}]
        self.assertEqual(service_loss(w, 1, 5), 0)
        self.assertEqual(service_loss(w, 0, 5), 5 * 2 * 50)

    def test_req_10_one_slot_goes_to_the_heavier_exposure(self):
        w = W3({"d1": {"crit": 5, "windows": [0]}, "d2": {"crit": 1, "windows": [0]}})
        w.rel = {("plain", "libz"): {"1.0.0": [], "1.1.0": []}}
        w.run = {d: {("plain", "libz"): "1.0.0"} for d in w.deps}
        w.adv = [{"id": "A1", "key": ("plain", "libz"), "ranges": [(None, "1.1.0")], "sev": 100, "pub": 0, "exp": None}]
        base, svc, none = one_day(self, w, 1)
        self.assertEqual(svc, 1 * 100)
        self.assertLessEqual(svc, base)

    # ---------------------------------------------------------------- REQ-11
    def test_req_11_an_upgrade_that_becomes_allowed_after_another_is_added_is_taken(self):
        P = "plain"
        w = W3({"d1": {"crit": 3, "windows": [0, 3]}})
        w.rel = {(P, "x"): {"1.0.0": [], "2.0.0": [("y", "2.0.0", None)]}, (P, "y"): {"1.0.0": [], "2.0.0": []}}
        w.run = {"d1": {(P, "x"): "1.0.0", (P, "y"): "1.0.0"}}
        w.adv = [{"id": "A1", "key": (P, "x"), "ranges": [(None, "2.0.0")], "sev": 90, "pub": 0, "exp": None},
                 {"id": "A2", "key": (P, "y"), "ranges": [(None, "2.0.0")], "sev": 20, "pub": 0, "exp": None}]
        w.load()
        s, b = plan(0, 2)
        self.assertEqual(plan_ups(b), {("d1", P, "x"): "2.0.0", ("d1", P, "y"): "2.0.0"})
        w.load()
        s, b = plan(0, 1)
        self.assertEqual(plan_ups(b), {("d1", P, "y"): "2.0.0"})        # x alone needs y; y alone is allowed
        w.load()
        s, b = plan(0, 5)
        self.assertEqual(plan_ups(b), {("d1", P, "x"): "2.0.0", ("d1", P, "y"): "2.0.0"})

    def test_req_11_a_set_is_taken_when_nothing_is_allowed_alone(self):
        w = wren_ex()
        w.load()
        s, b = plan(0, 3)
        self.assertEqual(len(b["plan"]["upgrades"]), 3)
        # with a lighter single exposure beside it and three slots, both are closed
        w = wren_ex()
        w.rel[("wren", "solo")] = {"1.0.0": [], "1.1.0": []}
        w.run["d1"][("wren", "solo")] = "1.0.0"
        w.adv.append({"id": "A2", "key": ("wren", "solo"), "ranges": [(None, "1.1.0")], "sev": 5, "pub": 0, "exp": None})
        w.load()
        s, b = plan(0, 4)
        self.assertEqual(len(b["plan"]["upgrades"]), 4)
        w.check_plan(self, b["plan"], 0, 4)

    def test_req_11_heavy_set_against_light_single_with_two_slots_does_not_lose_to_the_starting_policy(self):
        # The starting policy adds the light single first (the heavy exposure has no allowed single upgrade), which leaves
        # no room for the heavy set; a service that plans better takes the heavy set.
        w = W3({"d1": {"crit": 5, "windows": [0]}, "d2": {"crit": 1, "windows": [0]}})
        w.rel = {("wren", "libz"): {"1.0.0": [], "1.1.0": []},
                 ("wren", "api"): {"1.0.0": [("libz", None, "1.1.0")], "2.0.0": [("libz", "1.1.0", None)]},
                 ("wren", "light"): {"1.0.0": [], "1.1.0": []}}
        w.run = {"d1": {("wren", "libz"): "1.0.0", ("wren", "api"): "1.0.0"}, "d2": {("wren", "light"): "1.0.0"}}
        w.adv = [{"id": "A1", "key": ("wren", "libz"), "ranges": [(None, "1.1.0")], "sev": 100, "pub": 0, "exp": None},
                 {"id": "A2", "key": ("wren", "light"), "ranges": [(None, "1.1.0")], "sev": 10, "pub": 0, "exp": None}]
        base, svc, none = one_day(self, w, 2)
        self.assertLessEqual(svc, base)
        self.assertEqual(svc, 1 * 10)         # the heavy exposure (weight 500) is closed with its two-upgrade set

    def test_req_11_sets_across_deployments_share_slots_when_chosen(self):
        w = wren_example_many(4)
        base, svc, none = one_day(self, w, 3)
        self.assertLessEqual(svc, base)
        self.assertEqual(svc, 0)

    def test_req_11_random_single_day_worlds_never_leave_more_risk_than_the_starting_policy_in_total(self):
        tot_s = tot_b = 0
        for seed in range(40):
            for slots in (1, 3):
                w = random_world(seed, n_dep=4)
                for a in w.adv:
                    a["exp"] = None
                base, svc, none = one_day(self, w, slots)
                tot_s += svc
                tot_b += base
        self.assertLessEqual(tot_s, tot_b)


def wren_ex(n=1):
    from test_plans3 import wren_example
    return wren_example(n)


def wren_example_many(n):
    return wren_ex(n)
