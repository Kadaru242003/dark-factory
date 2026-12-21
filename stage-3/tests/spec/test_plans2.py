from common import *
from oracle import newer, same


def check_plan2(tc, plan_, day, slots, running, released, windows, frozen=(), yanked=()):
    """running {(dep,eco,pkg): ver}; released {(eco,pkg): [texts]}; windows {dep:set}; frozen: {dep: {days}};
    yanked: {(eco,pkg,text)}; returns number of slots used"""
    ups = plan_["upgrades"]
    tc.assertEqual((plan_["day"], plan_["slots"]), (day, slots))
    seen, groups, plain = set(), set(), 0
    for u in ups:
        tc.assertEqual(set(u), {"deployment_id", "ecosystem", "package", "version"}, u)
        d, e, p, v = u["deployment_id"], u["ecosystem"], u["package"], u["version"]
        tc.assertNotIn((d, e, p), seen, "two upgrades for one deployment and package")
        seen.add((d, e, p))
        tc.assertIn(day % 7, windows[d], u)
        tc.assertNotIn(day, dict(frozen).get(d, ()), "frozen deployment upgraded: %s" % (u,))
        tc.assertIn((d, e, p), running, u)
        tc.assertIn(v, released[(e, p)], "version not as released: %s" % (u,))
        for (ye, yp, yv) in yanked:
            tc.assertFalse((ye, yp) == (e, p) and same(e, yv, v), "yanked release upgraded to: %s" % (u,))
        tc.assertTrue(newer(e, v, running[(d, e, p)]), u)
        if e == "plain":
            plain += 1
        else:
            groups.add((e, p, v))
    used = plain + len(groups)
    tc.assertLessEqual(used, slots)
    return used


class Slots(Base):
    def setUp(self):
        reset(world(wide(8)))

    def _wren_world(self, n=4, extra=()):
        for v in ("1.0.0", "1.1.0", "1.2.0"):
            release("libz", v, 0, eco="wren")
        for i in range(1, n + 1):
            scan("e%d" % i, [("wren", "libz", "1.0.0")] + list(extra), 0)
        advisory("A1", "libz", [rng("1.0.0", "1.1.0")], 50, 100, 0, eco="wren")

    # REQ-17
    def test_req_21_s2_17_same_package_same_version_share_one_slot(self):
        self._wren_world(5)
        s, b = plan(1, 1)
        self.assertEqual(s, 201)
        ups = b["plan"]["upgrades"]
        self.assertEqual(sorted(u["deployment_id"] for u in ups), ["e1", "e2", "e3", "e4", "e5"])
        vs = {(u["ecosystem"], u["package"], u["version"]) for u in ups}
        self.assertEqual(len(vs), 1)                                   # one version: one slot
        self.assertIn(vs.pop()[2], ("1.1.0", "1.2.0"))                 # any release outside the range

    def test_req_21_s2_17_heron_and_crane_share_slots_too(self):
        for eco, vs in (("heron", ("1.0", "2.0")), ("crane", ("1.0", "2.0"))):
            with self.subTest(eco):
                reset(world(wide(8)))
                for v in vs:
                    release("libz", v, 0, eco=eco)
                for i in range(1, 7):
                    scan("e%d" % i, [(eco, "libz", vs[0])], 0)
                advisory("A1", "libz", [rng(None, vs[1])], 50, 100, 0, eco=eco)
                s, b = plan(1, 1)
                self.assertEqual(len(b["plan"]["upgrades"]), 6)
                self.assertEqual(check_plan2(self, b["plan"], 1, 1,
                                             {("e%d" % i, eco, "libz"): vs[0] for i in range(1, 7)},
                                             {(eco, "libz"): list(vs)}, {"e%d" % i: set(range(7)) for i in range(1, 7)}), 1)

    def test_req_21_s2_17_every_plain_upgrade_takes_its_own_slot(self):
        for v in ("1.0.0", "1.1.0"):
            release("libz", v, 0)
        for i in range(1, 9):
            scan("e%d" % i, [("libz", "1.0.0")], 0)
        advisory("A1", "libz", [rng(None, "1.1.0")], 50, 100, 0)
        for slots, want in ((0, 0), (1, 1), (3, 3), (7, 7), (8, 8), (50, 8)):
            with self.subTest(slots):
                reset(world(wide(8)))
                for v in ("1.0.0", "1.1.0"):
                    release("libz", v, 0)
                for i in range(1, 9):
                    scan("e%d" % i, [("libz", "1.0.0")], 0)
                advisory("A1", "libz", [rng(None, "1.1.0")], 50, 100, 0)
                s, b = plan(1, slots)
                self.assertEqual(len(b["plan"]["upgrades"]), want)

    def test_req_21_s2_17_ecosystems_are_different_packages_for_slots(self):
        # wren libz and crane libz at the same text 1.1.0 do not share a slot
        for e in ("wren", "crane"):
            for v in ("1.0.0", "1.1.0"):
                release("libz", v, 0, eco=e)
        for i in range(1, 5):
            scan("e%d" % i, [("wren", "libz", "1.0.0"), ("crane", "libz", "1.0.0")], 0)
        for e in ("wren", "crane"):
            advisory("A-" + e, "libz", [rng(None, "1.1.0")], 50, 100, 0, eco=e)
        s, b = plan(1, 1)
        ups = b["plan"]["upgrades"]
        self.assertEqual(len({u["ecosystem"] for u in ups}), 1)        # one slot: one ecosystem only
        self.assertEqual(len(ups), 4)
        reset(world(wide(8)))
        for e in ("wren", "crane"):
            for v in ("1.0.0", "1.1.0"):
                release("libz", v, 0, eco=e)
        for i in range(1, 5):
            scan("e%d" % i, [("wren", "libz", "1.0.0"), ("crane", "libz", "1.0.0")], 0)
        for e in ("wren", "crane"):
            advisory("A-" + e, "libz", [rng(None, "1.1.0")], 50, 100, 0, eco=e)
        s, b = plan(1, 2)
        self.assertEqual(len(b["plan"]["upgrades"]), 8)

    def test_req_21_s2_17_different_versions_need_different_slots(self):
        for v in ("1.0.0", "1.1.0", "1.2.0"):
            release("libz", v, 0, eco="wren")
        scan("e1", [("wren", "libz", "1.0.0")], 0)
        scan("e2", [("wren", "libz", "1.1.0")], 0)
        scan("e3", [("wren", "libz", "1.0.0")], 0)
        advisory("A1", "libz", [rng("1.0.0", "1.1.0")], 50, 100, 0, eco="wren")
        advisory("A2", "libz", [rng("1.1.0", "1.2.0")], 50, 100, 0, eco="wren")
        run = {("e1", "wren", "libz"): "1.0.0", ("e2", "wren", "libz"): "1.1.0", ("e3", "wren", "libz"): "1.0.0"}
        rel = {("wren", "libz"): ["1.0.0", "1.1.0", "1.2.0"]}
        win = {"e1": set(range(7)), "e2": set(range(7)), "e3": set(range(7))}
        s, b = plan(1, 2)
        self.assertEqual(len(b["plan"]["upgrades"]), 3)    # e1, e3 share a slot; e2 or everything on 1.2.0
        check_plan2(self, b["plan"], 1, 2, run, rel, win)
        reset(world(wide(8)))
        for v in ("1.0.0", "1.1.0", "1.2.0"):
            release("libz", v, 0, eco="wren")
        scan("e1", [("wren", "libz", "1.0.0")], 0); scan("e2", [("wren", "libz", "1.1.0")], 0)
        advisory("A1", "libz", [rng("1.0.0", "1.1.0")], 50, 100, 0, eco="wren")
        advisory("A2", "libz", [rng("1.1.0", "1.2.0")], 50, 100, 0, eco="wren")
        s, b = plan(1, 1)
        used = check_plan2(self, b["plan"], 1, 1, {k: v for k, v in run.items() if k[0] != "e3"}, rel, win)
        self.assertEqual(used, 1)

    def test_req_21_s2_17_one_upgrade_per_deployment_and_package(self):
        for v in ("1.0.0", "1.1.0", "1.2.0", "1.3.0"):
            release("libz", v, 0, eco="wren")
        scan("e1", [("wren", "libz", "1.0.0")], 0)
        advisory("A1", "libz", [rng(None, "1.1.0")], 50, 100, 0, eco="wren")
        advisory("A2", "libz", [rng(None, "1.2.0")], 60, 100, 0, eco="wren")
        s, b = plan(1, 9)
        self.assertEqual(len(b["plan"]["upgrades"]), 1)
        self.assertIn(b["plan"]["upgrades"][0]["version"], ("1.2.0", "1.3.0"))

    # REQ-18
    def test_req_21_s2_18_uses_every_slot_while_work_closes_exposures(self):
        self._wren_world(4, extra=())
        for v in ("1.0", "1.1"):
            release("zz", v, 0, eco="crane")
        for e in ("e1", "e2"):
            scan(e, [("wren", "libz", "1.0.0"), ("crane", "zz", "1.0")], 0)
        advisory("A2", "zz", [rng(None, "1.1")], 50, 100, 0, eco="crane")
        run = {("e%d" % i, "wren", "libz"): "1.0.0" for i in range(1, 5)}
        run[("e1", "crane", "zz")] = "1.0"; run[("e2", "crane", "zz")] = "1.0"
        rel = {("wren", "libz"): ["1.0.0", "1.1.0", "1.2.0"], ("crane", "zz"): ["1.0", "1.1"]}
        win = {"e%d" % i: set(range(7)) for i in range(1, 9)}
        s, b = plan(1, 2)
        self.assertEqual(check_plan2(self, b["plan"], 1, 2, run, rel, win), 2)
        self.assertEqual(len(b["plan"]["upgrades"]), 6)

    def test_req_21_s2_18_fewer_slots_used_only_when_nothing_more_closes(self):
        self._wren_world(4)
        s, b = plan(1, 5)
        used = check_plan2(self, b["plan"], 1, 5, {("e%d" % i, "wren", "libz"): "1.0.0" for i in range(1, 5)},
                           {("wren", "libz"): ["1.0.0", "1.1.0", "1.2.0"]}, {"e%d" % i: set(range(7)) for i in range(1, 5)})
        self.assertEqual(used, 1)
        self.assertEqual(len(b["plan"]["upgrades"]), 4)

    def test_req_21_s2_18_plain_slots_exact(self):
        for v in ("1.0.0", "1.1.0"):
            release("libz", v, 0)
            release("zz", v, 0)
        for i in range(1, 6):
            scan("e%d" % i, [("libz", "1.0.0"), ("zz", "1.0.0")], 0)
        advisory("A1", "libz", [rng(None, "1.1.0")], 50, 100, 0)
        advisory("A2", "zz", [rng(None, "1.1.0")], 50, 100, 0)
        s, b = plan(1, 7)
        self.assertEqual(len(b["plan"]["upgrades"]), 7)
        self.assertEqual(len({(u["deployment_id"], u["package"]) for u in b["plan"]["upgrades"]}), 7)

    def test_req_21_s2_18_an_exposure_no_version_closes_is_skipped_not_blocking(self):
        for v in ("1.0.0", "1.1.0"):
            release("libz", v, 0, eco="wren")
            release("zz", v, 0, eco="wren")
        scan("e1", [("wren", "libz", "1.0.0"), ("wren", "zz", "1.0.0")], 0)
        advisory("A1", "libz", [rng(None, None)], 99, 100, 0, eco="wren")      # nothing closes it
        advisory("A2", "zz", [rng(None, "1.1.0")], 10, 100, 0, eco="wren")
        s, b = plan(1, 1)
        self.assertEqual([(u["package"], u["version"]) for u in b["plan"]["upgrades"]], [("zz", "1.1.0")])

    def test_req_21_s2_18_slots_zero_and_big(self):
        self._wren_world(3)
        self.assertEqual(plan(1, 0)[1]["plan"]["upgrades"], [])

    def test_req_21_s2_18_exposure_closed_by_a_later_version_only(self):
        # oldest release outside the ranges is not the oldest newer release
        for v in ("1.0.0", "1.1.0", "1.2.0", "1.3.0"):
            release("libz", v, 0, eco="wren")
        scan("e1", [("wren", "libz", "1.0.0")], 0)
        advisory("A1", "libz", [rng("1.0.0", "1.2.0")], 50, 100, 0, eco="wren")
        s, b = plan(1, 3)
        self.assertEqual(len(b["plan"]["upgrades"]), 1)
        self.assertIn(b["plan"]["upgrades"][0]["version"], ("1.2.0", "1.3.0"))      # 1.1.0 is inside the range

    # REQ-31 shape checks on a small known world
    def test_req_21_s2_31_closing_version_in_heron_order(self):
        for v in ("1.0", "1.0.post1", "1.0.1.dev0", "1.1", "2.0"):
            release("libz", v, 0, eco="heron")
        scan("e1", [("heron", "libz", "1.0")], 0)
        advisory("A1", "libz", [rng("1.0", "1.0.1")], 50, 100, 0, eco="heron")
        s, b = plan(1, 2)
        # 1.0.post1 is inside [1.0, 1.0.1); 1.0.1.dev0 is older than 1.0.1 so inside too; 1.1 is the oldest outside
        ups = b["plan"]["upgrades"]
        self.assertEqual(len(ups), 1)
        self.assertEqual({k: v for k, v in ups[0].items() if k != "version"},
                         {"deployment_id": "e1", "ecosystem": "heron", "package": "libz"})
        self.assertIn(ups[0]["version"], ("1.1", "2.0"))

    def test_req_21_s2_31_weight_order_when_slots_limited_across_ecosystems(self):
        for e in ("wren", "crane"):
            for v in ("1.0", "1.1") if e == "crane" else ("1.0.0", "1.1.0"):
                release("libz", v, 0, eco=e)
        scan("e1", [("wren", "libz", "1.0.0"), ("crane", "libz", "1.0")], 0)
        advisory("A1", "libz", [rng(None, "1.1.0")], 20, 100, 0, eco="wren")
        advisory("A2", "libz", [rng(None, "1.1")], 90, 100, 0, eco="crane")
        s, b = plan(1, 1)
        self.assertEqual(b["plan"]["upgrades"], [{"deployment_id": "e1", "ecosystem": "crane", "package": "libz", "version": "1.1"}])


class Yanks(Base):
    def setUp(self):
        reset(world(wide(4)))

    def _rel(self):
        for v in ("1.0.0", "1.1.0", "1.2.0", "1.3.0"):
            release("libz", v, 0, eco="wren")

    # REQ-19
    def test_req_21_s2_19_response_and_permissions(self):
        self._rel()
        for tok, want in ((OPS, 403), (SCAN, 403), (T1, 403), (T2, 403), (None, 401), ("nope", 401)):
            with self.subTest(tok):
                r = call("POST", "/yanks", {"ecosystem": "wren", "package": "libz", "version": "1.1.0", "day": 0}, tok)
                self.assertEqual(r[0], want, r)
                self.assertEqual(r[1]["error"]["code"], "forbidden" if want == 403 else "unauthenticated")
        s, b = yank("libz", "1.1.0", 4, eco="wren")
        self.assertEqual((s, b), (200, {"yank": {"ecosystem": "wren", "package": "libz", "version": "1.1.0", "day": 4}}))

    def test_req_21_s2_19_errors(self):
        self._rel()
        self.assertErr(yank("libz", "9.9.9", 0, eco="wren"), 409, "unknown_release")
        self.assertErr(yank("nope", "1.1.0", 0, eco="wren"), 409, "unknown_release")
        self.assertErr(yank("libz", "1.1.0", 0, eco="crane"), 409, "unknown_release")       # other ecosystem
        self.assertErr(yank("libz", "1.1.0", 0), 409, "unknown_release")                      # plain
        self.assertOk(yank("libz", "1.1.0", 0, eco="wren"))
        self.assertErr(yank("libz", "1.1.0", 1, eco="wren"), 409, "already_yanked")
        self.assertOk(yank("libz", "1.2.0", 1, eco="wren"))
        # the same package in another ecosystem is a separate release
        release("libz", "1.1.0", 1, eco="crane")
        self.assertOk(yank("libz", "1.1.0", 1, eco="crane"))

    def test_req_21_s2_19_plain_default_ecosystem(self):
        release("libz", "1.0.0", 0)
        s, b = yank("libz", "1.0.0", 0)
        self.assertEqual(b, {"yank": {"ecosystem": "plain", "package": "libz", "version": "1.0.0", "day": 0}})
        s, b = yank("libz", "1.0.0", 0, eco="plain")
        self.assertEqual((s, b["error"]["code"]), (409, "already_yanked"))

    def test_req_21_s2_19_validation(self):
        self._rel()
        base = {"ecosystem": "wren", "package": "libz", "version": "1.1.0", "day": 1}
        for k in ("package", "version", "day"):
            b = dict(base); del b[k]
            self.assertErr(call("POST", "/yanks", b, FEED), 422, "validation_failed")
        for bad in (dict(base, extra=1), dict(base, day=-1), dict(base, day=1.0), dict(base, day="1"), dict(base, day=True),
                    dict(base, package="Libz"), dict(base, package=""), dict(base, package=3), dict(base, version=None)):
            with self.subTest(bad):
                self.assertErr(call("POST", "/yanks", bad, FEED), 422, "validation_failed")
        for raw in ("[]", "null", "3", "{", "", '"x"'):
            self.assertErr(call("POST", "/yanks", raw=raw, token=FEED), 422, "validation_failed")
        self.assertOk(yank("libz", "1.1.0", 1, eco="wren"))      # nothing above changed state

    def test_req_21_s2_19_idempotency_key_required_and_replayed(self):
        self._rel()
        self.assertErr(yank("libz", "1.1.0", 1, key=None, eco="wren"), 422, "validation_failed")
        self.assertErr(yank("libz", "1.1.0", 1, key="", eco="wren"), 422, "validation_failed")
        self.assertErr(yank("libz", "1.1.0", 1, key="k" * 201, eco="wren"), 422, "validation_failed")
        r1 = yank("libz", "1.1.0", 1, key="yk1", eco="wren")
        self.assertEqual(r1[0], 200)
        self.assertEqual(yank("libz", "1.1.0", 1, key="yk1", eco="wren"), r1)
        # even a stale-day or later repeat returns the first response
        call("POST", "/plans", {"day": 9, "slots": 0}, OPS)
        self.assertEqual(yank("libz", "1.1.0", 1, key="yk1", eco="wren"), r1)
        self.assertErr(yank("libz", "1.1.0", 9, key="yk1", eco="wren"), 409, "idempotency_key_reuse")
        self.assertErr(yank("libz", "1.2.0", 1, key="yk1", eco="wren"), 409, "idempotency_key_reuse")
        self.assertErr(call("POST", "/releases", {"package": "x", "version": "1.0.0", "day": 9}, FEED, "yk1"), 409,
                       "idempotency_key_reuse")
        # a refusal is replayed too
        r2 = yank("libz", "1.1.0", 9, key="yk2", eco="wren")
        self.assertEqual(r2[1]["error"]["code"], "already_yanked")
        self.assertEqual(yank("libz", "1.1.0", 9, key="yk2", eco="wren"), r2)

    def test_req_21_s2_19_stale_time_and_day_rise(self):
        self._rel()
        self.assertOk(plan(5, 0), 201)
        self.assertErr(yank("libz", "1.1.0", 4, eco="wren"), 409, "stale_time")
        # stale beats a state error; the refused request changed nothing
        self.assertErr(yank("libz", "9.9.9", 4, eco="wren"), 409, "stale_time")
        self.assertOk(yank("libz", "1.1.0", 5, eco="wren"))
        self.assertEqual(summary()["day"], 5)
        self.assertOk(yank("libz", "1.2.0", 8, eco="wren"))
        self.assertEqual(summary()["day"], 8)
        # a refusal does not raise the day
        self.assertErr(yank("libz", "1.2.0", 20, eco="wren"), 409, "already_yanked")
        self.assertEqual(summary()["day"], 8)
        self.assertErr(yank("libz", "9.9.9", 30, eco="wren"), 409, "unknown_release")
        self.assertEqual(summary()["day"], 8)

    def test_req_21_s2_19_check_order(self):
        self._rel()
        good = {"ecosystem": "wren", "package": "libz", "version": "1.1.0", "day": 0}
        # token before permission before body before key before stale before state
        self.assertErr(call("POST", "/yanks", {"junk": 1}, None, "k1"), 401, "unauthenticated")
        self.assertErr(call("POST", "/yanks", {"junk": 1}, OPS, "k2"), 403, "forbidden")
        self.assertErr(call("POST", "/yanks", {"junk": 1}, FEED, None), 422, "validation_failed")
        self.assertErr(call("POST", "/yanks", dict(good, day=-1), FEED, None), 422, "validation_failed")
        plan(5, 0)
        self.assertErr(call("POST", "/yanks", dict(good, day=1), FEED, None), 422, "validation_failed")   # key missing before stale
        self.assertErr(call("POST", "/yanks", dict(good, day=1), FEED, "kk"), 409, "stale_time")
        self.assertErr(call("POST", "/yanks", dict(good, day=1, version="7.7.7"), FEED, "kk2"), 409, "stale_time")
        self.assertErr(call("POST", "/yanks", dict(good, day=5, version="7.7.7"), FEED, "kk3"), 409, "unknown_release")
        # a reused key is recognised before stale_time
        self.assertOk(call("POST", "/yanks", dict(good, day=5), FEED, "kk4"))
        plan(7, 0)
        self.assertEqual(call("POST", "/yanks", dict(good, day=5), FEED, "kk4")[0], 200)

    # REQ-20
    def test_req_21_s2_20_plan_skips_yanked_release(self):
        self._rel()
        scan("e1", [("wren", "libz", "1.0.0")], 0)
        advisory("A1", "libz", [rng("1.0.0", "1.1.0")], 50, 100, 0, eco="wren")
        self.assertOk(yank("libz", "1.1.0", 1, eco="wren"))
        s, b = plan(1, 3)
        self.assertEqual(len(b["plan"]["upgrades"]), 1)
        self.assertIn(b["plan"]["upgrades"][0]["version"], ("1.2.0", "1.3.0"))

    def test_req_21_s2_20_yank_by_other_spelling_and_all_closing_versions_yanked(self):
        for v in ("1.0", "1.1", "2.0"):
            release("libz", v, 0, eco="heron")
        scan("e1", [("heron", "libz", "1.0")], 0)
        advisory("A1", "libz", [rng(None, "1.1")], 50, 100, 0, eco="heron")
        self.assertOk(yank("libz", "1.1.0", 1, eco="heron"))
        self.assertOk(yank("libz", "2", 1, eco="heron"))
        s, b = plan(1, 3)
        self.assertEqual(b["plan"]["upgrades"], [])

    def test_req_21_s2_20_yanking_does_not_touch_other_packages_or_ecosystems(self):
        for e, vs in (("wren", ("1.0.0", "1.1.0")), ("crane", ("1.0.0", "1.1.0")), ("plain", ("1.0.0", "1.1.0"))):
            for v in vs:
                release("libz", v, 0, eco=e)
        for i, e in enumerate(("wren", "crane", "plain"), 1):
            scan("e%d" % i, [(e, "libz", "1.0.0")], 0)
            advisory("A-" + e, "libz", [rng(None, "1.1.0")], 50, 100, 0, eco=e)
        self.assertOk(yank("libz", "1.1.0", 1, eco="wren"))
        s, b = plan(1, 10)
        self.assertEqual(sorted((u["ecosystem"], u["deployment_id"]) for u in b["plan"]["upgrades"]),
                         [("crane", "e2"), ("plain", "e3")])

    def test_req_21_s2_20_scan_may_report_a_yanked_release_and_exposure_stays(self):
        self._rel()
        advisory("A1", "libz", [rng("1.0.0", "1.2.0")], 50, 100, 0, eco="wren")
        self.assertOk(yank("libz", "1.1.0", 0, eco="wren"))
        s, b = scan("e1", [("wren", "libz", "1.1.0")], 0)
        self.assertEqual(s, 200, b)
        self.assertEqual([x["advisory_id"] for x in exposures()[1]["exposures"]], ["A1"])
        self.assertErr(release("libz", "1.1.0", 0, eco="wren"), 409, "already_released")
        # a yanked running version still upgrades to a newer, unyanked release
        s, b = plan(1, 2)
        self.assertEqual(len(b["plan"]["upgrades"]), 1)
        self.assertIn(b["plan"]["upgrades"][0]["version"], ("1.2.0", "1.3.0"))

    def test_req_21_s2_20_yank_takes_effect_from_the_yank_on(self):
        self._rel()
        scan("e1", [("wren", "libz", "1.0.0")], 0)
        advisory("A1", "libz", [rng("1.0.0", "1.1.0")], 50, 100, 0, eco="wren")
        s, b = plan(1, 3)
        self.assertEqual(len(b["plan"]["upgrades"]), 1)
        self.assertIn(b["plan"]["upgrades"][0]["version"], ("1.1.0", "1.2.0", "1.3.0"))      # not yanked yet
        scan("e1", [("wren", "libz", "1.0.0")], 1)     # team did not carry it out
        self.assertOk(yank("libz", "1.1.0", 2, eco="wren"))
        ups = plan(2, 3)[1]["plan"]["upgrades"]
        self.assertEqual(len(ups), 1)
        self.assertIn(ups[0]["version"], ("1.2.0", "1.3.0"))

    def test_req_21_s2_20_yank_survives_export_import(self):
        self._rel()
        scan("e1", [("wren", "libz", "1.0.0")], 0)
        advisory("A1", "libz", [rng("1.0.0", "1.1.0")], 50, 100, 0, eco="wren")
        r = yank("libz", "1.1.0", 1, key="exp-y", eco="wren")
        s, doc = call("GET", "/_test/export")
        reset()
        self.assertEqual(call("POST", "/_test/import", doc)[0], 204)
        self.assertEqual(yank("libz", "1.1.0", 1, key="exp-y", eco="wren"), r)
        self.assertErr(yank("libz", "1.1.0", 1, eco="wren"), 409, "already_yanked")
        ups = plan(2, 3)[1]["plan"]["upgrades"]
        self.assertEqual(len(ups), 1)
        self.assertIn(ups[0]["version"], ("1.2.0", "1.3.0"))


class Freezes(Base):
    def setUp(self):
        reset(world(wide(4)))

    def _vuln(self):
        for v in ("1.0.0", "1.1.0"):
            release("libz", v, 0, eco="wren")
        for d in ("e1", "e2", "d1", "d3"):
            scan(d, [("wren", "libz", "1.0.0")], 0)
        advisory("A1", "libz", [rng(None, "1.1.0")], 50, 100, 0, eco="wren")

    # REQ-21
    def test_req_21_s2_21_response_and_callers(self):
        self._vuln()
        s, b = freeze("e1", 12, 15, 10)
        self.assertEqual((s, b), (201, {"freeze": {"deployment_id": "e1", "from": 12, "until": 15, "day": 10}}))
        s, b = freeze("d1", 12, 12, 10, token=T1)
        self.assertEqual((s, b), (201, {"freeze": {"deployment_id": "d1", "from": 12, "until": 12, "day": 10}}))
        s, b = freeze("d3", 10, 11, 10, token=T2)
        self.assertEqual(s, 201)
        for tok, want in ((FEED, 403), (SCAN, 403), (None, 401), ("zzz", 401)):
            r = freeze("e1", 12, 15, 10, token=tok)
            self.assertEqual(r[0], want, (tok, r))
        self.assertEqual(freeze("e1", 12, 15, 10, token=FEED)[1]["error"]["code"], "forbidden")

    def test_req_21_s2_21_not_found(self):
        self._vuln()
        self.assertErr(freeze("nope", 1, 2, 0), 404, "not_found")
        self.assertErr(freeze("nope", 1, 2, 0, token=T1), 404, "not_found")
        self.assertErr(freeze("d3", 1, 2, 0, token=T1), 404, "not_found")      # another team's, to a team
        self.assertErr(freeze("d1", 1, 2, 0, token=T2), 404, "not_found")
        self.assertEqual(plan(1, 10)[0], 201)

    def test_req_21_s2_21_validation(self):
        base = {"deployment_id": "e1", "from": 5, "until": 6, "day": 3}
        for bad in (dict(base, **{"from": 2}), dict(base, **{"from": 4, "until": 3}), dict(base, day=-1),
                    dict(base, **{"from": 5.0}), dict(base, until=6.0), dict(base, day=3.0), dict(base, **{"from": "5"}),
                    dict(base, until=None), dict(base, extra=1), dict(base, deployment_id=3), dict(base, deployment_id=""),
                    dict(base, deployment_id="bad id"), dict(base, until=True)):
            with self.subTest(bad):
                self.assertErr(call("POST", "/freezes", bad, OPS), 422, "validation_failed")
        for k in base:
            b = dict(base); del b[k]
            self.assertErr(call("POST", "/freezes", b, OPS), 422, "validation_failed")
        for raw in ("[]", "null", "{", "1"):
            self.assertErr(call("POST", "/freezes", raw=raw, token=OPS), 422, "validation_failed")
        self.assertEqual(freeze("e1", 3, 3, 3)[0], 201)         # from == day == until is fine
        self.assertEqual(freeze("e1", 1000000, 1000000, 3)[0], 201)

    def test_req_21_s2_21_idempotency_and_stale(self):
        r1 = freeze("e1", 6, 7, 2, key="fk1")
        self.assertEqual(r1[0], 201)
        self.assertEqual(freeze("e1", 6, 7, 2, key="fk1"), r1)
        self.assertErr(freeze("e1", 6, 8, 2, key="fk1"), 409, "idempotency_key_reuse")
        self.assertErr(freeze("e1", 6, 7, 2, key=None), 422, "validation_failed")
        plan(5, 0)
        self.assertEqual(freeze("e1", 6, 7, 2, key="fk1"), r1)
        self.assertErr(freeze("e1", 6, 7, 4), 409, "stale_time")
        self.assertEqual(freeze("e2", 6, 7, 5)[0], 201)
        self.assertEqual(summary()["day"], 5)
        self.assertEqual(freeze("e2", 10, 11, 9)[0], 201)
        self.assertEqual(summary()["day"], 9)
        self.assertErr(freeze("e2", 8, 11, 9, token=FEED), 403, "forbidden")
        self.assertEqual(summary()["day"], 9)

    # REQ-22
    def _plan_on(self, freezes, day, who="e1"):
        reset(world(wide(4)))
        self._vuln()
        for f in freezes:
            self.assertEqual(freeze(who, f[0], f[1], f[2] if len(f) > 2 else 0)[0], 201)
        s, b = plan(day, 10)
        self.assertEqual(s, 201, b)
        return {u["deployment_id"] for u in b["plan"]["upgrades"]}

    def test_req_21_s2_22_frozen_days_are_inclusive(self):
        for day, frozen in ((2, False), (3, True), (4, True), (5, True), (6, False), (0, False)):
            with self.subTest(day):
                ups = self._plan_on([(3, 5)], day)
                self.assertEqual("e1" in ups, not frozen, (day, ups))
                self.assertIn("e2", ups)                      # another deployment is not affected

    def test_req_21_s2_22_single_day_and_union_of_freezes(self):
        self.assertNotIn("e1", self._plan_on([(4, 4)], 4))
        self.assertIn("e1", self._plan_on([(4, 4)], 5))
        self.assertIn("e1", self._plan_on([(4, 4)], 3))
        fr = [(3, 3), (5, 5)]
        self.assertNotIn("e1", self._plan_on(fr, 3))
        self.assertIn("e1", self._plan_on(fr, 4))
        self.assertNotIn("e1", self._plan_on(fr, 5))
        fr = [(3, 5), (4, 9)]
        for d in (3, 4, 5, 6, 9):
            self.assertNotIn("e1", self._plan_on(fr, d))
        self.assertIn("e1", self._plan_on(fr, 10))

    def test_req_21_s2_22_overrides_windows_and_no_slot_is_spent(self):
        # d1 windows are 0 and 3: plan day 3 would normally include it
        ups = self._plan_on([(3, 3)], 3, who="d1")
        self.assertNotIn("d1", ups)
        self.assertIn("e1", ups)
        self.assertIn("d3", ups)
        # a frozen deployment does not use a slot
        reset(world(wide(4)))
        self._vuln()
        freeze("e1", 3, 3, 0); freeze("e2", 3, 3, 0)
        s, b = plan(3, 2)
        self.assertEqual({u["deployment_id"] for u in b["plan"]["upgrades"]}, {"d1", "d3"})

    def test_req_21_s2_22_team_freeze_counts_and_cannot_touch_others(self):
        self._vuln()
        self.assertEqual(freeze("d1", 3, 3, 0, token=T1)[0], 201)
        self.assertErr(freeze("d3", 3, 3, 0, token=T1), 404, "not_found")
        s, b = plan(3, 10)
        deps = {u["deployment_id"] for u in b["plan"]["upgrades"]}
        self.assertNotIn("d1", deps)
        self.assertIn("d3", deps)

    def test_req_21_s2_22_freeze_created_later_applies_to_later_plan_days(self):
        self._vuln()
        plan(1, 0)
        self.assertEqual(freeze("e1", 2, 4, 1)[0], 201)
        for d in (2, 3):
            self.assertNotIn("e1", {u["deployment_id"] for u in plan(d, 10)[1]["plan"]["upgrades"]})
            scan("e2", [("wren", "libz", "1.0.0")], d)

    def test_req_21_s2_22_freeze_survives_export_import(self):
        self._vuln()
        r = freeze("e1", 3, 5, 0, key="fexp")
        s, doc = call("GET", "/_test/export")
        reset()
        self.assertEqual(call("POST", "/_test/import", doc)[0], 204)
        self.assertEqual(freeze("e1", 3, 5, 0, key="fexp"), r)
        self.assertNotIn("e1", {u["deployment_id"] for u in plan(4, 10)[1]["plan"]["upgrades"]})

    def test_req_21_s2_32_s2_17_freeze_check_order(self):
        good = {"deployment_id": "e1", "from": 6, "until": 7, "day": 0}
        self.assertErr(call("POST", "/freezes", {"junk": 1}, None, "a1"), 401, "unauthenticated")
        self.assertErr(call("POST", "/freezes", {"junk": 1}, FEED, "a2"), 403, "forbidden")
        self.assertErr(call("POST", "/freezes", {"junk": 1}, SCAN, "a3"), 403, "forbidden")
        self.assertErr(call("POST", "/freezes", {"junk": 1}, OPS, "a4"), 422, "validation_failed")
        self.assertErr(call("POST", "/freezes", good, OPS, None), 422, "validation_failed")
        plan(5, 0)
        stale = dict(good, day=1, **{"from": 6})
        self.assertErr(call("POST", "/freezes", stale, OPS, None), 422, "validation_failed")    # key before stale
        self.assertErr(call("POST", "/freezes", stale, OPS, "a5"), 409, "stale_time")
        self.assertEqual(call("POST", "/freezes", dict(good, day=5), OPS, "a6")[0], 201)
        plan(8, 0)
        self.assertEqual(call("POST", "/freezes", dict(good, day=5), OPS, "a6")[0], 201)       # repeat before stale
        self.assertEqual(summary()["day"], 8)
