from common import *

ECOS = ("plain", "wren", "heron", "crane")


class Ecosystems(Base):
    # ---- REQ-1: package = ecosystem + name
    def test_req_21_s2_1_same_name_two_ecosystems_are_two_packages(self):
        self.assertOk(release("libz", "1.0.0", 0, eco="wren"), 201)
        self.assertOk(release("libz", "1.0.0", 0, eco="crane"), 201)
        self.assertOk(release("libz", "1.0.0", 0, eco="heron"), 201)
        self.assertOk(release("libz", "1.0.0", 0), 201)          # plain
        self.assertErr(release("libz", "1.0.0", 0, eco="wren"), 409, "already_released")
        self.assertErr(release("libz", "1.0.0", 0, eco="plain"), 409, "already_released")
        self.assertErr(release("libz", "1.0.0", 0), 409, "already_released")

    def test_req_21_s2_1_release_in_one_ecosystem_is_unknown_in_another(self):
        self.assertOk(release("libz", "1.0.0", 0, eco="wren"), 201)
        self.assertErr(scan("d1", [("crane", "libz", "1.0.0")], 0), 409, "unknown_release")
        self.assertErr(scan("d1", [("libz", "1.0.0")], 0), 409, "unknown_release")
        self.assertOk(scan("d1", [("wren", "libz", "1.0.0")], 0))

    def test_req_21_s2_1_deployment_may_run_both(self):
        release("libz", "1.0.0", 0, eco="wren")
        release("libz", "2.0", 0, eco="crane")
        s, b = scan("d1", [("wren", "libz", "1.0.0"), ("crane", "libz", "2.0")], 0)
        self.assertEqual(s, 200)
        self.assertEqual(b["deployment"]["packages"],
                         [{"ecosystem": "crane", "package": "libz", "version": "2.0"},
                          {"ecosystem": "wren", "package": "libz", "version": "1.0.0"}])

    def test_req_21_s2_1_same_package_twice_in_one_ecosystem_is_422(self):
        release("libz", "1.0.0", 0, eco="wren"); release("libz", "1.1.0", 0, eco="wren")
        self.assertErr(scan("d1", [("wren", "libz", "1.0.0"), ("wren", "libz", "1.1.0")], 0), 422, "validation_failed")
        release("libz", "1.0.0", 0)
        # omitted ecosystem is plain, so these two are the same package
        self.assertErr(scan("d1", [("libz", "1.0.0"), ("plain", "libz", "1.0.0")], 0), 422, "validation_failed")

    def test_req_21_s2_1_advisory_only_hits_its_own_ecosystem(self):
        for e in ("wren", "crane", "plain"):
            release("libz", "1.0.0", 0, eco=e)
            release("libz", "1.1.0", 0, eco=e)
        scan("d1", [("wren", "libz", "1.0.0"), ("crane", "libz", "1.0.0"), ("libz", "1.0.0")], 0)
        self.assertOk(advisory("A1", "libz", [rng("1.0.0", "1.1.0")], 50, 100, 0, eco="crane"), 201)
        s, b = exposures()
        self.assertEqual([(e["ecosystem"], e["advisory_id"]) for e in b["exposures"]], [("crane", "A1")])
        self.assertEqual(summary()["open_exposures"], 1)
        self.assertOk(advisory("A2", "libz", [rng("1.0.0", "1.1.0")], 50, 100, 0), 201)  # plain
        s, b = exposures()
        self.assertEqual([(e["ecosystem"], e["advisory_id"]) for e in b["exposures"]], [("crane", "A1"), ("plain", "A2")])

    def test_req_21_s2_1_plan_upgrades_keep_ecosystems_apart(self):
        # only the wren libz has a newer release; the plain one does not
        release("libz", "1.0.0", 0, eco="wren"); release("libz", "1.1.0", 0, eco="wren")
        release("libz", "1.0.0", 0)
        scan("d3", [("wren", "libz", "1.0.0"), ("libz", "1.0.0")], 0)
        advisory("A1", "libz", [rng(None, "1.1.0")], 50, 100, 0, eco="wren")
        advisory("A2", "libz", [rng(None, "1.1.0")], 50, 100, 0)   # plain; nothing closes it
        s, b = plan(1, 10)
        self.assertEqual(s, 201)
        self.assertEqual(b["plan"]["upgrades"],
                         [{"deployment_id": "d3", "ecosystem": "wren", "package": "libz", "version": "1.1.0"}])

    def test_req_21_s2_1_advisory_id_unique_across_ecosystems(self):
        self.assertOk(advisory("A1", "libz", [rng(None, None)], eco="wren"), 201)
        self.assertErr(advisory("A1", "libz", [rng(None, None)], eco="crane"), 409, "already_exists")

    # ---- REQ-2: ecosystem field and its validation
    def test_req_21_s2_2_default_is_plain_and_explicit_plain_same(self):
        s, b = release("libz", "1.0.0", 0)
        self.assertEqual(s, 201)
        self.assertEqual(b["release"]["ecosystem"], "plain")
        self.assertErr(release("libz", "1.0.0", 0, eco="plain"), 409, "already_released")
        self.assertOk(scan("d1", [("libz", "1.0.0")], 0))
        self.assertOk(scan("d1", [("plain", "libz", "1.0.0")], 0))
        s, b = advisory("A1", "libz", [rng(None, None)], 50, 1, 0, eco="plain")
        self.assertEqual(b["advisory"]["ecosystem"], "plain")

    def test_req_21_s2_2_all_four_values_accepted(self):
        for i, e in enumerate(ECOS):
            self.assertOk(release("libz", "1.0.0", 0, eco=e), 201)
            self.assertOk(advisory("A%d" % i, "libz", [rng(None, None)], 50, 1, 0, eco=e), 201)
            self.assertOk(scan("d%d" % (1 + i % 3), [(e, "libz", "1.0.0")], 0))
            self.assertOk(yank("libz", "1.0.0", 0, eco=e))

    BAD = ["Plain", "WREN", "npm", "", " wren", "wren ", "pypi", "heron\n", 5, True, False, ["wren"], {"a": 1}, None]

    def test_req_21_s2_2_invalid_ecosystem_in_release(self):
        for e in self.BAD:
            with self.subTest(repr(e)):
                self.assertErr(call("POST", "/releases", {"ecosystem": e, "package": "libz", "version": "1.0.0", "day": 0},
                                    FEED), 422, "validation_failed")
        self.assertEqual(summary()["day"], 0)
        self.assertOk(release("libz", "1.0.0", 0), 201)     # nothing was stored

    def test_req_21_s2_2_invalid_ecosystem_in_advisory(self):
        for e in self.BAD:
            with self.subTest(repr(e)):
                self.assertErr(call("POST", "/advisories", {"ecosystem": e, "advisory_id": "A1", "package": "libz",
                                                            "ranges": [rng(None, None)], "severity": 1, "likelihood": 1,
                                                            "day": 0}, FEED), 422, "validation_failed")
        self.assertOk(advisory("A1", "libz", [rng(None, None)]), 201)

    def test_req_21_s2_2_invalid_ecosystem_in_scan_entry(self):
        release("libz", "1.0.0", 0)
        for e in self.BAD:
            with self.subTest(repr(e)):
                self.assertErr(call("POST", "/deployments/d1/scans",
                                    {"day": 0, "packages": [{"ecosystem": e, "package": "libz", "version": "1.0.0"}]}, SCAN),
                               422, "validation_failed")
        s, b = call("GET", "/deployments/d1", None, OPS)
        self.assertEqual(b["deployment"]["packages"], [])

    def test_req_21_s2_2_invalid_ecosystem_in_yank(self):
        release("libz", "1.0.0", 0)
        for e in self.BAD:
            with self.subTest(repr(e)):
                self.assertErr(call("POST", "/yanks", {"ecosystem": e, "package": "libz", "version": "1.0.0", "day": 0}, FEED),
                               422, "validation_failed")
        self.assertOk(yank("libz", "1.0.0", 0))

    def test_req_21_s2_2_ecosystem_validated_before_state(self):
        # unknown ecosystem is a body error, not an unknown release
        self.assertErr(call("POST", "/yanks", {"ecosystem": "npm", "package": "nope", "version": "1.0.0", "day": 0}, FEED),
                       422, "validation_failed")
        self.assertErr(call("POST", "/deployments/d1/scans",
                            {"day": 0, "packages": [{"ecosystem": "npm", "package": "nope", "version": "1.0.0"}]}, SCAN),
                       422, "validation_failed")

    # ---- REQ-3: every record carries its ecosystem
    def test_req_21_s2_3_release_and_advisory_records(self):
        s, b = release("libz", "2.0", 3, eco="heron")
        self.assertEqual((s, b), (201, {"release": {"ecosystem": "heron", "package": "libz", "version": "2.0", "day": 3, "requires": []}}))
        s, b = release("zz", "1.0.0", 3)
        self.assertEqual(b, {"release": {"ecosystem": "plain", "package": "zz", "version": "1.0.0", "day": 3, "requires": []}})
        s, b = advisory("A1", "libz", [rng("1.0", "2.0")], 75, 120, 3, eco="heron")
        want = {"advisory_id": "A1", "ecosystem": "heron", "package": "libz", "ranges": [rng("1.0", "2.0")],
                "severity": 75, "likelihood": 120, "published_day": 3, "exploited_day": None}
        self.assertEqual((s, b), (201, {"advisory": want}))
        s, b = call("GET", "/advisories/A1", None, OPS)
        self.assertEqual((s, b), (200, {"advisory": want}))
        s, b = call("POST", "/advisories/A1/exploited", {"day": 4}, FEED)
        self.assertEqual(b, {"advisory": dict(want, exploited_day=4)})

    def test_req_21_s2_3_deployment_and_exposure_records(self):
        release("libz", "1.0", 0, eco="heron")
        self.assertOk(release("libz", "2.0", 0, eco="heron"), 201)
        s, b = scan("d1", [("heron", "libz", "1.0")], 1)
        self.assertEqual(b, {"deployment": {"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 3],
                                            "packages": [{"ecosystem": "heron", "package": "libz", "version": "1.0"}],
                                            "last_scan_day": 1}})
        s, b = call("GET", "/deployments/d1", None, T1)
        self.assertEqual(b["deployment"]["packages"], [{"ecosystem": "heron", "package": "libz", "version": "1.0"}])
        advisory("A1", "libz", [rng(None, "2.0")], 50, 100, 2, eco="heron")
        s, b = exposures()
        self.assertEqual(b["exposures"], [{"deployment_id": "d1", "advisory_id": "A1", "ecosystem": "heron", "package": "libz",
                                           "version": "1.0", "opened_day": 2, "fix_by": 92, "exploited": False,
                                           "overdue": False, "via": ["libz"]}])
        s, b = exposures(T1)
        self.assertEqual(b["exposures"][0]["ecosystem"], "heron")

    def test_req_21_s2_3_plan_upgrade_and_yank_records(self):
        release("libz", "1.0", 0, eco="heron"); release("libz", "2.0", 0, eco="heron")
        scan("d3", [("heron", "libz", "1.0")], 0)
        advisory("A1", "libz", [rng(None, "2.0")], 50, 100, 0, eco="heron")
        s, b = plan(1, 3)
        self.assertEqual(b, {"plan": {"day": 1, "slots": 3, "upgrades": [
            {"deployment_id": "d3", "ecosystem": "heron", "package": "libz", "version": "2.0"}]}})
        s, b = yank("libz", "2.0", 2, eco="heron")
        self.assertEqual((s, b), (200, {"yank": {"ecosystem": "heron", "package": "libz", "version": "2.0", "day": 2}}))
        s, b = yank("zz", "1.0.0", 2)
        self.assertEqual(s, 409)
        release("zz", "1.0.0", 2)
        s, b = yank("zz", "1.0.0", 2)
        self.assertEqual(b, {"yank": {"ecosystem": "plain", "package": "zz", "version": "1.0.0", "day": 2}})

    def test_req_21_s2_3_export_import_keeps_ecosystems(self):
        release("libz", "1.0", 0, eco="heron"); release("libz", "2.0", 0, eco="heron")
        scan("d3", [("heron", "libz", "1.0")], 0)
        advisory("A1", "libz", [rng(None, "2.0")], 50, 100, 0, eco="heron")
        before = exposures()[1]
        s, doc = call("GET", "/_test/export")
        self.assertEqual(s, 200)
        reset()
        self.assertEqual(exposures()[1]["exposures"], [])
        self.assertEqual(call("POST", "/_test/import", doc)[0], 204)
        self.assertEqual(exposures()[1], before)
        self.assertErr(release("libz", "1.0", 0, eco="heron"), 409, "already_released")

    # ---- REQ-4: package order in a deployment
    def test_req_21_s2_4_order_ecosystem_then_name(self):
        ents = [("wren", "aaa"), ("plain", "zzz"), ("heron", "mmm"), ("crane", "zzz"), ("crane", "a-b"),
                ("crane", "a0"), ("crane", "ab"), ("plain", "aaa"), ("heron", "m"), ("wren", "z9"), ("crane", "a")]
        for e, p in ents:
            release(p, "1.0.0", 0, eco=e)
        want = [{"ecosystem": e, "package": p, "version": "1.0.0"} for e, p in sorted(ents)]
        for perm in (ents, list(reversed(ents)), sorted(ents, key=lambda x: (x[1], x[0]))):
            s, b = scan("d1", [(e, p, "1.0.0") for e, p in perm], 0)
            self.assertEqual(b["deployment"]["packages"], want)
            s, b = call("GET", "/deployments/d1", None, T1)
            self.assertEqual(b["deployment"]["packages"], want)
        self.assertEqual([e for e, _ in sorted(ents)][:3], ["crane"] * 3)

    def test_req_21_s2_4_name_order_is_string_order_not_numeric(self):
        for p in ("a10", "a9", "a-1", "a1", "b", "a"):
            release(p, "1.0.0", 0, eco="wren")
        s, b = scan("d1", [("wren", p, "1.0.0") for p in ("b", "a9", "a10", "a-1", "a", "a1")], 0)
        self.assertEqual([x["package"] for x in b["deployment"]["packages"]], ["a", "a-1", "a1", "a10", "a9", "b"])

    # ---- REQ-5: ecosystem filter
    def _multi(self):
        for e, v in (("plain", "1.0.0"), ("wren", "1.0.0"), ("heron", "1.0"), ("crane", "1.0")):
            release("libz", v, 0, eco=e)
            release("libz", {"plain": "1.0.1", "wren": "1.1.0", "heron": "1.1", "crane": "1.1"}[e], 0, eco=e)
        scan("d1", [("plain", "libz", "1.0.0"), ("wren", "libz", "1.0.0"), ("heron", "libz", "1.0"), ("crane", "libz", "1.0")], 0)
        scan("d3", [("wren", "libz", "1.0.0"), ("crane", "libz", "1.0")], 0)
        for e, f in (("plain", "1.0.1"), ("wren", "1.1.0"), ("heron", "1.1"), ("crane", "1.1")):
            advisory("A-" + e, "libz", [rng(None, f)], 50, 100, 0, eco=e)

    def test_req_21_s2_5_filter_by_each_ecosystem(self):
        self._multi()
        s, b = exposures()
        self.assertEqual(len(b["exposures"]), 6)
        for e, n in (("plain", 1), ("wren", 2), ("heron", 1), ("crane", 2)):
            with self.subTest(e):
                s, b = exposures(q="?ecosystem=" + e)
                self.assertEqual(s, 200)
                self.assertEqual(len(b["exposures"]), n)
                self.assertTrue(all(x["ecosystem"] == e for x in b["exposures"]))
                self.assertFalse(b["has_more"])

    def test_req_21_s2_5_filter_combined_with_other_parameters(self):
        self._multi()
        s, b = exposures(q="?ecosystem=wren&limit=1")
        self.assertEqual([(x["deployment_id"], x["advisory_id"]) for x in b["exposures"]], [("d1", "A-wren")])
        self.assertTrue(b["has_more"])
        s, b = exposures(q="?ecosystem=wren&limit=1&after=d1/A-wren")
        self.assertEqual([(x["deployment_id"], x["advisory_id"]) for x in b["exposures"]], [("d3", "A-wren")])
        self.assertFalse(b["has_more"])
        s, b = exposures(q="?ecosystem=crane&deployment_id=d3")
        self.assertEqual([(x["deployment_id"], x["advisory_id"]) for x in b["exposures"]], [("d3", "A-crane")])
        s, b = exposures(q="?ecosystem=heron&deployment_id=d3")
        self.assertEqual((s, b), (200, {"exposures": [], "has_more": False}))
        # team sees only its own
        s, b = exposures(T2, "?ecosystem=wren")
        self.assertEqual([x["deployment_id"] for x in b["exposures"]], ["d3"])
        s, b = exposures(T1, "?ecosystem=heron")
        self.assertEqual(len(b["exposures"]), 1)
        s, b = exposures(T2, "?ecosystem=heron")
        self.assertEqual(b["exposures"], [])

    def test_req_21_s2_5_invalid_ecosystem_query(self):
        self._multi()
        for q in ("?ecosystem=npm", "?ecosystem=Wren", "?ecosystem=wren,heron", "?ecosystem=plain%20", "?ecosystem=WREN"):
            with self.subTest(q):
                self.assertErr(exposures(q=q), 422, "validation_failed")
        self.assertErr(exposures(T1, "?ecosystem=npm"), 422, "validation_failed")
        self.assertErr(exposures(q="?ecosystem=npm&limit=0"), 422, "validation_failed")

    def test_req_21_s2_5_empty_ecosystem_query_is_422_assumption(self):
        # ASSUMPTION: an empty value is "any other value" and so 422.
        self.assertErr(exposures(q="?ecosystem="), 422, "validation_failed")

    # ---- REQ-8: versions are kept as written
    def test_req_21_s2_8_release_keeps_text(self):
        for e, v in (("heron", "1.0.0"), ("crane", "1.00"), ("wren", "1.0.0+Build.5"), ("heron", "0!2.0")):
            s, b = release("libz-" + e, v, 0, eco=e)
            self.assertEqual(b["release"]["version"], v)

    def test_req_21_s2_8_scan_exposure_and_range_keep_text(self):
        release("libz", "1.0", 0, eco="heron"); release("libz", "2.0", 0, eco="heron")
        s, b = advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "2.0.0.0"}], 50, 100, 0, eco="heron")
        self.assertEqual(b["advisory"]["ranges"], [{"introduced": "1.0.0", "fixed": "2.0.0.0"}])
        s, b = scan("d1", [("heron", "libz", "1.0.0")], 0)       # same version as the release "1.0"
        self.assertEqual(s, 200)
        self.assertEqual(b["deployment"]["packages"][0]["version"], "1.0.0")
        self.assertEqual(exposures()[1]["exposures"][0]["version"], "1.0.0")
        s, b = scan("d1", [("heron", "libz", "0!1.0")], 1)       # a later scan rewrites the text
        self.assertEqual(b["deployment"]["packages"][0]["version"], "0!1.0")
        self.assertEqual(exposures()[1]["exposures"][0]["version"], "0!1.0")
        self.assertEqual(call("GET", "/advisories/A1", None, OPS)[1]["advisory"]["ranges"],
                         [{"introduced": "1.0.0", "fixed": "2.0.0.0"}])

    def test_req_21_s2_8_plan_names_release_as_released_and_yank_too(self):
        release("libz", "1.0", 0, eco="heron"); release("libz", "2.0.0", 0, eco="heron")
        scan("d3", [("heron", "libz", "1.0.0")], 0)
        advisory("A1", "libz", [{"introduced": None, "fixed": "2.0"}], 50, 100, 0, eco="heron")
        s, b = plan(1, 2)
        self.assertEqual(b["plan"]["upgrades"], [{"deployment_id": "d3", "ecosystem": "heron", "package": "libz",
                                                  "version": "2.0.0"}])
        s, b = yank("libz", "2.0", 2, eco="heron")
        self.assertEqual(b["yank"]["version"], "2.0.0")
        s, b = yank("libz", "2.0.0.0", 2, eco="heron")
        self.assertEqual((s, b["error"]["code"]), (409, "already_yanked"))
