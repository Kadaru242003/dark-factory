import copy
from concurrent.futures import ThreadPoolExecutor
from h3 import *


class Requires(Base):
    # ---------------------------------------------------------------- REQ-1
    def test_req_1_release_accepts_requires_and_shows_it(self):
        reqs = [R("libz", "1.2.0", "2.0.0"), R("zlib", None, "3.0.0"), R("qq", "0.1.0", None), R("any", None, None)]
        s, b = rel3("app", "2.1.0", 3, reqs)
        self.assertEqual(s, 201, b)
        self.assertEqual(b["release"], {"ecosystem": "plain", "package": "app", "version": "2.1.0", "day": 3, "requires": reqs})

    def test_req_1_requires_empty_list_is_allowed(self):
        s, b = rel3("app", "1.0.0", 0, [])
        self.assertEqual(s, 201, b)
        self.assertEqual(b["release"]["requires"], [])

    def test_req_1_up_to_ten_requirements(self):
        reqs = [R("p%d" % i, "1.0.0", "2.0.0") for i in range(10)]
        s, b = rel3("app", "1.0.0", 0, reqs)
        self.assertEqual(s, 201, b)
        self.assertEqual(b["release"]["requires"], reqs)

    def test_req_1_required_package_need_not_have_a_release(self):
        s, b = rel3("app", "1.0.0", 0, [R("ghost", "1.0.0", None)])
        self.assertEqual(s, 201, b)
        self.assertEqual(rel3("ghost", "1.0.0", 0)[0], 201)

    def test_req_1_requirements_in_each_ecosystem_use_its_version_text(self):
        cases = {"wren": ("1.4.0-rc.2+exp.7", "2.0.0"), "heron": ("0.3", "1!0.1"), "crane": ("0.9~rc1-1", "2:0.1"),
                 "plain": ("1.0.0", "1.10.0")}
        for eco, (i, f) in cases.items():
            with self.subTest(eco):
                s, b = rel3("app", "1.0.0" if eco in ("plain", "wren") else ("1.0" if eco == "heron" else "1.0-1"), 0,
                            [R("lib", i, f)], eco=eco)
                self.assertEqual(s, 201, b)
                self.assertEqual(b["release"]["requires"], [R("lib", i, f)])
                self.assertEqual(b["release"]["ecosystem"], eco)

    def test_req_1_requirement_range_text_must_be_a_version_of_the_ecosystem(self):
        for eco, bad in (("plain", "1.0"), ("plain", "1.0.0-rc.1"), ("wren", "1.0"), ("heron", "1.0.0.0.0.0"),
                         ("crane", "x1"), ("wren", "01.0.0")):
            with self.subTest((eco, bad)):
                for rg in (R("lib", bad, None), R("lib", None, bad)):
                    self.assertErr(rel3("app", "1.0.0" if eco in ("plain", "wren") else ("1.0" if eco == "heron" else "1.0"),
                                        0, [rg], eco=eco), 422, "validation_failed")

    def test_req_1_range_bounds_are_in_the_release_ecosystem_order(self):
        # in wren a release candidate is older than its release; the bound text is wren text, not plain
        s, b = rel3("app", "1.0.0", 0, [R("lib", "1.0.0-rc.1", "1.0.0")], eco="wren")
        self.assertEqual(s, 201, b)
        # introduced must be older than fixed in that order: 1.0.0 is newer than 1.0.0-rc.1
        self.assertErr(rel3("app", "2.0.0", 0, [R("lib", "1.0.0", "1.0.0-rc.1")], eco="wren"), 422, "validation_failed")
        # heron: 1.0 and 1.0.0 are the same version, so introduced is not older than fixed
        self.assertErr(rel3("app", "1.0", 0, [R("lib", "1.0", "1.0.0")], eco="heron"), 422, "validation_failed")

    def test_req_1_range_introduced_not_older_than_fixed_is_422_assumption(self):
        # ASSUMPTION: ranges are validated as for advisories (stage-1 section 3): introduced older than fixed
        self.assertErr(rel3("app", "1.0.0", 0, [R("lib", "2.0.0", "1.0.0")]), 422, "validation_failed")
        self.assertErr(rel3("app", "1.0.0", 0, [R("lib", "1.0.0", "1.0.0")]), 422, "validation_failed")

    def test_req_1_requires_changes_nothing_a_release_had_before(self):
        self.assertEqual(rel3("lib", "1.0.0", 0)[0], 201)
        s, b = rel3("app", "1.0.0", 0, [R("lib", "1.0.0", None)])
        self.assertEqual(s, 201, b)
        self.assertEqual(set(b["release"]), {"ecosystem", "package", "version", "day", "requires"})

    def test_req_1_release_with_requires_needs_feed_token_and_checks_in_order(self):
        body = {"package": "app", "version": "1.0.0", "day": 0, "requires": [R("lib", "1.0.0", None)]}
        self.assertEqual(call("POST", "/releases", body, None)[0], 401)
        self.assertEqual(call("POST", "/releases", body, OPS)[0], 403)
        self.assertEqual(call("POST", "/releases", body, "nope")[0], 401)

    def test_req_1_retry_with_same_key_returns_first_response(self):
        body = {"package": "app", "version": "1.0.0", "day": 2, "requires": [R("lib", "1.0.0", None)]}
        s1, b1 = call("POST", "/releases", body, FEED, "k-req-1")
        s2, b2 = call("POST", "/releases", body, FEED, "k-req-1")
        self.assertEqual((s1, s2), (201, 201))
        self.assertEqual(b1, b2)
        body2 = dict(body, requires=[R("lib", "1.0.0", "2.0.0")])
        self.assertErr(call("POST", "/releases", body2, FEED, "k-req-1"), 409, "idempotency_key_reuse")

    def test_req_1_same_release_with_requires_concurrently_exactly_one_wins(self):
        body = {"package": "app", "version": "1.0.0", "day": 0, "requires": [R("lib", "1.0.0", None)]}
        with ThreadPoolExecutor(30) as ex:
            res = list(ex.map(lambda i: call("POST", "/releases", body, FEED, "c-%d" % i), range(30)))
        codes = sorted(s for s, _ in res)
        self.assertEqual(codes.count(201), 1, codes)
        for s, b in res:
            if s != 201:
                self.assertEqual((s, b["error"]["code"]), (409, "already_released"))

    def test_req_1_release_requires_requirements_are_per_ecosystem_package(self):
        # a requirement of a wren release is on the wren package; a crane package of the same name is unrelated
        self.assertEqual(rel3("lib", "1.0", 0, eco="crane")[0], 201)
        self.assertEqual(rel3("app", "1.0.0", 0, [R("lib", "1.0.0", None)], eco="wren")[0], 201)

    # ---------------------------------------------------------------- REQ-2
    def test_req_2_requirement_naming_the_releases_own_package_is_422(self):
        self.assertErr(rel3("app", "1.0.0", 0, [R("app", "1.0.0", None)]), 422, "validation_failed")
        self.assertErr(rel3("app", "1.0.0", 0, [R("lib", None, None), R("app", None, None)]), 422, "validation_failed")
        for eco in ("wren", "heron", "crane"):
            with self.subTest(eco):
                self.assertErr(rel3("app", "1.0.0" if eco == "wren" else "1.0", 0, [R("app", None, None)], eco=eco),
                               422, "validation_failed")

    def test_req_2_same_package_twice_is_422_even_with_different_ranges(self):
        self.assertErr(rel3("app", "1.0.0", 0, [R("lib", "1.0.0", "2.0.0"), R("lib", "3.0.0", None)]), 422, "validation_failed")
        self.assertErr(rel3("app", "1.0.0", 0, [R("lib", None, None), R("lib", None, None)]), 422, "validation_failed")
        self.assertErr(rel3("app", "1.0.0", 0, [R("a", None, None), R("b", None, None), R("a", None, None)]), 422,
                       "validation_failed")

    def test_req_2_more_than_ten_requirements_is_422(self):
        self.assertErr(rel3("app", "1.0.0", 0, [R("p%d" % i, None, None) for i in range(11)]), 422, "validation_failed")
        self.assertErr(rel3("app", "1.0.0", 0, [R("p%d" % i, None, None) for i in range(40)]), 422, "validation_failed")

    def test_req_2_malformed_requirements_are_422(self):
        bad = [
            "libz", 5, [{"package": "lib"}], [{"range": {"introduced": None, "fixed": None}}],
            [{"package": "lib", "range": "1.0.0"}], [{"package": "lib", "range": []}],
            [{"package": "lib", "range": {"introduced": None, "fixed": None}, "extra": 1}],
            [{"package": "lib", "range": {"introduced": None, "fixed": None, "extra": 1}}],
            [{"package": "lib", "range": {"introduced": 1, "fixed": None}}],
            [{"package": "Lib", "range": {"introduced": None, "fixed": None}}],
            [{"package": "", "range": {"introduced": None, "fixed": None}}],
            [{"package": 5, "range": {"introduced": None, "fixed": None}}],
            [{"package": "-lib", "range": {"introduced": None, "fixed": None}}],
            [{"package": "lib", "ecosystem": "plain", "range": {"introduced": None, "fixed": None}}],
            [None], ["lib"], [[]],
            [{"package": "lib", "range": {"introduced": "1.0.0", "fixed": "x"}}],
        ]
        for i, requires in enumerate(bad):
            with self.subTest(i=i, requires=requires):
                self.assertErr(rel3("app", "1.0.0", 0, requires), 422, "validation_failed")
        # nothing was released by any of the refusals
        self.assertEqual(rel3("app", "1.0.0", 0, [])[0], 201)

    def test_req_2_requires_null_is_422_assumption(self):
        # ASSUMPTION: null is not a list, so it is a wrong type (stage-1 section 4)
        self.assertErr(call("POST", "/releases", {"package": "app", "version": "1.0.0",
                       "day": 0, "requires": None}, FEED), 422, "validation_failed")

    def test_req_2_refused_release_is_not_released(self):
        self.assertErr(rel3("app", "1.0.0", 0, [R("app", None, None)]), 422, "validation_failed")
        self.assertErr(scan("d1", [("app", "1.0.0")], 0), 409, "unknown_release")
        self.assertEqual(rel3("app", "1.0.0", 0, [R("lib", None, None)])[0], 201)

    def test_req_2_validation_comes_before_already_released(self):
        self.assertEqual(rel3("app", "1.0.0", 0)[0], 201)
        self.assertErr(rel3("app", "1.0.0", 0, [R("app", None, None)]), 422, "validation_failed")
        self.assertErr(rel3("app", "1.0.0", 0, [R("lib", None, None)]), 409, "already_released")
        self.assertErr(rel3("app", "1.0.0", 0, []), 409, "already_released")

    def test_req_2_validation_comes_before_stale_time(self):
        self.assertEqual(rel3("other", "1.0.0", 5)[0], 201)
        self.assertErr(rel3("app", "1.0.0", 1, [R("app", None, None)]), 422, "validation_failed")
        self.assertErr(rel3("app", "1.0.0", 1, [R("lib", None, None)]), 409, "stale_time")

    def test_req_2_requires_must_be_a_list_not_other_type(self):
        for v in ({}, "x", 3, True, {"package": "lib"}):
            with self.subTest(v=v):
                self.assertErr(rel3("app", "1.0.0", 0, v), 422, "validation_failed")

    def test_req_2_ten_distinct_packages_in_other_ecosystem_ok_eleven_not(self):
        for eco, ver in (("wren", "1.0.0"), ("heron", "1.0"), ("crane", "1.0")):
            with self.subTest(eco):
                self.assertEqual(rel3("app", ver, 0, [R("p%d" % i) for i in range(10)], eco=eco)[0], 201)
                self.assertErr(rel3("app2", ver, 0, [R("p%d" % i) for i in range(11)], eco=eco), 422, "validation_failed")

    # ---------------------------------------------------------------- REQ-3
    def test_req_3_release_without_requires_shows_empty_list(self):
        s, b = rel3("app", "1.0.0", 0)
        self.assertEqual(s, 201)
        self.assertEqual(b["release"]["requires"], [])
        for eco, v in (("wren", "1.0.0"), ("heron", "1.0"), ("crane", "1.0")):
            s, b = rel3("app", v, 0, eco=eco)
            self.assertEqual(b["release"]["requires"], [], eco)

    def test_req_3_ranges_keep_their_versions_as_written(self):
        reqs = [R("a", "1.0", "2.0.0"), R("b", "1!0.3", None), R("c", None, "1.0.0")]
        s, b = rel3("app", "1.0", 0, reqs, eco="heron")
        self.assertEqual(s, 201, b)
        self.assertEqual(b["release"]["requires"], reqs)
        s, b = rel3("app2", "1.0.0", 0, [R("a", "1.0.0+x", "1.0.1-rc.1+y")], eco="wren")
        self.assertEqual(b["release"]["requires"], [R("a", "1.0.0+x", "1.0.1-rc.1+y")])
        s, b = rel3("app3", "1.0", 0, [R("a", "1:1.0-0", "2:0.9~rc1")], eco="crane")
        self.assertEqual(b["release"]["requires"], [R("a", "1:1.0-0", "2:0.9~rc1")])

    def test_req_3_range_always_shows_both_bounds(self):
        s, b = call("POST", "/releases", {"package": "app", "version": "1.0.0", "day": 0,
                                           "requires": [{"package": "lib", "range": {"introduced": "1.0.0", "fixed": None}}]},
                    FEED)
        self.assertEqual(s, 201, b)
        self.assertEqual(b["release"]["requires"][0]["range"], {"introduced": "1.0.0", "fixed": None})

    def test_req_3_requirements_keep_the_order_given_assumption(self):
        # ASSUMPTION: the record shows the requirements as the request listed them
        reqs = [R("zz"), R("aa"), R("mm", "1.0.0", None)]
        s, b = rel3("app", "1.0.0", 0, reqs)
        self.assertEqual(b["release"]["requires"], reqs)

    def test_req_3_requires_survive_export_and_import(self):
        rel3("app", "1.0.0", 0, [R("lib", "1.0.0", "2.0.0")], key="rel-keep")
        s, doc = call("GET", "/_test/export")
        self.assertEqual(s, 200)
        reset()
        self.assertEqual(call("POST", "/_test/import", doc)[0], 204)
        s, b = call("POST", "/releases", {"package": "app", "version": "1.0.0", "day": 0,
                                           "requires": [R("lib", "1.0.0", "2.0.0")]}, FEED, "rel-keep")
        self.assertEqual(s, 201)
        self.assertEqual(b["release"]["requires"], [R("lib", "1.0.0", "2.0.0")])
        self.assertErr(rel3("app", "1.0.0", 0, [R("lib", "1.0.0", "2.0.0")]), 409, "already_released")
        # the imported requires still decide via
        rel3("lib", "1.5.0", 0)
        scan("d1", [("app", "1.0.0"), ("lib", "1.5.0")], 0)
        advisory("A1", "lib", [rng(None, "2.0.0")], 50, 100, 0)
        self.assertEqual(via_of("d1", "A1"), ["app"])

    # ---------------------------------------------------------------- REQ-4
    def _vuln_lib(self):
        advisory("A1", "lib", [rng(None, "9.0.0")], 50, 100, 0)

    def test_req_4_requirement_listed_by_the_running_release_makes_it_required(self):
        rel3("lib", "1.0.0", 0)
        rel3("app", "1.0.0", 0, [R("lib", "1.0.0", "2.0.0")])
        scan("d1", [("app", "1.0.0"), ("lib", "1.0.0")], 0)
        self._vuln_lib()
        self.assertEqual(via_of("d1", "A1"), ["app"])

    def test_req_4_only_the_release_the_deployment_runs_counts(self):
        rel3("lib", "1.0.0", 0)
        rel3("app", "1.0.0", 0)
        rel3("app", "2.0.0", 0, [R("lib", "1.0.0", None)])
        scan("d1", [("app", "1.0.0"), ("lib", "1.0.0")], 0)
        self._vuln_lib()
        self.assertEqual(via_of("d1", "A1"), ["lib"])
        scan("d1", [("app", "2.0.0"), ("lib", "1.0.0")], 1)
        self.assertEqual(via_of("d1", "A1"), ["app"])
        scan("d1", [("app", "1.0.0"), ("lib", "1.0.0")], 2)
        self.assertEqual(via_of("d1", "A1"), ["lib"])

    def test_req_4_a_requirement_that_does_not_hold_still_means_the_package_is_required_assumption(self):
        # ASSUMPTION: "requires" is the listing of the running release; "holds" is separate (spec "Requirements").
        rel3("lib", "1.0.0", 0)
        rel3("lib", "3.0.0", 0)
        rel3("app", "1.0.0", 0, [R("lib", "1.0.0", "2.0.0")])
        scan("d1", [("app", "1.0.0"), ("lib", "3.0.0")], 0)
        advisory("A1", "lib", [rng("3.0.0", None)], 50, 100, 0)
        self.assertEqual(via_of("d1", "A1"), ["app"])

    def test_req_4_requirement_on_a_package_not_run_changes_nothing_visible(self):
        rel3("app", "1.0.0", 0, [R("ghost", "1.0.0", None)])
        scan("d1", [("app", "1.0.0")], 0)
        advisory("A1", "app", [rng(None, "9.0.0")], 50, 100, 0)
        self.assertEqual(via_of("d1", "A1"), ["app"])

    def test_req_4_requirements_are_per_deployment(self):
        rel3("lib", "1.0.0", 0)
        rel3("app", "1.0.0", 0, [R("lib", None, None)])
        scan("d1", [("app", "1.0.0"), ("lib", "1.0.0")], 0)
        scan("d2", [("lib", "1.0.0")], 0)
        self._vuln_lib()
        self.assertEqual(via_of("d1", "A1"), ["app"])
        self.assertEqual(via_of("d2", "A1"), ["lib"])

    def test_req_4_holding_decides_what_a_plan_may_do(self):
        # app 2.0.0 requires lib 1.1.0 or newer; lib 1.1.0 is yanked, so no plan can move lib to it
        w = W3({"d1": {"crit": 3, "windows": [0, 3]}})
        w.rel = {("plain", "app"): {"1.0.0": [], "2.0.0": [("lib", "1.1.0", None)]},
                 ("plain", "lib"): {"1.0.0": [], "1.1.0": []}}
        w.run = {"d1": {("plain", "app"): "1.0.0", ("plain", "lib"): "1.0.0"}}
        w.adv = [{"id": "A1", "key": ("plain", "app"), "ranges": [(None, "2.0.0")], "sev": 50, "pub": 0, "exp": None}]
        w.load()
        self.assertEqual(yank("lib", "1.1.0", 0)[0], 200)
        s, b = plan(0, 5)
        self.assertEqual(s, 201, b)
        self.assertEqual(b["plan"]["upgrades"], [])       # the requirement of app 2.0.0 does not hold with lib 1.0.0
        # a scan may still report the yanked release; with lib 1.1.0 run the requirement holds and app may move
        scan("d1", [("app", "1.0.0"), ("lib", "1.1.0")], 1)
        s, b = plan(3, 5)
        self.assertEqual(b["plan"]["upgrades"], [{"deployment_id": "d1", "ecosystem": "plain", "package": "app",
                                                  "version": "2.0.0"}])


class Via(Base):
    def setUp(self):
        reset()

    def run_dep(self, pkgs, dep="d1", day=0):
        """pkgs: {name: [(requirement names)]}; every package is released at 1.0.0 requiring the given names."""
        for n, rs in pkgs.items():
            self.assertEqual(rel3(n, "1.0.0", day, [R(r, None, None) for r in rs])[0], 201)
        self.assertEqual(scan(dep, [(n, "1.0.0") for n in sorted(pkgs)], day)[0], 200)

    def vuln_all(self, names):
        for i, n in enumerate(names):
            advisory("V-%s" % n, n, [rng(None, "2.0.0")], 50, 100, 0)

    def via(self, name, dep="d1"):
        return via_of(dep, "V-%s" % name)

    # ---------------------------------------------------------------- REQ-5 / REQ-6
    def test_req_6_every_exposure_carries_via_and_exact_field_set(self):
        self.run_dep({"a": []})
        self.vuln_all(["a"])
        e = exp_list()[0]
        self.assertEqual(set(e), {"deployment_id", "advisory_id", "ecosystem", "package", "version", "opened_day", "fix_by",
                                  "exploited", "overdue", "via"})
        self.assertEqual(e["via"], ["a"])

    def test_req_6_package_that_is_top_level_includes_itself(self):
        self.run_dep({"a": [], "b": [], "c": []})
        self.vuln_all(["a", "b", "c"])
        for n in "abc":
            self.assertEqual(self.via(n), [n])

    def test_req_5_package_required_by_another_is_not_top_level(self):
        self.run_dep({"app": ["lib"], "lib": []})
        self.vuln_all(["app", "lib"])
        self.assertEqual(self.via("app"), ["app"])
        self.assertEqual(self.via("lib"), ["app"])          # lib is not top-level, so it is not in its own via

    def test_req_6_chain_reaches_the_top(self):
        self.run_dep({"a": ["b"], "b": ["c"], "c": ["d"], "d": []})
        self.vuln_all(list("abcd"))
        for n in "abcd":
            self.assertEqual(self.via(n), ["a"], n)

    def test_req_6_several_top_levels_are_listed_in_package_order_without_repeats(self):
        # diamond: x and y both require m, m requires leaf; z requires leaf too
        self.run_dep({"zeta": ["leaf"], "x": ["m"], "y": ["m"], "m": ["leaf"], "leaf": []})
        self.vuln_all(["leaf", "m"])
        self.assertEqual(self.via("leaf"), ["x", "y", "zeta"])
        self.assertEqual(self.via("m"), ["x", "y"])

    def test_req_6_package_order_is_character_order_not_numeric_or_case_folded(self):
        names = ["a-b", "a0", "a1", "a10", "a2", "ab", "b", "9z"]
        pk = {n: ["tgt"] for n in names}
        pk["tgt"] = []
        self.run_dep(pk)
        self.vuln_all(["tgt"])
        self.assertEqual(self.via("tgt"), sorted(names))
        self.assertEqual(sorted(names)[:3], ["9z", "a-b", "a0"])

    def test_req_6_two_routes_to_the_same_top_level_give_one_entry(self):
        self.run_dep({"top": ["l", "r"], "l": ["t"], "r": ["t"], "t": []})
        self.vuln_all(["t"])
        self.assertEqual(self.via("t"), ["top"])

    def test_req_6_cycle_with_no_top_level_gives_empty_list(self):
        self.run_dep({"a": ["b"], "b": ["a"]})
        self.vuln_all(["a", "b"])
        self.assertEqual(self.via("a"), [])
        self.assertEqual(self.via("b"), [])

    def test_req_6_cycle_reached_from_a_top_level(self):
        self.run_dep({"top": ["a"], "a": ["b"], "b": ["a"]})
        self.vuln_all(["a", "b", "top"])
        self.assertEqual(self.via("a"), ["top"])
        self.assertEqual(self.via("b"), ["top"])
        self.assertEqual(self.via("top"), ["top"])

    def test_req_6_larger_cycle_and_tail(self):
        self.run_dep({"a": ["b"], "b": ["c"], "c": ["a", "tail"], "tail": []})
        self.vuln_all(["a", "tail"])
        self.assertEqual(self.via("a"), [])
        self.assertEqual(self.via("tail"), [])         # reached only from a cycle: no top-level reaches it

    def test_req_6_only_top_levels_that_reach_it_are_listed(self):
        self.run_dep({"a": ["t"], "b": ["u"], "t": [], "u": []})
        self.vuln_all(["t", "u"])
        self.assertEqual(self.via("t"), ["a"])
        self.assertEqual(self.via("u"), ["b"])

    def test_req_6_requirements_to_packages_not_run_are_not_followed(self):
        self.run_dep({"a": ["gone"], "b": []})
        self.vuln_all(["a", "b"])
        self.assertEqual(self.via("a"), ["a"])
        self.assertEqual(self.via("b"), ["b"])

    def test_req_6_deployments_are_independent(self):
        for n, rs in {"app": ["lib"], "lib": []}.items():
            rel3(n, "1.0.0", 0, [R(r) for r in rs])
        scan("d1", [("app", "1.0.0"), ("lib", "1.0.0")], 0)
        scan("d2", [("lib", "1.0.0")], 0)
        scan("d3", [("app", "1.0.0"), ("lib", "1.0.0")], 0)
        self.vuln_all(["lib"])
        self.assertEqual([(e["deployment_id"], e["via"]) for e in exp_list()],
                         [("d1", ["app"]), ("d2", ["lib"]), ("d3", ["app"])])

    def test_req_6_via_is_per_ecosystem_package(self):
        rel3("libz", "1.0.0", 0, eco="wren")
        rel3("api", "1.0.0", 0, [R("libz")], eco="wren")
        rel3("libz", "1.0", 0, eco="crane")
        scan("d1", [("wren", "api", "1.0.0"), ("wren", "libz", "1.0.0"), ("crane", "libz", "1.0")], 0)
        advisory("W", "libz", [rng(None, "2.0.0")], 50, 100, 0, eco="wren")
        advisory("C", "libz", [rng(None, "2.0")], 50, 100, 0, eco="crane")
        self.assertEqual(via_of("d1", "W"), ["api"])
        self.assertEqual(via_of("d1", "C"), ["libz"])           # nothing of crane requires it

    def test_req_6_ecosystem_is_not_part_of_the_names_in_via(self):
        rel3("lib", "1.0", 0, eco="heron")
        rel3("app", "1.0", 0, [R("lib")], eco="heron")
        scan("d1", [("heron", "app", "1.0"), ("heron", "lib", "1.0")], 0)
        advisory("H", "lib", [rng(None, "2.0")], 50, 100, 0, eco="heron")
        self.assertEqual(via_of("d1", "H"), ["app"])
        self.assertEqual(exp_list()[0]["ecosystem"], "heron")

    def test_req_6_follows_what_the_latest_scan_reports_and_the_exposure_stays_the_same(self):
        for n, rs in {"app": ["lib"], "other": ["lib"], "lib": []}.items():
            rel3(n, "1.0.0", 0, [R(r) for r in rs])
        scan("d1", [("app", "1.0.0"), ("lib", "1.0.0")], 0)
        advisory("A1", "lib", [rng(None, "2.0.0")], 50, 100, 0)
        e0 = exp_list()[0]
        self.assertEqual(e0["via"], ["app"])
        scan("d1", [("app", "1.0.0"), ("lib", "1.0.0"), ("other", "1.0.0")], 2)
        e1 = exp_list()[0]
        self.assertEqual(e1["via"], ["app", "other"])
        self.assertEqual({k: v for k, v in e1.items() if k != "via"}, {k: v for k, v in e0.items() if k != "via"})
        scan("d1", [("other", "1.0.0"), ("lib", "1.0.0")], 3)
        self.assertEqual(exp_list()[0]["via"], ["other"])
        scan("d1", [("lib", "1.0.0")], 4)
        self.assertEqual(exp_list()[0]["via"], ["lib"])

    def test_req_6_via_follows_a_new_release_requirement_after_upgrade(self):
        rel3("lib", "1.0.0", 0)
        rel3("lib", "1.5.0", 0)
        rel3("app", "1.0.0", 0)
        rel3("app", "2.0.0", 0, [R("lib", "1.5.0", None)])
        scan("d1", [("app", "1.0.0"), ("lib", "1.0.0")], 0)
        advisory("A1", "lib", [rng(None, "1.2.0")], 50, 100, 0)
        self.assertEqual(via_of("d1", "A1"), ["lib"])
        scan("d1", [("app", "2.0.0"), ("lib", "1.0.0")], 1)         # now app 2.0.0 lists lib
        self.assertEqual(via_of("d1", "A1"), ["app"])

    def test_req_6_via_shown_to_teams_and_with_filters_and_paging(self):
        for n, rs in {"app": ["lib"], "lib": []}.items():
            rel3(n, "1.0.0", 0, [R(r) for r in rs])
        scan("d1", [("app", "1.0.0"), ("lib", "1.0.0")], 0)
        scan("d3", [("lib", "1.0.0")], 0)
        advisory("A1", "lib", [rng(None, "2.0.0")], 50, 100, 0)
        advisory("A2", "app", [rng(None, "2.0.0")], 50, 100, 0)
        s, b = get_exposures("", T1)
        self.assertEqual([(e["advisory_id"], e["via"]) for e in b["exposures"]], [("A1", ["app"]), ("A2", ["app"])])
        s, b = get_exposures("?limit=1&after=d1/A1", OPS)
        self.assertEqual([(key_of(e), e["via"]) for e in b["exposures"]], [(("d1", "A2"), ["app"])])
        s, b = get_exposures("?deployment_id=d3", OPS)
        self.assertEqual([e["via"] for e in b["exposures"]], [["lib"]])
        s, b = get_exposures("?ecosystem=plain&limit=100", T2)
        self.assertEqual([(key_of(e), e["via"]) for e in b["exposures"]], [(("d3", "A1"), ["lib"])])

    def test_req_6_exposure_via_with_ten_requirements_and_many_top_levels(self):
        names = ["t%02d" % i for i in range(10)]
        for n in names:
            rel3(n, "1.0.0", 0, [R("core")])
        rel3("core", "1.0.0", 0)
        scan("d1", [(n, "1.0.0") for n in names] + [("core", "1.0.0")], 0)
        advisory("A1", "core", [rng(None, "2.0.0")], 50, 100, 0)
        self.assertEqual(via_of("d1", "A1"), names)
        rel3("hub", "1.0.0", 0, [R(n) for n in names])
        scan("d1", [(n, "1.0.0") for n in names] + [("core", "1.0.0"), ("hub", "1.0.0")], 1)
        self.assertEqual(via_of("d1", "A1"), ["hub"])
