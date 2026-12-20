"""Headless check of stage-2/dashboard.py against a fake fleet API.
Run inside df-harness-runner with the repo mounted at /repo."""
import json, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
sys.path.insert(0, "/repo/stage-2")
import dashboard
from playwright.sync_api import sync_playwright

ECO = ["plain", "wren", "heron", "crane"]
EXPS = [{"deployment_id": "d%03d" % i, "advisory_id": "A/%d" % i, "ecosystem": ECO[i % 4],
         "package": "libz", "version": "1.%d" % i, "opened_day": 0, "fix_by": 7 + i,
         "exploited": i % 5 == 0, "overdue": i % 3 == 0} for i in range(80)]
MODE = {"slow": 0, "empty": False}

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/dashboard":
            return self.send(200, dashboard.render_dashboard(), "text/html; charset=utf-8")
        if self.headers.get("Authorization") != "Bearer ops":
            return self.send(403, b'{"error":"forbidden"}', "application/json")
        if u.path == "/summary":
            return self.send(200, json.dumps({"day": 41, "open_exposures": 80, "overdue": 27,
                "exploited_open": 16, "risk": 187400}).encode(), "application/json")
        q = parse_qs(u.query)
        rows = [e for e in EXPS if not q.get("ecosystem") or e["ecosystem"] == q["ecosystem"][0]]
        if MODE["empty"]: rows = []
        rows = rows[: int(q.get("limit", ["100"])[0])]
        return self.send(200, json.dumps({"exposures": rows, "has_more": False}).encode(), "application/json")
    def send(self, code, body, ct):
        self.send_response(code); self.send_header("Content-Type", ct)
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

srv = ThreadingHTTPServer(("127.0.0.1", 8765), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = "http://127.0.0.1:8765/dashboard"
T = lambda p, s: p.locator('[data-testid="%s"]' % s)
out = "/repo/evidence/stage-2/ui/"
fails = []
def check(c, m):
    if not c: fails.append(m); print("FAIL", m)

with sync_playwright() as pw:
    b = pw.chromium.launch()
    for name, w, h in (("desktop", 1280, 800), ("phone", 390, 800)):
        p = b.new_page(viewport={"width": w, "height": h})
        reqs = []; p.on("request", lambda r: reqs.append(r.url))
        p.goto(URL)
        check(p.locator('[data-testid^="summary-"]:visible, [data-testid^="exposure-"]:visible').count() == 0, name + " fleet hidden before open")
        check(not T(p, "dashboard-error").is_visible(), name + " error hidden initially")
        p.screenshot(path=out + name + "-before-open.png", full_page=True)
        T(p, "dashboard-token").fill("wrong"); T(p, "dashboard-open").click()
        T(p, "dashboard-error").wait_for()
        check(p.locator('[data-testid^="summary-"]:visible, [data-testid^="exposure-"]:visible').count() == 0, name + " no fleet on bad token")
        p.screenshot(path=out + name + "-error.png", full_page=True)
        T(p, "dashboard-token").fill("ops"); T(p, "dashboard-open").click()
        T(p, "summary-day").wait_for()
        check(T(p, "summary-risk").inner_text() == "187400", name + " risk")
        check(not T(p, "dashboard-error").is_visible(), name + " error cleared")
        rows = T(p, "exposures").locator(":scope > *")
        check(rows.count() == 50, name + " 50 rows, got %d" % rows.count())
        check(T(p, "exposure-d000/A/0-package").inner_text() == "plain libz", name + " package text")
        check(T(p, "exposure-d000/A/0-state").inner_text() == "exploited", name + " state exploited")
        check(T(p, "exposure-d003/A/3-state").inner_text() == "overdue", name + " state overdue")
        check(T(p, "exposure-d001/A/1-state").inner_text() == "open", name + " state open")
        check(T(p, "exposure-d001/A/1-due").inner_text() == "8", name + " due")
        p.screenshot(path=out + name + "-many-rows.png", full_page=True)
        check(p.evaluate("document.documentElement.scrollWidth <= innerWidth"), name + " no horizontal overflow")
        T(p, "exposures-ecosystem").select_option("heron")
        p.wait_for_function("document.querySelectorAll('[data-testid=exposures] > *').length==20")
        check(T(p, "exposure-d002/A/2-package").inner_text() == "heron libz", name + " filter heron")
        T(p, "dashboard-refresh").click(); p.wait_for_timeout(300)
        check(T(p, "exposures-ecosystem").input_value() == "heron" and T(p, "dashboard-token").input_value() == "ops", name + " refresh keeps filter and token")
        check(T(p, "exposures").locator(":scope > *").count() == 20, name + " refresh keeps filtered list")
        p.screenshot(path=out + name + "-filtered-refreshed.png", full_page=True)
        MODE["empty"] = True; T(p, "dashboard-refresh").click(); p.wait_for_timeout(300)
        check(T(p, "exposures").locator(":scope > *").count() == 0, name + " empty")
        p.screenshot(path=out + name + "-empty.png", full_page=True); MODE["empty"] = False
        check(all(r.startswith("http://127.0.0.1:8765") for r in reqs), name + " only same-host requests")
        p.close()
    b.close()
print("FAILS:", fails or "none")
sys.exit(1 if fails else 0)
