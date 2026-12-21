import copy, json, os
from h3 import *

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
DOC = json.load(open(os.path.join(HERE, "stage2_export.json")))
EXP = json.load(open(os.path.join(HERE, "stage2_expect.json")))
LOG = EXP["log"]
STATE = EXP["state"]
HIGH = EXP["highest_day"]          # 9


def imp(doc=None):
    return call("POST", "/_test/import", copy.deepcopy(doc if doc is not None else DOC))


def ent(l):
    return call(l["method"], l["path"], l["body"], l["token"], l["key"])


def with_via(exposures):
    out = copy.deepcopy(exposures)
    for e in out["exposures"]:
        e["via"] = [e["package"]]
    return out


class ImportStage2(Base):
    """a document exported by the stage-2 service (made by running it; see fixtures/)"""

    def setUp(self):
        reset()
        self.assertEqual(imp()[0], 204)

    # ---------------------------------------------------------------- REQ-19
    def test_req_19_import_returns_204_and_the_state_is_there(self):
        s, b = get_exposures("")
        self.assertEqual(s, 200)
        self.assertEqual(b, with_via(STATE["exposures"]))
        self.assertEqual(summ(), (200, STATE["summary"]))
        self.assertEqual(dep_get("d1"), (200, STATE["d1"]))
        self.assertEqual(dep_get("d2"), (200, STATE["d2"]))
        self.assertEqual(call("GET", "/deployments/d3", None, "t2-new"), (200, STATE["d3"]))
        self.assertEqual(call("GET", "/deployments/d3", None, T2)[0], 401)     # the rotated token carried over

    def test_req_19_every_package_keeps_its_ecosystem(self):
        d1 = dep_get("d1")[1]["deployment"]
        self.assertEqual([(p["ecosystem"], p["package"], p["version"]) for p in d1["packages"]],
                         [("heron", "app", "2.0"), ("wren", "libz", "2.0.0")])
        s, b = call("GET", "/advisories/A2", None, OPS)
        self.assertEqual((b["advisory"]["ecosystem"], b["advisory"]["package"]), ("heron", "app"))
        s, b = call("GET", "/advisories/A1", None, OPS)
        self.assertEqual((b["advisory"]["ecosystem"], b["advisory"]["exploited_day"]), ("wren", 3))
        s, b = get_exposures("?ecosystem=plain")
        self.assertEqual({(e["ecosystem"], e["package"]) for e in b["exposures"]}, {("plain", "zz")})
        self.assertEqual(get_exposures("?ecosystem=wren")[1], {"exposures": [], "has_more": False})

    def test_req_19_imported_releases_require_nothing(self):
        for e in get_exposures("")[1]["exposures"]:
            self.assertEqual(e["via"], [e["package"]], e)
        # every imported package is top-level: re-scan the deployment with all of them
        self.assertEqual(scan("d1", [("heron", "app", "1.0"), ("wren", "libz", "1.0.0")], 9)[0], 200)
        self.assertEqual(len(get_exposures("?deployment_id=d1")[1]["exposures"]), 2)
        for e in get_exposures("?deployment_id=d1")[1]["exposures"]:
            self.assertEqual(e["via"], [e["package"]])

    def test_req_19_imported_releases_can_be_required_by_new_ones(self):
        s, b = rel3("client", "1.0.0", 10, [R("libz", None, None)], eco="wren")
        self.assertEqual(s, 201, b)
        self.assertEqual(scan("d3", [("plain", "zz", "1.0.0"), ("wren", "client", "1.0.0"), ("wren", "libz", "1.0.0")], 10)[0], 200)
        s, b = get_exposures("?deployment_id=d3&ecosystem=wren")
        self.assertEqual([(e["advisory_id"], e["via"]) for e in b["exposures"]], [("A1", ["client"])])

    def test_req_19_completed_responses_repeat_exactly(self):
        for l in LOG:
            with self.subTest(l["key"]):
                self.assertEqual(ent(l), (l["status"], l["response"]))
        self.assertEqual(get_exposures("")[1], with_via(STATE["exposures"]))
        self.assertEqual(summ(), (200, STATE["summary"]))

    def test_req_19_a_repeated_release_has_no_requires_field_as_before(self):
        l = LOG[0]
        self.assertEqual(l["path"], "/releases")
        s, b = ent(l)
        self.assertEqual(s, 201)
        self.assertEqual(b, l["response"])
        self.assertNotIn("requires", b["release"])

    def test_req_19_same_key_other_body_is_reuse_after_import(self):
        l = LOG[0]
        s, b = call(l["method"], l["path"], dict(l["body"], version="9.9.9"), l["token"], l["key"])
        self.assertEqual((s, b["error"]["code"]), (409, "idempotency_key_reuse"))
        s, b = call(l["method"], l["path"], dict(l["body"], requires=[R("x")]), l["token"], l["key"])
        self.assertEqual((s, b["error"]["code"]), (409, "idempotency_key_reuse"))

    def test_req_19_refusals_of_the_old_service_are_repeated_too(self):
        refusals = [l for l in LOG if l["status"] >= 400]
        self.assertTrue(refusals)
        for l in refusals:
            self.assertEqual(ent(l), (l["status"], l["response"]))

    def test_req_19_the_quarter_continues_from_where_the_export_left_it(self):
        self.assertErr(rel3("fresh", "1.0.0", HIGH - 1), 409, "stale_time")
        s, b = plan(8, 1)                    # day 8 already has a plan, but the day is also stale: stale_time comes first
        self.assertEqual((s, b["error"]["code"]), (409, "stale_time"))
        self.assertErr(rel3("libz", "1.0.0", HIGH, eco="wren"), 409, "already_released")
        self.assertErr(rel3("libz", "1.2.0", HIGH, eco="wren"), 409, "already_released")
        self.assertErr(advisory("A1", "libz", [rng(None, None)], 1, 1, HIGH, eco="wren"), 409, "already_exists")
        self.assertErr(call("POST", "/advisories/A1/exploited", {"day": HIGH}, FEED), 409, "already_exploited")
        self.assertErr(yank("libz", "2.0.0", HIGH, eco="wren"), 409, "already_yanked")
        self.assertEqual(rel3("fresh", "1.0.0", HIGH)[0], 201)

    def test_req_19_new_requests_work_on_the_imported_state(self):
        self.assertEqual(rel3("api", "1.0.0", 10, [R("libz", None, "3.0.0")], eco="wren")[0], 201)
        self.assertEqual(rel3("libz", "3.0.0", 10, eco="wren")[0], 201)
        self.assertEqual(scan("d2", [("wren", "api", "1.0.0"), ("wren", "libz", "2.0.0"), ("plain", "zz", "1.0.0")], 10)[0], 200)
        self.assertEqual(advisory("N1", "libz", [rng(None, "3.0.0")], 90, 10, 10, eco="wren")[0], 201)
        e = [x for x in get_exposures("?deployment_id=d2")[1]["exposures"] if x["advisory_id"] == "N1"]
        self.assertEqual([(x["version"], x["via"], x["opened_day"], x["fix_by"]) for x in e], [("2.0.0", ["api"], 10, 17)])
        s, b = plan(10, 5)
        self.assertEqual(s, 201, b)
        self.assertEqual(call("POST", "/deployments/d1/changes", {"day": 11, "criticality": 1}, OPS)[0], 200)
        self.assertEqual(call("POST", "/tokens", {"team_id": "t1", "token": "t1-next", "day": 11}, OPS)[0], 200)
        self.assertEqual(call("GET", "/deployments/d1", None, "t1-next")[0], 200)

    def test_req_19_plan_after_import_follows_requirements_of_new_releases(self):
        # d2's day-10 plan: A3 (plain zz < 1.0.1) can be closed by a new zz release only
        self.assertEqual(rel3("zz", "1.0.1", 10)[0], 201)
        self.assertEqual(rel3("zz", "1.0.2", 10, [R("nothere")])[0], 201)    # needs a package nobody runs
        s, b = plan(10, 3)
        self.assertEqual(s, 201, b)
        ups = {(u["deployment_id"], u["package"]): u["version"] for u in b["plan"]["upgrades"] if u["package"] == "zz"}
        # d2 has a window on day 10 mod 7 = 3? it has [1], d3 has every day
        self.assertEqual(ups, {("d3", "zz"): "1.0.1"})

    def test_req_19_export_after_import_round_trips(self):
        s, doc = call("GET", "/_test/export")
        self.assertEqual(s, 200)
        before = (get_exposures("")[1], summ())
        reset()
        self.assertEqual(call("POST", "/_test/import", doc)[0], 204)
        self.assertEqual((get_exposures("")[1], summ()), before)
        for l in LOG:
            self.assertEqual(ent(l), (l["status"], l["response"]))

    def test_req_19_import_replaces_existing_state(self):
        reset(world(wide(3)))
        rel3("other", "1.0.0", 0, eco="crane")
        self.assertEqual(imp()[0], 204)
        self.assertEqual(call("GET", "/deployments/e1", None, OPS)[0], 404)
        self.assertEqual(rel3("other", "1.0.0", HIGH, eco="crane")[0], 201)

    def test_req_19_tampered_stage_2_document_is_refused_assumption(self):
        # ASSUMPTION: an altered document is one the service did not produce (stage-1 section 13)
        reset()
        bad = copy.deepcopy(DOC)
        bad["journal"][1]["effect"]["version"] = "7.7.7"
        s, b = imp(bad)
        self.assertEqual((s, b["error"]["code"]), (422, "validation_failed"))
        self.assertEqual(dep_get("d1")[1]["deployment"]["packages"], [])
        bad = copy.deepcopy(DOC)
        bad["journal"] = bad["journal"][:-1]
        self.assertEqual(imp(bad)[0], 422)
        bad = copy.deepcopy(DOC)
        bad["digest"] = "0" * len(bad["digest"])
        self.assertEqual(imp(bad)[0], 422)
        for junk in ({}, [], "x", {"service": "exposure"}):
            self.assertEqual(imp(junk)[0], 422, junk)

    def test_req_19_stage_1_document_still_imports(self):
        s1 = json.load(open(os.path.join(HERE, "stage1_export.json")))
        reset()
        self.assertEqual(imp(s1)[0], 204)
        self.assertEqual(summ()[1]["day"], 4)

    # ---------------------------------------------------------------- REQ-20
    def test_req_20_as_of_before_the_highest_day_of_the_document_is_422(self):
        for d in range(0, HIGH):
            with self.subTest(as_of=d):
                self.assertErr(get_exposures("?as_of=%d" % d), 422, "validation_failed")
                self.assertErr(summ("?as_of=%d" % d), 422, "validation_failed")
                self.assertErr(dep_get("d1", "?as_of=%d" % d), 422, "validation_failed")
                self.assertErr(dep_get("d3", "?as_of=%d" % d, "t2-new"), 422, "validation_failed")

    def test_req_20_as_of_the_highest_day_is_the_imported_state(self):
        s, b = get_exposures("?as_of=%d" % HIGH)
        self.assertEqual((s, b), (200, with_via(STATE["exposures"])))
        self.assertEqual(summ("?as_of=%d" % HIGH), (200, STATE["summary"]))
        self.assertEqual(dep_get("d1", "?as_of=%d" % HIGH), (200, STATE["d1"]))
        self.assertEqual(dep_get("d2", "?as_of=%d" % HIGH), (200, STATE["d2"]))

    def test_req_20_a_day_after_the_highest_is_422_until_the_service_has_accepted_it(self):
        self.assertErr(get_exposures("?as_of=%d" % (HIGH + 1)), 422, "validation_failed")
        self.assertEqual(rel3("fresh", "1.0.0", HIGH + 1)[0], 201)
        self.assertEqual(get_exposures("?as_of=%d" % (HIGH + 1))[0], 200)

    def test_req_20_later_requests_make_the_imported_day_a_past_day(self):
        self.assertEqual(scan("d3", [("plain", "zz", "1.0.0")], 11)[0], 200)          # d3 no longer runs wren libz
        self.assertEqual(scan("d1", [("heron", "app", "2.0")], 12)[0], 200)
        s, b = get_exposures("?as_of=%d" % HIGH)
        self.assertEqual((s, b), (200, with_via(STATE["exposures"])))
        s, b = summ("?as_of=%d" % HIGH)
        self.assertEqual(b, STATE["summary"])
        self.assertEqual(dep_get("d3", "?as_of=%d" % HIGH, "t2-new"), (200, STATE["d3"]))
        self.assertEqual(dep_get("d1", "?as_of=%d" % HIGH), (200, STATE["d1"]))
        for d in range(0, HIGH):
            self.assertErr(get_exposures("?as_of=%d" % d), 422, "validation_failed")
            self.assertErr(dep_get("d1", "?as_of=%d" % d), 422, "validation_failed")
        s, b = dep_get("d1", "?as_of=12")
        self.assertEqual(b["deployment"]["last_scan_day"], 12)
        self.assertEqual(summ("?as_of=11")[1]["day"], 11)

    def test_req_20_as_of_after_the_import_sees_new_history_from_the_import_on(self):
        rel3("newlib", "1.0.0", 10, eco="crane")
        scan("d2", [("plain", "zz", "1.0.0"), ("crane", "newlib", "1.0.0")], 10)
        advisory("N1", "newlib", [rng(None, "2.0.0")], 50, 10, 11, eco="crane")
        s, b = get_exposures("?as_of=10&deployment_id=d2")
        self.assertEqual([key_of(e) for e in b["exposures"]], [("d2", "A3")])
        s, b = get_exposures("?as_of=11&deployment_id=d2")
        self.assertEqual([key_of(e) for e in b["exposures"]], [("d2", "A3"), ("d2", "N1")])
        s, b = dep_get("d2", "?as_of=10")
        self.assertEqual([p["package"] for p in b["deployment"]["packages"]], ["newlib", "zz"])
        s, b = dep_get("d2", "?as_of=9")
        self.assertEqual(b["deployment"]["packages"], STATE["d2"]["deployment"]["packages"])
        self.assertEqual(b["deployment"]["last_scan_day"], 6)

    def test_req_20_a_new_import_resets_the_floor(self):
        reset()
        self.assertEqual(get_exposures("?as_of=0")[0], 200)
        self.assertEqual(imp()[0], 204)
        self.assertErr(get_exposures("?as_of=0"), 422, "validation_failed")
        reset()
        self.assertEqual(get_exposures("?as_of=0")[0], 200)
