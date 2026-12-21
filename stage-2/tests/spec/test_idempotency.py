from common import *


class Idempotency(Base):
    def test_req_32_s1_34_key_required_on_all_post_endpoints(self):
        release("libz", "1.0.0", 0)
        advisory("A1", "libz", [rng(None, None)])
        reqs = [
            ("/releases", {"package": "p", "version": "1.0.0", "day": 0}, FEED),
            ("/advisories", {"advisory_id": "A2", "package": "p", "ranges": [rng(None, None)], "severity": 1, "likelihood": 1, "day": 0}, FEED),
            ("/advisories/A1/exploited", {"day": 0}, FEED),
            ("/deployments/d1/scans", {"day": 0, "packages": []}, SCAN),
            ("/deployments/d1/changes", {"day": 0, "criticality": 2}, OPS),
            ("/tokens", {"team_id": "t1", "token": "n1", "day": 0}, OPS),
            ("/plans", {"day": 0, "slots": 1}, OPS),
        ]
        for p, b, t in reqs:
            for k in (None, "", "x" * 201):
                with self.subTest((p, k and len(k))):
                    self.assertErr(call("POST", p, b, t, key=k), 422, "validation_failed")
            with self.subTest(("ok", p)):
                self.assertIn(call("POST", p, b, t, key=("%03d" % len(p) + "k" * 200)[:200])[0], (200, 201))

    def test_req_32_s1_34_key_lengths(self):
        self.assertOk(release("a", "1.0.0", key="k"), 201)
        self.assertOk(release("a", "1.0.1", key="k" * 200), 201)
        self.assertErr(release("a", "1.0.2", key="k" * 201), 422, "validation_failed")

    def test_req_32_s1_34_replay_returns_first_response(self):
        r1 = release("libz", "1.0.0", 3, key="K1")
        r2 = release("libz", "1.0.0", 3, key="K1")
        self.assertEqual(r1[0], 201)
        self.assertEqual(r1, r2)
        self.assertEqual(release("libz", "1.0.0", 3)[0], 409)

    def test_req_32_s1_34_replay_of_each_endpoint(self):
        release("libz", "1.0.0", 0, key="r"); release("libz", "1.1.0", 0)
        steps = [
            ("/advisories", {"advisory_id": "A1", "package": "libz", "ranges": [rng("1.0.0", "1.1.0")], "severity": 5, "likelihood": 1, "day": 1}, FEED),
            ("/advisories/A1/exploited", {"day": 2}, FEED),
            ("/deployments/d1/scans", {"day": 3, "packages": [{"package": "libz", "version": "1.0.0"}]}, SCAN),
            ("/deployments/d1/changes", {"day": 4, "criticality": 4}, OPS),
            ("/tokens", {"team_id": "t2", "token": "t2new", "day": 5}, OPS),
            ("/plans", {"day": 6, "slots": 3}, OPS),
        ]
        for i, (p, b, t) in enumerate(steps):
            k = "step-%d" % i
            r1 = call("POST", p, b, t, key=k)
            self.assertIn(r1[0], (200, 201), (p, r1))
            r2 = call("POST", p, b, t, key=k)
            self.assertEqual(r1, r2, p)
        # replays did not change state: highest day 6, one exposure open
        self.assertEqual(summary()["day"], 6)
        self.assertEqual(len(exposures()[1]["exposures"]), 1)

    def test_req_32_s1_34_replay_after_stale(self):
        r1 = release("libz", "1.0.0", 3, key="K")
        release("other", "1.0.0", 10)
        r2 = release("libz", "1.0.0", 3, key="K")
        self.assertEqual(r1, r2)
        self.assertEqual(r2[0], 201)
        # a different key at the same stale day is stale
        self.assertErr(release("libz", "1.0.1", 3), 409, "stale_time")

    def test_req_32_s1_34_refusals_are_replayed(self):
        r1 = scan("d1", [("libz", "1.0.0")], 0, key="S")
        self.assertErr(r1, 409, "unknown_release")
        release("libz", "1.0.0", 0)
        r2 = scan("d1", [("libz", "1.0.0")], 0, key="S")
        self.assertEqual(r1, r2)
        self.assertEqual(call("GET", "/deployments/d1", None, OPS)[1]["deployment"]["last_scan_day"], None)
        r1 = release("libz", "1.0.0", 0, key="R2")
        self.assertErr(r1, 409, "already_released")
        self.assertEqual(release("libz", "1.0.0", 0, key="R2"), r1)
        r1 = plan(0, 1, key="P1"); plan(0, 1, key="P2")
        self.assertEqual(plan(0, 1, key="P1"), r1)
        self.assertEqual(r1[0], 201)

    def test_req_32_s1_34_stale_refusal_replayed(self):
        release("a", "1.0.0", 10)
        r1 = release("b", "1.0.0", 3, key="ST")
        self.assertErr(r1, 409, "stale_time")
        self.assertEqual(release("b", "1.0.0", 3, key="ST"), r1)

    def test_req_32_s1_34_key_reuse_different_body_or_path(self):
        release("libz", "1.0.0", 0, key="K")
        self.assertErr(release("libz", "1.0.1", 0, key="K"), 409, "idempotency_key_reuse")
        self.assertErr(release("libz", "1.0.0", 1, key="K"), 409, "idempotency_key_reuse")
        self.assertErr(call("POST", "/plans", {"day": 0, "slots": 1}, FEED, key="K"), 403, "forbidden")
        advisory("A1", "libz", [rng(None, None)], key="K2")
        self.assertErr(call("POST", "/advisories/A1/exploited", {"day": 0}, FEED, key="K2"), 409, "idempotency_key_reuse")
        # not created by the reuse
        self.assertOk(release("libz", "1.0.1", 0), 201)

    def test_req_32_s1_34_key_reuse_across_paths_same_caller(self):
        release("a", "1.0.0", 0, key="KK")
        r = call("POST", "/advisories", {"advisory_id": "A1", "package": "a", "ranges": [rng(None, None)],
                                         "severity": 1, "likelihood": 1, "day": 0}, FEED, key="KK")
        self.assertErr(r, 409, "idempotency_key_reuse")
        self.assertEqual(call("GET", "/advisories/A1", None, OPS)[0], 404)

    def test_req_32_s1_34_keys_scoped_per_caller(self):
        self.assertOk(release("libz", "1.0.0", 0, key="SAME"), 201)
        self.assertOk(plan(0, 1, key="SAME"), 201)
        self.assertEqual(scan("d1", [], 0, key="SAME")[0], 200)
        # each caller still replays its own
        self.assertEqual(release("libz", "1.0.0", 0, key="SAME")[0], 201)
        self.assertEqual(plan(0, 1, key="SAME")[0], 201)

    def test_req_32_s1_21_new_team_token(self):
        s, b = call("POST", "/tokens", {"team_id": "t1", "token": "t1-new", "day": 12}, OPS)
        self.assertEqual((s, b), (200, {"token": {"team_id": "t1", "day": 12}}))
        self.assertErr(call("GET", "/deployments/d1", None, T1), 401, "unauthenticated")
        s, b = call("GET", "/deployments/d1", None, "t1-new")
        self.assertEqual(s, 200)
        self.assertErr(call("GET", "/deployments/d3", None, "t1-new"), 404, "not_found")
        self.assertEqual(summary()["day"], 12)
        self.assertEqual(call("GET", "/deployments/d3", None, T2)[0], 200)  # others unaffected

    def test_req_32_s1_21_token_taken(self):
        for tok in (T1, T2, FEED, SCAN, OPS):
            with self.subTest(tok):
                self.assertErr(call("POST", "/tokens", {"team_id": "t1", "token": tok, "day": 0}, OPS), 409, "token_taken")
        call("POST", "/tokens", {"team_id": "t1", "token": "n1", "day": 0}, OPS)
        # an old token that was replaced is still "held ever"
        self.assertErr(call("POST", "/tokens", {"team_id": "t2", "token": T1, "day": 0}, OPS), 409, "token_taken")
        self.assertErr(call("POST", "/tokens", {"team_id": "t1", "token": "n1", "day": 0}, OPS), 409, "token_taken")
        self.assertErr(call("POST", "/tokens", {"team_id": "t1", "token": T1, "day": 0}, OPS), 409, "token_taken")

    def test_req_32_s1_21_unknown_team_and_validation(self):
        self.assertErr(call("POST", "/tokens", {"team_id": "nope", "token": "x", "day": 0}, OPS), 404, "not_found")
        for b in ({"token": "x", "day": 0}, {"team_id": "t1", "day": 0}, {"team_id": "t1", "token": "x"},
                  {"team_id": "t1", "token": "", "day": 0}, {"team_id": "t1", "token": 5, "day": 0},
                  {"team_id": "t1", "token": "x", "day": 0, "extra": 1},
                  {"team_id": "t1", "token": "x", "day": 0, "feed": True, "scanner": True},
                  {"team_id": "t1", "token": "x", "day": 0, "role": "team", "feed": True},
                  {"team_id": "t1", "token": "x", "day": -1}):
            with self.subTest(b):
                self.assertErr(call("POST", "/tokens", b, OPS), 422, "validation_failed")

    def test_req_32_s1_21_taken_token_does_not_change_anything(self):
        call("POST", "/tokens", {"team_id": "t1", "token": FEED, "day": 5}, OPS)
        self.assertEqual(summary()["day"], 0)
        self.assertEqual(call("GET", "/deployments/d1", None, T1)[0], 200)

    def test_req_32_s1_21_new_token_token_not_echoed(self):
        s, b = call("POST", "/tokens", {"team_id": "t2", "token": "secret-zzz", "day": 0}, OPS)
        self.assertNotIn("secret-zzz", str(b))
        self.assertEqual(set(b["token"]), {"team_id", "day"})

    def test_req_32_s1_21_repeated_rotation(self):
        for i in range(3):
            self.assertOk(call("POST", "/tokens", {"team_id": "t1", "token": "r%d" % i, "day": i}, OPS))
        self.assertEqual(call("GET", "/deployments/d1", None, "r2")[0], 200)
        for t in (T1, "r0", "r1"):
            self.assertEqual(call("GET", "/deployments/d1", None, t)[0], 401)

    def test_req_32_s1_34_team_keys_survive_token_change_replays_scoped_by_team(self):
        # ops keys unaffected by team token rotation; ops key replays after rotation
        r1 = call("POST", "/tokens", {"team_id": "t1", "token": "n9", "day": 0}, OPS, key="OK")
        r2 = call("POST", "/tokens", {"team_id": "t1", "token": "n9", "day": 0}, OPS, key="OK")
        self.assertEqual(r1, r2)
        self.assertEqual(r1[0], 200)
