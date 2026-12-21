from common import *


class Contract(Base):
    def test_req_21_s1_15_health(self):
        s, _ = call("GET", "/health")
        self.assertEqual(s, 200)

    def test_req_21_s1_15_health_needs_no_token(self):
        self.assertEqual(call("GET", "/health", token=None)[0], 200)

    def test_req_21_s1_18_reset_returns_204_and_clears(self):
        release("libz", "1.0.0", 5)
        advisory("A1", "libz", [rng(None, None)])
        plan(6, 3)
        reset()
        self.assertEqual(summary(), {"day": 0, "open_exposures": 0, "overdue": 0, "exploited_open": 0, "risk": 0})
        self.assertOk(release("libz", "1.0.0", 0), 201)
        self.assertOk(advisory("A1", "libz", [rng(None, None)]), 201)
        self.assertOk(plan(0, 3), 201)
        self.assertEqual(call("GET", "/advisories/A9", None, OPS)[0], 404)

    def test_req_21_s1_18_reset_resets_tokens(self):
        call("POST", "/tokens", {"team_id": "t1", "token": "newtok", "day": 0}, OPS)
        reset()
        self.assertEqual(call("GET", "/deployments/d1", None, T1)[0], 200)
        self.assertEqual(call("GET", "/deployments/d1", None, "newtok")[0], 401)

    def _bad_reset(self, mutate):
        release("libz", "1.0.0", 3)
        w = world()
        mutate(w)
        s, b = call("POST", "/_test/reset", w)
        self.assertEqual(s, 422, (s, b))
        self.assertEqual(b["error"]["code"], "validation_failed")
        # state untouched
        self.assertErr(release("libz", "1.0.0", 3), 409, "already_released")
        self.assertEqual(summary()["day"], 3)
        self.assertEqual(call("GET", "/deployments/d1", None, T1)[0], 200)

    def test_req_21_s1_18_reset_invalid_bodies_change_nothing(self):
        cases = {
            "dup team": lambda w: w["teams"].append({"team_id": "t1", "token": "zz"}),
            "dup team token": lambda w: w["teams"].append({"team_id": "t3", "token": T1}),
            "empty token": lambda w: w["teams"].append({"team_id": "t3", "token": ""}),
            "empty feed": lambda w: w.update(feed_token=""),
            "missing ops": lambda w: w.pop("ops_token"),
            "extra top": lambda w: w.update(extra=1),
            "extra team field": lambda w: w["teams"][0].update(x=1),
            "extra dep field": lambda w: w["deployments"][0].update(x=1),
            "dup dep": lambda w: w["deployments"].append(dict(w["deployments"][0])),
            "unknown team": lambda w: w["deployments"][0].update(team_id="nope"),
            "crit 0": lambda w: w["deployments"][0].update(criticality=0),
            "crit 6": lambda w: w["deployments"][0].update(criticality=6),
            "crit float": lambda w: w["deployments"][0].update(criticality=3.0),
            "crit bool": lambda w: w["deployments"][0].update(criticality=True),
            "crit str": lambda w: w["deployments"][0].update(criticality="3"),
            "windows empty": lambda w: w["deployments"][0].update(windows=[]),
            "windows dup": lambda w: w["deployments"][0].update(windows=[1, 1]),
            "windows 7": lambda w: w["deployments"][0].update(windows=[7]),
            "windows -1": lambda w: w["deployments"][0].update(windows=[-1]),
            "windows float": lambda w: w["deployments"][0].update(windows=[1.0]),
            "windows bool": lambda w: w["deployments"][0].update(windows=[True]),
            "windows not list": lambda w: w["deployments"][0].update(windows=3),
            "teams not list": lambda w: w.update(teams="x"),
            "bad id": lambda w: w["deployments"][0].update(deployment_id="a/b"),
            "token int": lambda w: w.update(scanner_token=5),
        }
        for name, m in cases.items():
            with self.subTest(name):
                reset()
                self._bad_reset(m)

    def test_req_21_s1_18_reset_malformed_json(self):
        for raw in ("{", "", "[]", "null", "42"):
            with self.subTest(raw):
                s, _ = call("POST", "/_test/reset", raw=raw)
                self.assertEqual(s, 422)

    def test_req_21_s1_18_reset_accepts_edge_world(self):
        w = world()
        w["deployments"][0]["windows"] = [6, 0]
        w["deployments"][0]["criticality"] = 5
        w["teams"].append({"team_id": "A_b.c:d-9" + "x" * 55, "token": "q"})
        reset(w)
        self.assertEqual(call("GET", "/deployments/d1", None, OPS)[0], 200)

    def test_req_21_s1_16_error_shape(self):
        for resp in (call("GET", "/summary"), call("GET", "/summary", None, T1),
                     call("GET", "/deployments/nope", None, OPS), release("libz", "bad", 0)):
            s, b = resp
            self.assertEqual(set(b.keys()), {"error"})
            self.assertIsInstance(b["error"]["code"], str)
            self.assertIsInstance(b["error"]["message"], str)

    def test_req_21_s1_16_malformed_bodies(self):
        for raw in ("{", "", "[]", "null", '"x"', "12", "{'a':1}"):
            with self.subTest(raw):
                s, b = call("POST", "/releases", raw=raw, token=FEED)
                self.assertErr((s, b), 422, "validation_failed")

    def test_req_21_s1_16_missing_and_wrong_type_fields(self):
        good = {"package": "libz", "version": "1.0.0", "day": 0}
        for k in good:
            with self.subTest("missing " + k):
                b = dict(good); b.pop(k)
                self.assertErr(call("POST", "/releases", b, FEED), 422, "validation_failed")
        for k, v in (("package", 5), ("package", None), ("version", 1), ("version", None),
                     ("day", "1"), ("day", 1.0), ("day", 1.5), ("day", True), ("day", None), ("day", -1),
                     ("day", [0])):
            with self.subTest("%s=%r" % (k, v)):
                b = dict(good); b[k] = v
                self.assertErr(call("POST", "/releases", b, FEED), 422, "validation_failed")
        self.assertErr(call("POST", "/releases", dict(good, extra=1), FEED), 422, "validation_failed")

    def test_req_21_s1_16_unknown_fields_nested(self):
        self.assertErr(call("POST", "/advisories", {"advisory_id": "A1", "package": "libz",
                       "ranges": [{"introduced": None, "fixed": None, "x": 1}], "severity": 5,
                       "likelihood": 5, "day": 0}, FEED), 422, "validation_failed")
        release("libz", "1.0.0")
        self.assertErr(call("POST", "/deployments/d1/scans", {"day": 0, "packages": [
            {"package": "libz", "version": "1.0.0", "x": 1}]}, SCAN), 422, "validation_failed")
        self.assertErr(call("POST", "/deployments/d1/scans", {"day": 0, "packages": [], "x": 1}, SCAN),
                       422, "validation_failed")
        self.assertErr(call("POST", "/plans", {"day": 0, "slots": 1, "x": 1}, OPS), 422, "validation_failed")

    def test_req_21_s1_16_unknown_path_ids_404(self):
        self.assertErr(call("GET", "/deployments/nope", None, OPS), 404, "not_found")
        self.assertErr(scan("nope", [], 0), 404, "not_found")
        self.assertErr(call("POST", "/deployments/nope/changes", {"day": 0, "criticality": 2}, OPS), 404, "not_found")
        self.assertErr(call("GET", "/advisories/nope", None, OPS), 404, "not_found")
        self.assertErr(call("POST", "/advisories/nope/exploited", {"day": 0}, FEED), 404, "not_found")

    def test_req_21_s1_17_order_token_before_everything(self):
        self.assertErr(call("POST", "/deployments/nope/scans", raw="{", token=None), 401, "unauthenticated")
        self.assertErr(call("POST", "/deployments/nope/scans", raw="{", token="bogus"), 401, "unauthenticated")

    def test_req_21_s1_17_order_permission_before_path_and_body(self):
        self.assertErr(call("POST", "/deployments/nope/scans", raw="{", token=OPS), 403, "forbidden")
        self.assertErr(call("POST", "/advisories/nope/exploited", raw="{", token=OPS), 403, "forbidden")

    def test_req_21_s1_17_order_path_before_body(self):
        self.assertErr(call("POST", "/deployments/nope/scans", raw="{", token=SCAN), 404, "not_found")
        self.assertErr(call("POST", "/deployments/nope/changes", {"zz": 1}, OPS), 404, "not_found")
        self.assertErr(call("POST", "/advisories/nope/exploited", {"zz": 1}, FEED), 404, "not_found")

    def test_req_21_s1_17_order_body_before_key_and_stale(self):
        release("libz", "1.0.0", 10)
        # invalid body at a stale day -> 422
        self.assertErr(call("POST", "/releases", {"package": "libz", "version": "x", "day": 1}, FEED), 422, "validation_failed")
        # invalid body with key reuse -> 422
        k = "key-order-1"
        self.assertOk(release("libz", "1.1.0", 10, key=k), 201)
        self.assertErr(call("POST", "/releases", {"package": "libz", "version": "bad", "day": 10}, FEED, k), 422, "validation_failed")

    def test_req_21_s1_17_order_key_before_stale(self):
        k = "key-order-2"
        self.assertOk(release("libz", "1.0.0", 10, key=k), 201)
        self.assertErr(call("POST", "/releases", {"package": "libz", "version": "2.0.0", "day": 3}, FEED, k),
                       409, "idempotency_key_reuse")

    def test_req_21_s1_17_order_stale_before_state(self):
        release("libz", "1.0.0", 10)
        self.assertErr(release("libz", "1.0.0", 3), 409, "stale_time")
        self.assertErr(scan("d1", [("nope", "1.0.0")], 3), 409, "stale_time")
        self.assertErr(call("POST", "/advisories/A9/exploited", {"day": 3}, FEED), 404, "not_found")  # path before stale
        advisory("A1", "libz", [rng(None, None)], day=10)
        self.assertErr(advisory("A1", "libz", [rng(None, None)], day=3), 409, "stale_time")
        self.assertErr(plan(3, 1), 409, "stale_time")

    def test_req_21_s1_17_missing_key_is_422_before_state(self):
        release("libz", "1.0.0", 0)
        self.assertErr(release("libz", "1.0.0", 0, key=None), 422, "validation_failed")

    def test_req_21_s1_19_unauthenticated(self):
        eps = [("GET", "/summary"), ("GET", "/exposures"), ("GET", "/deployments/d1"), ("GET", "/advisories/A1"),
               ("POST", "/releases"), ("POST", "/plans"), ("POST", "/tokens")]
        for m, p in eps:
            for tok in (None, "nope", ""):
                with self.subTest((m, p, tok)):
                    s, b = call(m, p, {"day": 0} if m == "POST" else None, token=tok)
                    self.assertErr((s, b), 401, "unauthenticated")

    def test_req_21_s1_19_non_bearer_scheme_is_401(self):
        s, b = call("GET", "/summary", headers={"Authorization": "Basic " + OPS})
        self.assertErr((s, b), 401, "unauthenticated")
        s, b = call("GET", "/summary", headers={"Authorization": OPS})
        self.assertErr((s, b), 401, "unauthenticated")

    def test_req_21_s1_19_caller_table(self):
        release("libz", "1.0.0", 0)
        advisory("A1", "libz", [rng(None, None)], day=0)
        roles = {"feed": FEED, "scan": SCAN, "team": T1, "ops": OPS}
        valid = {
            "release": ("POST", "/releases", {"package": "p2", "version": "1.0.0", "day": 0}, {"feed"}),
            "adv": ("POST", "/advisories", {"advisory_id": "A2", "package": "p2", "ranges": [rng(None, None)],
                                            "severity": 1, "likelihood": 1, "day": 0}, {"feed"}),
            "exploited": ("POST", "/advisories/A1/exploited", {"day": 0}, {"feed"}),
            "scan": ("POST", "/deployments/d1/scans", {"day": 0, "packages": []}, {"scan"}),
            "plan": ("POST", "/plans", {"day": 0, "slots": 0}, {"ops"}),
            "change": ("POST", "/deployments/d1/changes", {"day": 0, "criticality": 2}, {"ops"}),
            "tokens": ("POST", "/tokens", {"team_id": "t2", "token": "brandnew", "day": 0}, {"ops"}),
            "summary": ("GET", "/summary", None, {"ops"}),
            "advget": ("GET", "/advisories/A1", None, {"ops"}),
            "depget": ("GET", "/deployments/d1", None, {"ops", "team"}),
            "exps": ("GET", "/exposures", None, {"ops", "team"}),
        }
        for name, (m, p, b, allowed) in valid.items():
            for r, tok in roles.items():
                if r in allowed:
                    continue
                with self.subTest((name, r)):
                    self.assertErr(call(m, p, b, tok), 403, "forbidden")
        for name, (m, p, b, allowed) in valid.items():
            for r, tok in roles.items():
                if r not in allowed or name in ("tokens",):
                    continue
                with self.subTest(("allowed", name, r)):
                    s, _ = call(m, p, b, tok)
                    self.assertIn(s, (200, 201), (name, r))

    def test_req_21_s1_20_other_team_deployment_is_404(self):
        self.assertErr(call("GET", "/deployments/d3", None, T1), 404, "not_found")
        self.assertErr(call("GET", "/deployments/d1", None, T2), 404, "not_found")
        self.assertEqual(call("GET", "/deployments/d3", None, OPS)[0], 200)
        self.assertEqual(call("GET", "/deployments/d3", None, T2)[0], 200)
