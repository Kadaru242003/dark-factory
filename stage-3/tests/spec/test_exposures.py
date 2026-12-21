from common import *


class Fields(Base):
    def test_req_21_s1_28_fix_by_table(self):
        for sev, add in ((100, 7), (90, 7), (89, 30), (70, 30), (69, 90), (40, 90), (39, 180), (0, 180)):
            with self.subTest(sev):
                reset()
                release("libz", "1.0.0", 0)
                scan("d1", [("libz", "1.0.0")], 2)
                advisory("A1", "libz", [rng(None, None)], sev, 1, 4)
                e = exposures()[1]["exposures"][0]
                self.assertEqual((e["opened_day"], e["fix_by"]), (4, 4 + add))

    def test_req_21_s1_28_exposure_fields_exact(self):
        self.setup_vuln(sev=75, day=4)
        e = exposures()[1]["exposures"]
        self.assertEqual(e, [{"deployment_id": "d1", "advisory_id": "A1", "ecosystem": "plain", "package": "libz", "version": "1.0.0",
                              "opened_day": 4, "fix_by": 34, "exploited": False, "overdue": False, "via": ["libz"]}])

    def test_req_21_s1_28_overdue_boundary(self):
        self.setup_vuln(sev=95, day=0)  # fix_by 7
        release("other", "1.0.0", 7)
        self.assertFalse(exposures()[1]["exposures"][0]["overdue"])
        self.assertEqual(summary()["overdue"], 0)
        release("other", "1.0.1", 8)
        self.assertTrue(exposures()[1]["exposures"][0]["overdue"])
        self.assertEqual(summary()["overdue"], 1)

    def test_req_21_s1_28_reopen_is_new_exposure(self):
        self.setup_vuln(sev=95, day=0)
        scan("d1", [("libz", "1.3.0")], 3)
        scan("d1", [("libz", "1.0.0")], 10)
        e = exposures()[1]["exposures"][0]
        self.assertEqual((e["opened_day"], e["fix_by"], e["overdue"]), (10, 17, False))

    def test_req_21_s1_28_version_follows_running(self):
        self.setup_vuln(sev=50)
        scan("d1", [("libz", "1.1.0")], 2)
        e = exposures()[1]["exposures"][0]
        self.assertEqual((e["version"], e["opened_day"]), ("1.1.0", 0))

    def test_req_21_s1_28_scan_to_another_exposed_version_keeps_exposure(self):
        # no closing/reopening when still inside the ranges
        self.setup_vuln(sev=95, day=0)
        scan("d1", [("libz", "1.1.0")], 6)
        e = exposures()[1]["exposures"][0]
        self.assertEqual((e["opened_day"], e["fix_by"]), (0, 7))

    def test_req_21_s1_28_multiple_advisories_one_deployment(self):
        self.setup_vuln(sev=50)
        advisory("A2", "libz", [rng("1.0.0", "1.1.0")], 95, 1, 2)
        advisory("A3", "libz", [rng("1.1.0", None)], 95, 1, 2)
        es = exposures()[1]["exposures"]
        self.assertEqual([(e["advisory_id"], e["opened_day"]) for e in es], [("A1", 0), ("A2", 2)])

    def test_req_21_s1_28_exploited_does_not_close_or_move(self):
        self.setup_vuln(sev=50)
        call("POST", "/advisories/A1/exploited", {"day": 5}, FEED)
        e = exposures()[1]["exposures"][0]
        self.assertEqual((e["opened_day"], e["fix_by"], e["exploited"]), (0, 90, True))


class Listing(Base):
    def populate(self):
        w = world([{"deployment_id": x, "team_id": "t1", "criticality": 1, "windows": [0]} for x in ("d10", "d20")])
        reset(w)
        release("libz", "1.0.0")
        for d in ("d1", "d10", "d2", "d20", "d3"):
            scan(d, [("libz", "1.0.0")])
        for a in ("A2", "A10", "B", "a1"):
            advisory(a, "libz", [rng(None, None)], 10)

    def keys(self, q="", token=OPS):
        s, b = exposures(token, q)
        self.assertEqual(s, 200, b)
        return [(e["deployment_id"], e["advisory_id"]) for e in b["exposures"]], b["has_more"]

    def test_req_21_s1_29_order(self):
        self.populate()
        ks, hm = self.keys()
        self.assertFalse(hm)
        self.assertEqual(len(ks), 20)
        self.assertEqual(ks, sorted(ks))
        self.assertEqual(ks[:5], [("d1", "A10"), ("d1", "A2"), ("d1", "B"), ("d1", "a1"), ("d10", "A10")])

    def test_req_21_s1_29_team_scope(self):
        self.populate()
        ks, _ = self.keys(token=T1)
        self.assertEqual({k[0] for k in ks}, {"d1", "d10", "d2", "d20"})
        ks, _ = self.keys(token=T2)
        self.assertEqual({k[0] for k in ks}, {"d3"})
        self.assertEqual(len(ks), 4)

    def test_req_21_s1_29_limit_and_paging(self):
        self.populate()
        allk, _ = self.keys()
        got, after = [], None
        for i in range(30):
            q = "?limit=3" + ("&after=" + after if after else "")
            s, b = exposures(OPS, q)
            self.assertEqual(s, 200)
            self.assertLessEqual(len(b["exposures"]), 3)
            got += [(e["deployment_id"], e["advisory_id"]) for e in b["exposures"]]
            if not b["has_more"]:
                break
            self.assertEqual(len(b["exposures"]), 3)
            last = b["exposures"][-1]
            after = last["deployment_id"] + "/" + last["advisory_id"]
        self.assertEqual(got, allk)

    def test_req_21_s1_29_has_more_exact(self):
        self.populate()
        self.assertTrue(self.keys("?limit=19")[1])
        self.assertFalse(self.keys("?limit=20")[1])
        self.assertFalse(self.keys("?limit=500")[1])
        ks, hm = self.keys("?limit=1")
        self.assertEqual((len(ks), hm), (1, True))

    def test_req_21_s1_29_default_limit_100(self):
        w = world([{"deployment_id": "x%03d" % i, "team_id": "t1", "criticality": 1, "windows": [0]} for i in range(60)])
        reset(w)
        release("libz", "1.0.0")
        for i in range(60):
            scan("x%03d" % i, [("libz", "1.0.0")])
        advisory("A1", "libz", [rng(None, None)]); advisory("A2", "libz", [rng(None, None)])
        ks, hm = self.keys()
        self.assertEqual((len(ks), hm), (100, True))
        ks, hm = self.keys("?limit=500")
        self.assertEqual((len(ks), hm), (120, False))

    def test_req_21_s1_29_after_strictly_and_nonexistent(self):
        self.populate()
        ks, _ = self.keys("?after=d1/A2")
        self.assertEqual(ks[0], ("d1", "B"))
        ks, _ = self.keys("?after=d1/A5")  # not an existing exposure
        self.assertEqual(ks[0], ("d1", "B"))
        ks, _ = self.keys("?after=d3/a1")
        self.assertEqual(ks, [])
        ks, _ = self.keys("?after=a/a")
        self.assertEqual(len(ks), 20)
        ks, _ = self.keys("?after=d10/A10&deployment_id=d10")
        self.assertEqual(ks, [("d10", "A2"), ("d10", "B"), ("d10", "a1")])

    def test_req_21_s1_29_deployment_filter(self):
        self.populate()
        ks, _ = self.keys("?deployment_id=d2")
        self.assertEqual(ks, [("d2", "A10"), ("d2", "A2"), ("d2", "B"), ("d2", "a1")])
        ks, _ = self.keys("?deployment_id=d1", T1)
        self.assertEqual(len(ks), 4)
        self.assertErr(exposures(OPS, "?deployment_id=nope"), 404, "not_found")
        self.assertErr(exposures(T1, "?deployment_id=d3"), 404, "not_found")
        self.assertErr(exposures(T1, "?deployment_id=nope"), 404, "not_found")
        # deployment with no exposures
        reset()
        self.assertEqual(self.keys("?deployment_id=d1")[0], [])

    def test_req_21_s1_29_bad_params(self):
        self.populate()
        for q in ("?limit=0", "?limit=501", "?limit=-1", "?limit=abc", "?limit=1.5", "?limit=", "?limit=1e1",
                  "?after=d1", "?after=d1/", "?after=/A1", "?after=a/b/c", "?after=", "?after=d%201/A1",
                  "?after=d1/A1/", "?after=%C3%A9/a"):
            with self.subTest(q):
                self.assertErr(exposures(OPS, q), 422, "validation_failed")

    def test_req_21_s1_29_closed_exposures_not_listed(self):
        self.populate()
        release("libz", "2.0.0")
        advisory("Z", "libz", [rng("1.0.0", "2.0.0")], 10)
        scan("d1", [("libz", "2.0.0")])
        ks, _ = self.keys("?deployment_id=d1")
        self.assertNotIn(("d1", "Z"), ks)

    def test_req_21_s1_29_empty_listing(self):
        s, b = exposures()
        self.assertEqual(b, {"exposures": [], "has_more": False})


class Summary(Base):
    def test_req_21_s1_32_summary_empty(self):
        self.assertEqual(summary(), {"day": 0, "open_exposures": 0, "overdue": 0, "exploited_open": 0, "risk": 0})

    def test_req_21_s1_32_weights(self):
        # crit 3, sev 60; d1
        self.setup_vuln(sev=60)  # fix_by = 90
        self.assertEqual(summary(), {"day": 0, "open_exposures": 1, "overdue": 0, "exploited_open": 0, "risk": 180})
        call("POST", "/advisories/A1/exploited", {"day": 5}, FEED)
        self.assertEqual(summary(), {"day": 5, "open_exposures": 1, "overdue": 0, "exploited_open": 1, "risk": 1800})
        release("other", "1.0.0", 90)
        self.assertEqual(summary()["risk"], 1800)
        release("other", "1.0.1", 91)
        self.assertEqual(summary(), {"day": 91, "open_exposures": 1, "overdue": 1, "exploited_open": 1, "risk": 9000})

    def test_req_21_s1_32_overdue_only_multiplier(self):
        self.setup_vuln(sev=95)  # fix_by 7, crit 3
        release("other", "1.0.0", 8)
        self.assertEqual(summary()["risk"], 3 * 95 * 5)

    def test_req_21_s1_32_exploited_day_equal_current_counts(self):
        self.setup_vuln(sev=20)
        call("POST", "/advisories/A1/exploited", {"day": 4}, FEED)
        self.assertEqual(summary()["risk"], 3 * 20 * 10)

    def test_req_21_s1_32_sum_of_many(self):
        self.setup_vuln(sev=50)
        scan("d3", [("libz", "1.1.0")], 0)     # crit 5
        scan("d2", [("libz", "1.0.0")], 0)     # crit 2
        advisory("A2", "libz", [rng("1.1.0", None)], 10, 1, 0)
        s = summary()
        # d1: A1 3*50; d2: A1 2*50; d3: A1 5*50, A2 5*10
        self.assertEqual((s["open_exposures"], s["risk"]), (4, 150 + 100 + 250 + 50))

    def test_req_21_s1_32_closing_reduces_risk(self):
        self.setup_vuln(sev=50)
        scan("d1", [("libz", "1.3.0")], 1)
        self.assertEqual(summary(), {"day": 1, "open_exposures": 0, "overdue": 0, "exploited_open": 0, "risk": 0})

    def test_req_21_s1_32_summary_day_follows_highest(self):
        release("a", "1.0.0", 17)
        self.assertEqual(summary()["day"], 17)
        self.assertErr(call("GET", "/summary", None, T1), 403, "forbidden")
