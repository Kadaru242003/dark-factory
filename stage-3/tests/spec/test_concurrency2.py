import uuid
from concurrent.futures import ThreadPoolExecutor
from common import *
from test_concurrency import par, tally, N


class Concurrency2(Base):
    def setUp(self):
        reset(world(wide(6)))

    def test_req_21_s2_19_concurrent_same_yank_exactly_one(self):
        release("libz", "1.0", 0, eco="heron")
        rs = par(lambda i: yank("libz", "1.0", 0, eco="heron"))
        self.assertEqual(tally(rs), {(200, None): 1, (409, "already_yanked"): N - 1})

    def test_req_21_s2_7_concurrent_yank_other_spellings_exactly_one(self):
        release("libz", "1.0", 0, eco="heron")
        spell = ["1.0", "1.0.0", "0!1.0", "1.0.0.0", "1", "1.0.0.0.0"]
        rs = par(lambda i: yank("libz", spell[i % len(spell)], 0, eco="heron"))
        self.assertEqual(tally(rs), {(200, None): 1, (409, "already_yanked"): N - 1})
        self.assertTrue(all(b["yank"]["version"] == "1.0" for s, b in rs if s == 200))

    def test_req_21_s2_19_concurrent_same_key_one_effect(self):
        release("libz", "1.0", 0, eco="heron")
        rs = par(lambda i: yank("libz", "1.0", 0, key="ykey", eco="heron"))
        self.assertEqual(tally(rs), {(200, None): N})
        self.assertTrue(all(r == rs[0] for r in rs))
        self.assertErr(yank("libz", "1.0", 0, eco="heron"), 409, "already_yanked")

    def test_req_21_s2_21_concurrent_same_key_identical_answers(self):
        rs = par(lambda i: freeze("e1", 3, 4, 0, key="fkey"))
        self.assertEqual(tally(rs), {(201, None): N})
        self.assertTrue(all(r == rs[0] for r in rs))
        self.assertEqual(rs[0][1], {"freeze": {"deployment_id": "e1", "from": 3, "until": 4, "day": 0}})

    def test_req_21_s2_32_s2_7_same_key_different_bodies_freeze_one_wins(self):
        rs = par(lambda i: freeze("e1", 3, 4 + i % 2, 0, key="fkey2"))
        t = tally(rs)
        self.assertEqual(set(t) - {(201, None), (409, "idempotency_key_reuse")}, set())
        self.assertGreaterEqual(t.get((201, None), 0), 1)
        self.assertGreaterEqual(t.get((409, "idempotency_key_reuse"), 0), 1)

    def test_req_21_s2_7_concurrent_equal_versions_released_once(self):
        spell = ["1.0", "1.0.0", "0!1.0", "1.0.0.0", "1", "1.0.0.0.0"]
        rs = par(lambda i: release("libz", spell[i % len(spell)], 0, eco="heron"))
        self.assertEqual(tally(rs), {(201, None): 1, (409, "already_released"): N - 1})
        for eco, spell in (("wren", ["1.0.0+a%d" % i for i in range(7)]), ("crane", ["1.0", "1.0-0", "1.00", "0:1.0", "1.0-00"])):
            rs = par(lambda i: release("libz", spell[i % len(spell)], 0, eco=eco))
            self.assertEqual(tally(rs), {(201, None): 1, (409, "already_released"): N - 1}, eco)

    def test_req_21_s2_32_s2_7_same_name_different_ecosystems_all_succeed(self):
        eco = ["plain", "wren", "heron", "crane"]
        v = {"plain": "1.0.0", "wren": "1.0.0", "heron": "1.0", "crane": "1.0"}
        rs = par(lambda i: release("libz", v[eco[i % 4]], 0, eco=eco[i % 4]), 4)
        self.assertEqual(tally(rs), {(201, None): 4})

    def test_req_21_s2_32_s2_7_yank_and_plan_race_is_consistent(self):
        for v in ("1.0.0", "1.1.0", "1.2.0"):
            release("libz", v, 0, eco="wren")
        scan("e1", [("wren", "libz", "1.0.0")], 0)
        advisory("A1", "libz", [rng(None, "1.1.0")], 50, 100, 0, eco="wren")

        def f(i):
            if i % 2:
                return yank("libz", "1.1.0", 1, eco="wren")
            return plan(1 + (i // 2), 2)
        rs = par(f, 20)
        for i, (s, b) in enumerate(rs):
            if i % 2:
                self.assertIn(s, (200, 409))
            else:
                self.assertIn(s, (201, 409))
        # after the race the yank has happened exactly once and later plans avoid 1.1.0
        s, b = plan(50, 2)
        self.assertEqual(s, 201)
        for u in b["plan"]["upgrades"]:
            self.assertNotEqual(u["version"], "1.1.0")

    def test_req_21_s2_32_s2_7_concurrent_scans_across_ecosystems_and_reads(self):
        for e in ("plain", "wren", "heron", "crane"):
            release("libz", "1.0.0" if e in ("plain", "wren") else "1.0", 0, eco=e)
            advisory("A-" + e, "libz", [rng(None, None)], 50, 1, 0, eco=e)

        def f(i):
            e = ("plain", "wren", "heron", "crane")[i % 4]
            v = "1.0.0" if e in ("plain", "wren") else "1.0"
            if i % 3 == 0:
                return exposures(q="?ecosystem=" + e)
            return scan("e%d" % (1 + i % 6), [(e, "libz", v)], 0)
        rs = par(f, 48)
        self.assertTrue(all(s == 200 for s, _ in rs), [r for r in rs if r[0] != 200][:2])
        self.assertEqual(call("GET", "/deployments/e1", None, OPS)[0], 200)
