import uuid
from concurrent.futures import ThreadPoolExecutor
from common import *

N = 40


def par(fn, n=N):
    with ThreadPoolExecutor(max_workers=n) as ex:
        return list(ex.map(fn, range(n)))


def tally(rs):
    out = {}
    for s, b in rs:
        c = (s, b["error"]["code"]) if isinstance(b, dict) and "error" in b else (s, None)
        out[c] = out.get(c, 0) + 1
    return out


class Concurrency(Base):
    def test_req_32_s1_7_same_release_exactly_one(self):
        rs = par(lambda i: release("libz", "1.0.0", 0))
        self.assertEqual(tally(rs), {(201, None): 1, (409, "already_released"): N - 1})

    def test_req_32_s1_7_same_advisory_exactly_one(self):
        rs = par(lambda i: advisory("A1", "libz", [rng(None, None)], 50, 1, 0))
        self.assertEqual(tally(rs), {(201, None): 1, (409, "already_exists"): N - 1})

    def test_req_32_s1_7_same_exploited_exactly_one(self):
        advisory("A1", "libz", [rng(None, None)])
        rs = par(lambda i: call("POST", "/advisories/A1/exploited", {"day": 1}, FEED))
        self.assertEqual(tally(rs), {(200, None): 1, (409, "already_exploited"): N - 1})

    def test_req_32_s1_7_same_day_plan_exactly_one(self):
        rs = par(lambda i: plan(4, 3))
        self.assertEqual(tally(rs), {(201, None): 1, (409, "already_planned"): N - 1})

    def test_req_32_s1_7_same_token_exactly_one(self):
        rs = par(lambda i: call("POST", "/tokens", {"team_id": "t1", "token": "same-new", "day": 0}, OPS))
        self.assertEqual(tally(rs), {(200, None): 1, (409, "token_taken"): N - 1})
        self.assertEqual(call("GET", "/deployments/d1", None, "same-new")[0], 200)

    def test_req_32_s1_7_different_tokens_same_team_one_survives(self):
        rs = par(lambda i: call("POST", "/tokens", {"team_id": "t1", "token": "tk%d" % i, "day": 0}, OPS))
        self.assertEqual(tally(rs), {(200, None): N})
        alive = [i for i in range(N) if call("GET", "/deployments/d1", None, "tk%d" % i)[0] == 200]
        self.assertEqual(len(alive), 1)

    def test_req_32_s1_7_same_key_same_body_one_effect(self):
        k = "conc-key"
        rs = par(lambda i: release("libz", "1.0.0", 0, key=k))
        self.assertEqual(tally(rs), {(201, None): N})
        self.assertTrue(all(r == rs[0] for r in rs))
        self.assertErr(release("libz", "1.0.0", 0), 409, "already_released")

    def test_req_32_s1_7_same_key_same_body_plan(self):
        k = "conc-plan"
        rs = par(lambda i: plan(2, 4, key=k))
        self.assertEqual(tally(rs), {(201, None): N})
        self.assertErr(plan(2, 4), 409, "already_planned")

    def test_req_32_s1_7_same_key_different_body_one_wins(self):
        k = "conc-key2"
        rs = par(lambda i: release("libz", "1.%d.0" % (i % 2), 0, key=k))
        t = tally(rs)
        self.assertEqual(set(t) - {(201, None), (409, "idempotency_key_reuse")}, set())
        self.assertGreaterEqual(t.get((201, None), 0), 1)
        self.assertGreaterEqual(t.get((409, "idempotency_key_reuse"), 0), 1)
        r0 = release("libz", "1.0.0", 0)
        r1 = release("libz", "1.1.0", 0)
        self.assertEqual(sorted([r0[0], r1[0]]), [201, 409])

    def test_req_32_s1_7_highest_day_consistent(self):
        def f(i):
            return call("POST", "/releases", {"package": "p%d" % i, "version": "1.0.0", "day": i}, FEED,
                        key=uuid.uuid4().hex)
        rs = par(f)
        ok_days = [i for i, (s, b) in enumerate(rs) if s == 201]
        for i, (s, b) in enumerate(rs):
            self.assertIn(s, (201, 409))
            if s == 409:
                self.assertEqual(b["error"]["code"], "stale_time")
        self.assertEqual(summary()["day"], max(ok_days))

    def test_req_32_s1_7_concurrent_scans_and_reads(self):
        for v in ("1.0.0", "1.1.0"):
            release("libz", v)
        advisory("A1", "libz", [rng(None, "1.1.0")], 50)

        def f(i):
            if i % 2:
                return scan("d1", [("libz", "1.0.0")], 0)
            return exposures()
        rs = par(f)
        self.assertTrue(all(s == 200 for s, _ in rs))
        self.assertEqual(len(exposures()[1]["exposures"]), 1)

    def test_req_32_s1_7_concurrent_plan_days_distinct(self):
        rs = par(lambda i: plan(i, 1), 20)
        ok = [i for i, (s, _) in enumerate(rs) if s == 201]
        self.assertEqual(summary()["day"], max(ok))
        for s, b in rs:
            self.assertIn(s, (201, 409))

    def test_req_32_s1_7_concurrent_distinct_releases_all_succeed(self):
        rs = par(lambda i: release("libz", "1.%d.0" % i, 0))
        self.assertEqual(tally(rs), {(201, None): N})
