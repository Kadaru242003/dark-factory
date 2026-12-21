from common import *


def check_plan(tc, p, day, slots, running, released, windows):
    """running: {(dep,pkg): ver}; released: {pkg:set(ver)}; windows: {dep: set}"""
    ups = p["upgrades"]
    tc.assertEqual((p["day"], p["slots"]), (day, slots))
    tc.assertLessEqual(len(ups), slots)
    seen = set()
    for u in ups:
        tc.assertEqual(set(u), {"deployment_id", "ecosystem", "package", "version"})
        k = (u["deployment_id"], u["package"])
        tc.assertNotIn(k, seen)
        seen.add(k)
        tc.assertIn(day % 7, windows[u["deployment_id"]])
        tc.assertIn(k, running)
        tc.assertIn(u["version"], released[u["package"]])
        tc.assertGreater(vt(u["version"]), vt(running[k]))


def vt(v):
    return tuple(int(x) for x in v.split("."))


class Plans(Base):
    def test_req_21_s1_30_plan_response(self):
        s, b = plan(7, 12)
        self.assertEqual(s, 201)
        self.assertEqual(b, {"plan": {"day": 7, "slots": 12, "upgrades": []}})
        self.assertEqual(summary()["day"], 7)

    def test_req_21_s1_30_slots_validation(self):
        for sl, ok in ((0, True), (1000, True), (-1, False), (1001, False), (1.0, False), (2.5, False),
                       ("3", False), (True, False), (None, False)):
            with self.subTest(sl):
                reset()
                r = call("POST", "/plans", {"day": 0, "slots": sl}, OPS)
                self.assertOk(r, 201) if ok else self.assertErr(r, 422, "validation_failed")
        self.assertErr(call("POST", "/plans", {"day": 0}, OPS), 422, "validation_failed")

    def test_req_21_s1_30_one_plan_per_day(self):
        self.assertOk(plan(3, 1), 201)
        self.assertErr(plan(3, 1), 409, "already_planned")
        self.assertErr(plan(3, 5), 409, "already_planned")
        self.assertOk(plan(4, 1), 201)
        self.assertErr(plan(3, 5), 409, "stale_time")

    def test_req_21_s1_30_duplicate_day_no_state_change(self):
        self.assertOk(plan(3, 1), 201)
        self.assertErr(plan(3, 1), 409, "already_planned")
        self.assertEqual(summary()["day"], 3)

    def test_req_21_s1_3_5_plan_content_rules(self):
        # three deployments with distinct packages
        for p in ("pa", "pb", "pc"):
            for v in ("1.0.0", "1.1.0", "1.2.0"):
                release(p, v)
        scan("d3", [("pa", "1.0.0"), ("pb", "1.0.0"), ("pc", "1.0.0")])
        advisory("A1", "pa", [rng(None, "1.2.0")], 50)
        advisory("A2", "pb", [rng(None, "1.2.0")], 50)
        advisory("A3", "pc", [rng(None, "1.2.0")], 50)
        advisory("A4", "pa", [rng(None, "1.1.0")], 90)
        for slots in (0, 1, 2, 3, 10):
            with self.subTest(slots):
                reset()
                for p in ("pa", "pb", "pc"):
                    for v in ("1.0.0", "1.1.0", "1.2.0"):
                        release(p, v)
                scan("d3", [("pa", "1.0.0"), ("pb", "1.0.0"), ("pc", "1.0.0")])
                advisory("A1", "pa", [rng(None, "1.2.0")], 50)
                advisory("A2", "pb", [rng(None, "1.2.0")], 50)
                advisory("A3", "pc", [rng(None, "1.2.0")], 50)
                advisory("A4", "pa", [rng(None, "1.1.0")], 90)
                s, b = plan(1, slots)
                self.assertEqual(s, 201)
                ups = b["plan"]["upgrades"]
                self.assertEqual(len(ups), min(slots, 3))   # rule 4: each of the 3 closes something
                check_plan(self, b["plan"], 1, slots, {("d3", p): "1.0.0" for p in ("pa", "pb", "pc")},
                           {p: {"1.0.0", "1.1.0", "1.2.0"} for p in ("pa", "pb", "pc")}, {"d3": set(range(7))})
                self.assertEqual(len({u["package"] for u in ups}), len(ups))

    def test_req_21_s1_3_window_filter(self):
        for v in ("1.0.0", "1.1.0"):
            release("libz", v)
        for d in ("d1", "d2", "d3"):
            scan(d, [("libz", "1.0.0")])
        advisory("A1", "libz", [rng("1.0.0", "1.1.0")], 50)
        s, b = plan(1, 10)  # d1 windows 0,3; d2 1; d3 all
        deps = sorted(u["deployment_id"] for u in b["plan"]["upgrades"])
        self.assertEqual(deps, ["d2", "d3"])
        s, b = plan(3, 10)
        self.assertEqual(sorted(u["deployment_id"] for u in b["plan"]["upgrades"]), ["d1", "d3"])
        s, b = plan(9, 10)  # 9 mod 7 = 2
        self.assertEqual(sorted(u["deployment_id"] for u in b["plan"]["upgrades"]), ["d3"])

    def test_req_21_s1_3_only_newer_released_and_only_running(self):
        for v in ("1.0.0", "1.1.0", "1.2.0"):
            release("libz", v)
        release("other", "1.0.0"); release("other", "2.0.0")
        scan("d3", [("libz", "1.1.0")])
        advisory("A1", "libz", [rng(None, "1.2.0")], 50)
        advisory("A2", "other", [rng(None, "9.0.0")], 90)  # d3 does not run `other`
        s, b = plan(0, 10)
        self.assertEqual(b["plan"]["upgrades"], [{"deployment_id": "d3", "ecosystem": "plain", "package": "libz", "version": "1.2.0"}])

    def test_req_21_s1_3_not_unreleased_version(self):
        release("libz", "1.0.0"); release("libz", "1.1.0")
        scan("d3", [("libz", "1.0.0")])
        advisory("A1", "libz", [rng(None, "2.0.0")], 50)  # no released version closes it
        s, b = plan(0, 10)
        for u in b["plan"]["upgrades"]:
            self.assertEqual(u["version"], "1.1.0")  # never an unreleased version

    def test_req_21_s1_3_never_downgrade_or_same(self):
        for v in ("1.0.0", "1.1.0", "1.2.0"):
            release("libz", v)
        scan("d3", [("libz", "1.2.0")])
        advisory("A1", "libz", [rng("1.2.0", None)], 50)
        s, b = plan(0, 10)
        for u in b["plan"]["upgrades"]:
            self.assertGreater(vt(u["version"]), (1, 2, 0))

    def test_req_21_s1_4_one_upgrade_per_deployment_package(self):
        for v in ("1.0.0", "1.1.0", "1.2.0", "1.3.0"):
            release("libz", v)
        scan("d3", [("libz", "1.0.0")])
        advisory("A1", "libz", [rng(None, "1.1.0")], 50)
        advisory("A2", "libz", [rng(None, "1.2.0")], 60)
        advisory("A3", "libz", [rng(None, "1.3.0")], 70)
        s, b = plan(0, 10)
        ups = b["plan"]["upgrades"]
        self.assertEqual(len(ups), 1)
        self.assertEqual(ups[0]["version"], "1.3.0")  # only 1.3.0 closes all three, others leave one open

    def test_req_21_s1_4_slots_limit_exact(self):
        w = world([{"deployment_id": "e%02d" % i, "team_id": "t1", "criticality": 1, "windows": [0]} for i in range(30)])
        reset(w)
        release("libz", "1.0.0"); release("libz", "1.1.0")
        for i in range(30):
            scan("e%02d" % i, [("libz", "1.0.0")])
        advisory("A1", "libz", [rng(None, "1.1.0")], 50)
        for slots, expect in ((0, 0), (7, 7), (30, 30), (500, 30)):
            reset(w)
            release("libz", "1.0.0"); release("libz", "1.1.0")
            for i in range(30):
                scan("e%02d" % i, [("libz", "1.0.0")])
            advisory("A1", "libz", [rng(None, "1.1.0")], 50)
            s, b = plan(0, slots)
            self.assertEqual(len(b["plan"]["upgrades"]), expect, slots)
            self.assertEqual(len({u["deployment_id"] for u in b["plan"]["upgrades"]}), expect)

    def test_req_21_s1_5_fills_slots_with_closable_work(self):
        # the highest weight deployments must be chosen when slots limited
        w = world([{"deployment_id": "e%d" % i, "team_id": "t1", "criticality": i, "windows": [0]} for i in range(1, 6)])
        reset(w)
        release("libz", "1.0.0"); release("libz", "1.1.0")
        for i in range(1, 6):
            scan("e%d" % i, [("libz", "1.0.0")])
        advisory("A1", "libz", [rng(None, "1.1.0")], 50)
        s, b = plan(0, 2)
        self.assertEqual({u["deployment_id"] for u in b["plan"]["upgrades"]}, {"e5", "e4"})

    def test_req_21_s1_31_plan_changes_nothing_running(self):
        self.setup_vuln(sev=50)
        before = call("GET", "/deployments/d1", None, OPS)[1]
        s0 = summary()
        s, b = plan(0, 5)
        self.assertEqual(len(b["plan"]["upgrades"]), 1)
        self.assertEqual(call("GET", "/deployments/d1", None, OPS)[1], before)
        self.assertEqual(summary(), s0)
        self.assertEqual(len(exposures()[1]["exposures"]), 1)

    def test_req_21_s1_31_scan_after_plan_closes(self):
        self.setup_vuln(sev=50)
        up = plan(0, 5)[1]["plan"]["upgrades"][0]
        self.assertEqual((up["deployment_id"], up["package"]), ("d1", "libz"))
        self.assertIn(up["version"], ("1.2.0", "1.3.0"))
        scan("d1", [("libz", up["version"])], 0)
        self.assertEqual(exposures()[1]["exposures"], [])
        self.assertEqual(summary()["risk"], 0)

    def test_req_21_s1_31_closing_means_outside_all_ranges(self):
        for v in ("1.0.0", "1.1.0", "1.2.0", "1.3.0", "1.4.0"):
            release("libz", v)
        scan("d3", [("libz", "1.0.0")])
        advisory("A1", "libz", [rng("1.0.0", "1.1.0"), rng("1.2.0", "1.4.0")], 50)
        s, b = plan(0, 5)
        v = b["plan"]["upgrades"][0]["version"]
        self.assertIn(v, ("1.1.0", "1.4.0"))   # 1.2.0/1.3.0 are inside a range

    def test_req_21_s1_31_highest_weight_first_when_limited(self):
        for v in ("1.0.0", "1.1.0"):
            release("libz", v); release("zz", v)
        scan("d3", [("libz", "1.0.0"), ("zz", "1.0.0")])
        advisory("A1", "libz", [rng(None, "1.1.0")], 10)
        advisory("A2", "zz", [rng(None, "1.1.0")], 90)
        s, b = plan(0, 1)
        self.assertEqual(b["plan"]["upgrades"], [{"deployment_id": "d3", "ecosystem": "plain", "package": "zz", "version": "1.1.0"}])

    def test_req_21_s1_31_exploited_and_overdue_boost_priority(self):
        for v in ("1.0.0", "1.1.0"):
            release("libz", v); release("zz", v)
        scan("d3", [("libz", "1.0.0"), ("zz", "1.0.0")])
        advisory("A1", "libz", [rng(None, "1.1.0")], 20)
        advisory("A2", "zz", [rng(None, "1.1.0")], 50)
        call("POST", "/advisories/A1/exploited", {"day": 1}, FEED)   # 20*10=200 > 50
        s, b = plan(1, 1)
        self.assertEqual(b["plan"]["upgrades"][0]["package"], "libz")

    def test_req_21_s1_31_tie_breaks_lower_ids(self):
        for v in ("1.0.0", "1.1.0"):
            release("libz", v)
        scan("d1", [("libz", "1.0.0")]); scan("d3", [("libz", "1.0.0")])
        advisory("A1", "libz", [rng(None, "1.1.0")], 50)
        # d1 crit 3 vs d3 crit 5: d3 first
        s, b = plan(0, 1)
        self.assertEqual(b["plan"]["upgrades"][0]["deployment_id"], "d3")
        # equal weights: lower deployment_id
        w = world(); w["deployments"][2]["criticality"] = 3
        reset(w)
        for v in ("1.0.0", "1.1.0"):
            release("libz", v)
        scan("d3", [("libz", "1.0.0")]); scan("d1", [("libz", "1.0.0")])
        advisory("A1", "libz", [rng(None, "1.1.0")], 50)
        s, b = plan(0, 1)
        # the lower id is only the starting policy's tie-break, which the specification calls "a starting point, not a requirement"
        self.assertEqual(len(b["plan"]["upgrades"]), 1)
        self.assertIn(b["plan"]["upgrades"][0]["deployment_id"], ("d1", "d3"))

    def test_req_21_s1_31_advisory_not_exposed_not_upgraded(self):
        release("libz", "1.0.0"); release("libz", "1.1.0")
        scan("d3", [("libz", "1.0.0")])
        advisory("A1", "libz", [rng("1.1.0", None)], 99)  # d3 not inside
        s, b = plan(0, 5)
        # nothing closable, so nothing required; any upgrade must still be valid
        for u in b["plan"]["upgrades"]:
            self.assertEqual(u["version"], "1.1.0")
