import json, os, re, unittest, urllib.error, urllib.request, uuid
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

BASE = os.environ.get("BASE_URL", "http://127.0.0.1:8080").rstrip("/")
FEED, SCAN, OPS = "feed-tok", "scan-tok", "ops-tok"
T1, T2 = "t1-tok", "t2-tok"
ECOS = ["plain", "wren", "heron", "crane"]


def api(method, path, body=None, token=None, key=True):
    h = {}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    if token:
        h["Authorization"] = "Bearer " + token
    if method == "POST" and key and not path.startswith("/_test"):
        h["Idempotency-Key"] = uuid.uuid4().hex
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            st, txt = r.status, r.read()
    except urllib.error.HTTPError as e:
        st, txt = e.code, e.read()
    return st, (json.loads(txt) if txt else None)


def reset(extra=()):
    deps = [{"deployment_id": "d1", "team_id": "t1", "criticality": 5, "windows": list(range(7))},
            {"deployment_id": "d2", "team_id": "t2", "criticality": 2, "windows": list(range(7))}] + list(extra)
    w = {"teams": [{"team_id": "t1", "token": T1}, {"team_id": "t2", "token": T2}], "deployments": deps,
         "feed_token": FEED, "scanner_token": SCAN, "ops_token": OPS}
    assert api("POST", "/_test/reset", w)[0] == 204


def rel(eco, pkg, ver, day=0):
    assert api("POST", "/releases", {"ecosystem": eco, "package": pkg, "version": ver, "day": day}, FEED)[0] == 201


def adv(aid, eco, pkg, rngs, sev, day=0):
    s, b = api("POST", "/advisories", {"advisory_id": aid, "ecosystem": eco, "package": pkg, "ranges": rngs,
                                       "severity": sev, "likelihood": 100, "day": day}, FEED)
    assert s == 201, (s, b)


def scan(dep, ents, day=0):
    s, b = api("POST", "/deployments/%s/scans" % dep, {"day": day, "packages": [
        {"ecosystem": e, "package": p, "version": v} for e, p, v in ents]}, SCAN)
    assert s == 200, (s, b)


def seed_mixed():
    reset()
    rel("plain", "libz", "1.0.0"); rel("plain", "libz", "1.1.0")
    rel("heron", "libz", "1.0"); rel("heron", "libz", "2.0")
    rel("crane", "lib2", "1.0"); rel("crane", "lib2", "1.1")
    rel("wren", "w", "1.0.0"); rel("wren", "w", "1.1.0")
    scan("d1", [("plain", "libz", "1.0.0"), ("heron", "libz", "1.0.0"), ("crane", "lib2", "1.0"), ("wren", "w", "1.0.0")])
    scan("d2", [("plain", "libz", "1.0.0"), ("wren", "w", "1.0.0")])
    adv("P1", "plain", "libz", [{"introduced": None, "fixed": "1.1.0"}], 100)
    adv("H1", "heron", "libz", [{"introduced": "1.0", "fixed": "2.0"}], 50)
    adv("C1", "crane", "lib2", [{"introduced": None, "fixed": "1.1"}], 95)
    adv("W1", "wren", "w", [{"introduced": None, "fixed": "1.1.0"}], 10)
    assert api("POST", "/advisories/P1/exploited", {"day": 1}, FEED)[0] == 200
    assert api("POST", "/plans", {"day": 9, "slots": 0}, OPS)[0] == 201


class Dash(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def setUp(self):
        self.ctx = self.browser.new_context()
        self.page = self.ctx.new_page()
        self.requests = []
        self.page.on("request", lambda r: self.requests.append(r.url))

    def tearDown(self):
        self.ctx.close()

    # helpers
    def t(self, tid):
        return self.page.locator('[data-testid="%s"]' % tid)

    def goto(self):
        self.page.goto(BASE + "/dashboard")
        self.page.wait_for_load_state("load")

    def open(self, token=OPS):
        self.t("dashboard-token").fill(token)
        self.t("dashboard-open").click()

    def wait_shown(self):
        self.t("summary-day").wait_for(state="visible", timeout=8000)

    def visible_with_prefix(self, prefix):
        loc = self.page.locator('[data-testid^="%s"]' % prefix)
        return [loc.nth(i).get_attribute("data-testid") for i in range(loc.count()) if loc.nth(i).is_visible()]

    def displayed_with_prefix(self, prefix):
        """elements the browser would render (not display:none / hidden, nor inside such an ancestor), even when empty"""
        return self.page.evaluate(
            "(p) => [...document.querySelectorAll('[data-testid^=\"' + p + '\"]')]"
            ".filter(e => e.checkVisibility({checkOpacity: true, checkVisibilityCSS: true}))"
            ".map(e => e.getAttribute('data-testid'))", prefix)

    def assert_no_fleet(self, msg=""):
        self.assertEqual(self.visible_with_prefix("summary-"), [], msg)
        self.assertEqual(self.visible_with_prefix("exposure-"), [], msg)
        # an empty panel counts: nothing of the fleet is rendered, not even the containers or empty cells
        self.assertEqual(self.displayed_with_prefix("summary-"), [], msg)
        self.assertEqual(self.displayed_with_prefix("exposure-"), [], msg)

    def text(self, tid):
        return self.t(tid).first.text_content().strip()

    def rows(self):
        kids = self.t("exposures").locator(":scope > *")
        return [kids.nth(i).get_attribute("data-testid") for i in range(kids.count())]

    # REQ-24
    def test_req_21_s2_24_served_without_token_and_loads_nothing_elsewhere(self):
        seed_mixed()
        st, body = None, None
        with urllib.request.urlopen(BASE + "/dashboard", timeout=10) as r:
            st = r.status
            ctype = r.headers.get("Content-Type", "")
            body = r.read().decode("utf-8", "replace")
        self.assertEqual(st, 200)
        self.assertIn("text/html", ctype)
        self.goto()
        self.t("dashboard-token").wait_for(state="visible")
        self.open()
        self.wait_shown()
        host = urlparse(BASE).netloc
        for u in self.requests:
            p = urlparse(u)
            self.assertTrue(p.scheme in ("data", "blob", "about") or p.netloc == host, "request to another host: " + u)
        self.assertTrue(self.requests)

    def test_req_21_s2_24_dashboard_is_public_and_a_token_in_the_url_is_not_needed(self):
        for hdr in ({}, {"Authorization": "Bearer nope"}, {"Authorization": "Bearer " + T1}):
            req = urllib.request.Request(BASE + "/dashboard", headers=hdr)
            with urllib.request.urlopen(req, timeout=10) as r:
                self.assertEqual(r.status, 200)
                self.assertIn(b"dashboard-open", r.read())

    # REQ-25
    def test_req_21_s2_25_controls_exist_and_error_hidden_at_first(self):
        seed_mixed()
        self.goto()
        for tid in ("dashboard-token", "dashboard-open", "dashboard-refresh"):
            self.assertEqual(self.t(tid).count(), 1, tid)
        self.assertEqual(self.t("dashboard-token").first.evaluate("e => e.tagName"), "INPUT")
        self.assertEqual(self.t("dashboard-open").first.evaluate("e => e.tagName"), "BUTTON")
        self.assertEqual(self.t("dashboard-refresh").first.evaluate("e => e.tagName"), "BUTTON")
        self.assertFalse(self.t("dashboard-error").count() and self.t("dashboard-error").first.is_visible())

    def test_req_21_s2_25_wrong_token_shows_error_and_no_fleet(self):
        seed_mixed()
        for tok in ("wrong", T1, FEED, SCAN, "", OPS + "x", OPS.upper()):
            with self.subTest(tok):
                self.goto()
                self.open(tok)
                self.t("dashboard-error").wait_for(state="visible", timeout=8000)
                self.assertTrue(self.text("dashboard-error"))
                self.assert_no_fleet("bad token %r" % tok)

    def test_req_21_s2_25_ops_token_shows_fleet_and_no_error(self):
        seed_mixed()
        self.goto()
        self.open()
        self.wait_shown()
        self.assertFalse(self.t("dashboard-error").count() and self.t("dashboard-error").first.is_visible())

    def test_req_21_s2_25_error_clears_after_a_good_token_and_fleet_clears_after_a_bad_one(self):
        seed_mixed()
        self.goto()
        self.open("bad")
        self.t("dashboard-error").wait_for(state="visible", timeout=8000)
        self.open(OPS)
        self.wait_shown()
        self.assertFalse(self.t("dashboard-error").count() and self.t("dashboard-error").first.is_visible())
        self.open("bad again")
        self.t("dashboard-error").wait_for(state="visible", timeout=8000)
        self.assert_no_fleet("after a good open and a bad one")

    def test_req_21_s2_25_refresh_reads_again_keeping_token_and_filter(self):
        seed_mixed()
        self.goto()
        self.open()
        self.wait_shown()
        self.t("exposures-ecosystem").select_option("wren")
        self.page.wait_for_function(
            "() => [...document.querySelectorAll('[data-testid^=\"exposure-\"][data-testid$=\"-package\"]')]"
            ".every(e => e.textContent.trim().startsWith('wren '))")
        before = self.rows()
        self.assertTrue(before)
        # something changes behind the page's back
        adv("W2", "wren", "w", [{"introduced": None, "fixed": "1.1.0"}], 20, 9)
        self.t("dashboard-refresh").click()
        self.page.wait_for_function("(n) => document.querySelectorAll('[data-testid=\"exposures\"] > *').length > n", arg=len(before),
                                    timeout=8000)
        after = self.rows()
        self.assertEqual(len(after), len(before) + 2)
        self.assertEqual(self.t("exposures-ecosystem").first.input_value(), "wren")
        for tid in after:
            self.assertTrue(self.text(tid + "-package").startswith("wren "), tid)
        self.assertEqual(self.t("dashboard-token").first.input_value(), OPS)
        self.assertEqual(self.text("summary-open-exposures"), str(api("GET", "/summary", None, OPS)[1]["open_exposures"]))

    def test_req_21_s2_25_refresh_after_token_rotation_is_an_error(self):
        seed_mixed()
        self.goto()
        self.open()
        self.wait_shown()
        s, b = api("POST", "/_test/reset", {"teams": [{"team_id": "t1", "token": T1}], "deployments": [
            {"deployment_id": "d1", "team_id": "t1", "criticality": 1, "windows": [0]}],
            "feed_token": FEED, "scanner_token": SCAN, "ops_token": "ops-2"})
        self.assertEqual(s, 204)
        self.t("dashboard-refresh").click()
        self.t("dashboard-error").wait_for(state="visible", timeout=8000)
        self.assert_no_fleet("refresh with a rotated token")

    # REQ-26
    def test_req_21_s2_26_summary_fields_match_the_api(self):
        seed_mixed()
        want = api("GET", "/summary", None, OPS)[1]
        self.assertGreater(want["risk"], 9999)                       # a number with thousands to format
        self.goto()
        self.open()
        self.wait_shown()
        for key, tid in (("day", "summary-day"), ("open_exposures", "summary-open-exposures"), ("overdue", "summary-overdue"),
                         ("exploited_open", "summary-exploited-open"), ("risk", "summary-risk")):
            txt = self.text(tid)
            self.assertRegex(txt, r"^(0|[1-9][0-9]*)$", tid)
            self.assertEqual(int(txt), want[key], tid)
            self.assertTrue(self.t(tid).first.is_visible())

    def test_req_21_s2_26_zero_values_and_empty_fleet(self):
        reset()
        self.goto()
        self.open()
        self.wait_shown()
        for tid in ("summary-day", "summary-open-exposures", "summary-overdue", "summary-exploited-open", "summary-risk"):
            self.assertEqual(self.text(tid), "0", tid)
        self.assertEqual(self.rows(), [])

    # REQ-27
    def test_req_21_s2_27_ecosystem_select_options_and_filtering(self):
        seed_mixed()
        self.goto()
        self.open()
        self.wait_shown()
        sel = self.t("exposures-ecosystem")
        self.assertEqual(sel.first.evaluate("e => e.tagName"), "SELECT")
        vals = sel.first.evaluate("e => [...e.options].map(o => o.value)")
        self.assertEqual(len(vals), 5)
        self.assertEqual(sorted(vals), sorted([""] + ECOS))
        self.assertEqual(sel.first.input_value(), "")
        allrows = self.rows()
        self.assertEqual(len(allrows), 6)       # d1: 4 exposures, d2: 2
        for eco in ECOS:
            sel.select_option(eco)
            want = [x for x in api("GET", "/exposures?ecosystem=" + eco, None, OPS)[1]["exposures"]]
            ids = ["exposure-%s/%s" % (x["deployment_id"], x["advisory_id"]) for x in want]
            self.page.wait_for_function(
                "(ids) => JSON.stringify([...document.querySelectorAll('[data-testid=\"exposures\"] > *')]"
                ".map(e => e.getAttribute('data-testid'))) === JSON.stringify(ids)", arg=ids, timeout=8000)
            self.assertEqual(self.rows(), ids, eco)
        sel.select_option("")
        self.page.wait_for_function("(n) => document.querySelectorAll('[data-testid=\"exposures\"] > *').length === n",
                                    arg=len(allrows), timeout=8000)
        self.assertEqual(self.rows(), allrows)

    # REQ-28
    def test_req_21_s2_28_first_fifty_rows_in_api_order(self):
        reset()
        rel("wren", "w", "1.0.0"); rel("wren", "w", "2.0.0")
        rel("heron", "h", "1.0"); rel("heron", "h", "2.0")
        scan("d1", [("wren", "w", "1.0.0"), ("heron", "h", "1.0")])
        scan("d2", [("wren", "w", "1.0.0")])
        for i in range(40):
            adv("W%03d" % i, "wren", "w", [{"introduced": None, "fixed": "2.0.0"}], 50)
        for i in range(30):
            adv("H%03d" % i, "heron", "h", [{"introduced": None, "fixed": "2.0"}], 50)
        s, b = api("GET", "/exposures?limit=500", None, OPS)
        allx = b["exposures"]
        self.assertEqual(len(allx), 110)
        self.goto()
        self.open()
        self.wait_shown()
        self.assertEqual(self.rows(), ["exposure-%s/%s" % (x["deployment_id"], x["advisory_id"]) for x in allx[:50]])
        self.t("exposures-ecosystem").select_option("heron")
        hx = api("GET", "/exposures?limit=500&ecosystem=heron", None, OPS)[1]["exposures"]
        self.assertEqual(len(hx), 30)
        self.page.wait_for_function("(n) => document.querySelectorAll('[data-testid=\"exposures\"] > *').length === n",
                                    arg=30, timeout=8000)
        self.assertEqual(self.rows(), ["exposure-%s/%s" % (x["deployment_id"], x["advisory_id"]) for x in hx])
        self.t("exposures-ecosystem").select_option("wren")
        wx = api("GET", "/exposures?limit=500&ecosystem=wren", None, OPS)[1]["exposures"]
        self.assertEqual(len(wx), 80)
        self.page.wait_for_function("(n) => document.querySelectorAll('[data-testid=\"exposures\"] > *').length === n",
                                    arg=50, timeout=8000)
        self.assertEqual(self.rows(), ["exposure-%s/%s" % (x["deployment_id"], x["advisory_id"]) for x in wx[:50]])

    def test_req_21_s2_28_exactly_fifty_and_fifty_one(self):
        reset()
        rel("wren", "w", "1.0.0"); rel("wren", "w", "2.0.0")
        scan("d1", [("wren", "w", "1.0.0")])
        for i in range(50):
            adv("W%03d" % i, "wren", "w", [{"introduced": None, "fixed": "2.0.0"}], 50)
        self.goto(); self.open(); self.wait_shown()
        self.assertEqual(len(self.rows()), 50)
        adv("W050", "wren", "w", [{"introduced": None, "fixed": "2.0.0"}], 50)
        self.t("dashboard-refresh").click()
        self.page.wait_for_timeout(800)
        rows = self.rows()
        self.assertEqual(len(rows), 50)
        self.assertEqual(rows[-1], "exposure-d1/W049")

    # REQ-29
    def test_req_21_s2_29_row_cells(self):
        seed_mixed()
        xs = api("GET", "/exposures?limit=500", None, OPS)[1]["exposures"]
        self.goto(); self.open(); self.wait_shown()
        self.assertEqual(len(self.rows()), len(xs))
        states = set()
        for x in xs:
            base = "exposure-%s/%s" % (x["deployment_id"], x["advisory_id"])
            self.assertEqual(self.t(base).count(), 1, base)
            self.assertEqual(self.text(base + "-package"), "%s %s" % (x["ecosystem"], x["package"]))
            self.assertEqual(self.text(base + "-version"), x["version"])
            due = self.text(base + "-due")
            self.assertRegex(due, r"^(0|[1-9][0-9]*)$")
            self.assertEqual(int(due), x["fix_by"])
            st = "exploited" if x["exploited"] else "overdue" if x["overdue"] else "open"
            self.assertEqual(self.text(base + "-state"), st, base)
            states.add(st)
            for suf in ("-package", "-version", "-due", "-state"):
                self.assertTrue(self.page.locator('[data-testid="%s"] [data-testid="%s"]' % (base, base + suf)).count() == 1
                                or self.t(base + suf).count() == 1)
        self.assertEqual(states, {"exploited", "overdue", "open"})

    def test_req_21_s2_29_version_text_as_the_scan_wrote_it(self):
        seed_mixed()
        self.goto(); self.open(); self.wait_shown()
        self.assertEqual(self.text("exposure-d1/H1-version"), "1.0.0")      # released as 1.0
        self.assertEqual(self.text("exposure-d1/H1-package"), "heron libz")
        self.assertEqual(self.text("exposure-d1/P1-state"), "exploited")     # exploited wins over overdue
        self.assertEqual(self.text("exposure-d1/C1-state"), "overdue")
        self.assertEqual(self.text("exposure-d1/H1-state"), "open")
        self.assertEqual(self.text("exposure-d1/P1-due"), "7")
        self.assertEqual(self.text("exposure-d1/H1-due"), "90")
        self.assertEqual(self.text("exposure-d1/W1-due"), "180")

    def test_req_21_s2_29_ids_with_special_characters(self):
        reset([{"deployment_id": "dep:1.a_b-C", "team_id": "t1", "criticality": 1, "windows": [0]}])
        rel("crane", "lib", "1.0"); rel("crane", "lib", "2.0")
        scan("dep:1.a_b-C", [("crane", "lib", "1.0")])
        adv("A.1:x_y-Z", "crane", "lib", [{"introduced": None, "fixed": "2.0"}], 50)
        self.goto(); self.open(); self.wait_shown()
        self.assertEqual(self.rows(), ["exposure-dep:1.a_b-C/A.1:x_y-Z"])
        self.assertEqual(self.text("exposure-dep:1.a_b-C/A.1:x_y-Z-package"), "crane lib")

    # REQ-30
    def test_req_21_s2_30_nothing_visible_before_open(self):
        seed_mixed()
        self.goto()
        self.t("dashboard-token").wait_for(state="visible")
        self.page.wait_for_timeout(500)
        self.assert_no_fleet("on load")
        self.t("dashboard-token").fill(OPS)           # typing a token is not opening
        self.page.wait_for_timeout(300)
        self.assert_no_fleet("after typing a token")

    def test_req_21_s2_30_the_check_sees_the_panel_once_opened(self):
        seed_mixed()
        self.goto()
        self.open()
        self.wait_shown()
        self.assertEqual(len(self.displayed_with_prefix("summary-")), 5)
        self.assertTrue(self.t("exposures").first.evaluate("e => e.checkVisibility({checkOpacity: true, checkVisibilityCSS: true})"))

    def test_req_21_s2_30_refresh_before_open_shows_nothing(self):
        # the spec: before dashboard-open succeeds, no summary-* or exposure-* element is visible
        seed_mixed()
        self.goto()
        self.t("dashboard-token").fill(OPS)
        self.t("dashboard-refresh").click()
        self.page.wait_for_timeout(800)
        self.assert_no_fleet("after refresh before open")
