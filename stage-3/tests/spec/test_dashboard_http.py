import re
import urllib.request
from common import *


class DashboardHttp(Base):
    def fetch(self, headers=None):
        req = urllib.request.Request(BASE + "/dashboard", headers=headers or {})
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read().decode("utf-8", "replace")

    def test_req_21_s2_24_no_token_needed(self):
        for h in ({}, {"Authorization": "Bearer nope"}, {"Authorization": "Bearer " + T1}, {"Authorization": "Bearer " + OPS}):
            s, ct, body = self.fetch(h)
            self.assertEqual(s, 200)
            self.assertIn("text/html", ct.lower())
            self.assertIn("<", body)

    def test_req_21_s2_24_page_names_its_controls(self):
        s, ct, body = self.fetch()
        for tid in ("dashboard-token", "dashboard-open", "dashboard-refresh"):
            self.assertIn(tid, body)

    def test_req_21_s2_24_no_other_host_referenced(self):
        s, ct, body = self.fetch()
        self.assertFalse(re.search(r'(src|href|action|data|poster|srcset)\s*=\s*["\']?\s*(https?:)?//', body, re.I), "external reference")
        self.assertFalse(re.search(r'url\(\s*["\']?\s*(https?:)?//', body, re.I))
        self.assertFalse(re.search(r'@import\s+(url\()?["\']?\s*(https?:)?//', body, re.I))
        for m in re.finditer(r'(fetch|open|XMLHttpRequest|importScripts|WebSocket|EventSource|sendBeacon)\s*\(\s*["\']\s*(https?:)?//', body):
            self.fail("script contacts another host: " + m.group(0))
        for m in re.finditer(r'https?://([A-Za-z0-9.-]+)', body):
            # a namespace such as http://www.w3.org/2000/svg is not a request, but any other host is suspicious
            self.assertIn(m.group(1), ("www.w3.org",), "other host in the page: " + m.group(0))

    def test_req_21_s2_24_dashboard_does_not_leak_fleet_data(self):
        release("libz", "1.0.0", 0)
        scan("d1", [("libz", "1.0.0")], 0)
        advisory("SECRET-ADV-ID", "libz", [rng(None, None)], 50, 1, 0)
        s, ct, body = self.fetch()
        self.assertNotIn("SECRET-ADV-ID", body)
        self.assertNotIn(OPS, body)
        self.assertNotIn(T1, body)
        self.assertNotIn(FEED, body)
