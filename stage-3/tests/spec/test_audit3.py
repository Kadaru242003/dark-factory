"""Tests added after the stage-3 audit: boundaries and puzzles that the first suite did not pin down."""
from h3 import *
from test_plans3 import wren_example, ups_of
from test_policy3 import baseline_loss, service_loss

P = "plain"


def one_dep(rel, run, adv, windows=(0, 3), crit=3):
    w = W3({"d1": {"crit": crit, "windows": list(windows)}})
    w.rel = rel
    w.run = {"d1": run}
    w.adv = adv
    return w


def A(aid, key, ranges, sev=50, pub=0):
    return {"id": aid, "key": key, "ranges": ranges, "sev": sev, "pub": pub, "exp": None}


class Boundaries(Base):
    # ---------------------------------------------------------------- REQ-1
    def test_req_1_the_eleventh_requirement_is_refused_and_the_tenth_is_not(self):
        for n, want in ((9, 201), (10, 201), (11, 422), (12, 422), (20, 422)):
            with self.subTest(n=n):
                reset()
                s, b = rel3("app", "1.0.0", 0, [R("p%d" % i, "1.0.0", None) for i in range(n)])
                self.assertEqual(s, want, b)
                if want == 422:
                    self.assertEqual(b["error"]["code"], "validation_failed")
                    self.assertEqual(scan("d1", [("app", "1.0.0")], 0)[0], 409)      # nothing was released
                else:
                    self.assertEqual(len(b["release"]["requires"]), n)

    def test_req_1_eleven_requirements_are_refused_in_every_ecosystem(self):
        for eco, v in (("plain", "1.0.0"), ("wren", "1.0.0"), ("heron", "1.0"), ("crane", "1.0")):
            with self.subTest(eco):
                self.assertEqual(rel3("app", v, 0, [R("p%d" % i) for i in range(10)], eco=eco)[0], 201)
                s, b = rel3("app2", v, 0, [R("p%d" % i) for i in range(11)], eco=eco)
                self.assertEqual((s, b["error"]["code"]), (422, "validation_failed"))


class Sets(Base):
    # ---------------------------------------------------------------- REQ-8
    def test_req_8_upgrades_that_need_each_other_are_taken_together_not_one_at_a_time(self):
        rel = {(P, "x"): {"1.0.0": [("y", None, "2.0.0")], "2.0.0": [("y", "2.0.0", None)]},
               (P, "y"): {"1.0.0": [("x", None, "2.0.0")], "2.0.0": [("x", "2.0.0", None)]}}
        w = one_dep(rel, {(P, "x"): "1.0.0", (P, "y"): "1.0.0"}, [A("A1", (P, "x"), [(None, "2.0.0")])])
        w.load()
        s, b = plan(0, 2)
        self.assertEqual(ups_of(b), [("d1", P, "x", "2.0.0"), ("d1", P, "y", "2.0.0")])
        w.check_plan(self, b["plan"], 0, 2)

    def test_req_8_a_set_of_four_whose_members_all_depend_on_one_another(self):
        names = ["a", "b", "c", "d"]
        rel, run = {}, {}
        for n in names:
            others = [o for o in names if o != n]
            rel[(P, n)] = {"1.0.0": [(o, None, "2.0.0") for o in others], "2.0.0": [(o, "2.0.0", None) for o in others]}
            run[(P, n)] = "1.0.0"
        w = one_dep(rel, run, [A("A1", (P, "a"), [(None, "2.0.0")])])
        w.load()
        s, b = plan(0, 4)
        self.assertEqual(len(b["plan"]["upgrades"]), 4)
        w.check_plan(self, b["plan"], 0, 4)
        w.load()
        s, b = plan(0, 3)
        self.assertEqual(b["plan"]["upgrades"], [])

    def test_req_8_a_package_that_is_not_upgraded_still_binds_the_set(self):
        # app (not upgraded) requires lib below 2.0.0: lib may go to 1.5.0 but never to 2.0.0, as a set or alone
        rel = {(P, "lib"): {"1.0.0": [], "1.5.0": [], "2.0.0": []}, (P, "app"): {"1.0.0": [("lib", None, "2.0.0")]}}
        w = one_dep(rel, {(P, "lib"): "1.0.0", (P, "app"): "1.0.0"}, [A("A1", (P, "lib"), [(None, "1.2.0")])])
        w.load()
        s, b = plan(0, 5)
        self.assertEqual(ups_of(b), [("d1", P, "lib", "1.5.0")])

    def test_req_8_two_deployments_are_two_independent_sets_sharing_slots(self):
        w = wren_example(2)
        w.load()
        s, b = plan(0, 3)
        self.assertEqual(len(b["plan"]["upgrades"]), 6)
        self.assertEqual(w.check_plan(self, b["plan"], 0, 3), 3)

    def test_req_8_the_worked_example_with_a_third_client_that_stays_compatible(self):
        w = wren_example(1)
        w.rel[("wren", "cli")] = {"1.0.0": [("libz", "1.0.0", None)], "2.0.0": [("libz", "1.0.0", None)]}
        w.run["d1"][("wren", "cli")] = "1.0.0"
        w.load()
        s, b = plan(0, 3)
        self.assertEqual(ups_of(b), [("d1", "wren", "api", "2.0.0"), ("d1", "wren", "libz", "1.1.0"),
                                     ("d1", "wren", "worker", "2.0.0")])

    # ---------------------------------------------------------------- REQ-9
    def chain(self, n, decoy=True):
        """p0 is exposed; p_i 2.0.0 needs p_(i+1) 2.0.0 or newer; the last needs nothing. p2 2.0.0 needs p3 in [2.5.0, 3.0.0)."""
        rel, run = {}, {}
        for i in range(n):
            nm = "p%d" % i
            nxt = "p%d" % (i + 1)
            if i == n - 1:
                rel[(P, nm)] = {"1.0.0": [], "2.0.0": []}
            elif i == 2 and decoy:
                rel[(P, nm)] = {"1.0.0": [], "2.0.0": [(nxt, "2.5.0", "3.0.0")]}
            else:
                rel[(P, nm)] = {"1.0.0": [], "2.0.0": [(nxt, "2.0.0", None)]}
            run[(P, nm)] = "1.0.0"
        if decoy and n > 3:
            rel[(P, "p3")] = {"1.0.0": [], "2.0.0": [], "2.5.0": rel[(P, "p3")]["2.0.0"], "3.0.0": rel[(P, "p3")]["2.0.0"]}
            rel[(P, "guard")] = {"1.0.0": [("p3", None, "3.0.0")]}
            run[(P, "guard")] = "1.0.0"
        return rel, run

    def test_req_9_a_closing_set_found_only_by_search_is_found(self):
        for n in (4, 5, 6):
            with self.subTest(n=n):
                rel, run = self.chain(n)
                w = one_dep(rel, run, [A("A1", (P, "p0"), [(None, "2.0.0")], 100)])
                w.load()
                s, b = plan(0, 10)
                self.assertEqual(s, 201, b)
                ups = plan_ups(b)
                self.assertEqual(ups.get(("d1", P, "p0")), "2.0.0", ups)
                self.assertEqual(ups[("d1", P, "p3")], "2.5.0")
                w.check_plan(self, b["plan"], 0, 10)
                self.assertEqual(exp_list() and len(exp_list()), 1)

    def test_req_9_a_long_chain_needs_exactly_its_length_in_slots(self):
        rel, run = self.chain(6, decoy=False)
        w = one_dep(rel, run, [A("A1", (P, "p0"), [(None, "2.0.0")], 100)])
        for slots, closed in ((7, True), (6, True), (5, False), (3, False)):
            with self.subTest(slots=slots):
                w.load()
                s, b = plan(0, slots)
                self.assertEqual(s, 201, b)
                self.assertEqual(("d1", P, "p0") in plan_ups(b), closed, b)
                w.check_plan(self, b["plan"], 0, slots)

    def test_req_9_search_with_a_decoy_in_a_second_deployment(self):
        rel, run = self.chain(5)
        w = W3({"d1": {"crit": 3, "windows": [0]}, "d2": {"crit": 1, "windows": [0]}})
        w.rel = rel
        w.run = {"d1": run, "d2": dict(run)}
        w.adv = [A("A1", (P, "p0"), [(None, "2.0.0")], 100)]
        w.load()
        s, b = plan(0, 12)
        ups = plan_ups(b)
        for d in ("d1", "d2"):
            self.assertEqual(ups.get((d, P, "p0")), "2.0.0", ups)
        w.check_plan(self, b["plan"], 0, 12)

    # ---------------------------------------------------------------- REQ-10
    def test_req_10_older_closing_version_with_requirements_still_preferred(self):
        rel = {(P, "libz"): {"1.0.0": [], "1.1.0": [], "1.2.0": []},
               (P, "app"): {"1.0.0": [("libz", None, "1.2.0")]}}
        adv = [A("A1", (P, "libz"), [(None, "1.1.0")], 80, 0)]
        w = one_dep(rel, {(P, "libz"): "1.0.0", (P, "app"): "1.0.0"}, adv, windows=(0,))
        w.load()
        s, b = plan(0, 1)
        self.assertEqual(plan_ups(b), {("d1", P, "libz"): "1.1.0"})       # 1.2.0 would break app's requirement anyway

    # ---------------------------------------------------------------- REQ-11
    def fewest_world(self):
        rel = {(P, "libz"): {"1.0.0": [], "1.1.0": []},
               (P, "api"): {"1.0.0": [("libz", None, "1.1.0")], "2.0.0": [("libz", "1.1.0", None)]},
               (P, "y"): {"1.0.0": [], "2.0.0": [("libz", "1.1.0", None)]},
               (P, "z1"): {"1.0.0": [], "2.0.0": []}, (P, "z2"): {"1.0.0": [], "2.0.0": []}}
        run = {(P, "libz"): "1.0.0", (P, "api"): "1.0.0", (P, "y"): "1.0.0", (P, "z1"): "1.0.0", (P, "z2"): "1.0.0"}
        adv = [A("A1", (P, "libz"), [(None, "1.1.0")], 100), A("A2", (P, "y"), [(None, "2.0.0")], 10)]
        return one_dep(rel, run, adv, windows=(0,), crit=5)

    def test_req_11_the_set_with_fewest_upgrades_leaves_room_for_what_it_unlocks(self):
        w = self.fewest_world()
        w.load()
        s, b = plan(0, 3)
        self.assertEqual(plan_ups(b), {("d1", P, "libz"): "1.1.0", ("d1", P, "api"): "2.0.0", ("d1", P, "y"): "2.0.0"})
        self.assertEqual(risk_after(w, plan_ups(b), 0), 0)

    def test_req_11_fewest_set_with_one_more_slot_adds_nothing_unneeded_that_costs_a_gain(self):
        w = self.fewest_world()
        w.load()
        s, b = plan(0, 3)
        self.assertEqual(len(b["plan"]["upgrades"]), 3)
        w.check_plan(self, b["plan"], 0, 3)
        base, svc, none = one_day(self, w, 3)
        self.assertEqual(svc, 0)
        self.assertLessEqual(svc, base)

    def test_req_11_fewest_set_across_two_deployments_with_tight_slots(self):
        w = W3({"d1": {"crit": 5, "windows": [0]}, "d2": {"crit": 1, "windows": [0]}})
        f = self.fewest_world()
        w.rel = f.rel
        w.run = {"d1": dict(f.run["d1"]), "d2": dict(f.run["d1"])}
        w.adv = f.adv
        base, svc, none = one_day(self, w, 3)
        self.assertLessEqual(svc, base)


class TieLoss(Base):
    # ---------------------------------------------------------------- REQ-10
    def test_req_10_loss_when_a_later_advisory_hits_the_newest_closing_version(self):
        # a policy that takes the newest of several equally good closing versions is hit on day 3; the starting policy is not
        for n_vers in (3, 4, 5):
            with self.subTest(n_vers=n_vers):
                vs = ["1.%d.0" % i for i in range(n_vers + 1)]
                rel = {(P, "libz"): {v: [] for v in vs}}
                adv = [A("A1", (P, "libz"), [(None, "1.1.0")], 80, 0),
                       A("A2", (P, "libz"), [(vs[-1], None)], 80, 3)]
                w = one_dep(rel, {(P, "libz"): vs[0]}, adv, windows=(0,))
                self.assertLessEqual(service_loss(w, 1, 9), baseline_loss(w, 1, 9))

    def test_req_10_loss_when_later_advisories_hit_the_newest_versions_of_several_packages(self):
        rel, run, adv = {}, {}, []
        for i, n in enumerate(("a", "b", "c")):
            vs = ["1.%d.0" % j for j in range(5)]
            rel[(P, n)] = {v: [] for v in vs}
            run[(P, n)] = vs[0]
            adv.append(A("X%d" % i, (P, n), [(None, "1.1.0")], 60 + i, 0))
            adv.append(A("Y%d" % i, (P, n), [(vs[-1], None)], 60, 2 + i))
        w = one_dep(rel, run, adv, windows=(0,))
        self.assertLessEqual(service_loss(w, 3, 9), baseline_loss(w, 3, 9))
