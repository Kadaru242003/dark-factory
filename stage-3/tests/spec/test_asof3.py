import copy
from h3 import *

SEV = {"A1": 95, "A2": 50, "A3": 30, "A4": 20, "A6": 80}
EXPD = {"A1": 3, "A6": 14}
LAST = 15


def crit_at(dep, d):
    if dep == "d1":
        return 3 if d < 3 else (5 if d < 15 else 1)
    return {"d2": 2, "d3": 5}[dep]


def expected_summary(exps, d):
    risk = over = expl = 0
    for e in exps:
        w = crit_at(e["deployment_id"], d) * SEV[e["advisory_id"]]
        if e["exploited"]:
            w *= 10
            expl += 1
        if e["overdue"]:
            w *= 5
            over += 1
        risk += w
    return {"day": d, "open_exposures": len(exps), "overdue": over, "exploited_open": expl, "risk": risk}


class History(Base):
    """a 15-day history; after every day with requests the live answers are recorded, and later read back with as_of"""

    def setUp(self):
        reset()
        self.snaps = {}
        self.build()

    def snap(self, d):
        s, ex = get_exposures("")
        self.assertEqual(s, 200, ex)
        s, sm = summ()
        self.assertEqual(sm["day"], d)
        deps = {}
        for dep in ("d1", "d2", "d3"):
            s, b = dep_get(dep)
            deps[dep] = b
        self.snaps[d] = {"exposures": ex, "summary": sm, "deps": deps}

    def ok(self, resp, st=200):
        self.assertEqual(resp[0], st, resp)

    def build(self):
        ok = self.ok
        for v in ("1.0.0", "1.1.0", "1.2.0"):
            ok(rel3("libz", v, 0), 201)
        ok(rel3("other", "1.0.0", 0), 201)
        ok(scan("d1", [("libz", "1.0.0"), ("other", "1.0.0")], 0))
        ok(advisory("A1", "libz", [rng(None, "1.2.0")], 95, 100, 0), 201)
        self.snap(0)
        ok(scan("d3", [("libz", "1.1.0")], 2))
        ok(advisory("A2", "other", [rng("1.0.0", "1.1.0")], 50, 100, 2), 201)
        self.snap(2)
        ok(call("POST", "/advisories/A1/exploited", {"day": 3}, FEED))
        ok(call("POST", "/deployments/d1/changes", {"day": 3, "criticality": 5, "windows": [1, 2]}, OPS))
        self.snap(3)
        ok(rel3("other", "1.1.0", 4, [R("libz")]), 201)
        ok(scan("d3", [("libz", "1.1.0"), ("other", "1.1.0")], 4))
        self.snap(4)
        ok(scan("d1", [("libz", "1.2.0"), ("other", "1.0.0")], 5))
        ok(scan("d2", [("libz", "1.0.0")], 5))
        self.snap(5)
        ok(advisory("A3", "libz", [rng(None, "1.1.0")], 30, 100, 8), 201)
        self.snap(8)
        ok(scan("d3", [("libz", "1.2.0"), ("other", "1.1.0")], 10))
        self.snap(10)
        ok(advisory("A4", "other", [rng(None, "1.1.0")], 20, 100, 12), 201)
        ok(scan("d1", [("libz", "1.2.0"), ("other", "1.1.0")], 12))
        self.snap(12)
        ok(advisory("A6", "libz", [rng("1.2.0", "9.0.0")], 80, 100, 13), 201)
        self.snap(13)
        ok(call("POST", "/advisories/A6/exploited", {"day": 14}, FEED))
        self.snap(14)
        ok(call("POST", "/deployments/d1/changes", {"day": 15, "criticality": 1}, OPS))
        self.snap(15)

    def base(self, d):
        return self.snaps[max(k for k in self.snaps if k <= d)]

    def expected_exposures(self, d):
        out = []
        for e in self.base(d)["exposures"]["exposures"]:
            e = dict(e)
            e["overdue"] = d > e["fix_by"]
            e["exploited"] = EXPD.get(e["advisory_id"], 10 ** 9) <= d
            out.append(e)
        return out

    def asof(self, d, q="", token=OPS):
        return get_exposures("?as_of=%s%s" % (d, q), token)

    # ---------------------------------------------------------------- REQ-14
    def test_req_14_exposures_as_of_every_day_match_the_fleet_as_it_stood(self):
        for d in range(0, LAST + 1):
            with self.subTest(day=d):
                s, b = self.asof(d)
                self.assertEqual(s, 200, b)
                self.assertEqual(b, {"exposures": self.expected_exposures(d), "has_more": False})

    def test_req_14_as_of_the_highest_day_equals_the_live_answer(self):
        s, b = self.asof(LAST)
        self.assertEqual((s, b), get_exposures(""))
        self.assertEqual(self.snaps[LAST]["exposures"], b)

    def test_req_14_nothing_later_is_visible(self):
        by_day = {d: {key_of(e) for e in self.asof(d)[1]["exposures"]} for d in range(LAST + 1)}
        self.assertEqual(by_day[0], {("d1", "A1")})
        self.assertEqual(by_day[1], {("d1", "A1")})
        self.assertEqual(by_day[2], {("d1", "A1"), ("d3", "A1"), ("d1", "A2")})
        self.assertEqual(by_day[4], {("d1", "A1"), ("d3", "A1"), ("d1", "A2")})
        self.assertEqual(by_day[5], {("d3", "A1"), ("d1", "A2"), ("d2", "A1")})
        self.assertEqual(by_day[8], {("d3", "A1"), ("d1", "A2"), ("d2", "A1"), ("d2", "A3")})
        self.assertEqual(by_day[9], by_day[8])
        self.assertEqual(by_day[10], {("d1", "A2"), ("d2", "A1"), ("d2", "A3")})
        self.assertEqual(by_day[13], {("d2", "A1"), ("d2", "A3"), ("d1", "A6"), ("d3", "A6")})
        self.assertEqual(by_day[15], by_day[13])

    def test_req_14_exposure_opened_and_closed_on_the_same_day_is_not_there(self):
        # A4 opened on d1 and the scan on the same day 12 closed it, with A2
        for d in (12, 13, 14, 15):
            self.assertNotIn(("d1", "A4"), {key_of(e) for e in self.asof(d)[1]["exposures"]})
            self.assertNotIn(("d1", "A2"), {key_of(e) for e in self.asof(d)[1]["exposures"]})
        self.assertIn(("d1", "A2"), {key_of(e) for e in self.asof(11)[1]["exposures"]})

    def test_req_14_closing_day_is_the_first_day_it_is_gone(self):
        self.assertIn(("d3", "A1"), {key_of(e) for e in self.asof(9)[1]["exposures"]})
        self.assertNotIn(("d3", "A1"), {key_of(e) for e in self.asof(10)[1]["exposures"]})
        self.assertNotIn(("d1", "A1"), {key_of(e) for e in self.asof(5)[1]["exposures"]})
        self.assertIn(("d1", "A1"), {key_of(e) for e in self.asof(4)[1]["exposures"]})

    def test_req_14_version_and_via_are_those_of_that_day(self):
        s, b = self.asof(2)
        e = {key_of(x): x for x in b["exposures"]}
        self.assertEqual(e[("d3", "A1")]["version"], "1.1.0")
        self.assertEqual(e[("d3", "A1")]["via"], ["libz"])          # before other 1.1.0 existed
        s, b = self.asof(4)
        e = {key_of(x): x for x in b["exposures"]}
        self.assertEqual(e[("d3", "A1")]["via"], ["other"])
        self.assertEqual(e[("d1", "A1")]["version"], "1.0.0")
        self.assertEqual(e[("d1", "A1")]["via"], ["libz"])          # d1 runs other 1.0.0, which requires nothing
        s, b = self.asof(13)
        e = {key_of(x): x for x in b["exposures"]}
        self.assertEqual(e[("d1", "A6")]["version"], "1.2.0")
        self.assertEqual(e[("d1", "A6")]["via"], ["other"])
        self.assertEqual(e[("d2", "A1")]["via"], ["libz"])

    def test_req_14_opened_day_and_fix_by_do_not_move(self):
        for d in range(5, LAST + 1):
            e = {key_of(x): x for x in self.asof(d)[1]["exposures"]}
            self.assertEqual((e[("d2", "A1")]["opened_day"], e[("d2", "A1")]["fix_by"]), (5, 12))
        e = {key_of(x): x for x in self.asof(3)[1]["exposures"]}
        self.assertEqual((e[("d1", "A1")]["opened_day"], e[("d1", "A1")]["fix_by"]), (0, 7))

    def test_req_14_a_day_without_requests_shows_the_state_of_the_day_before(self):
        for d in (1, 6, 7, 9, 11):
            s, b = self.asof(d)
            self.assertEqual([key_of(x) for x in b["exposures"]], [key_of(x) for x in self.base(d)["exposures"]["exposures"]], d)

    def test_req_14_as_of_does_not_change_what_the_service_has_accepted(self):
        before = (get_exposures(""), summ())
        for d in range(LAST + 1):
            self.asof(d)
            summ("?as_of=%d" % d)
        self.assertEqual((get_exposures(""), summ()), before)
        self.assertEqual(release("newone", "1.0.0", LAST)[0], 201)       # the highest accepted day is still 15

    def test_req_14_as_of_after_more_days_still_shows_the_past(self):
        self.assertEqual(release("later", "1.0.0", 20)[0], 201)
        self.assertEqual(scan("d2", [("libz", "1.2.0")], 22)[0], 200)
        for d in range(LAST + 1):
            s, b = self.asof(d)
            self.assertEqual(b, {"exposures": self.expected_exposures(d), "has_more": False}, d)
        s, b = self.asof(22)
        self.assertNotIn(("d2", "A1"), {key_of(x) for x in b["exposures"]})
        s, b = self.asof(21)
        self.assertIn(("d2", "A1"), {key_of(x) for x in b["exposures"]})

    def test_req_14_history_survives_export_and_import(self):
        s, doc = call("GET", "/_test/export")
        self.assertEqual(s, 200)
        want = {d: self.asof(d) for d in range(LAST + 1)}
        reset()
        self.assertEqual(call("POST", "/_test/import", doc)[0], 204)
        for d in range(LAST + 1):
            self.assertEqual(self.asof(d), want[d], d)
        for d in range(LAST + 1):
            self.assertEqual(summ("?as_of=%d" % d), (200, expected_summary(self.expected_exposures(d), d)), d)

    def test_req_14_team_sees_its_own_deployments_as_of(self):
        s, b = self.asof(13, token=T1)
        self.assertEqual(s, 200)
        self.assertEqual({e["deployment_id"] for e in b["exposures"]}, {"d1", "d2"})
        s, b = self.asof(13, token=T2)
        self.assertEqual({e["deployment_id"] for e in b["exposures"]}, {"d3"})
        want = [e for e in self.expected_exposures(13) if e["deployment_id"] in ("d1", "d2")]
        self.assertEqual(self.asof(13, token=T1)[1]["exposures"], want)

    # ---------------------------------------------------------------- REQ-15
    def test_req_15_exploited_is_whether_exploited_day_is_at_most_as_of(self):
        for d in range(LAST + 1):
            with self.subTest(day=d):
                for e in self.asof(d)[1]["exposures"]:
                    want = (e["advisory_id"] == "A1" and d >= 3) or (e["advisory_id"] == "A6" and d >= 14)
                    self.assertEqual(e["exploited"], want, (d, e))

    def test_req_15_overdue_is_whether_as_of_is_greater_than_fix_by(self):
        # d2/A1 was opened on day 5 with fix_by 12
        for d, want in ((5, False), (11, False), (12, False), (13, True), (14, True), (15, True)):
            e = {key_of(x): x for x in self.asof(d)[1]["exposures"]}
            self.assertEqual(e[("d2", "A1")]["overdue"], want, d)
        # d3/A1 opened on day 2 with fix_by 9: boundary at 9 and 10 (open until it is closed on day 10)
        e = {key_of(x): x for x in self.asof(9)[1]["exposures"]}
        self.assertFalse(e[("d3", "A1")]["overdue"])
        e = {key_of(x): x for x in self.asof(7)[1]["exposures"]}
        self.assertFalse(e[("d1", "A2")]["overdue"])

    def test_req_15_current_fields_do_not_leak_into_the_past(self):
        # A1 is exploited from day 3 on; as of day 2 it is not
        e = {key_of(x): x for x in self.asof(2)[1]["exposures"]}
        self.assertFalse(e[("d3", "A1")]["exploited"])
        self.assertFalse(e[("d1", "A1")]["exploited"])
        e = {key_of(x): x for x in self.asof(3)[1]["exposures"]}
        self.assertTrue(e[("d3", "A1")]["exploited"])
        live = {key_of(x): x for x in get_exposures("")[1]["exposures"]}
        self.assertTrue(live[("d1", "A6")]["exploited"])
        e = {key_of(x): x for x in self.asof(13)[1]["exposures"]}
        self.assertFalse(e[("d1", "A6")]["exploited"])

    # ---------------------------------------------------------------- REQ-16
    def test_req_16_summary_day_is_as_of_and_counts_match_for_every_day(self):
        for d in range(LAST + 1):
            with self.subTest(day=d):
                s, b = summ("?as_of=%d" % d)
                self.assertEqual(s, 200, b)
                self.assertEqual(b, expected_summary(self.expected_exposures(d), d))

    def test_req_16_summary_as_of_the_highest_day_equals_live(self):
        self.assertEqual(summ("?as_of=%d" % LAST), (200, self.snaps[LAST]["summary"]))
        self.assertEqual(summ(), summ("?as_of=%d" % LAST))

    def test_req_16_weights_use_the_criticality_of_that_day(self):
        # d1/A6 (severity 80, exploited on day 14): criticality 5 on day 14, 1 on day 15
        r14 = summ("?as_of=14")[1]
        r15 = summ("?as_of=15")[1]
        self.assertEqual(r14["risk"] - r15["risk"], (5 - 1) * 80 * 10)
        self.assertEqual((r14["open_exposures"], r15["open_exposures"]), (4, 4))
        self.assertEqual(r15, summ()[1])
        # before the change of day 3, d1's criticality was 3
        r2, r3 = summ("?as_of=2")[1], summ("?as_of=3")[1]
        self.assertEqual(r2["risk"], 3 * 95 + 5 * 95 + 3 * 50)
        self.assertEqual(r3["risk"], 5 * 95 * 10 + 5 * 95 * 10 + 5 * 50)

    def test_req_16_weights_use_exploited_and_overdue_on_that_day(self):
        # d2/A1: opened day 5, severity 95, exploited from day 3, fix_by 12: weight 2*95*10 on day 12, five times that on day 13
        r12 = summ("?as_of=12")[1]
        r13 = summ("?as_of=13")[1]
        self.assertEqual((r12["overdue"], r13["overdue"]), (0, 1))
        self.assertEqual(r13["risk"] - r12["risk"], 2 * 95 * 10 * 4 + 5 * 80 + 5 * 80)
        self.assertEqual(r12, expected_summary(self.expected_exposures(12), 12))
        self.assertEqual(r13, expected_summary(self.expected_exposures(13), 13))
        self.assertEqual((r12["exploited_open"], r13["exploited_open"]), (1, 1))

    def test_req_16_summary_for_day_zero_and_for_empty_fleet(self):
        self.assertEqual(summ("?as_of=0")[1], expected_summary(self.expected_exposures(0), 0))
        reset()
        self.assertEqual(summ("?as_of=0"), (200, {"day": 0, "open_exposures": 0, "overdue": 0, "exploited_open": 0, "risk": 0}))

    def test_req_16_as_of_summary_on_a_gap_day_uses_that_days_weights(self):
        # day 7: d1/A2 (opened 2, fix_by 92) etc; day 9: d3/A1 fix_by 9 not yet overdue; the A1 exposures of d2 (fix_by 12)
        for d in (1, 6, 7, 9, 11):
            self.assertEqual(summ("?as_of=%d" % d)[1], expected_summary(self.expected_exposures(d), d), d)
        self.assertEqual(summ("?as_of=9")[1]["overdue"], 0)


class Query(Base):
    # ---------------------------------------------------------------- REQ-13
    def setUp(self):
        reset()
        rel3("libz", "1.0.0", 0)
        scan("d1", [("libz", "1.0.0")], 2)
        advisory("A1", "libz", [rng(None, "2.0.0")], 50, 100, 5)
        release("other", "1.0.0", 9)                 # highest accepted day is 9

    def test_req_13_valid_values_are_zero_to_the_highest_accepted_day(self):
        for d in range(0, 10):
            self.assertEqual(get_exposures("?as_of=%d" % d)[0], 200, d)
            self.assertEqual(summ("?as_of=%d" % d)[0], 200, d)
            self.assertEqual(dep_get("d1", "?as_of=%d" % d)[0], 200, d)

    def test_req_13_a_day_after_the_highest_accepted_day_is_422(self):
        for v in (10, 11, 100, 10 ** 9):
            self.assertErr(get_exposures("?as_of=%d" % v), 422, "validation_failed")
            self.assertErr(summ("?as_of=%d" % v), 422, "validation_failed")
            self.assertErr(dep_get("d1", "?as_of=%d" % v), 422, "validation_failed")

    def test_req_13_not_an_integer_is_422(self):
        for v in ("-1", "abc", "", "1.5", "5.0", "1e1", "0x5", "true", "null", "5%20", "%205", "--1", "9999999999999999999999"):
            with self.subTest(v=v):
                self.assertErr(get_exposures("?as_of=" + v), 422, "validation_failed")
                self.assertErr(summ("?as_of=" + v), 422, "validation_failed")
                self.assertErr(dep_get("d1", "?as_of=" + v), 422, "validation_failed")

    def test_req_13_highest_accepted_day_moves_the_upper_bound(self):
        self.assertErr(get_exposures("?as_of=10"), 422, "validation_failed")
        self.assertEqual(release("again", "1.0.0", 10)[0], 201)
        self.assertEqual(get_exposures("?as_of=10")[0], 200)
        self.assertErr(get_exposures("?as_of=11"), 422, "validation_failed")

    def test_req_13_refused_requests_do_not_raise_the_bound(self):
        self.assertErr(release("libz", "1.0.0", 12), 409, "already_released")
        self.assertErr(get_exposures("?as_of=12"), 422, "validation_failed")
        self.assertEqual(get_exposures("?as_of=9")[0], 200)

    def test_req_13_fresh_reset_allows_only_day_zero(self):
        reset()
        self.assertEqual(get_exposures("?as_of=0")[0], 200)
        self.assertEqual(summ("?as_of=0")[0], 200)
        self.assertErr(get_exposures("?as_of=1"), 422, "validation_failed")
        self.assertErr(summ("?as_of=1"), 422, "validation_failed")

    def test_req_13_checks_come_after_the_token_and_the_caller(self):
        self.assertEqual(call("GET", "/exposures?as_of=abc", None, None)[0], 401)
        self.assertEqual(call("GET", "/exposures?as_of=abc", None, "nope")[0], 401)
        self.assertEqual(call("GET", "/summary?as_of=abc", None, None)[0], 401)
        self.assertEqual(call("GET", "/summary?as_of=abc", None, T1)[0], 403)
        self.assertEqual(call("GET", "/summary?as_of=3", None, T1)[0], 403)
        self.assertEqual(call("GET", "/summary?as_of=abc", None, FEED)[0], 403)
        self.assertEqual(call("GET", "/deployments/d1?as_of=abc", None, FEED)[0], 403)
        self.assertEqual(call("GET", "/deployments/d1?as_of=abc", None, None)[0], 401)

    def test_req_13_deployment_path_is_checked_before_as_of(self):
        self.assertErr(dep_get("nope", "?as_of=abc"), 404, "not_found")
        self.assertErr(dep_get("nope", "?as_of=500"), 404, "not_found")
        self.assertErr(dep_get("d3", "?as_of=abc", T1), 404, "not_found")           # another team's
        self.assertErr(dep_get("d1", "?as_of=abc", T1), 422, "validation_failed")

    def test_req_13_as_of_is_checked_after_limit_and_after_and_alongside_them(self):
        # every combination of a bad limit or after with a bad or good as_of is one 422
        for q in ("?limit=0&as_of=abc", "?limit=501&as_of=3", "?limit=x&as_of=3", "?after=bad&as_of=abc", "?after=a/b/c&as_of=3",
                  "?as_of=abc&limit=0", "?as_of=3&after=nope", "?as_of=3&limit=0"):
            with self.subTest(q=q):
                self.assertErr(get_exposures(q), 422, "validation_failed")

    def test_req_13_without_as_of_the_answers_are_live(self):
        s, b = get_exposures("")
        self.assertEqual([key_of(e) for e in b["exposures"]], [("d1", "A1")])
        self.assertEqual(summ()[1]["day"], 9)
        self.assertEqual(dep_get("d1")[1]["deployment"]["last_scan_day"], 2)

    def test_req_13_as_of_zero_is_valid_and_not_treated_as_absent(self):
        s, b = get_exposures("?as_of=0")
        self.assertEqual(b, {"exposures": [], "has_more": False})
        self.assertEqual(summ("?as_of=0")[1]["day"], 0)
        s, b = dep_get("d1", "?as_of=0")
        self.assertEqual(b["deployment"]["packages"], [])
        self.assertIsNone(b["deployment"]["last_scan_day"])

    # ---------------------------------------------------------------- REQ-17
    def history(self):
        reset()
        for v in ("1.0.0", "1.1.0"):
            rel3("libz", v, 0)
        rel3("heronlib", "1.0", 0, eco="heron")
        for d in ("d1", "d2", "d3"):
            scan(d, [("libz", "1.0.0")] + ([("heron", "heronlib", "1.0")] if d == "d1" else []), 1)
        for i, a in enumerate(("A1", "A2", "A3")):
            advisory(a, "libz", [rng(None, "1.1.0")], 30 + i, 100, 2)
        advisory("H1", "heronlib", [rng(None, "2.0")], 30, 100, 2, eco="heron")
        scan("d3", [("libz", "1.1.0")], 6)                 # d3 closes its three exposures on day 6
        release("x", "1.0.0", 8)

    def test_req_17_deployment_id_filter_applies(self):
        self.history()
        s, b = get_exposures("?as_of=4&deployment_id=d2")
        self.assertEqual([key_of(e) for e in b["exposures"]], [("d2", "A1"), ("d2", "A2"), ("d2", "A3")])
        s, b = get_exposures("?as_of=7&deployment_id=d3")
        self.assertEqual(b["exposures"], [])
        s, b = get_exposures("?as_of=4&deployment_id=d3")
        self.assertEqual(len(b["exposures"]), 3)
        self.assertErr(get_exposures("?as_of=4&deployment_id=nope"), 404, "not_found")

    def test_req_17_ecosystem_filter_applies(self):
        self.history()
        s, b = get_exposures("?as_of=4&ecosystem=heron")
        self.assertEqual([key_of(e) for e in b["exposures"]], [("d1", "H1")])
        s, b = get_exposures("?as_of=4&ecosystem=plain")
        self.assertEqual(len(b["exposures"]), 9)
        s, b = get_exposures("?as_of=7&ecosystem=plain")
        self.assertEqual(len(b["exposures"]), 6)
        self.assertEqual(get_exposures("?as_of=4&ecosystem=wren")[1], {"exposures": [], "has_more": False})
        self.assertErr(get_exposures("?as_of=4&ecosystem=rust"), 422, "validation_failed")

    def test_req_17_limit_and_after_page_through_the_past(self):
        self.history()
        full = get_exposures("?as_of=4")[1]["exposures"]
        self.assertEqual(len(full), 10)
        got, after, pages = [], None, 0
        while True:
            q = "?as_of=4&limit=3" + ("&after=%s/%s" % after if after else "")
            s, b = get_exposures(q)
            self.assertEqual(s, 200, b)
            got += b["exposures"]
            pages += 1
            if not b["has_more"]:
                break
            after = key_of(b["exposures"][-1])
        self.assertEqual(got, full)
        self.assertEqual(pages, 4)
        self.assertEqual([key_of(e) for e in full], sorted(key_of(e) for e in full))
        s, b = get_exposures("?as_of=4&limit=3&after=d3/A3")
        self.assertEqual(b, {"exposures": [], "has_more": False})

    def test_req_17_after_may_name_an_exposure_that_is_no_longer_open(self):
        self.history()
        # d3 exposures were open on day 4 and closed on day 6; paging as of day 7 after d3/A1 continues after it
        s, b = get_exposures("?as_of=7&after=d2/A3")
        self.assertEqual(b["exposures"], [])
        s, b = get_exposures("?as_of=7&after=d1/A3")
        self.assertEqual([key_of(e) for e in b["exposures"]], [("d1", "H1"), ("d2", "A1"), ("d2", "A2"), ("d2", "A3")])

    def test_req_17_limit_is_still_checked_with_as_of(self):
        self.history()
        for v in ("0", "501", "-1", "x", "1.5"):
            self.assertErr(get_exposures("?as_of=4&limit=" + v), 422, "validation_failed")
        self.assertEqual(len(get_exposures("?as_of=4&limit=500")[1]["exposures"]), 10)
        s, b = get_exposures("?as_of=4&limit=1")
        self.assertEqual((len(b["exposures"]), b["has_more"]), (1, True))
        s, b = get_exposures("?as_of=4&limit=10")
        self.assertEqual((len(b["exposures"]), b["has_more"]), (10, False))

    def test_req_17_default_limit_is_a_hundred_with_as_of(self):
        reset(world(wide(8)))
        rel3("libz", "1.0.0", 0)
        for i in range(1, 9):
            scan("e%d" % i, [("libz", "1.0.0")], 0)
        for i in range(15):
            advisory("B%02d" % i, "libz", [rng(None, "2.0.0")], 10, 100, 0)
        s, b = get_exposures("?as_of=0")
        self.assertEqual((len(b["exposures"]), b["has_more"]), (100, True))
        s, b = get_exposures("?as_of=0&limit=500")
        self.assertEqual((len(b["exposures"]), b["has_more"]), (120, False))

    def test_req_17_team_visibility_and_deployment_filter_of_another_team(self):
        self.history()
        self.assertErr(get_exposures("?as_of=4&deployment_id=d3", T1), 404, "not_found")
        s, b = get_exposures("?as_of=4", T2)
        self.assertEqual({e["deployment_id"] for e in b["exposures"]}, {"d3"})
        s, b = get_exposures("?as_of=4&deployment_id=d1", T1)
        self.assertEqual(len(b["exposures"]), 4)
        self.assertErr(get_exposures("?as_of=4&limit=0", T1), 422, "validation_failed")

    def test_req_17_every_combination_equals_filtering_the_whole_past(self):
        self.history()
        full = {d: get_exposures("?as_of=%d" % d)[1]["exposures"] for d in (1, 2, 4, 6, 7)}
        for d, lst in full.items():
            for dep in ("d1", "d2", "d3"):
                want = [e for e in lst if e["deployment_id"] == dep]
                self.assertEqual(get_exposures("?as_of=%d&deployment_id=%s" % (d, dep))[1]["exposures"], want, (d, dep))
            for eco in ("plain", "heron"):
                want = [e for e in lst if e["ecosystem"] == eco]
                self.assertEqual(get_exposures("?as_of=%d&ecosystem=%s" % (d, eco))[1]["exposures"], want, (d, eco))


class DeploymentAsOf(Base):
    def setUp(self):
        reset()
        for v in ("1.0.0", "1.1.0"):
            rel3("libz", v, 0)
        rel3("zz", "1.0.0", 0)
        scan("d1", [("libz", "1.0.0")], 2)
        call("POST", "/deployments/d1/changes", {"day": 4, "criticality": 5}, OPS, "c4")
        scan("d1", [("libz", "1.1.0"), ("zz", "1.0.0")], 6)
        call("POST", "/deployments/d1/changes", {"day": 8, "windows": [5, 6]}, OPS, "c8")
        call("POST", "/deployments/d1/changes", {"day": 8, "criticality": 2, "windows": [1]}, OPS, "c8b")
        scan("d2", [("zz", "1.0.0")], 8)
        release("end", "1.0.0", 12)

    def dep(self, d, as_of, token=OPS):
        s, b = dep_get(d, "?as_of=%d" % as_of, token)
        self.assertEqual(s, 200, b)
        return b["deployment"]

    # ---------------------------------------------------------------- REQ-18
    def test_req_18_before_the_first_scan_nothing_is_run_and_last_scan_day_is_null(self):
        for d in (0, 1):
            x = self.dep("d1", d)
            self.assertEqual((x["packages"], x["last_scan_day"]), ([], None))
            self.assertEqual((x["criticality"], x["windows"]), (3, [0, 3]))
        x = self.dep("d2", 7)
        self.assertEqual((x["packages"], x["last_scan_day"]), ([], None))
        self.assertEqual((self.dep("d3", 12)["packages"], self.dep("d3", 12)["last_scan_day"]), ([], None))

    def test_req_18_scan_that_day_counts_and_the_latest_up_to_that_day_is_shown(self):
        x = self.dep("d1", 2)
        self.assertEqual(x["packages"], [{"ecosystem": "plain", "package": "libz", "version": "1.0.0"}])
        self.assertEqual(x["last_scan_day"], 2)
        for d in (3, 4, 5):
            x = self.dep("d1", d)
            self.assertEqual((x["packages"], x["last_scan_day"]),
                             ([{"ecosystem": "plain", "package": "libz", "version": "1.0.0"}], 2))
        x = self.dep("d1", 6)
        self.assertEqual(x["packages"], [{"ecosystem": "plain", "package": "libz", "version": "1.1.0"},
                                         {"ecosystem": "plain", "package": "zz", "version": "1.0.0"}])
        self.assertEqual(x["last_scan_day"], 6)
        self.assertEqual(self.dep("d1", 12)["last_scan_day"], 6)

    def test_req_18_criticality_and_windows_are_those_of_that_day(self):
        self.assertEqual((self.dep("d1", 3)["criticality"], self.dep("d1", 3)["windows"]), (3, [0, 3]))
        self.assertEqual((self.dep("d1", 4)["criticality"], self.dep("d1", 4)["windows"]), (5, [0, 3]))
        self.assertEqual((self.dep("d1", 7)["criticality"], self.dep("d1", 7)["windows"]), (5, [0, 3]))
        self.assertEqual((self.dep("d1", 8)["criticality"], self.dep("d1", 8)["windows"]), (2, [1]))
        self.assertEqual((self.dep("d1", 12)["criticality"], self.dep("d1", 12)["windows"]), (2, [1]))

    def test_req_18_fields_and_identity_stay_as_they_were(self):
        x = self.dep("d1", 6)
        self.assertEqual(set(x), {"deployment_id", "team_id", "criticality", "windows", "packages", "last_scan_day"})
        self.assertEqual((x["deployment_id"], x["team_id"]), ("d1", "t1"))

    def test_req_18_as_of_the_highest_day_equals_the_live_record(self):
        for dep in ("d1", "d2", "d3"):
            self.assertEqual(dep_get(dep, "?as_of=12"), dep_get(dep))

    def test_req_18_other_deployments_are_not_mixed_in(self):
        self.assertEqual(self.dep("d2", 8)["packages"], [{"ecosystem": "plain", "package": "zz", "version": "1.0.0"}])
        self.assertEqual(self.dep("d2", 12)["last_scan_day"], 8)
        self.assertEqual(self.dep("d3", 8)["last_scan_day"], None)

    def test_req_18_team_may_read_its_own_as_of_but_not_another_teams(self):
        self.assertEqual(self.dep("d3", 6, T2)["criticality"], 5)
        self.assertEqual(dep_get("d1", "?as_of=6", T1)[0], 200)
        self.assertErr(dep_get("d1", "?as_of=6", T2), 404, "not_found")
        self.assertErr(dep_get("d3", "?as_of=6", T1), 404, "not_found")
        self.assertEqual(dep_get("d1", "?as_of=6", FEED)[0], 403)
        self.assertEqual(dep_get("d1", "?as_of=6", None)[0], 401)

    def test_req_18_scan_that_empties_the_deployment(self):
        scan("d1", [], 12)
        self.assertEqual(self.dep("d1", 11)["last_scan_day"], 6)
        x = self.dep("d1", 12)
        self.assertEqual((x["packages"], x["last_scan_day"]), ([], 12))

    def test_req_18_two_scans_on_one_day_the_later_one_is_shown(self):
        scan("d3", [("libz", "1.0.0")], 12)
        scan("d3", [("libz", "1.1.0")], 12)
        x = self.dep("d3", 12)
        self.assertEqual(x["packages"], [{"ecosystem": "plain", "package": "libz", "version": "1.1.0"}])
        self.assertEqual(x["last_scan_day"], 12)
        self.assertEqual(self.dep("d3", 11)["last_scan_day"], None)

    def test_req_18_two_changes_on_one_day_both_apply(self):
        x = self.dep("d1", 8)
        self.assertEqual((x["criticality"], x["windows"]), (2, [1]))

    def test_req_18_history_survives_export_and_import(self):
        want = {(d, a): dep_get(d, "?as_of=%d" % a) for d in ("d1", "d2") for a in range(13)}
        s, doc = call("GET", "/_test/export")
        reset()
        self.assertEqual(call("POST", "/_test/import", doc)[0], 204)
        for (d, a), v in want.items():
            self.assertEqual(dep_get(d, "?as_of=%d" % a), v, (d, a))
