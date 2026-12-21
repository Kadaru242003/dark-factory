"""Headless check of /dashboard on the real stage-2 service. Run inside df-harness-runner, repo at /repo."""
import json, subprocess, sys, time, urllib.request, os
from playwright.sync_api import sync_playwright
env = dict(os.environ, PORT="8766", DATA_DIR="/tmp/ddata")
srv = subprocess.Popen([sys.executable, "/repo/stage-2/server.py"], env=env, cwd="/repo/stage-2")
B = "http://127.0.0.1:8766"
def call(m, p, body=None, tok=None, key=None):
    h = {"Content-Type": "application/json"}
    if tok: h["Authorization"] = "Bearer " + tok
    if key: h["Idempotency-Key"] = key
    r = urllib.request.Request(B + p, json.dumps(body).encode() if body is not None else None, h, method=m)
    try: return urllib.request.urlopen(r).status
    except urllib.error.HTTPError as e: return e.code
for _ in range(50):
    try: urllib.request.urlopen(B + "/health"); break
    except Exception: time.sleep(.2)
print(call("POST", "/_test/reset", {"teams": [{"team_id": "t1", "token": "tt"}],
  "deployments": [{"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0]}],
  "feed_token": "ff", "scanner_token": "ss", "ops_token": "ops"}))
for eco, v in (("heron", "1.0"), ("plain", "1.0.0")):
    print(call("POST", "/releases", {"ecosystem": eco, "package": "libz", "version": v, "day": 0}, "ff", "r" + eco))
    print(call("POST", "/advisories", {"advisory_id": "A" + eco, "ecosystem": eco, "package": "libz",
      "ranges": [{"introduced": v, "fixed": "9.0" if eco == "heron" else "9.0.0"}], "severity": 95, "likelihood": 100, "day": 0}, "ff", "a" + eco))
print(call("POST", "/deployments/d1/scans", {"day": 1, "packages": [{"ecosystem": "heron", "package": "libz", "version": "1.0"}, {"package": "libz", "version": "1.0.0"}]}, "ss", "s1"))
T = lambda p, s: p.locator('[data-testid="%s"]' % s)
fails = []
with sync_playwright() as pw:
    b = pw.chromium.launch()
    for name, w in (("desktop", 1280), ("phone", 390)):
        p = b.new_page(viewport={"width": w, "height": 800}); p.goto(B + "/dashboard")
        T(p, "dashboard-token").fill("nope"); T(p, "dashboard-open").click(); T(p, "dashboard-error").wait_for()
        T(p, "dashboard-token").fill("ops"); T(p, "dashboard-open").click(); T(p, "summary-day").wait_for()
        print(name, T(p, "summary-open-exposures").inner_text(), [e.inner_text() for e in p.locator('[data-testid$="-package"]').all()])
        if T(p, "exposures").locator(":scope > *").count() != 2: fails.append(name + " rows")
        if not p.evaluate("document.documentElement.scrollWidth <= innerWidth"): fails.append(name + " overflow")
        T(p, "exposures-ecosystem").select_option("heron"); p.wait_for_timeout(500)
        if T(p, "exposures").locator(":scope > *").count() != 1: fails.append(name + " filter")
        p.screenshot(path="/repo/evidence/stage-2/ui/real-%s.png" % name, full_page=True)
    b.close()
srv.terminate(); print("FAILS:", fails or "none")
