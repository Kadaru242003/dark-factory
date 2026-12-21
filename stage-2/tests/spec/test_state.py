from common import *


def export():
    s, b = call("GET", "/_test/export")
    assert s == 200, (s, b)
    return b


def imp(doc):
    return call("POST", "/_test/import", doc)


class State(Base):
    def populate(self):
        release("libz", "1.0.0", 0); release("libz", "1.1.0", 0)
        scan("d1", [("libz", "1.0.0")], 1, key="sk")
        advisory("A1", "libz", [rng("1.0.0", "1.1.0")], 95, 1, 2)
        call("POST", "/deployments/d1/changes", {"day": 3, "criticality": 5}, OPS)
        call("POST", "/advisories/A1/exploited", {"day": 4}, FEED)
        call("POST", "/tokens", {"team_id": "t2", "token": "t2-new", "day": 5}, OPS, key="tk")
        plan(6, 2, key="pk")

    def snapshot(self):
        return (summary(), exposures()[1], call("GET", "/deployments/d1", None, OPS)[1],
                call("GET", "/advisories/A1", None, OPS)[1])

    def test_req_32_s1_35_export_is_json(self):
        s, b = call("GET", "/_test/export")
        self.assertEqual(s, 200)
        self.assertIsNotNone(b)

    def test_req_32_s1_35_export_import_roundtrip(self):
        self.populate()
        snap = self.snapshot()
        doc = export()
        # mutate heavily
        release("libz", "2.0.0", 20)
        scan("d1", [], 21)
        plan(22, 3)
        reset()
        self.assertEqual(imp(doc)[0], 204)
        self.assertEqual(self.snapshot(), snap)
        self.assertEqual(call("GET", "/deployments/d3", None, "t2-new")[0], 200)
        self.assertEqual(call("GET", "/deployments/d3", None, T2)[0], 401)
        self.assertErr(release("libz", "1.0.0", 30), 409, "already_released")
        self.assertErr(plan(6, 1), 409, "already_planned")
        self.assertErr(call("POST", "/tokens", {"team_id": "t2", "token": T2, "day": 7}, OPS), 409, "token_taken")
        self.assertOk(release("libz", "2.0.0", 30), 201)

    def test_req_32_s1_35_import_restores_idempotency(self):
        self.populate()
        r1 = scan("d1", [("libz", "1.0.0")], 1, key="sk")
        doc = export()
        reset()
        self.assertEqual(imp(doc)[0], 204)
        self.assertEqual(scan("d1", [("libz", "1.0.0")], 1, key="sk"), r1)
        self.assertEqual(plan(6, 2, key="pk")[0], 201)
        self.assertErr(plan(7, 2, key="pk"), 409, "idempotency_key_reuse")

    def test_req_32_s1_35_import_restores_highest_day(self):
        release("a", "1.0.0", 11)
        doc = export()
        reset()
        self.assertEqual(summary()["day"], 0)
        imp(doc)
        self.assertEqual(summary()["day"], 11)
        self.assertErr(release("a", "1.0.1", 10), 409, "stale_time")

    def test_req_32_s1_35_import_restores_reset_config(self):
        doc = export()
        w = world(); w["deployments"] = w["deployments"][:1]
        reset(w)
        self.assertEqual(call("GET", "/deployments/d3", None, OPS)[0], 404)
        self.assertEqual(imp(doc)[0], 204)
        self.assertEqual(call("GET", "/deployments/d3", None, OPS)[0], 200)

    def test_req_32_s1_35_bad_import_changes_nothing(self):
        self.populate()
        snap = self.snapshot()
        good = export()
        bad = [{}, [], "x", 5, None, {"a": 1}, {"teams": []}]
        if isinstance(good, dict):
            for k in list(good)[:3]:
                d = dict(good); d.pop(k); bad.append(d)
        for doc in bad:
            with self.subTest(str(doc)[:40]):
                self.assertErr(imp(doc), 422, "validation_failed")
                self.assertEqual(self.snapshot(), snap)
        for raw in ("{", "", "not json"):
            s, b = call("POST", "/_test/import", raw=raw)
            self.assertEqual(s, 422)
        self.assertEqual(self.snapshot(), snap)

    def test_req_32_s1_35_import_behaves_like_exporter(self):
        self.populate()
        doc = export()
        a = (plan(8, 3), exposures())
        reset()
        imp(doc)
        b = (plan(8, 3), exposures())
        self.assertEqual(a, b)

    def test_req_32_s1_35_volume_timing(self):
        import time
        deps = [{"deployment_id": "v%03d" % i, "team_id": "t%d" % (i % 20), "criticality": 1 + i % 5,
                 "windows": [i % 7]} for i in range(300)]
        w = {"teams": [{"team_id": "t%d" % i, "token": "tt%d" % i} for i in range(20)], "deployments": deps,
             "feed_token": FEED, "scanner_token": SCAN, "ops_token": OPS}
        t = time.time(); reset(w); self.assertLess(time.time() - t, 10)
        for p in range(100):
            for v in range(3):
                self.assertEqual(release("p%03d" % p, "1.%d.0" % v, 0)[0], 201)
        for i in range(0, 300, 1):
            scan("v%03d" % i, [("p%03d" % ((i + j) % 100), "1.0.0") for j in range(30)], 0)
        for a in range(600):
            advisory("A%03d" % a, "p%03d" % (a % 100), [rng("1.0.0", "1.2.0")], 1 + a % 100, 10, 0)
        t = time.time(); s, _ = exposures(OPS, "?limit=500"); self.assertEqual(s, 200); self.assertLess(time.time() - t, 1)
        t = time.time(); self.assertEqual(plan(1, 1000)[0], 201); self.assertLess(time.time() - t, 1)
        t = time.time(); summary(); self.assertLess(time.time() - t, 1)
        t = time.time(); s, doc = call("GET", "/_test/export", timeout=30); self.assertEqual(s, 200); self.assertLess(time.time() - t, 10)
        t = time.time(); self.assertEqual(imp(doc)[0], 204); self.assertLess(time.time() - t, 10)
        t = time.time(); scan("v001", [], 2); self.assertLess(time.time() - t, 1)
