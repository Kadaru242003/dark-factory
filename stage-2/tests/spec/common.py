import json, os, unittest, uuid, urllib.request, urllib.error

BASE = os.environ.get("BASE_URL", "http://127.0.0.1:8080").rstrip("/")
FEED, SCAN, OPS = "feed-tok", "scan-tok", "ops-tok"
T1, T2 = "t1-tok", "t2-tok"
AUTO = object()


def call(method, path, body=None, token=None, key=AUTO, raw=None, headers=None, timeout=20):
    h = dict(headers or {})
    data = None
    if raw is not None:
        data = raw if isinstance(raw, bytes) else raw.encode()
        h.setdefault("Content-Type", "application/json")
    elif body is not None:
        data = json.dumps(body).encode()
        h.setdefault("Content-Type", "application/json")
    if token is not None:
        h["Authorization"] = "Bearer " + token
    if key is AUTO:
        if method == "POST" and not path.startswith("/_test"):
            h["Idempotency-Key"] = uuid.uuid4().hex
    elif key is not None:
        h["Idempotency-Key"] = key
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            status, txt = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, txt = e.code, e.read()
    try:
        js = json.loads(txt) if txt else None
    except ValueError:
        js = None
    return status, js


def world(extra_deps=None):
    deps = [
        {"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 3]},
        {"deployment_id": "d2", "team_id": "t1", "criticality": 2, "windows": [1]},
        {"deployment_id": "d3", "team_id": "t2", "criticality": 5, "windows": [0, 1, 2, 3, 4, 5, 6]},
    ]
    return {
        "teams": [{"team_id": "t1", "token": T1}, {"team_id": "t2", "token": T2}],
        "deployments": deps + (extra_deps or []),
        "feed_token": FEED, "scanner_token": SCAN, "ops_token": OPS,
    }


def wide(n=8, team="t1"):
    """n extra deployments e1..en, every weekday a window, criticality 1."""
    return [{"deployment_id": "e%d" % i, "team_id": team, "criticality": 1, "windows": list(range(7))}
            for i in range(1, n + 1)]


def reset(w=None):
    s, b = call("POST", "/_test/reset", w or world())
    assert s == 204, (s, b)


def release(pkg, ver, day=0, key=AUTO, eco=None):
    b = {"package": pkg, "version": ver, "day": day}
    if eco is not None:
        b["ecosystem"] = eco
    return call("POST", "/releases", b, FEED, key)


def advisory(aid, pkg, ranges, sev=50, lik=100, day=0, key=AUTO, eco=None):
    b = {"advisory_id": aid, "package": pkg, "ranges": ranges,
         "severity": sev, "likelihood": lik, "day": day}
    if eco is not None:
        b["ecosystem"] = eco
    return call("POST", "/advisories", b, FEED, key)


def yank(pkg, ver, day=0, key=AUTO, eco=None, token=FEED):
    b = {"package": pkg, "version": ver, "day": day}
    if eco is not None:
        b["ecosystem"] = eco
    return call("POST", "/yanks", b, token, key)


def freeze(dep, frm, until, day=0, key=AUTO, token=OPS):
    return call("POST", "/freezes", {"deployment_id": dep, "from": frm, "until": until, "day": day}, token, key)


def rng(i, f):
    return {"introduced": i, "fixed": f}


def scan(dep, pkgs, day=0, key=AUTO, token=SCAN):
    """pkgs entries are (package, version) or (ecosystem, package, version)."""
    ents = []
    for e in pkgs:
        if len(e) == 2:
            ents.append({"package": e[0], "version": e[1]})
        else:
            ents.append({"ecosystem": e[0], "package": e[1], "version": e[2]})
    return call("POST", "/deployments/%s/scans" % dep, {"day": day, "packages": ents}, token, key)


def plan(day, slots, key=AUTO, token=OPS):
    return call("POST", "/plans", {"day": day, "slots": slots}, token, key)


def exposures(token=OPS, q=""):
    return call("GET", "/exposures" + q, None, token)


def summary():
    s, b = call("GET", "/summary", None, OPS)
    assert s == 200, (s, b)
    return b


def err(resp):
    s, b = resp
    assert isinstance(b, dict) and "error" in b, resp
    assert set(b["error"].keys()) >= {"code", "message"}, resp
    return s, b["error"]["code"]


class Base(unittest.TestCase):
    def setUp(self):
        reset()

    def assertErr(self, resp, status, code):
        self.assertEqual(err(resp), (status, code), resp)

    def assertOk(self, resp, status=200):
        self.assertEqual(resp[0], status, resp)
        return resp[1]

    def setup_vuln(self, sev=50, day=0, dep="d1", running="1.0.0"):
        """libz released 1.0.0,1.1.0,1.2.0,1.3.0; A1 range [1.0.0,1.2.0); dep runs `running`."""
        for v in ("1.0.0", "1.1.0", "1.2.0", "1.3.0"):
            self.assertOk(release("libz", v, day), 201)
        self.assertOk(scan(dep, [("libz", running)], day))
        self.assertOk(advisory("A1", "libz", [rng("1.0.0", "1.2.0")], sev, 100, day), 201)
