import copy
from concurrent.futures import ThreadPoolExecutor
from common import *


def par(fn, n):
    with ThreadPoolExecutor(max_workers=n) as ex:
        return list(ex.map(fn, range(n)))


class Req2(Base):
    def test_req_32_s1_2_exposed_exactly_while_in_range(self):
        for v in ("1.0.0", "1.1.0", "1.2.0", "1.3.0"):
            release("libz", v, 0)
        release("other", "1.0.0", 0)
        advisory("A1", "libz", [rng("1.1.0", "1.3.0")], 50, 1, 0)
        cases = [([("libz", "1.0.0")], 0), ([("libz", "1.1.0")], 1), ([("libz", "1.2.0")], 1),
                 ([("libz", "1.3.0")], 0), ([("other", "1.1.0" if False else "1.0.0")], 0), ([], 0),
                 ([("libz", "1.2.0"), ("other", "1.0.0")], 1)]
        for pk, n in cases:
            with self.subTest(pk):
                scan("d1", pk, 0)
                self.assertEqual(len(exposures(OPS, "?deployment_id=d1")[1]["exposures"]), n)

    def test_req_32_s1_2_other_deployments_unaffected(self):
        for v in ("1.0.0", "1.2.0"):
            release("libz", v, 0)
        advisory("A1", "libz", [rng("1.0.0", "1.2.0")], 50, 1, 0)
        scan("d1", [("libz", "1.0.0")], 0)
        scan("d2", [("libz", "1.2.0")], 0)
        self.assertEqual([e["deployment_id"] for e in exposures()[1]["exposures"]], ["d1"])

    def test_req_32_s1_2_advisory_for_other_package_irrelevant(self):
        release("libz", "1.0.0", 0); release("zlib", "1.0.0", 0)
        scan("d1", [("libz", "1.0.0")], 0)
        advisory("A1", "zlib", [rng(None, None)], 50, 1, 0)
        self.assertEqual(exposures()[1]["exposures"], [])


class Req26(Base):
    def test_req_32_s1_26_packages_in_package_order(self):
        names = ["zeta", "alpha", "a-b", "a1", "9z", "mid", "b"]
        for n in names:
            release(n, "1.0.0", 0)
        scan("d1", [(n, "1.0.0") for n in names], 0)
        for tok in (OPS, T1):
            s, b = call("GET", "/deployments/d1", None, tok)
            self.assertEqual([p["package"] for p in b["deployment"]["packages"]], sorted(names))
        s, b = scan("d1", [(n, "1.0.0") for n in reversed(names)], 1)
        self.assertEqual([p["package"] for p in b["deployment"]["packages"]], sorted(names))

    def test_req_32_s1_26_last_scan_day_updates(self):
        self.assertIsNone(call("GET", "/deployments/d2", None, OPS)[1]["deployment"]["last_scan_day"])
        scan("d2", [], 3)
        self.assertEqual(call("GET", "/deployments/d2", None, T1)[1]["deployment"]["last_scan_day"], 3)
        scan("d2", [], 8)
        self.assertEqual(call("GET", "/deployments/d2", None, T1)[1]["deployment"]["last_scan_day"], 8)
        self.assertIsNone(call("GET", "/deployments/d1", None, OPS)[1]["deployment"]["last_scan_day"])


class Req17(Base):
    def test_req_32_s1_17_missing_key_vs_other_checks(self):
        release("a", "1.0.0", 10)
        nk = dict(key=None)
        self.assertErr(call("POST", "/releases", {"package": "b", "version": "1.0.0", "day": 1}, FEED, **nk), 422, "validation_failed")  # key before stale
        self.assertErr(call("POST", "/releases", {"package": "b", "version": "1.0.0", "day": 10}, None, **nk), 401, "unauthenticated")
        self.assertErr(call("POST", "/releases", {"package": "b", "version": "1.0.0", "day": 10}, OPS, **nk), 403, "forbidden")
        self.assertErr(call("POST", "/deployments/nope/scans", {"day": 10, "packages": []}, SCAN, **nk), 404, "not_found")
        self.assertErr(call("POST", "/releases", {"package": "b", "version": "bad", "day": 10}, FEED, **nk), 422, "validation_failed")
        self.assertErr(call("POST", "/releases", {"package": "a", "version": "1.0.0", "day": 10}, FEED, **nk), 422, "validation_failed")  # key before state
        self.assertErr(call("POST", "/releases", {"package": "b", "version": "1.0.0", "day": 10}, FEED, key="x" * 201), 422, "validation_failed")
        self.assertEqual(summary()["day"], 10)

    def test_req_32_s1_17_invalid_body_does_not_consume_key(self):
        r = call("POST", "/releases", {"package": "a", "version": "bad", "day": 1}, FEED, "K-inv")
        self.assertErr(r, 422, "validation_failed")
        self.assertErr(call("POST", "/releases", {"package": "a", "version": "bad", "day": 1}, FEED, "K-inv"), 422, "validation_failed")
        self.assertOk(call("POST", "/releases", {"package": "a", "version": "1.0.0", "day": 1}, FEED, "K-inv"), 201)

    def test_req_32_s1_17_reuse_with_invalid_body_is_422(self):
        self.assertOk(release("a", "1.0.0", 5, key="K"), 201)
        self.assertErr(call("POST", "/releases", {"package": "a", "version": "x", "day": 5}, FEED, "K"), 422, "validation_failed")
        self.assertErr(call("POST", "/releases", {"package": "a", "version": "1.0.1", "day": 5, "z": 1}, FEED, "K"), 422, "validation_failed")
        self.assertErr(call("POST", "/releases", raw="{", token=FEED, key="K"), 422, "validation_failed")
        self.assertErr(call("POST", "/deployments/nope/scans", {"day": 5, "packages": []}, SCAN, "K"), 404, "not_found")
        self.assertErr(call("POST", "/releases", {"package": "a", "version": "1.0.1", "day": 5}, OPS, "K"), 403, "forbidden")
        self.assertErr(call("POST", "/releases", {"package": "a", "version": "1.0.1", "day": 5}, None, "K"), 401, "unauthenticated")
        self.assertErr(call("POST", "/releases", {"package": "a", "version": "1.0.1", "day": 5}, FEED, "K"), 409, "idempotency_key_reuse")

    def test_req_32_s1_17_reuse_beats_stale_and_state(self):
        self.assertOk(release("a", "1.0.0", 5, key="K"), 201)
        release("b", "1.0.0", 9)
        self.assertErr(call("POST", "/releases", {"package": "a", "version": "1.0.1", "day": 1}, FEED, "K"), 409, "idempotency_key_reuse")
        self.assertErr(call("POST", "/releases", {"package": "a", "version": "1.0.1", "day": 20}, FEED, "K"), 409, "idempotency_key_reuse")
        self.assertEqual(summary()["day"], 9)


class Req7More(Base):
    def test_req_32_s1_7_repeated_pairs_identical_requests_one_effect(self):
        for rnd in range(25):
            k = "pair-%d" % rnd
            rs = par(lambda i: release("p%d" % rnd, "1.0.0", 0, key=k), 8)
            self.assertTrue(all(r == rs[0] and r[0] == 201 for r in rs), rs)
            self.assertErr(release("p%d" % rnd, "1.0.0", 0), 409, "already_released")

    def test_req_32_s1_7_repeated_rounds_unkeyed_identical(self):
        for rnd in range(25):
            rs = par(lambda i: release("q%d" % rnd, "1.0.0", 0), 6)
            self.assertEqual(sorted(r[0] for r in rs), [201] + [409] * 5, rs)

    def test_req_32_s1_7_identical_same_key_every_endpoint(self):
        release("libz", "1.0.0", 0)
        advisory("A1", "libz", [rng(None, None)], 50, 1, 0)
        reqs = [
            lambda k: advisory("A2", "libz", [rng(None, None)], 50, 1, 0, key=k),
            lambda k: call("POST", "/advisories/A1/exploited", {"day": 1}, FEED, k),
            lambda k: scan("d1", [("libz", "1.0.0")], 1, key=k),
            lambda k: call("POST", "/deployments/d1/changes", {"day": 1, "criticality": 4}, OPS, k),
            lambda k: call("POST", "/tokens", {"team_id": "t1", "token": "newt", "day": 1}, OPS, k),
            lambda k: plan(2, 3, key=k),
        ]
        for i, f in enumerate(reqs):
            for rnd in range(5):
                k = "ev-%d-%d" % (i, rnd)
                rs = par(lambda j: f(k), 10)
                self.assertTrue(all(r == rs[0] for r in rs), (i, rnd, rs))
                if rnd == 0:
                    self.assertIn(rs[0][0], (200, 201), (i, rs[0]))
        # one token, one plan, one advisory: second creation attempts conflict
        self.assertErr(plan(2, 3), 409, "already_planned")
        self.assertErr(advisory("A2", "libz", [rng(None, None)], 50, 1, 2), 409, "already_exists")

    def test_req_32_s1_7_concurrent_token_same_key_one_token(self):
        rs = par(lambda i: call("POST", "/tokens", {"team_id": "t1", "token": "nt", "day": 0}, OPS, "tk"), 20)
        self.assertTrue(all(r == rs[0] for r in rs))
        self.assertEqual(call("GET", "/deployments/d1", None, "nt")[0], 200)


class Req35More(Base):
    def populate(self):
        release("libz", "1.0.0", 0)
        scan("d1", [("libz", "1.0.0")], 1)
        advisory("A1", "libz", [rng(None, None)], 60, 1, 2)
        plan(3, 2)

    def snap(self):
        return (summary(), exposures()[1], call("GET", "/deployments/d1", None, OPS)[1])

    def leaves(self, o, path=()):
        if isinstance(o, dict):
            for k, v in o.items():
                yield from self.leaves(v, path + (k,))
        elif isinstance(o, list):
            for i, v in enumerate(o):
                yield from self.leaves(v, path + (i,))
        else:
            yield path, o

    def test_req_32_s1_35_tampered_export_rejected(self):
        self.populate()
        s, doc = call("GET", "/_test/export")
        self.assertEqual(s, 200)
        snap = self.snap()
        paths = list(self.leaves(doc))
        self.assertTrue(paths)
        tried = 0
        for path, val in paths[:60]:
            d = copy.deepcopy(doc)
            cur = d
            for p in path[:-1]:
                cur = cur[p]
            last = path[-1]
            if isinstance(val, bool):
                cur[last] = not val
            elif isinstance(val, (int, float)):
                cur[last] = val + 1
            elif isinstance(val, str):
                cur[last] = val + "x"
            else:
                continue
            tried += 1
            with self.subTest(path):
                r = call("POST", "/_test/import", d)
                self.assertErr(r, 422, "validation_failed")
                self.assertEqual(self.snap(), snap)
        self.assertGreater(tried, 3)

    def test_req_32_s1_35_truncated_and_extended_export_rejected(self):
        self.populate()
        s, doc = call("GET", "/_test/export")
        snap = self.snap()
        if isinstance(doc, dict):
            for k in list(doc):
                d = copy.deepcopy(doc); d.pop(k)
                with self.subTest("drop " + k):
                    self.assertErr(call("POST", "/_test/import", d), 422, "validation_failed")
            d = copy.deepcopy(doc); d["extra_field_x"] = 1
            with self.subTest("extra"):
                self.assertErr(call("POST", "/_test/import", d), 422, "validation_failed")
        self.assertEqual(self.snap(), snap)

    def test_req_32_s1_35_export_of_import_equivalent(self):
        self.populate()
        s, doc = call("GET", "/_test/export")
        reset()
        self.assertEqual(call("POST", "/_test/import", doc)[0], 204)
        s2, doc2 = call("GET", "/_test/export")
        self.assertEqual(doc, doc2)
