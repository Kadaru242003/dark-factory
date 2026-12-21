from common import *


class Versions(Base):
    def test_req_32_s1_12_valid_versions(self):
        for v in ("0.0.0", "1.2.3", "0.10.0", "123456789.987654321.100000000", "10.0.0", "0.0.9"):
            with self.subTest(v):
                self.assertOk(release("libz", v, 0), 201)

    def test_req_32_s1_12_invalid_versions(self):
        bad = ["01.2.3", "1.02.3", "1.2.03", "1.2", "1", "1.2.3.4", "1234567890.0.0", "0.1234567890.0",
               "0.0.1234567890", "1.2.-3", "+1.2.3", "1.2.3-rc1", "1.2.3+b", "v1.2.3", "", " 1.2.3", "1.2.3 ",
               "1.2.x", "1..3", ".1.2", "1.2.", "１.2.3", "1.2.3\n", "1_0.0.0", "0x1.0.0", "1.2.3.", "00.0.0",
               "1.0.0e1"]
        for v in bad:
            with self.subTest(repr(v)):
                self.assertErr(release("libz", v, 0), 422, "validation_failed")
        for v in (123, None, 1.5, True, ["1.0.0"], {"a": 1}):
            with self.subTest(repr(v)):
                self.assertErr(call("POST", "/releases", {"package": "libz", "version": v, "day": 0}, FEED),
                               422, "validation_failed")

    def test_req_32_s1_12_invalid_version_in_scan_and_range(self):
        release("libz", "1.0.0")
        self.assertErr(scan("d1", [("libz", "1.0")], 0), 422, "validation_failed")
        self.assertErr(advisory("A1", "libz", [rng("1.0", None)]), 422, "validation_failed")
        self.assertErr(advisory("A1", "libz", [rng(None, "01.0.0")]), 422, "validation_failed")

    def _exposed(self, ranges, ver):
        reset()
        release("libz", ver, 0)
        scan("d1", [("libz", ver)], 0)
        self.assertOk(advisory("A1", "libz", ranges, 50, 1, 0), 201)
        s, b = exposures()
        return len(b["exposures"]) == 1

    def test_req_32_s1_13_range_membership_table(self):
        T = [
            # introduced, fixed, v, inside
            ("1.0.0", "1.2.0", "1.0.0", True),
            ("1.0.0", "1.2.0", "1.1.9", True),
            ("1.0.0", "1.2.0", "1.2.0", False),
            ("1.0.0", "1.2.0", "0.9.9", False),
            ("1.9.0", "1.10.0", "1.9.5", True),
            ("1.9.0", "1.10.0", "1.10.0", False),
            ("1.9.0", "1.10.0", "1.10.1", False),
            ("1.9.0", "1.10.0", "1.2.0", False),
            ("1.9.0", "1.10.0", "1.9.0", True),
            ("1.9.0", None, "1.10.0", True),
            ("1.9.0", None, "1.8.9", False),
            ("1.10.0", None, "1.9.9", False),
            (None, "1.10.0", "1.9.9", True),
            (None, "1.10.0", "1.10.0", False),
            (None, "1.10.0", "0.0.0", True),
            (None, "0.0.1", "0.0.0", True),
            (None, "2.0.0", "10.0.0", False),
            (None, "10.0.0", "9.0.0", True),
            (None, None, "5.5.5", True),
            ("0.0.0", None, "0.0.0", True),
            ("2.0.0", "10.0.0", "9.99.99", True),
            ("100.0.0", None, "99.0.0", False),
            ("100.0.0", None, "100.0.0", True),
        ]
        for i, f, v, inside in T:
            with self.subTest((i, f, v)):
                self.assertEqual(self._exposed([rng(i, f)], v), inside)

    def test_req_32_s1_13_multiple_ranges_union(self):
        rs = [rng("1.0.0", "1.1.0"), rng("2.0.0", "2.1.0")]
        for v, inside in (("1.0.5", True), ("1.5.0", False), ("2.0.5", True), ("2.1.0", False), ("0.5.0", False)):
            with self.subTest(v):
                self.assertEqual(self._exposed(rs, v), inside)

    def test_req_32_s1_13_range_ordering_rules(self):
        for i, f in (("1.2.0", "1.2.0"), ("1.2.0", "1.1.9"), ("1.10.0", "1.9.0"), ("2.0.0", "1.99.99")):
            with self.subTest((i, f)):
                self.assertErr(advisory("A1", "libz", [rng(i, f)]), 422, "validation_failed")
        for i, f in (("1.9.0", "1.10.0"), ("0.0.0", "0.0.1"), (None, None), ("5.0.0", None), (None, "0.0.0")):
            with self.subTest(("ok", i, f)):
                reset()
                self.assertOk(advisory("A1", "libz", [rng(i, f)]), 201)

    def test_req_32_s1_13_range_missing_keys_or_types(self):
        for r in ({"introduced": "1.0.0"}, {"fixed": "1.0.0"}, {}, {"introduced": 1, "fixed": None},
                  {"introduced": None, "fixed": 2}, "x", None, 5):
            with self.subTest(repr(r)):
                self.assertErr(call("POST", "/advisories", {"advisory_id": "A1", "package": "libz", "ranges": [r],
                               "severity": 1, "likelihood": 1, "day": 0}, FEED), 422, "validation_failed")

    def test_req_32_s1_14_package_names(self):
        ok = ["a", "0", "libz", "a-b", "9-9", "a" + "b" * 63, "0abc"]
        bad = ["", "-a", "A", "Libz", "a_b", "a.b", "a b", "a" * 65, "é", "a/b", "a--" + "b" * 62 + "_"]
        for n in ok:
            with self.subTest(n):
                self.assertOk(release(n, "1.0.0", 0), 201)
        for n in bad:
            with self.subTest(n):
                self.assertErr(release(n, "1.0.0", 0), 422, "validation_failed")

    def test_req_32_s1_14_advisory_ids(self):
        ok = ["A", "a_b.c:d-9", "9", "x" * 64, "A1"]
        bad = ["", "x" * 65, "a b", "a/b", "a@b", "é", "a\n"]
        for n in ok:
            with self.subTest(n):
                self.assertOk(advisory(n, "libz", [rng(None, None)]), 201)
        for n in bad:
            with self.subTest(repr(n)):
                self.assertErr(advisory(n, "libz", [rng(None, None)]), 422, "validation_failed")

    def test_req_32_s1_14_string_ordering_of_ids(self):
        w = world([{"deployment_id": x, "team_id": "t1", "criticality": 1, "windows": [0]}
                   for x in ("d10", "D1", "d1-a", "d_1", "d.1")])
        reset(w)
        release("libz", "1.0.0")
        for d in ("d1", "d10", "D1", "d1-a", "d_1", "d.1", "d2", "d3"):
            scan(d, [("libz", "1.0.0")])
        advisory("A10", "libz", [rng(None, None)])
        advisory("A2", "libz", [rng(None, None)])
        s, b = exposures(q="?limit=500")
        keys = [(e["deployment_id"], e["advisory_id"]) for e in b["exposures"]]
        self.assertEqual(keys, sorted(keys))
        self.assertEqual(len(keys), 16)
        self.assertEqual(keys[0], ("D1", "A10"))
        self.assertEqual(keys[1], ("D1", "A2"))
        self.assertEqual(keys[2][0], "d.1")

    def test_req_32_s1_12_version_ordering_via_plan(self):
        # 1.10.0 is newer than 1.9.0 and 1.2.0
        for v in ("1.2.0", "1.9.0", "1.10.0"):
            release("libz", v, 0)
        scan("d3", [("libz", "1.9.0")], 0)
        advisory("A1", "libz", [rng("1.0.0", "1.10.0")], 80, 10, 0)
        s, b = plan(0, 5)
        self.assertEqual(s, 201, b)
        ups = b["plan"]["upgrades"]
        self.assertEqual(ups, [{"deployment_id": "d3", "ecosystem": "plain", "package": "libz", "version": "1.10.0"}])

    def test_req_32_s1_12_no_upgrade_to_older_numerically(self):
        for v in ("1.10.0", "1.9.0", "1.2.0"):
            release("libz", v, 0)
        scan("d3", [("libz", "1.10.0")], 0)
        advisory("A1", "libz", [rng("1.10.0", "2.0.0")], 80, 10, 0)
        s, b = plan(0, 5)
        self.assertEqual(s, 201)
        self.assertEqual(b["plan"]["upgrades"], [])
