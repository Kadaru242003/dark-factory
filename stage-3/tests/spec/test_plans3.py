import random
from h3 import *

WIN = [0, 3]


def wren_example(n=1, eco="wren"):
    w = W3({"d%d" % i: {"crit": 3, "windows": WIN} for i in range(1, n + 1)})
    w.rel = {(eco, "libz"): {"1.0.0": [], "1.1.0": [], "2.0.0": []},
             (eco, "api"): {"1.0.0": [("libz", None, "1.1.0")], "2.0.0": [("libz", "1.1.0", None)]},
             (eco, "worker"): {"1.0.0": [("libz", None, "1.1.0")], "2.0.0": [("libz", "1.1.0", "2.0.0")]}}
    w.run = {d: {(eco, "libz"): "1.0.0", (eco, "api"): "1.0.0", (eco, "worker"): "1.0.0"} for d in w.deps}
    w.adv = [{"id": "A1", "key": (eco, "libz"), "ranges": [(None, "1.1.0")], "sev": 50, "pub": 0, "exp": None}]
    return w


def ups_of(b):
    return sorted((u["deployment_id"], u["ecosystem"], u["package"], u["version"]) for u in b["plan"]["upgrades"])


class Example(Base):
    # ---------------------------------------------------------------- REQ-12 (the worked example)
    def test_req_12_three_slots_close_it_with_both_clients_and_libz_1_1_0(self):
        w = wren_example()
        w.load()
        s, b = plan(0, 3)
        self.assertEqual(s, 201, b)
        self.assertEqual(ups_of(b), [("d1", "wren", "api", "2.0.0"), ("d1", "wren", "libz", "1.1.0"),
                                     ("d1", "wren", "worker", "2.0.0")])
        w.check_plan(self, b["plan"], 0, 3)

    def test_req_12_never_moves_libz_to_2_0_0(self):
        for slots in (3, 4, 10, 1000):
            with self.subTest(slots):
                w = wren_example()
                w.load()
                s, b = plan(0, slots)
                self.assertEqual(s, 201, b)
                self.assertNotIn(("d1", "wren", "libz", "2.0.0"), ups_of(b))
                self.assertIn(("d1", "wren", "libz", "1.1.0"), ups_of(b))
                w.check_plan(self, b["plan"], 0, slots)

    def test_req_12_fewer_than_three_slots_leave_it_open(self):
        for slots in (0, 1, 2):
            with self.subTest(slots):
                w = wren_example()
                w.load()
                s, b = plan(0, slots)
                self.assertEqual(s, 201, b)
                self.assertEqual(b["plan"]["upgrades"], [])      # no allowed set fits, and no single upgrade is allowed
                self.assertEqual(len(exp_list()), 1)

    def test_req_12_rule_4_a_plan_with_unused_slots_has_no_closing_set_left(self):
        w = wren_example()
        w.load()
        s, b = plan(0, 50)
        self.assertEqual(s, 201, b)
        used = w.check_plan(self, b["plan"], 0, 50)
        self.assertEqual(used, 3)
        # carried out, the exposure is closed and the requirements hold
        scan("d1", [("wren", "libz", "1.1.0"), ("wren", "api", "2.0.0"), ("wren", "worker", "2.0.0")], 0)
        self.assertEqual(exp_list(), [])

    def test_req_12_example_in_every_ecosystem(self):
        for eco, vs in (("plain", ("1.0.0", "1.1.0", "2.0.0")), ("wren", ("1.0.0", "1.1.0", "2.0.0")),
                        ("heron", ("1.0", "1.1", "2.0")), ("crane", ("1.0", "1.1", "2.0"))):
            with self.subTest(eco):
                v0, v1, v2 = vs
                w = W3({"d1": {"crit": 3, "windows": WIN}})
                w.rel = {(eco, "libz"): {v0: [], v1: [], v2: []},
                         (eco, "api"): {v0: [("libz", None, v1)], v2: [("libz", v1, None)]},
                         (eco, "worker"): {v0: [("libz", None, v1)], v2: [("libz", v1, v2)]}}
                w.run = {"d1": {(eco, "libz"): v0, (eco, "api"): v0, (eco, "worker"): v0}}
                w.adv = [{"id": "A1", "key": (eco, "libz"), "ranges": [(None, v1)], "sev": 50, "pub": 0, "exp": None}]
                w.load()
                s, b = plan(0, 3)
                self.assertEqual(ups_of(b), [("d1", eco, "api", v2), ("d1", eco, "libz", v1), ("d1", eco, "worker", v2)])

    def test_req_12_without_a_window_nothing_is_planned(self):
        w = wren_example()
        w.load()
        s, b = plan(1, 3)
        self.assertEqual(b["plan"]["upgrades"], [])
        s, b = plan(3, 3)
        self.assertEqual(len(b["plan"]["upgrades"]), 3)

    def test_req_12_only_one_client_installed(self):
        w = wren_example()
        w.run["d1"].pop(("wren", "worker"))
        w.load()
        s, b = plan(0, 2)
        ups = plan_ups(b)
        self.assertEqual(ups[("d1", "wren", "api")], "2.0.0")
        self.assertIn(ups[("d1", "wren", "libz")], ("1.1.0", "2.0.0"))      # with no worker, libz 2.0.0 breaks nothing
        self.assertEqual(len(ups), 2)
        w.check_plan(self, b["plan"], 0, 2)
        w = wren_example()
        w.run["d1"].pop(("wren", "worker"))
        w.load()
        s, b = plan(0, 1)
        self.assertEqual(b["plan"]["upgrades"], [])


class SetWise(Base):
    def one_dep(self, rel, run, adv, windows=WIN):
        w = W3({"d1": {"crit": 3, "windows": windows}})
        w.rel = rel
        w.run = {"d1": run}
        w.adv = adv
        return w

    @staticmethod
    def adv(aid, key, ranges, sev=50):
        return {"id": aid, "key": key, "ranges": ranges, "sev": sev, "pub": 0, "exp": None}

    # ---------------------------------------------------------------- REQ-7
    def test_req_7_requirement_of_the_new_version_must_hold_after_the_upgrades(self):
        P = "plain"
        w = self.one_dep({(P, "x"): {"1.0.0": [], "2.0.0": [("y", "5.0.0", None)]}, (P, "y"): {"1.0.0": []}},
                         {(P, "x"): "1.0.0", (P, "y"): "1.0.0"}, [self.adv("A1", (P, "x"), [(None, "2.0.0")])])
        w.load()
        s, b = plan(0, 10)
        self.assertEqual(b["plan"]["upgrades"], [])        # y is not at 5.0.0 or newer
        # a requirement on a package the deployment does not run does not hold either
        w = self.one_dep({(P, "x"): {"1.0.0": [], "2.0.0": [("nothere", None, None)]}},
                         {(P, "x"): "1.0.0"}, [self.adv("A1", (P, "x"), [(None, "2.0.0")])])
        w.load()
        s, b = plan(0, 10)
        self.assertEqual(b["plan"]["upgrades"], [])

    def test_req_7_requirement_range_upper_bound_is_exclusive_and_lower_inclusive(self):
        P = "plain"
        for ver, ok in (("1.9.9", False), ("2.0.0", True), ("2.5.0", True), ("2.9.9", True), ("3.0.0", False)):
            with self.subTest(ver):
                w = self.one_dep({(P, "x"): {"1.0.0": [], "2.0.0": [("y", "2.0.0", "3.0.0")]}, (P, "y"): {ver: []}},
                                 {(P, "x"): "1.0.0", (P, "y"): ver}, [self.adv("A1", (P, "x"), [(None, "2.0.0")])])
                w.load()
                s, b = plan(0, 10)
                self.assertEqual(len(b["plan"]["upgrades"]), 1 if ok else 0, (ver, b))

    def test_req_7_requirement_on_an_upgraded_package_must_hold_too(self):
        P = "plain"
        w = self.one_dep({(P, "lib"): {"1.0.0": [], "1.5.0": [], "2.0.0": []},
                          (P, "app"): {"1.0.0": [("lib", "1.0.0", "2.0.0")]}},
                         {(P, "lib"): "1.0.0", (P, "app"): "1.0.0"}, [self.adv("A1", (P, "lib"), [(None, "1.2.0")])])
        w.load()
        s, b = plan(0, 10)
        self.assertEqual(ups_of(b), [("d1", P, "lib", "1.5.0")])
        w.check_plan(self, b["plan"], 0, 10)

    def test_req_7_only_version_that_breaks_a_requirement_on_it_leaves_exposure_open(self):
        P = "plain"
        w = self.one_dep({(P, "lib"): {"1.0.0": [], "2.0.0": []}, (P, "app"): {"1.0.0": [("lib", "1.0.0", "2.0.0")]}},
                         {(P, "lib"): "1.0.0", (P, "app"): "1.0.0"}, [self.adv("A1", (P, "lib"), [(None, "2.0.0")])])
        w.load()
        s, b = plan(0, 10)
        self.assertEqual(b["plan"]["upgrades"], [])

    def test_req_7_upgrades_on_one_day_are_carried_out_together_not_one_after_another(self):
        # x 2.0.0 requires y >= 2.0.0 and y 2.0.0 requires x >= 2.0.0: neither can move alone, both can move together
        P = "plain"
        w = self.one_dep({(P, "x"): {"1.0.0": [("y", None, "2.0.0")], "2.0.0": [("y", "2.0.0", None)]},
                          (P, "y"): {"1.0.0": [("x", None, "2.0.0")], "2.0.0": [("x", "2.0.0", None)]}},
                         {(P, "x"): "1.0.0", (P, "y"): "1.0.0"}, [self.adv("A1", (P, "x"), [(None, "2.0.0")])])
        w.load()
        s, b = plan(0, 2)
        self.assertEqual(ups_of(b), [("d1", P, "x", "2.0.0"), ("d1", P, "y", "2.0.0")])
        w.check_plan(self, b["plan"], 0, 2)
        w.load()
        s, b = plan(0, 1)
        self.assertEqual(b["plan"]["upgrades"], [])
        w.load()
        s, b = plan(0, 0)
        self.assertEqual(b["plan"]["upgrades"], [])

    def test_req_7_requirements_of_upgraded_packages_among_themselves_use_the_new_versions(self):
        P = "plain"
        # a 2 requires b in [2,3); b 2 requires c in [2,3); c 2 plain; a, b, c at 1 require nothing
        w = self.one_dep({(P, "a"): {"1.0.0": [], "2.0.0": [("b", "2.0.0", "3.0.0")]},
                          (P, "b"): {"1.0.0": [], "2.0.0": [("c", "2.0.0", "3.0.0")]},
                          (P, "c"): {"1.0.0": [], "2.0.0": []}},
                         {(P, "a"): "1.0.0", (P, "b"): "1.0.0", (P, "c"): "1.0.0"}, [self.adv("A1", (P, "a"), [(None, "2.0.0")])])
        w.load()
        s, b = plan(0, 3)
        self.assertEqual(ups_of(b), [("d1", P, "a", "2.0.0"), ("d1", P, "b", "2.0.0"), ("d1", P, "c", "2.0.0")])
        w.load()
        s, b = plan(0, 2)
        self.assertEqual(b["plan"]["upgrades"], [])

    def test_req_7_set_may_use_a_version_other_than_the_newest_for_another_package(self):
        P = "plain"
        w = self.one_dep({(P, "lib"): {"1.0.0": [], "1.1.0": [], "2.0.0": []},
                          (P, "x"): {"1.0.0": [("lib", None, "1.1.0")], "2.0.0": [("lib", "1.1.0", "2.0.0")]}},
                         {(P, "lib"): "1.0.0", (P, "x"): "1.0.0"}, [self.adv("A1", (P, "lib"), [(None, "1.1.0")])])
        w.load()
        s, b = plan(0, 2)
        self.assertEqual(ups_of(b), [("d1", P, "lib", "1.1.0"), ("d1", P, "x", "2.0.0")])

    def test_req_7_plan_never_breaks_a_requirement_whatever_the_slots_in_random_worlds(self):
        for seed in range(12):
            for slots in (1, 2, 4, 9):
                with self.subTest(seed=seed, slots=slots):
                    w = random_world(seed, n_dep=3)
                    w.load()
                    s, b = plan(0, slots)
                    self.assertEqual(s, 201, b)
                    w.check_plan(self, b["plan"], 0, slots, rule4=False)

    # ---------------------------------------------------------------- REQ-8
    def test_req_8_each_deployment_is_judged_by_what_it_runs(self):
        w = wren_example(3)
        w.run["d2"] = {("wren", "libz"): "1.0.0", ("wren", "api"): "1.0.0"}        # no worker there
        w.run["d3"] = {("wren", "libz"): "1.0.0", ("wren", "worker"): "1.0.0"}
        base, svc, none = one_day(self, w, 3)         # also checks the plan against rules 3 and 4
        self.assertLess(svc, none)
        self.assertLessEqual(svc, base)

    def test_req_8_wren_sets_on_many_deployments_share_three_slots(self):
        w = wren_example(5)
        w.load()
        s, b = plan(0, 3)
        self.assertEqual(len(b["plan"]["upgrades"]), 15)
        self.assertEqual(w.check_plan(self, b["plan"], 0, 3), 3)
        for d in w.deps:
            self.assertNotIn((d, "wren", "libz", "2.0.0"), ups_of(b))

    def test_req_8_plain_sets_take_a_slot_per_upgrade(self):
        w = wren_example(5, eco="plain")
        w.load()
        s, b = plan(0, 6)
        self.assertEqual(s, 201, b)
        ups = ups_of(b)
        self.assertEqual(len(ups), 6)                     # two whole sets of three
        self.assertEqual(len({u[0] for u in ups}), 2)
        for d in {u[0] for u in ups}:
            self.assertEqual(sorted(u[2:] for u in ups if u[0] == d),
                             [("api", "2.0.0"), ("libz", "1.1.0"), ("worker", "2.0.0")])
        w.check_plan(self, b["plan"], 0, 6)
        w.load()
        s, b = plan(0, 5)                                  # one whole set plus nothing that fits and stays valid
        self.assertEqual(len(b["plan"]["upgrades"]), 3)
        w.check_plan(self, b["plan"], 0, 5)

    def test_req_8_set_closing_upgrade_on_a_yanked_version_is_not_available(self):
        w = wren_example()
        w.load()
        self.assertEqual(yank("api", "2.0.0", 0, eco="wren")[0], 200)
        w.yanked.add(("wren", "api", "2.0.0"))
        s, b = plan(0, 10)
        self.assertEqual(b["plan"]["upgrades"], [])

    def test_req_8_frozen_deployment_gets_no_set(self):
        w = wren_example(2)
        w.load()
        self.assertEqual(freeze("d1", 0, 0, 0)[0], 201)
        s, b = plan(0, 3)
        self.assertEqual({u["deployment_id"] for u in b["plan"]["upgrades"]}, {"d2"})

    def test_req_8_window_is_still_required_for_every_upgrade_of_a_set(self):
        w = wren_example(2)
        w.deps["d2"]["windows"] = [1]
        w.load()
        s, b = plan(0, 3)
        self.assertEqual({u["deployment_id"] for u in b["plan"]["upgrades"]}, {"d1"})

    def test_req_8_at_most_one_upgrade_per_deployment_and_package(self):
        w = wren_example(3)
        w.load()
        s, b = plan(0, 50)
        seen = [(u["deployment_id"], u["ecosystem"], u["package"]) for u in b["plan"]["upgrades"]]
        self.assertEqual(len(seen), len(set(seen)))

    def test_req_8_set_must_be_released_versions_only(self):
        w = wren_example()
        w.rel[("wren", "api")].pop("2.0.0")          # api 2.0.0 does not exist
        w.load()
        s, b = plan(0, 10)
        self.assertEqual(b["plan"]["upgrades"], [])

    def test_req_8_requires_in_another_ecosystem_of_same_name_do_not_interfere(self):
        w = wren_example()
        # crane packages of the same names, unrelated to the wren ones
        w.rel[("crane", "libz")] = {"1.0": [], "1.1": []}
        w.rel[("crane", "api")] = {"1.0": [], "2.0": [("libz", "9.0", None)]}
        w.run["d1"][("crane", "libz")] = "1.0"
        w.run["d1"][("crane", "api")] = "1.0"
        w.load()
        s, b = plan(0, 3)
        self.assertEqual(ups_of(b), [("d1", "wren", "api", "2.0.0"), ("d1", "wren", "libz", "1.1.0"),
                                     ("d1", "wren", "worker", "2.0.0")])

    # ---------------------------------------------------------------- REQ-9
    def test_req_9_unused_slot_means_no_closing_set_is_left(self):
        for slots in (4, 5, 9):
            with self.subTest(slots):
                w = wren_example(1)
                # a second, independent exposure that one upgrade closes
                w.rel[("wren", "solo")] = {"1.0.0": [], "1.1.0": []}
                w.run["d1"][("wren", "solo")] = "1.0.0"
                w.adv.append({"id": "A2", "key": ("wren", "solo"), "ranges": [(None, "1.1.0")], "sev": 10, "pub": 0, "exp": None})
                w.load()
                s, b = plan(0, slots)
                self.assertEqual(s, 201, b)
                self.assertEqual(w.check_plan(self, b["plan"], 0, slots), 4)
                self.assertEqual(len(b["plan"]["upgrades"]), 4)

    def test_req_9_set_across_two_exposures_of_one_deployment(self):
        P = "plain"
        w = W3({"d1": {"crit": 3, "windows": WIN}})
        w.rel = {(P, "a"): {"1.0.0": [], "2.0.0": [("b", "2.0.0", None)]}, (P, "b"): {"1.0.0": [], "2.0.0": []}}
        w.run = {"d1": {(P, "a"): "1.0.0", (P, "b"): "1.0.0"}}
        w.adv = [{"id": "A1", "key": (P, "a"), "ranges": [(None, "2.0.0")], "sev": 90, "pub": 0, "exp": None},
                 {"id": "A2", "key": (P, "b"), "ranges": [(None, "2.0.0")], "sev": 10, "pub": 0, "exp": None}]
        w.load()
        s, b = plan(0, 3)
        self.assertEqual(ups_of(b), [("d1", P, "a", "2.0.0"), ("d1", P, "b", "2.0.0")])
        w.load()
        s, b = plan(0, 2)
        self.assertEqual(ups_of(b), [("d1", P, "a", "2.0.0"), ("d1", P, "b", "2.0.0")])
        w.load()
        s, b = plan(0, 1)
        # a alone is not allowed (it needs b at 2.0.0 or newer); b alone is, and a free slot must be used for it
        self.assertEqual(ups_of(b), [("d1", P, "b", "2.0.0")])

    def test_req_9_slots_zero_gives_an_empty_plan_and_one_slot_gives_one_upgrade_where_allowed(self):
        P = "plain"
        w = W3({"d1": {"crit": 3, "windows": WIN}})
        w.rel = {(P, "a"): {"1.0.0": [], "2.0.0": []}, (P, "b"): {"1.0.0": [], "2.0.0": []}}
        w.run = {"d1": {(P, "a"): "1.0.0", (P, "b"): "1.0.0"}}
        w.adv = [{"id": "A1", "key": (P, "a"), "ranges": [(None, "2.0.0")], "sev": 90, "pub": 0, "exp": None},
                 {"id": "A2", "key": (P, "b"), "ranges": [(None, "2.0.0")], "sev": 10, "pub": 0, "exp": None}]
        w.load()
        s, b = plan(0, 0)
        self.assertEqual(b["plan"]["upgrades"], [])
        w.load()
        s, b = plan(0, 1)
        self.assertEqual(len(b["plan"]["upgrades"]), 1)
        w.check_plan(self, b["plan"], 0, 1)

    def test_req_9_a_closing_set_on_another_deployment_still_counts(self):
        w = wren_example(2)
        w.load()
        s, b = plan(0, 6)
        self.assertEqual(w.check_plan(self, b["plan"], 0, 6), 3)      # d2 shares the same three slots
        self.assertEqual(len(b["plan"]["upgrades"]), 6)

    def test_req_9_random_quarters_obey_rule_4_with_requirements(self):
        for seed in range(6):
            for slots in (2, 3, 5):
                with self.subTest(seed=seed, slots=slots):
                    audit_quarter3(self, seed, slots)


def random_world(seed, n_dep=4, eco_list=("plain", "wren")):
    r = random.Random(7000 + seed)
    POOL = {"plain": ["1.0.0", "1.1.0", "2.0.0", "2.1.0"], "wren": ["1.0.0", "1.1.0", "2.0.0-rc.1", "2.0.0"]}
    w = W3({"q%d" % i: {"crit": r.randint(1, 5), "windows": [0, 3]} for i in range(n_dep)})
    names = ["p0", "p1", "p2", "p3"]
    for eco in eco_list:
        for n in names:
            vs = {}
            for v in POOL[eco]:
                reqs = []
                if r.random() < .5:
                    for o in r.sample([x for x in names if x != n], r.randint(1, 2)):
                        lo = r.choice([None] + POOL[eco][:3])
                        hi_choices = [x for x in POOL[eco] + [None]]
                        hi = r.choice(hi_choices)
                        if lo is not None and hi is not None and cmp(eco, lo, hi) >= 0:
                            hi = None
                        reqs.append((o, lo, hi))
                vs[v] = reqs
            w.rel[(eco, n)] = vs
    for d in w.deps:
        keys = [(e, n) for e in eco_list for n in names]
        w.run[d] = {k: r.choice(POOL[k[0]][:2]) for k in r.sample(keys, r.randint(3, 5))}
    for i in range(6):
        k = (r.choice(eco_list), r.choice(names))
        pool = POOL[k[0]]
        lo = r.randint(0, 2)
        hi = r.randint(lo + 1, 3)
        w.adv.append({"id": "AD%d" % i, "key": k, "ranges": [(pool[lo] if r.random() < .7 else None, pool[hi])],
                      "sev": r.choice([10, 50, 80, 95]), "pub": 0, "exp": None})
    return w


def audit_quarter3(tc, seed, slots, days=10):
    """play a quarter against the service; every plan obeys rules 3 and 4 as the specification words them"""
    w = random_world(seed)
    w.load()
    for day in range(days):
        s, b = plan(day, slots)
        tc.assertEqual(s, 201, b)
        w.check_plan(tc, b["plan"], day, slots)
        touched = set()
        for u in b["plan"]["upgrades"]:
            w.run[u["deployment_id"]][(u["ecosystem"], u["package"])] = u["version"]
            touched.add(u["deployment_id"])
        for d in sorted(touched):
            assert scan(d, [(k[0], k[1], v) for k, v in sorted(w.run[d].items())], day)[0] == 200
