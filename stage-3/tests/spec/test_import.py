import copy, json, os
from common import *

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
DOC = json.load(open(os.path.join(HERE, "stage1_export.json")))
EXP = json.load(open(os.path.join(HERE, "stage1_expect.json")))
LOG = EXP["log"]
STATE = EXP["state"]
TOK = {"feed": "feed-tok", "scan": "scan-tok", "ops": "ops-tok"}


def imp(doc=None):
    return call("POST", "/_test/import", copy.deepcopy(doc if doc is not None else DOC))


def ent(l):
    return call(l["method"], l["path"], l["body"], l["token"], l["key"])


class ImportStage1(Base):
    """A document exported by the stage-1 service (made by running it; see fixtures/)."""

    def setUp(self):
        reset()
        self.assertEqual(imp()[0], 204)

    def with_eco(self, x):
        """the stage-1 record with the ecosystem a stage-2 service attaches"""
        x = copy.deepcopy(x)

        def walk(o):
            if isinstance(o, dict):
                if "package" in o and "ecosystem" not in o and ("version" in o or "ranges" in o):
                    o["ecosystem"] = "plain"
                for v in o.values():
                    walk(v)
            elif isinstance(o, list):
                for v in o:
                    walk(v)
        walk(x)
        return x

    def norm(self, o):
        return json.loads(json.dumps(o, sort_keys=True))

    def test_req_21_s2_23_import_returns_204_and_state_is_plain(self):
        s, b = call("GET", "/deployments/d1", None, OPS)
        self.assertEqual(s, 200)
        d = b["deployment"]
        self.assertEqual(d["packages"], [{"ecosystem": "plain", "package": "libz", "version": "1.0.0"},
                                         {"ecosystem": "plain", "package": "zz", "version": "1.0.0"}])
        self.assertEqual((d["criticality"], d["windows"], d["last_scan_day"]), (4, [0, 3], 1))
        s, b = call("GET", "/deployments/d3", None, OPS)
        self.assertEqual(b["deployment"]["packages"], [{"ecosystem": "plain", "package": "libz", "version": "1.1.0"}])
        s, b = call("GET", "/advisories/A1", None, OPS)
        self.assertEqual(b["advisory"]["ecosystem"], "plain")
        self.assertEqual(b["advisory"]["exploited_day"], 3)
        self.assertEqual(b["advisory"]["ranges"], [{"introduced": "1.0.0", "fixed": "1.2.0"}])

    def test_req_21_s2_23_exposures_and_summary_continue(self):
        s, b = exposures()
        want = self.with_eco(STATE["exposures"])
        for x in want["exposures"]:
            x["via"] = [x["package"]]      # stage 3: nothing requires anything, every package is top-level
        self.assertEqual(self.norm(b), self.norm(want))
        self.assertEqual(summary(), STATE["summary"])
        s, b = exposures(q="?ecosystem=plain")
        self.assertEqual(len(b["exposures"]), 3)
        s, b = exposures(q="?ecosystem=wren")
        self.assertEqual(b["exposures"], [])
        # teams and tokens came across
        s, b = exposures(T1)
        self.assertEqual({x["deployment_id"] for x in b["exposures"]}, {"d1"})
        self.assertEqual(call("GET", "/deployments/d3", None, "t2-new")[0], 200)   # rotated token
        self.assertEqual(call("GET", "/deployments/d3", None, T2)[0], 401)          # old one is unknown

    def test_req_21_s2_23_completed_responses_repeat_exactly(self):
        for l in LOG:
            with self.subTest(l["key"]):
                s, b = ent(l)
                self.assertEqual((s, b), (l["status"], l["response"]))
        # and nothing was applied twice
        self.assertEqual(summary(), STATE["summary"])
        self.assertEqual(len(exposures()[1]["exposures"]), 3)
        # the same key with another body is reuse, also after the import
        l = LOG[0]
        s, b = call(l["method"], l["path"], dict(l["body"], version="9.9.9"), l["token"], l["key"])
        self.assertEqual((s, b["error"]["code"]), (409, "idempotency_key_reuse"))
        s, b = call("POST", "/yanks", {"package": "libz", "version": "1.0.0", "day": 4}, FEED, l["key"])
        self.assertEqual((s, b["error"]["code"]), (409, "idempotency_key_reuse"))

    def test_req_21_s2_23_quarter_continues_from_the_export(self):
        self.assertEqual(summary()["day"], 4)
        self.assertErr(release("newpkg", "1.0.0", 3), 409, "stale_time")
        s, b = plan(4, 1)
        self.assertEqual((s, b["error"]["code"]), (409, "already_planned"))
        self.assertErr(release("libz", "1.0.0", 4), 409, "already_released")
        self.assertErr(release("libz", "1.0.0", 4, eco="plain"), 409, "already_released")
        self.assertOk(release("libz", "1.0.0", 4, eco="wren"), 201)
        self.assertErr(advisory("A1", "libz", [rng(None, None)], 1, 1, 4), 409, "already_exists")
        self.assertErr(call("POST", "/advisories/A1/exploited", {"day": 4}, FEED), 409, "already_exploited")
        s, b = plan(5, 3)
        self.assertEqual(s, 201)
        ups = b["plan"]["upgrades"]
        self.assertTrue(ups)
        for u in ups:
            self.assertEqual(set(u), {"deployment_id", "ecosystem", "package", "version"})
            self.assertEqual(u["ecosystem"], "plain")
        self.assertEqual(summary()["day"], 5)

    def test_req_21_s2_23_upgrade_carried_out_after_import(self):
        s, b = plan(5, 5)
        ups = {(u["deployment_id"], u["package"]): u["version"] for u in b["plan"]["upgrades"]}
        run = {"d1": {"libz": "1.0.0", "zz": "1.0.0"}, "d3": {"libz": "1.1.0"}}
        for (d, p), v in ups.items():
            run[d][p] = v
        for d, pk in run.items():
            self.assertEqual(scan(d, sorted(pk.items()), 5)[0], 200)
        open_ = exposures()[1]["exposures"]
        self.assertLess(len(open_), 3)

    def test_req_21_s2_23_new_state_changes_work_on_imported_state(self):
        self.assertOk(call("POST", "/deployments/d1/changes", {"day": 6, "criticality": 1}, OPS), 200)
        self.assertOk(call("POST", "/tokens", {"team_id": "t1", "token": "t1-next", "day": 6}, OPS), 200)
        self.assertEqual(call("GET", "/deployments/d1", None, "t1-next")[0], 200)
        self.assertOk(release("libz", "3.0.0", 6), 201)
        self.assertEqual(freeze("d3", 7, 8, 6)[0], 201)
        self.assertEqual(yank("libz", "1.2.0", 6)[0], 200)
        s, b = plan(7, 5)
        self.assertEqual(s, 201)
        self.assertNotIn("d3", {u["deployment_id"] for u in b["plan"]["upgrades"]})
        for u in b["plan"]["upgrades"]:
            self.assertNotEqual((u["package"], u["version"]), ("libz", "1.2.0"))

    def test_req_21_s2_23_export_after_import_round_trips(self):
        s, doc = call("GET", "/_test/export")
        self.assertEqual(s, 200)
        before = (exposures()[1], summary())
        reset()
        self.assertEqual(call("POST", "/_test/import", doc)[0], 204)
        self.assertEqual((exposures()[1], summary()), before)
        for l in LOG:
            self.assertEqual(ent(l), (l["status"], l["response"]))

    def test_req_21_s2_23_import_replaces_existing_state(self):
        reset(world(wide(3)))
        release("other", "1.0.0", 0, eco="crane")
        self.assertEqual(imp()[0], 204)
        self.assertEqual(call("GET", "/deployments/e1", None, OPS)[0], 404)
        self.assertOk(release("other", "1.0.0", 4, eco="crane"), 201)

    def test_req_21_s2_23_tampered_stage_1_document_is_refused_assumption(self):
        # ASSUMPTION: a stage-1 document that was altered is a document the service did not produce.
        reset()
        bad = copy.deepcopy(DOC)
        bad["journal"][1]["effect"]["version"] = "7.7.7"
        s, b = imp(bad)
        self.assertEqual((s, b["error"]["code"]), (422, "validation_failed"))
        self.assertEqual(call("GET", "/deployments/d1", None, OPS)[1]["deployment"]["packages"], [])   # not imported
        bad = copy.deepcopy(DOC)
        bad["journal"] = bad["journal"][:-1]
        self.assertEqual(imp(bad)[0], 422)
        for junk in ({}, [], "x", None, {"service": "exposure"}, {"journal": []}):
            self.assertEqual(call("POST", "/_test/import", junk)[0], 422, junk)
