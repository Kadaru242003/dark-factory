from common import *


class Releases(Base):
    def test_req_21_s1_22_release_created(self):
        s, b = release("libz", "1.2.0", 0)
        self.assertEqual(s, 201)
        self.assertEqual(b, {"release": {"ecosystem": "plain", "package": "libz", "version": "1.2.0", "day": 0, "requires": []}})

    def test_req_21_s1_22_release_duplicate(self):
        release("libz", "1.2.0", 2)
        self.assertErr(release("libz", "1.2.0", 3), 409, "already_released")
        self.assertOk(release("libz", "1.2.1", 3), 201)
        self.assertOk(release("other", "1.2.0", 3), 201)

    def test_req_21_s1_22_refused_release_does_not_raise_day(self):
        release("libz", "1.0.0", 2)
        self.assertErr(release("libz", "1.0.0", 50), 409, "already_released")
        self.assertEqual(summary()["day"], 2)
        self.assertOk(release("libz", "1.1.0", 3), 201)

    def test_req_21_s1_10_day_rules(self):
        self.assertOk(release("a", "1.0.0", 5), 201)
        self.assertErr(release("a", "1.1.0", 4), 409, "stale_time")
        self.assertOk(release("a", "1.1.0", 5), 201)
        self.assertEqual(summary()["day"], 5)
        self.assertOk(release("a", "1.2.0", 9), 201)
        self.assertEqual(summary()["day"], 9)
        self.assertErr(release("a", "1.3.0", 8), 409, "stale_time")
        # stale changed nothing
        self.assertOk(release("a", "1.3.0", 9), 201)

    def test_req_21_s1_10_invalid_request_does_not_raise_day(self):
        call("POST", "/releases", {"package": "libz", "version": "bad", "day": 99}, FEED)
        self.assertEqual(summary()["day"], 0)
        call("POST", "/releases", {"package": "libz", "version": "1.0.0", "day": 99}, "wrongtoken")
        self.assertEqual(summary()["day"], 0)
        call("POST", "/releases", {"package": "libz", "version": "1.0.0", "day": 99}, OPS)
        self.assertEqual(summary()["day"], 0)

    def test_req_21_s1_10_all_state_changing_endpoints_check_stale(self):
        release("libz", "1.0.0", 10)
        advisory("A1", "libz", [rng(None, None)], day=10)
        reqs = [
            ("POST", "/releases", {"package": "q", "version": "1.0.0", "day": 9}, FEED),
            ("POST", "/advisories", {"advisory_id": "A2", "package": "q", "ranges": [rng(None, None)],
                                     "severity": 1, "likelihood": 1, "day": 9}, FEED),
            ("POST", "/advisories/A1/exploited", {"day": 9}, FEED),
            ("POST", "/deployments/d1/scans", {"day": 9, "packages": []}, SCAN),
            ("POST", "/deployments/d1/changes", {"day": 9, "criticality": 4}, OPS),
            ("POST", "/tokens", {"team_id": "t1", "token": "zzz", "day": 9}, OPS),
            ("POST", "/plans", {"day": 9, "slots": 1}, OPS),
        ]
        for m, p, b, t in reqs:
            with self.subTest(p):
                self.assertErr(call(m, p, b, t), 409, "stale_time")
        self.assertEqual(call("GET", "/deployments/d1", None, OPS)[1]["deployment"]["criticality"], 3)
        self.assertEqual(call("GET", "/deployments/d1", None, "zzz")[0], 401)
        self.assertEqual(call("GET", "/advisories/A1", None, OPS)[1]["advisory"]["exploited_day"], None)
        self.assertEqual(call("GET", "/advisories/A2", None, OPS)[0], 404)
        self.assertOk(plan(10, 1), 201)

    def test_req_21_s1_10_day_field_must_be_present_and_integer(self):
        for d in (-1, 1.0, 2.5, "3", True, None):
            with self.subTest(repr(d)):
                self.assertErr(call("POST", "/plans", {"day": d, "slots": 1}, OPS), 422, "validation_failed")
        self.assertErr(call("POST", "/plans", {"slots": 1}, OPS), 422, "validation_failed")

    def test_req_21_s1_11_windows_mod_7(self):
        # d1 windows [0,3]; days 7,10,14 are in, 8 is not
        for v in ("1.0.0", "1.1.0"):
            release("libz", v, 0)
        scan("d1", [("libz", "1.0.0")], 0)
        advisory("A1", "libz", [rng("1.0.0", "1.1.0")], 50, 1, 0)
        for day, expect in ((1, False), (2, False), (3, True)):
            reset(); release("libz", "1.0.0", 0); release("libz", "1.1.0", 0)
            scan("d1", [("libz", "1.0.0")], 0); advisory("A1", "libz", [rng("1.0.0", "1.1.0")], 50, 1, 0)
            ups = plan(day, 10)[1]["plan"]["upgrades"]
            self.assertEqual(bool(ups), expect, (day, ups))
        for day, expect in ((7, True), (8, False), (10, True), (13, False), (14, True), (17, True), (21, True), (22, False), (700, True), (703, True), (704, False)):
            with self.subTest(day):
                reset(); release("libz", "1.0.0", 0); release("libz", "1.1.0", 0)
                scan("d1", [("libz", "1.0.0")], 0); advisory("A1", "libz", [rng("1.0.0", "1.1.0")], 50, 1, 0)
                ups = plan(day, 10)[1]["plan"]["upgrades"]
                self.assertEqual(bool(ups), expect, (day, ups))


class Advisories(Base):
    def test_req_21_s1_23_create_response(self):
        s, b = advisory("A1", "libz", [rng("1.0.0", "1.2.0")], 75, 120, 3)
        self.assertEqual(s, 201)
        self.assertEqual(b, {"advisory": {"advisory_id": "A1", "ecosystem": "plain", "package": "libz",
                                          "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                                          "severity": 75, "likelihood": 120, "published_day": 3,
                                          "exploited_day": None}})

    def test_req_21_s1_23_duplicate(self):
        advisory("A1", "libz", [rng(None, None)])
        self.assertErr(advisory("A1", "libz", [rng(None, None)]), 409, "already_exists")
        self.assertErr(advisory("A1", "other", [rng("1.0.0", None)], 9, 9, 1), 409, "already_exists")

    def test_req_21_s1_23_bounds(self):
        for sev, lik, ok in ((0, 0, True), (100, 1000, True), (-1, 0, False), (101, 0, False), (0, -1, False),
                             (0, 1001, False), (3.0, 1, False), (1, 3.0, False), ("5", 1, False),
                             (1, "5", False), (True, 1, False), (1, True, False), (None, 1, False), (50.5, 1, False)):
            with self.subTest((sev, lik)):
                reset()
                r = advisory("A1", "libz", [rng(None, None)], sev, lik)
                if ok:
                    self.assertOk(r, 201)
                else:
                    self.assertErr(r, 422, "validation_failed")

    def test_req_21_s1_23_ranges_count(self):
        for n, ok in ((0, False), (1, True), (10, True), (11, False)):
            with self.subTest(n):
                reset()
                rs = [rng("%d.0.0" % i, "%d.5.0" % i) for i in range(n)]
                r = advisory("A1", "libz", rs)
                self.assertErr(r, 422, "validation_failed") if not ok else self.assertOk(r, 201)
        self.assertErr(call("POST", "/advisories", {"advisory_id": "A1", "package": "libz", "ranges": "x",
                       "severity": 1, "likelihood": 1, "day": 0}, FEED), 422, "validation_failed")

    def test_req_21_s1_23_missing_fields(self):
        good = {"advisory_id": "A1", "package": "libz", "ranges": [rng(None, None)], "severity": 1, "likelihood": 1, "day": 0}
        for k in good:
            with self.subTest(k):
                b = dict(good); b.pop(k)
                self.assertErr(call("POST", "/advisories", b, FEED), 422, "validation_failed")
        self.assertErr(call("POST", "/advisories", dict(good, extra=1), FEED), 422, "validation_failed")

    def test_req_21_s1_23_package_need_not_be_released(self):
        self.assertOk(advisory("A1", "never-released", [rng(None, None)]), 201)
        self.assertEqual(call("GET", "/advisories/A1", None, OPS)[0], 200)

    def test_req_21_s1_23_publication_opens_exposure_on_published_day(self):
        release("libz", "1.0.0", 0)
        scan("d1", [("libz", "1.0.0")], 1)
        advisory("A1", "libz", [rng("1.0.0", "1.2.0")], 50, 1, 3)
        s, b = exposures()
        self.assertEqual(b["exposures"], [{"deployment_id": "d1", "advisory_id": "A1", "ecosystem": "plain", "package": "libz",
                                           "version": "1.0.0", "opened_day": 3, "fix_by": 93,
                                           "exploited": False, "overdue": False, "via": ["libz"]}])

    def test_req_21_s1_23_publication_not_matching_opens_nothing(self):
        release("libz", "1.2.0", 0)
        scan("d1", [("libz", "1.2.0")], 1)
        advisory("A1", "libz", [rng("1.0.0", "1.2.0")], 50, 1, 3)
        advisory("A2", "other", [rng(None, None)], 50, 1, 3)
        self.assertEqual(exposures()[1]["exposures"], [])

    def test_req_21_s1_24_exploited(self):
        advisory("A1", "libz", [rng("1.0.0", "1.2.0")], 75, 120, 3)
        s, b = call("POST", "/advisories/A1/exploited", {"day": 9}, FEED)
        self.assertEqual(s, 200)
        self.assertEqual(b["advisory"]["exploited_day"], 9)
        self.assertEqual(b["advisory"]["advisory_id"], "A1")
        self.assertEqual(b["advisory"]["published_day"], 3)
        self.assertEqual(summary()["day"], 9)
        self.assertErr(call("POST", "/advisories/A1/exploited", {"day": 12}, FEED), 409, "already_exploited")
        self.assertEqual(call("GET", "/advisories/A1", None, OPS)[1]["advisory"]["exploited_day"], 9)
        self.assertEqual(summary()["day"], 9)

    def test_req_21_s1_24_exploited_validation(self):
        advisory("A1", "libz", [rng(None, None)])
        for b in ({}, {"day": -1}, {"day": 1.0}, {"day": "1"}, {"day": 1, "x": 1}):
            with self.subTest(b):
                self.assertErr(call("POST", "/advisories/A1/exploited", b, FEED), 422, "validation_failed")
        self.assertEqual(call("GET", "/advisories/A1", None, OPS)[1]["advisory"]["exploited_day"], None)

    def test_req_21_s1_24_get_advisory(self):
        advisory("A1", "libz", [rng(None, "2.0.0"), rng("3.0.0", None)], 7, 8, 1)
        s, b = call("GET", "/advisories/A1", None, OPS)
        self.assertEqual(b["advisory"]["ranges"], [rng(None, "2.0.0"), rng("3.0.0", None)])
        self.assertEqual(b["advisory"]["severity"], 7)
        self.assertEqual(b["advisory"]["likelihood"], 8)

    def test_req_21_s1_24_exploited_marks_exposure(self):
        self.setup_vuln(sev=50)
        advisory("A9", "libz", [rng(None, None)], 10, 1, 0)
        call("POST", "/advisories/A1/exploited", {"day": 2}, FEED)
        es = exposures()[1]["exposures"]
        self.assertEqual({e["advisory_id"]: e["exploited"] for e in es}, {"A1": True, "A9": False})


class Scans(Base):
    def test_req_21_s1_25_scan_replaces(self):
        for p in ("aaa", "libz", "zlib"):
            release(p, "1.0.0")
        s, b = scan("d1", [("zlib", "1.0.0"), ("aaa", "1.0.0"), ("libz", "1.0.0")], 4)
        self.assertEqual(s, 200)
        d = b["deployment"]
        self.assertEqual(d["packages"], [{"ecosystem": "plain", "package": "aaa", "version": "1.0.0"}, {"ecosystem": "plain", "package": "libz", "version": "1.0.0"},
                                         {"ecosystem": "plain", "package": "zlib", "version": "1.0.0"}])
        self.assertEqual(d["last_scan_day"], 4)
        s, b = scan("d1", [("libz", "1.0.0")], 5)
        self.assertEqual(b["deployment"]["packages"], [{"ecosystem": "plain", "package": "libz", "version": "1.0.0"}])
        s, b = scan("d1", [], 6)
        self.assertEqual(b["deployment"]["packages"], [])
        self.assertEqual(b["deployment"]["last_scan_day"], 6)

    def test_req_21_s1_25_scan_response_has_deployment_fields(self):
        s, b = scan("d1", [], 0)
        self.assertEqual(b, {"deployment": {"deployment_id": "d1", "team_id": "t1", "criticality": 3,
                                            "windows": [0, 3], "packages": [], "last_scan_day": 0}})

    def test_req_21_s1_25_duplicate_package_422(self):
        release("libz", "1.0.0"); release("libz", "1.1.0")
        scan("d1", [("libz", "1.0.0")], 0)
        self.assertErr(scan("d1", [("libz", "1.0.0"), ("libz", "1.1.0")], 1), 422, "validation_failed")
        self.assertErr(scan("d1", [("libz", "1.0.0"), ("libz", "1.0.0")], 1), 422, "validation_failed")
        self.assertEqual(call("GET", "/deployments/d1", None, OPS)[1]["deployment"]["last_scan_day"], 0)
        self.assertEqual(summary()["day"], 0)

    def test_req_21_s1_25_dup_package_beats_unknown_release(self):
        self.assertErr(scan("d1", [("nope", "1.0.0"), ("nope", "1.0.0")], 0), 422, "validation_failed")

    def test_req_21_s1_25_unknown_release_409_changes_nothing(self):
        release("libz", "1.0.0", 0)
        scan("d1", [("libz", "1.0.0")], 0)
        self.assertErr(scan("d1", [("libz", "9.9.9")], 3), 409, "unknown_release")
        self.assertErr(scan("d1", [("libz", "1.0.0"), ("nope", "1.0.0")], 3), 409, "unknown_release")
        d = call("GET", "/deployments/d1", None, OPS)[1]["deployment"]
        self.assertEqual(d["packages"], [{"ecosystem": "plain", "package": "libz", "version": "1.0.0"}])
        self.assertEqual(d["last_scan_day"], 0)
        self.assertEqual(summary()["day"], 0)

    def test_req_21_s1_25_scan_validation(self):
        release("libz", "1.0.0")
        for b in ({"packages": []}, {"day": 0}, {"day": 0, "packages": None}, {"day": 0, "packages": {}},
                  {"day": 0, "packages": [{"package": "libz"}]}, {"day": 0, "packages": [{"version": "1.0.0"}]},
                  {"day": 0, "packages": ["libz"]}, {"day": 0, "packages": [{"package": "Bad", "version": "1.0.0"}]},
                  {"day": 0, "packages": [{"package": "libz", "version": 1}]}):
            with self.subTest(b):
                self.assertErr(call("POST", "/deployments/d1/scans", b, SCAN), 422, "validation_failed")

    def test_req_21_s1_25_scan_opens_and_closes_on_scan_day(self):
        for v in ("1.0.0", "1.2.0"):
            release("libz", v, 0)
        advisory("A1", "libz", [rng("1.0.0", "1.2.0")], 50, 1, 0)
        self.assertEqual(exposures()[1]["exposures"], [])
        scan("d1", [("libz", "1.0.0")], 4)
        e = exposures()[1]["exposures"]
        self.assertEqual((e[0]["opened_day"], e[0]["fix_by"], e[0]["version"]), (4, 94, "1.0.0"))
        scan("d1", [("libz", "1.0.0")], 6)  # unchanged: same exposure
        self.assertEqual(exposures()[1]["exposures"][0]["opened_day"], 4)
        scan("d1", [("libz", "1.2.0")], 8)
        self.assertEqual(exposures()[1]["exposures"], [])
        scan("d1", [("libz", "1.0.0")], 20)
        e = exposures()[1]["exposures"]
        self.assertEqual((e[0]["opened_day"], e[0]["fix_by"]), (20, 110))
        scan("d1", [], 25)
        self.assertEqual(exposures()[1]["exposures"], [])

    def test_req_21_s1_1_only_scan_changes_what_runs(self):
        self.setup_vuln(sev=50)
        before = call("GET", "/deployments/d1", None, OPS)[1]
        plan(0, 10)
        call("POST", "/deployments/d1/changes", {"day": 1, "criticality": 5, "windows": [0]}, OPS)
        advisory("A2", "libz", [rng(None, None)], 1, 1, 1)
        call("POST", "/advisories/A1/exploited", {"day": 2}, FEED)
        release("libz", "1.4.0", 3)
        after = call("GET", "/deployments/d1", None, OPS)[1]["deployment"]
        self.assertEqual(after["packages"], before["deployment"]["packages"])
        self.assertEqual(after["last_scan_day"], before["deployment"]["last_scan_day"])

    def test_req_21_s1_1_scan_does_not_change_other_deployments(self):
        release("libz", "1.0.0"); scan("d1", [("libz", "1.0.0")], 0)
        scan("d2", [], 0)
        self.assertEqual(call("GET", "/deployments/d1", None, OPS)[1]["deployment"]["packages"],
                         [{"ecosystem": "plain", "package": "libz", "version": "1.0.0"}])

    def test_req_21_s1_26_get_deployment(self):
        s, b = call("GET", "/deployments/d1", None, T1)
        self.assertEqual(b, {"deployment": {"deployment_id": "d1", "team_id": "t1", "criticality": 3,
                                            "windows": [0, 3], "packages": [], "last_scan_day": None}})
        s, b = call("GET", "/deployments/d3", None, OPS)
        self.assertEqual(b["deployment"]["team_id"], "t2")
        self.assertEqual(sorted(b["deployment"]["windows"]), [0, 1, 2, 3, 4, 5, 6])

    def test_req_21_s1_26_scan_by_team_or_ops_forbidden(self):
        self.assertErr(scan("d1", [], 0, token=T1), 403, "forbidden")
        self.assertErr(scan("d1", [], 0, token=OPS), 403, "forbidden")


class Changes(Base):
    def post(self, b, dep="d1", **kw):
        return call("POST", "/deployments/%s/changes" % dep, b, OPS, **kw)

    def test_req_21_s1_27_change_values(self):
        s, b = self.post({"day": 20, "criticality": 5, "windows": [1, 4]})
        self.assertEqual(s, 200)
        d = b["deployment"]
        self.assertEqual((d["criticality"], sorted(d["windows"]), d["deployment_id"], d["team_id"]), (5, [1, 4], "d1", "t1"))
        self.assertEqual(summary()["day"], 20)
        d = call("GET", "/deployments/d1", None, T1)[1]["deployment"]
        self.assertEqual((d["criticality"], sorted(d["windows"])), (5, [1, 4]))

    def test_req_21_s1_27_partial_changes(self):
        d = self.post({"day": 1, "criticality": 1})[1]["deployment"]
        self.assertEqual((d["criticality"], sorted(d["windows"])), (1, [0, 3]))
        d = self.post({"day": 1, "windows": [6]})[1]["deployment"]
        self.assertEqual((d["criticality"], d["windows"]), (1, [6]))

    def test_req_21_s1_27_change_validation(self):
        bad = [{"day": 1}, {"criticality": 2}, {"day": 1, "criticality": 0}, {"day": 1, "criticality": 6},
               {"day": 1, "criticality": 2.0}, {"day": 1, "criticality": True}, {"day": 1, "criticality": "2"},
               {"day": 1, "windows": []}, {"day": 1, "windows": [7]}, {"day": 1, "windows": [1, 1]},
               {"day": 1, "windows": [-1]}, {"day": 1, "windows": [1.0]}, {"day": 1, "windows": "1"},
               {"day": 1, "criticality": 2, "x": 1}, {"day": 1, "criticality": None}, {"day": 1, "windows": None}]
        for b in bad:
            with self.subTest(b):
                self.assertErr(self.post(b), 422, "validation_failed")
        self.assertEqual(call("GET", "/deployments/d1", None, OPS)[1]["deployment"]["criticality"], 3)
        self.assertEqual(summary()["day"], 0)

    def test_req_21_s1_27_change_affects_plans(self):
        for v in ("1.0.0", "1.1.0"):
            release("libz", v)
        scan("d1", [("libz", "1.0.0")]); advisory("A1", "libz", [rng("1.0.0", "1.1.0")])
        self.post({"day": 1, "windows": [4]})
        self.assertEqual(plan(3, 5)[1]["plan"]["upgrades"], [])   # old window day 3
        self.assertEqual(len(plan(4, 5)[1]["plan"]["upgrades"]), 1)

    def test_req_21_s1_27_change_affects_weights_and_not_fix_by(self):
        self.setup_vuln(sev=50)
        self.assertEqual(summary()["risk"], 150)  # 3*50
        e0 = exposures()[1]["exposures"][0]
        self.post({"day": 2, "criticality": 5})
        self.assertEqual(summary()["risk"], 250)
        e1 = exposures()[1]["exposures"][0]
        self.assertEqual((e0["opened_day"], e0["fix_by"]), (e1["opened_day"], e1["fix_by"]))
        self.post({"day": 3, "windows": [2]})
        self.assertEqual(exposures()[1]["exposures"][0]["fix_by"], e0["fix_by"])

    def test_req_21_s1_6_fix_by_is_fixed_when_opened(self):
        self.setup_vuln(sev=95, day=0)  # fix_by 7
        self.assertEqual(exposures()[1]["exposures"][0]["fix_by"], 7)
        scan("d1", [("libz", "1.1.0")], 5)   # still exposed; unchanged
        call("POST", "/advisories/A1/exploited", {"day": 6}, FEED)
        self.post({"day": 7, "criticality": 1})
        release("libz", "1.4.0", 9)
        self.assertEqual(exposures()[1]["exposures"][0]["fix_by"], 7)
        self.assertEqual(exposures()[1]["exposures"][0]["opened_day"], 0)

    def test_req_21_s1_27_path_and_role(self):
        self.assertErr(self.post({"day": 1, "criticality": 2}, dep="nope"), 404, "not_found")
        self.assertErr(call("POST", "/deployments/d1/changes", {"day": 1, "criticality": 2}, T1), 403, "forbidden")
        self.assertErr(call("POST", "/deployments/d1/changes", {"day": 1, "criticality": 2}, SCAN), 403, "forbidden")
