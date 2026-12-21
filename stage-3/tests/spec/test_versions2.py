from common import *

N9 = "123456789"

VALID = {
    "plain": ["0.0.0", "1.2.3", "123456789.987654321.100000000", "10.0.0"],
    "wren": ["1.4.0", "1.4.0-rc.2", "1.4.0+exp.7", "1.4.0-rc.2+exp.7", "0.0.0-0", "1.0.0-a-b", "1.0.0-0a", "1.0.0--",
             "1.0.0+001", "1.0.0+0.01", "1.0.0-" + N9, "1.0.0-A.b.0.9-z", "1.0.0-rc.1+build.5.x-y", "123456789.0.0-1",
             "1.0.0-0", "1.0.0+-", "1.0.0-01a", "1.0.0-1.0.0.0"],
    "heron": ["2.0", "1.4.2", "1!0.3", "2.0rc1", "2.0.post3", "3.1.dev0", "0", "7", "0!1.0", "1.2.3.4.5", "1.0a0", "1.0b12",
              "1.0.dev123456789", "123456789!123456789.0.0.0.0", "1.0.post0", "0.0.0.0.0", "1.0rc0"],
    "crane": ["1.2", "1.2-3", "2:0.9~rc1-1", "1.10+dfsg.1", "0", "1", "0:1", "1.0-0", "1~", "1.0~~", "1.00", "1.0-00",
              "0000001", "123456789", "1.123456789", "1.0-123456789", "1a", "1.0.", "1+", "1.0-a", "1.0-~", "1.0-.", "9:1",
              "1.0-1.0", "1A.B"],
}
INVALID = {
    "plain": ["01.2.3", "1.02.3", "1.2.03", "1.2", "1", "1.2.3.4", "1234567890.0.0", "1.2.3-rc1", "1.2.3+b", "v1.2.3", "",
              " 1.2.3", "1.2.3 ", "1.2.x", "1..3", "1.2.", "1.2.3\n", "1.0.0-0"],
    "wren": ["1.4", "1", "1.4.0.0", "01.0.0", "1.4.0-", "1.4.0+", "1.4.0-rc..1", "1.4.0-rc.", "1.4.0-.rc", "1.4.0-rc_1",
             "1.4.0+a+b", "1.4.0-rc+", "1.4.0-01", "1.4.0-rc.01", "1.4.0-" + "1234567890", "1.4.0-rc.1234567890",
             "1.4.0-1.00", "v1.4.0", "1.4.0 ", " 1.4.0", "1.4.0-é", "1.4.0+bé", "", "1.4.0-rc 1", "1.4.0+a.",
             "1.4.0+.a", "1.4.0+a..b", "1.4.0-a+", "1.4.0#1", "1.4.0.-rc", "00.0.0", "1.00.0", "1.0.00", "-1.0.0"],
    "heron": ["", "1.0.0.0.0.0", "1.0rc", "1.0.rc1", "1.0.a1", "1.0post1", "1.0dev1", "1.0a1.post2", "1.0.post1.dev2",
              "01.0", "1.00", "1!", "!1.0", "1!2!3", "1.0+local", "v1.0", "1.0a01", "1.0A1", "1.", ".1", "1..0", "1.0-1",
              "1234567890!1.0", "01!1.0", "1.0.post", "1.0.dev", "1.0a", "1.0b-1", "1.0 ", " 1.0", "1.0.0.0.0.1",
              "1.0c1", "1.0.final", "1.0.post01", "1.0rc1.0", "1.0.dev1.0", "1.0.post1a", "1.0a1b2", "-1.0", "1.0.1234567890",
              "1.0.post1234567890", "1.0rc1234567890", "a1.0", "1,0", "1_0", "1.0.POST1", "1.0.Dev1", "1.0RC1"],
    "crane": ["", "a1", "~1", ".1", "-1", ":1.0", "1:2:3", "1.0-", "1.0 ", " 1.0", "1.0_1", "1.0-1-2", "01:1.0", "1234567890:1.0",
              "1.1234567890", "000000000001", "1.0-1234567890", "1.0-00000000001", "1:", "x:1.0", "1.0:1", "1.0!1", "1.0,1",
              "1.0é", "1.0\n", "1.0-é", "1.0-1_2", "-", "1:-1", "1.0-1.0-", "1.0 -1", "1.0--1"],
}
# 64 / 65 characters: the longest valid text of each ecosystem and one character more
L64 = {"wren": "1.0.0-" + "a" * 58, "heron": N9 + "!" + ".".join([N9] * 5) + "rc123",
       "crane": "1." + "a" * 62, "plain": None}
L65 = {"wren": "1.0.0-" + "a" * 59, "heron": N9 + "!" + ".".join([N9] * 5) + "rc1234",
       "crane": "1." + "a" * 63, "plain": None}

# Strictly ascending chains; each group is a list of spellings of one version.
CHAINS = {
    "plain": [["0.0.0"], ["0.0.9"], ["0.0.10"], ["0.0.100"], ["0.1.0"], ["0.9.0"], ["0.10.0"], ["1.0.0"], ["1.0.9"], ["1.0.10"],
              ["1.9.0"], ["1.10.0"], ["2.0.0"], ["9.9.9"], ["10.0.0"], ["99.0.0"], ["100.0.0"], ["123456789.0.0"]],
    "wren": [["0.9.0"], ["1.0.0-0a"], ["1.0.0-1a"], ["1.0.0-A"], ["1.0.0-B"], ["1.0.0-Z"], ["1.0.0-a"], ["1.0.0-a-b"], ["1.0.0-a0"],
             ["1.0.0-alpha"], ["1.0.0-alpha.beta"], ["1.0.0-alpha.1"], ["1.0.0-beta"], ["1.0.0-beta.2"], ["1.0.0-beta.11"],
             ["1.0.0-rc.1", "1.0.0-rc.1+build.1", "1.0.0-rc.1+z"], ["1.0.0-rc.1.1"], ["1.0.0-rc.2"], ["1.0.0-rc.10"],
             ["1.0.0-0"], ["1.0.0-1"], ["1.0.0-9"], ["1.0.0-10"], ["1.0.0-100"], ["1.0.0-123456789"],
             ["1.0.0", "1.0.0+a", "1.0.0+b.2", "1.0.0+001", "1.0.0+1"], ["1.0.1-0"], ["1.0.1"], ["1.9.0"], ["1.10.0"],
             ["2.0.0-rc.1"], ["2.0.0", "2.0.0+exp.7"], ["10.0.0-1"], ["10.0.0"]],
    "heron": [["0.9"], ["1.0.dev0", "1.0.0.dev0", "0!1.0.dev0"], ["1.0.dev1"], ["1.0.dev10"], ["1.0a0", "1.0.0a0"], ["1.0a1", "1.0.0.0a1"],
              ["1.0a2"], ["1.0a10"], ["1.0b0"], ["1.0b3"], ["1.0rc0"], ["1.0rc2"],
              ["1.0", "1.0.0", "1.0.0.0", "1.0.0.0.0", "0!1.0", "0!1.0.0"], ["1.0.post0", "1.0.0.post0"], ["1.0.post1"],
              ["1.0.post10"], ["1.0.0.1.dev0"], ["1.0.0.1"], ["1.0.1.dev0"], ["1.0.1"], ["1.0.1.post0"], ["1.1"], ["1.9"],
              ["1.10"], ["2.0", "2", "2.0.0"], ["10.0"], ["123456789.0"], ["1!0.0.dev0"], ["1!0.1"], ["1!1.0"],
              ["2!0", "2!0.0.0"], ["10!0"]],
    "crane": [["0.9", "00.9", "0:0.9", "0.9-0"], ["1.0~~"], ["1.0~"], ["1.0~rc1"], ["1.0~rc2"], ["1.0~rc10"],
              ["1.0", "1.0-0", "1.00", "0:1.0", "1.0-00", "00001.0000", "1.0-0"], ["1.0-1"], ["1.0-2"], ["1.0-9"], ["1.0-10"],
              ["1.0-a"], ["1.0-b"], ["1.0A"], ["1.0a"], ["1.0b"], ["1.0.0", "1.0."], ["1.0+"], ["1.0+dfsg"], ["1.0+dfsg2"],
              ["1.0+dfsg.1"], ["1.1"], ["1.01.1"], ["1.9"], ["1.10"], ["1.10+dfsg.1"], ["1.11"], ["2.0"], ["2.0.1"], ["10"],
              ["1:0.1"], ["1:0.1-1"], ["2:0.9~rc1-1"], ["2:0.9"], ["10:0"]],
}


def build_chain(eco, groups):
    """one reset, every group released once, an advisory per spelling for introduced and for fixed,
    then scan d3 at every spelling and read the open exposures"""
    reset()
    flat = []
    for gi, g in enumerate(groups):
        for sp in g:
            flat.append((gi, sp))
    for g in groups:
        assert release("libz", g[0], 0, eco=eco)[0] == 201, g
    for j, (gi, sp) in enumerate(flat):
        s, b = advisory("I%03d" % j, "libz", [rng(sp, None)], 10, 1, 0, eco=eco)
        assert s == 201, (sp, s, b)
        s, b = advisory("F%03d" % j, "libz", [rng(None, sp)], 10, 1, 0, eco=eco)
        assert s == 201, (sp, s, b)
    return flat


def check_chain(tc, eco, groups):
    flat = build_chain(eco, groups)
    for gi, g in enumerate(groups):
        for sp in g:
            s, b = scan("d3", [(eco, "libz", sp)], 0)
            tc.assertEqual(s, 200, (eco, sp, b))
            tc.assertEqual(b["deployment"]["packages"][0]["version"], sp)
            s, b = exposures(q="?limit=500")
            got = {e["advisory_id"] for e in b["exposures"]}
            want = {("I%03d" if gj <= gi else "F%03d") % j for j, (gj, _) in enumerate(flat)}
            tc.assertEqual(got, want, "%s running %r: wrong ranges: %s" % (eco, sp, sorted(got ^ want)))
            tc.assertEqual({e["version"] for e in b["exposures"]}, {sp})


class Validity(Base):
    def _valid(self, eco):
        for v in VALID[eco]:
            with self.subTest(eco=eco, v=v):
                reset()
                s, b = release("libz", v, 0, eco=eco)
                self.assertEqual(s, 201, (v, b))
                self.assertEqual(b["release"]["version"], v)
                self.assertOk(scan("d1", [(eco, "libz", v)], 0))
                self.assertOk(advisory("A1", "libz", [rng(v, None)], 10, 1, 0, eco=eco), 201)
                self.assertOk(advisory("A2", "libz", [rng(None, v)], 10, 1, 0, eco=eco), 201)

    def _invalid(self, eco):
        reset()
        release("good", "1.0.0" if eco == "plain" else {"wren": "1.0.0", "heron": "1.0", "crane": "1.0"}[eco], 0, eco=eco)
        for v in INVALID[eco]:
            with self.subTest(eco=eco, v=v):
                self.assertErr(release("libz", v, 0, eco=eco), 422, "validation_failed")
                self.assertErr(scan("d1", [(eco, "libz", v)], 0), 422, "validation_failed")
                self.assertErr(advisory("A1", "libz", [rng(v, None)], 10, 1, 0, eco=eco), 422, "validation_failed")
                self.assertErr(advisory("A1", "libz", [rng(None, v)], 10, 1, 0, eco=eco), 422, "validation_failed")
                self.assertErr(yank("libz", v, 0, eco=eco), 422, "validation_failed")
        # none of that stored anything
        self.assertEqual(summary()["day"], 0)
        self.assertEqual(call("GET", "/advisories/A1", None, OPS)[0], 404)
        self.assertEqual(call("GET", "/deployments/d1", None, OPS)[1]["deployment"]["packages"], [])

    # REQ-10 plain
    def test_req_21_s2_10_plain_valid(self):
        self._valid("plain")

    def test_req_21_s2_10_plain_invalid(self):
        self._invalid("plain")

    def test_req_21_s2_10_plain_order(self):
        check_chain(self, "plain", CHAINS["plain"])

    def test_req_21_s2_10_explicit_plain_same_as_default(self):
        self.assertOk(release("libz", "1.2.3", 0, eco="plain"), 201)
        self.assertOk(scan("d1", [("libz", "1.2.3")], 0))
        self.assertErr(release("libz", "1.2.3-rc1", 0, eco="plain"), 422, "validation_failed")
        self.assertErr(release("libz", "1.2.3-rc1", 0), 422, "validation_failed")

    # REQ-9 numbers
    def test_req_21_s2_9_number_limits_everywhere(self):
        for eco, good, bad in (
                ("plain", ["0.0.0", N9 + "." + N9 + "." + N9], ["0.0.0.0", "1234567890.0.0", "00.0.0", "0.00.0", "0.0.00", "-1.0.0", "+1.0.0", "0x1.0.0", "1e1.0.0", "1_0.0.0", "１.0.0"]),
                ("wren", ["0.0.0-0", "0.0.0-" + N9, "0.0.0-" + N9 + ".0"], ["0.0.0-00", "0.0.0-01", "0.0.0-1234567890", "0.0.0-0.01", "0.0.0-1.1234567890"]),
                ("heron", ["0!0", N9 + "!0", "0." + N9, "1.0a" + N9, "1.0.post0", "1.0.dev" + N9], ["00!0", "0!00", "1234567890!0", "0.1234567890", "1.0a00", "1.0a1234567890", "1.0.post01"]),
                ("crane", ["0:0", N9 + ":0", "0-0", "0." + N9, "000000001.0", "0-000000001"], ["00:0", "1234567890:0", "0.1234567890", "0-1234567890", "0.0000000001", "0:1.0-0000000001"]),
        ):
            for v in good:
                with self.subTest(eco=eco, good=v):
                    reset()
                    self.assertEqual(release("libz", v, 0, eco=eco)[0], 201, v)
            for v in bad:
                with self.subTest(eco=eco, bad=v):
                    reset()
                    self.assertErr(release("libz", v, 0, eco=eco), 422, "validation_failed")

    def test_req_21_s2_9_strings_compare_char_by_char(self):
        # wren alphanumeric pre-release identifiers compare as strings, not as numbers inside the text
        check_chain(self, "wren", [["1.0.0-a1"], ["1.0.0-a10"], ["1.0.0-a2"], ["1.0.0-a9"], ["1.0.0-b1"]])
        check_chain(self, "wren", [["1.0.0-1a"], ["1.0.0-9a"], ["1.0.0-a"]])

    # REQ-11 wren
    def test_req_21_s2_11_wren_valid(self):
        self._valid("wren")

    def test_req_21_s2_11_wren_invalid(self):
        self._invalid("wren")

    def test_req_21_s2_11_wren_numeric_identifier_must_be_a_number(self):
        for v in ("1.0.0-01", "1.0.0-00", "1.0.0-rc.01", "1.0.0-1234567890", "1.0.0-0.0.00"):
            reset()
            self.assertErr(release("libz", v, 0, eco="wren"), 422, "validation_failed")
        for v in ("1.0.0-0", "1.0.0-0a", "1.0.0-a01", "1.0.0-1-1", "1.0.0-01a", "1.0.0-rc.0a1", "1.0.0-0-0"):
            reset()
            self.assertOk(release("libz", v, 0, eco="wren"), 201)
        # build metadata identifiers have no such rule
        for v in ("1.0.0+01", "1.0.0+00", "1.0.0+1234567890", "1.0.0-rc.1+0.00.01"):
            reset()
            self.assertOk(release("libz", v, 0, eco="wren"), 201)

    # REQ-12 wren order
    def test_req_21_s2_12_wren_order(self):
        check_chain(self, "wren", CHAINS["wren"])

    def test_req_21_s2_12_wren_release_beats_pre_release_and_build_ignored(self):
        reset()
        self.assertOk(release("libz", "1.0.0+a", 0, eco="wren"), 201)
        self.assertErr(release("libz", "1.0.0+b", 0, eco="wren"), 409, "already_released")
        self.assertErr(release("libz", "1.0.0", 0, eco="wren"), 409, "already_released")
        self.assertOk(release("libz", "1.0.0-rc.1+a", 0, eco="wren"), 201)
        self.assertErr(release("libz", "1.0.0-rc.1+b", 0, eco="wren"), 409, "already_released")

    # REQ-13 heron
    def test_req_21_s2_13_heron_valid(self):
        self._valid("heron")

    def test_req_21_s2_13_heron_invalid(self):
        self._invalid("heron")

    # REQ-14 heron order
    def test_req_21_s2_14_heron_order(self):
        check_chain(self, "heron", CHAINS["heron"])

    def test_req_21_s2_14_heron_same_version_other_spelling_is_already_released(self):
        for a, b in (("1.0", "1.0.0"), ("1.0", "0!1.0.0.0.0"), ("2.0a1", "2.0.0a1"), ("1.0.post0", "1.0.0.post0"),
                     ("1.0.dev3", "1.0.0.0.dev3"), ("3", "3.0.0.0.0")):
            with self.subTest(a=a, b=b):
                reset()
                self.assertOk(release("libz", a, 0, eco="heron"), 201)
                self.assertErr(release("libz", b, 0, eco="heron"), 409, "already_released")
        for a, b in (("1.0", "1.0.0.1"), ("1.0", "1!1.0"), ("1.0rc1", "1.0")):
            with self.subTest(a=a, b=b):
                reset()
                self.assertOk(release("libz", a, 0, eco="heron"), 201)
                self.assertOk(release("libz", b, 0, eco="heron"), 201)

    # REQ-15 crane
    def test_req_21_s2_15_crane_valid(self):
        self._valid("crane")

    def test_req_21_s2_15_crane_invalid(self):
        self._invalid("crane")

    def test_req_21_s2_15_crane_missing_revision_is_zero(self):
        reset()
        self.assertOk(release("libz", "1.2", 0, eco="crane"), 201)
        for same in ("1.2-0", "1.2-00", "0:1.2", "0:1.2-000"):
            self.assertErr(release("libz", same, 0, eco="crane"), 409, "already_released")
        self.assertOk(release("libz", "1.2-1", 0, eco="crane"), 201)

    # REQ-16 crane order
    def test_req_21_s2_16_crane_order(self):
        check_chain(self, "crane", CHAINS["crane"])

    def test_req_21_s2_16_crane_tilde_letter_dot_plus_order(self):
        check_chain(self, "crane", [["1.0~~"], ["1.0~"], ["1.0"], ["1.0a"], ["1.0.0"], ["1.0+"]])
        check_chain(self, "crane", [["1.0~~a"], ["1.0~a"], ["1.0~z"], ["1.0"], ["1.0a"], ["1.0b"], ["1.0z"], ["1.0.0"], ["1.0+"]])
        check_chain(self, "crane", [["1-1"], ["1-1.1"], ["1-1+1"], ["1-1+1.1"], ["1-2"]])
        check_chain(self, "crane", [["1.9-1"], ["1.9-2"], ["1.10-0"], ["1.10-1"], ["2:1.0-0"]])

    # REQ-6 text validity everywhere, and the 64 character limit
    def test_req_21_s2_6_length_limit(self):
        for eco in ("wren", "heron", "crane"):
            with self.subTest(eco):
                self.assertEqual(len(L64[eco]), 64)
                self.assertEqual(len(L65[eco]), 65)
                reset()
                self.assertErr(release("libz", L65[eco], 0, eco=eco), 422, "validation_failed")
                self.assertErr(scan("d1", [(eco, "libz", L65[eco])], 0), 422, "validation_failed")
                self.assertErr(advisory("A1", "libz", [rng(L65[eco], None)], 10, 1, 0, eco=eco), 422, "validation_failed")
                self.assertErr(advisory("A1", "libz", [rng(None, L65[eco])], 10, 1, 0, eco=eco), 422, "validation_failed")
                self.assertErr(yank("libz", L65[eco], 0, eco=eco), 422, "validation_failed")
                s, b = release("libz", L64[eco], 0, eco=eco)
                self.assertEqual(s, 201, b)
                self.assertOk(scan("d1", [(eco, "libz", L64[eco])], 0))
                self.assertOk(advisory("A1", "libz", [rng(L64[eco], None)], 10, 1, 0, eco=eco), 201)
                self.assertOk(yank("libz", L64[eco], 0, eco=eco))

    def test_req_21_s2_6_bad_text_in_every_place_and_non_strings(self):
        for eco, bad in (("wren", "1.0"), ("heron", "1.0.rc1"), ("crane", "a1"), ("plain", "1.0")):
            with self.subTest(eco):
                reset()
                good = {"wren": "1.0.0", "heron": "1.0", "crane": "1.0", "plain": "1.0.0"}[eco]
                release("libz", good, 0, eco=eco)
                self.assertErr(scan("d1", [(eco, "libz", bad)], 0), 422, "validation_failed")
                self.assertErr(advisory("A1", "libz", [rng(bad, None)], 10, 1, 0, eco=eco), 422, "validation_failed")
                self.assertErr(advisory("A1", "libz", [rng(None, bad)], 10, 1, 0, eco=eco), 422, "validation_failed")
                self.assertErr(advisory("A1", "libz", [rng(good, bad)], 10, 1, 0, eco=eco), 422, "validation_failed")
                self.assertErr(yank("libz", bad, 0, eco=eco), 422, "validation_failed")
                for nonstr in (1, 1.5, True, None, ["1.0"], {"v": 1}):
                    self.assertErr(call("POST", "/releases", {"ecosystem": eco, "package": "libz", "version": nonstr, "day": 0},
                                        FEED), 422, "validation_failed")
                    self.assertErr(call("POST", "/yanks", {"ecosystem": eco, "package": "libz", "version": nonstr, "day": 0},
                                        FEED), 422, "validation_failed")

    def test_req_21_s2_6_a_range_bound_is_in_the_advisorys_ecosystem(self):
        # "1.0" is a crane/heron version but not plain/wren; "1.0.0-rc.1" is wren but not heron/crane/plain
        reset()
        self.assertOk(advisory("A1", "libz", [rng("1.0", "2.0")], 10, 1, 0, eco="heron"), 201)
        self.assertOk(advisory("A2", "libz", [rng("1.0", "2.0")], 10, 1, 0, eco="crane"), 201)
        self.assertErr(advisory("A3", "libz", [rng("1.0", "2.0")], 10, 1, 0, eco="wren"), 422, "validation_failed")
        self.assertErr(advisory("A4", "libz", [rng("1.0", "2.0")], 10, 1, 0), 422, "validation_failed")
        self.assertOk(advisory("A5", "libz", [rng("1.0.0-rc.1", "2.0.0")], 10, 1, 0, eco="wren"), 201)
        for e in ("plain", "heron"):
            self.assertErr(advisory("A6", "libz", [rng("1.0.0-rc.1", "2.0.0")], 10, 1, 0, eco=e), 422, "validation_failed")
        # a version valid in another ecosystem only, in a scan
        release("libz", "1.0.0", 0, eco="plain")
        self.assertErr(scan("d1", [("wren", "libz", "1.0")], 0), 422, "validation_failed")

    def test_req_21_s2_6_validation_precedes_existence(self):
        # bad text is 422 even though nothing is released
        self.assertErr(scan("d1", [("heron", "libz", "bad")], 0), 422, "validation_failed")
        self.assertErr(yank("libz", "bad", 0, eco="heron"), 422, "validation_failed")


class SameVersion(Base):
    # REQ-7
    def test_req_21_s2_7_range_bounds_must_be_ordered_by_ecosystem_order(self):
        for eco, a, b in (("heron", "1.0", "1.0.0"), ("heron", "1.0", "0!1.0.0"), ("wren", "1.0.0+a", "1.0.0+b"),
                          ("crane", "1.0", "1.00"), ("crane", "1.0", "0:1.0-0"), ("heron", "1.1", "1.0.9"),
                          ("wren", "1.0.0", "1.0.0-rc.1"), ("crane", "1.0a", "1.0"), ("crane", "1.0", "1.0~rc1"),
                          ("heron", "1.0", "1.0rc1"), ("heron", "1.0.post1", "1.0"), ("plain", "1.0.0", "1.0.0"),
                          ("plain", "2.0.0", "1.9.0")):
            with self.subTest(eco=eco, a=a, b=b):
                reset()
                self.assertErr(advisory("A1", "libz", [rng(a, b)], 10, 1, 0, eco=eco), 422, "validation_failed")
        for eco, a, b in (("heron", "1.0.dev0", "1.0"), ("wren", "1.0.0-rc.1", "1.0.0"), ("crane", "1.0~rc1", "1.0"),
                          ("crane", "1.0", "1.0-1"), ("heron", "1.0", "1.0.post0"), ("wren", "1.0.0-9", "1.0.0-10"),
                          ("crane", "1.9", "1.10")):
            with self.subTest(eco=eco, a=a, b=b):
                reset()
                self.assertOk(advisory("A1", "libz", [rng(a, b)], 10, 1, 0, eco=eco), 201)

    def test_req_21_s2_7_already_released_by_version_not_text(self):
        for eco, a, b in (("heron", "1.0", "1.0.0"), ("wren", "1.0.0-rc.1+x", "1.0.0-rc.1+y"), ("crane", "1.0", "1.00"),
                          ("crane", "1.0-0", "1.0"), ("heron", "0!3", "3.0")):
            with self.subTest(eco=eco, a=a, b=b):
                reset()
                self.assertOk(release("libz", a, 0, eco=eco), 201)
                self.assertErr(release("libz", b, 0, eco=eco), 409, "already_released")
                self.assertErr(release("libz", a, 0, eco=eco), 409, "already_released")
                # another ecosystem or package is unaffected
                self.assertOk(release("libz", "1.0.0", 0, eco="plain" if eco != "plain" else "wren"), 201)
                self.assertOk(release("other", b, 0, eco=eco), 201)

    def test_req_21_s2_7_scan_accepts_other_spelling_of_a_released_version(self):
        for eco, rel, scn in (("heron", "1.0", "1.0.0"), ("heron", "2.0", "0!2.0.0.0"), ("wren", "1.0.0", "1.0.0+x"),
                              ("wren", "1.0.0-rc.1+a", "1.0.0-rc.1"), ("crane", "1.0", "1.0-0"), ("crane", "1.0", "0:1.00")):
            with self.subTest(eco=eco, rel=rel, scn=scn):
                reset()
                release("libz", rel, 0, eco=eco)
                s, b = scan("d1", [(eco, "libz", scn)], 0)
                self.assertEqual(s, 200, b)
                self.assertEqual(b["deployment"]["packages"][0]["version"], scn)
        # a version that was never released in any spelling is unknown
        reset()
        release("libz", "1.0", 0, eco="heron")
        self.assertErr(scan("d1", [("heron", "libz", "1.0.1")], 0), 409, "unknown_release")
        self.assertErr(scan("d1", [("heron", "libz", "1.0rc1")], 0), 409, "unknown_release")
        self.assertErr(scan("d1", [("heron", "libz", "1!1.0")], 0), 409, "unknown_release")
        reset()
        release("libz", "1.0.0", 0, eco="wren")
        self.assertErr(scan("d1", [("wren", "libz", "1.0.0-rc.1")], 0), 409, "unknown_release")
        reset()
        release("libz", "1.0", 0, eco="crane")
        self.assertErr(scan("d1", [("crane", "libz", "1.0.0")], 0), 409, "unknown_release")
        self.assertErr(scan("d1", [("crane", "libz", "1.0-1")], 0), 409, "unknown_release")

    def test_req_21_s2_7_yank_finds_release_by_version(self):
        for eco, rel, ynk in (("heron", "1.0", "1.0.0"), ("wren", "1.0.0+a", "1.0.0+b"), ("crane", "1.0", "1.0-00")):
            with self.subTest(eco=eco):
                reset()
                release("libz", rel, 0, eco=eco)
                s, b = yank("libz", ynk, 1, eco=eco)
                self.assertEqual((s, b["yank"]["version"]), (200, rel))
                self.assertErr(yank("libz", rel, 1, eco=eco), 409, "already_yanked")
                self.assertErr(yank("libz", ynk, 1, eco=eco), 409, "already_yanked")

    def test_req_21_s2_7_equal_spelling_in_range_membership_and_upgrade_target(self):
        # running "1.0.0" (heron) == released "1.0", so the exposure is inside [1.0, 2.0); the fix must be newer
        release("libz", "1.0", 0, eco="heron"); release("libz", "2.0", 0, eco="heron"); release("libz", "1.5", 0, eco="heron")
        scan("d3", [("heron", "libz", "1.0.0.0")], 0)
        advisory("A1", "libz", [rng("1.0.0", "2")], 50, 100, 0, eco="heron")
        s, b = exposures()
        self.assertEqual(len(b["exposures"]), 1)
        s, b = plan(1, 5)
        self.assertEqual(b["plan"]["upgrades"], [{"deployment_id": "d3", "ecosystem": "heron", "package": "libz", "version": "2.0"}])
        # an upgrade is never to the version already running, however it is written
        reset()
        release("libz", "1.0", 0, eco="heron")
        scan("d3", [("heron", "libz", "1.0.0")], 0)
        advisory("A1", "libz", [rng(None, None)], 50, 100, 0, eco="heron")
        self.assertEqual(plan(1, 5)[1]["plan"]["upgrades"], [])

    def test_req_21_s2_7_wren_pre_release_upgrade_ordering(self):
        for v in ("1.0.0-rc.1", "1.0.0-rc.2", "1.0.0-rc.10", "1.0.0", "1.0.1-0"):
            release("libz", v, 0, eco="wren")
        scan("d3", [("wren", "libz", "1.0.0-rc.2")], 0)
        advisory("A1", "libz", [rng(None, "1.0.0")], 50, 100, 0, eco="wren")
        s, b = plan(1, 5)
        # rc.10 is newer than rc.2 but still inside the range; only 1.0.0 and 1.0.1-0 close it
        ups = b["plan"]["upgrades"]
        self.assertEqual(len(ups), 1)
        self.assertIn(ups[0]["version"], ("1.0.0", "1.0.1-0"))
