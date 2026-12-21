"""Exposure stage 3 service. Stdlib only. One global lock; state is rebuilt from a fsynced journal."""
import hashlib
import json
import os
import re
import sys
import threading
from typing import NamedTuple
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs

import versions
from versions import ECOSYSTEMS
from planner_policy import select_plan
from weights import weight
import dashboard

PKG_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
ID_RE = re.compile(r"[A-Za-z0-9_.:-]{1,64}")
DATA_DIR = os.environ.get("DATA_DIR", "/data")
JOURNAL = os.path.join(DATA_DIR, "journal.jsonl")
LOCK = threading.RLock()


class Api(Exception):
    def __init__(self, status, code, message=""):
        super().__init__(code)
        self.status, self.code, self.message = status, code, message or code


def bad(msg="invalid request"):
    return Api(422, "validation_failed", msg)


def is_int(x):
    return type(x) is int


def need_keys(obj, required, optional=()):
    if not isinstance(obj, dict):
        raise bad("object expected")
    for k in required:
        if k not in obj:
            raise bad("missing field " + k)
    for k in obj:
        if k not in required and k not in optional:
            raise bad("unknown field " + str(k))


def v_day(x):
    if not is_int(x) or x < 0:
        raise bad("day")
    return x


def v_id(x):
    if not isinstance(x, str) or not ID_RE.fullmatch(x):
        raise bad("id")
    return x


def v_pkg(x):
    if not isinstance(x, str) or not PKG_RE.fullmatch(x):
        raise bad("package")
    return x


def v_eco(b):
    """The optional "ecosystem" of a record: plain when absent, 422 for anything but the four names."""
    eco = b.get("ecosystem", "plain")
    if not isinstance(eco, str) or eco not in ECOSYSTEMS:
        raise bad("ecosystem")
    return eco


def v_ver(x, eco="plain"):
    if versions.key(eco, x) is None:
        raise bad("version")
    return x


def v_crit(x):
    if not is_int(x) or not 1 <= x <= 5:
        raise bad("criticality")
    return x


def v_windows(x):
    if not isinstance(x, list) or not x or any(not is_int(w) or not 0 <= w <= 6 for w in x) \
            or len(set(x)) != len(x):
        raise bad("windows")
    return list(x)


def v_ranges(x, eco="plain"):
    if not isinstance(x, list) or not 1 <= len(x) <= 10:
        raise bad("ranges")
    out = []
    for r in x:
        need_keys(r, ("introduced", "fixed"))
        lo, hi = r["introduced"], r["fixed"]
        if lo is not None:
            v_ver(lo, eco)
        if hi is not None:
            v_ver(hi, eco)
        if lo is not None and hi is not None and versions.key(eco, lo) >= versions.key(eco, hi):
            raise bad("introduced must be older than fixed")
        out.append({"introduced": lo, "fixed": hi})
    return out


def v_requires(x, eco, own):
    """The optional "requires" of a release: up to 10 requirements on other packages of the same ecosystem."""
    if not isinstance(x, list) or len(x) > 10:
        raise bad("requires")
    out, seen = [], set()
    for r in x:
        need_keys(r, ("package", "range"))
        name = v_pkg(r["package"])
        if name == own or name in seen:
            raise bad("requirement names own package or repeats a package")
        seen.add(name)
        out.append({"package": name, "range": v_ranges([r["range"]], eco)[0]})
    return out


def v_token(x):
    if not isinstance(x, str) or not x:
        raise bad("token")
    return x


def sev_window(sev):
    return 7 if sev >= 90 else 30 if sev >= 70 else 90 if sev >= 40 else 180


# ---------------------------------------------------------------- state

class State:
    def __init__(self, cfg):
        self.cfg = cfg
        self.tokens = {}          # token -> (role, team_id)
        self.used = set()
        self.role_token = {}      # "feed"/"scanner"/"ops" or "team:<id>" -> token
        for t in cfg["teams"]:
            self._give("team:" + t["team_id"], ("team", t["team_id"]), t["token"])
        for role in ("feed", "scanner", "ops"):
            self._give(role, (role, None), cfg[role + "_token"])
        self.teams = {t["team_id"] for t in cfg["teams"]}
        self.deps = {}
        for d in cfg["deployments"]:
            self.deps[d["deployment_id"]] = {
                "team_id": d["team_id"], "criticality": d["criticality"],
                "windows": list(d["windows"]), "packages": {}, "last_scan_day": None,
                "freezes": [], "pkg_hist": [(-1, {}, None)],
                "ch_hist": [(-1, d["criticality"], list(d["windows"]))]}
        self.releases = {}        # (eco, pkg) -> {version key: (version text, day)}
        self.yanked = set()       # (eco, pkg, version key)
        self.advs = {}
        self.advs_by_pkg = {}     # (eco, pkg) -> [advisory ids]
        self.exp = {}             # dep -> {adv: exposure}
        self.plans = {}
        self.highest = 0
        self.xhist = []           # every exposure that ever opened (for reading the past)
        self.xcache = (0, {})
        self.nops = 0
        self.floor = 0            # lowest as_of that can be read (raised by a stage-2 import)
        self.idem = {}            # (caller, key) -> (method+path, canon, status, resp)

    def _give(self, who, ident, token):
        old = self.role_token.get(who)
        if old is not None:
            self.tokens.pop(old, None)
        self.tokens[token] = ident
        self.role_token[who] = token
        self.used.add(token)

    # -- exposures
    def _match(self, adv, running):
        eco = adv["ecosystem"]
        v = running.get((eco, adv["package"]))
        return v is not None and versions.in_any(eco, versions.key(eco, v), adv["ranges"])

    def _open(self, dep_id, adv, day):
        running = self.deps[dep_id]["packages"][(adv["ecosystem"], adv["package"])]
        inst = {
            "deployment_id": dep_id, "advisory_id": adv["advisory_id"],
            "ecosystem": adv["ecosystem"], "package": adv["package"],
            "version": running, "opened_day": day, "fix_by": day + sev_window(adv["severity"]),
            "vers": [(day, running)], "closed_day": None}
        self.exp.setdefault(dep_id, {})[adv["advisory_id"]] = inst
        self.xhist.append(inst)

    def recompute_dep(self, dep_id, day):
        dep = self.deps[dep_id]
        cur = self.exp.setdefault(dep_id, {})
        want = set()
        for pkg in dep["packages"]:
            for aid in self.advs_by_pkg.get(pkg, ()):
                if self._match(self.advs[aid], dep["packages"]):
                    want.add(aid)
        for aid in list(cur):
            if aid not in want:
                cur.pop(aid)["closed_day"] = day
            else:
                v = dep["packages"][(cur[aid]["ecosystem"], cur[aid]["package"])]
                if v != cur[aid]["version"]:
                    cur[aid]["version"] = v
                    cur[aid]["vers"].append((day, v))
        for aid in want:
            if aid not in cur:
                self._open(dep_id, self.advs[aid], day)
        if not self.exp.get(dep_id):
            self.exp.pop(dep_id, None)

    # -- effects (shared by live requests and journal replay)
    def apply(self, e):
        op, day = e["op"], e["day"]
        self.nops += 1
        if op == "release":
            eco = e.get("ecosystem", "plain")
            self.releases.setdefault((eco, e["package"]), {})[versions.key(eco, e["version"])] = (
                e["version"], day, e.get("requires") or [])
        elif op == "yank":
            eco = e.get("ecosystem", "plain")
            self.yanked.add((eco, e["package"], versions.key(eco, e["version"])))
        elif op == "freeze":
            self.deps[e["deployment_id"]]["freezes"].append((e["from"], e["until"]))
        elif op == "advisory":
            adv = dict(e["advisory"])
            adv.setdefault("ecosystem", "plain")
            self.advs[adv["advisory_id"]] = adv
            self.advs_by_pkg.setdefault((adv["ecosystem"], adv["package"]), []).append(adv["advisory_id"])
            for dep_id, dep in self.deps.items():
                if self._match(adv, dep["packages"]):
                    self._open(dep_id, adv, day)
        elif op == "exploited":
            self.advs[e["advisory_id"]]["exploited_day"] = day
        elif op == "scan":
            dep = self.deps[e["deployment_id"]]
            dep["packages"] = {(p.get("ecosystem", "plain"), p["package"]): p["version"] for p in e["packages"]}
            dep["last_scan_day"] = day
            dep["pkg_hist"].append((day, dict(dep["packages"]), day))
            self.recompute_dep(e["deployment_id"], day)
        elif op == "change":
            dep = self.deps[e["deployment_id"]]
            if "criticality" in e:
                dep["criticality"] = e["criticality"]
            if "windows" in e:
                dep["windows"] = list(e["windows"])
            dep["ch_hist"].append((day, dep["criticality"], list(dep["windows"])))
        elif op == "token":
            who = e["role"] if e.get("role") else "team:" + e["team_id"]
            self._give(who, (e["role"], None) if e.get("role") else ("team", e["team_id"]), e["token"])
        elif op == "plan":
            self.plans[day] = {"day": day, "slots": e["slots"], "upgrades": e["upgrades"]}
        else:
            raise ValueError(op)
        self.highest = max(self.highest, day)

    # -- views (day None: now; otherwise as the fleet stood at the end of that day)
    def dep_at(self, dep_id, day=None):
        d = self.deps[dep_id]
        if day is None:
            return d["criticality"], d["windows"], d["packages"], d["last_scan_day"]
        crit, windows = next((c, w) for dd, c, w in reversed(d["ch_hist"]) if dd <= day)
        _, pk, scan = next(h for h in reversed(d["pkg_hist"]) if h[0] <= day)
        return crit, windows, pk, scan

    def dep_view(self, dep_id, day=None):
        d = self.deps[dep_id]
        crit, windows, pk, scan = self.dep_at(dep_id, day)
        return {"deployment_id": dep_id, "team_id": d["team_id"], "criticality": crit,
                "windows": windows,
                "packages": [{"ecosystem": p[0], "package": p[1], "version": pk[p]} for p in sorted(pk)],
                "last_scan_day": scan}

    def requires_of(self, eco, name, version, day=None):
        rel = self.releases.get((eco, name))
        if rel is None:
            return ()
        r = rel.get(versions.key(eco, version))
        return r[2] if r and (day is None or r[1] <= day) else ()

    def via(self, dep_id, cache, day=None):
        """{package pair: sorted list of top-level package names reaching it} for the deployment."""
        got = cache.get(dep_id)
        if got is not None:
            return got
        pk = self.dep_at(dep_id, day)[2]
        edges = {p: [(p[0], r["package"]) for r in self.requires_of(p[0], p[1], v, day)
                     if (p[0], r["package"]) in pk] for p, v in pk.items()}
        required = {q for qs in edges.values() for q in qs}
        reach = {}
        for top in sorted(p for p in pk if p not in required):
            stack, seen = [top], {top}
            while stack:
                for q in edges[stack.pop()]:
                    if q not in seen:
                        seen.add(q)
                        stack.append(q)
            for q in seen:
                reach.setdefault(q, set()).add(top[1])
        got = cache[dep_id] = {p: sorted(n) for p, n in reach.items()}
        return got

    def exp_view(self, e, day=None, cache=None):
        adv = self.advs[e["advisory_id"]]
        today = self.highest if day is None else day
        if cache is None:
            cache = {}
        v = self.via(e["deployment_id"], cache, day).get((e["ecosystem"], e["package"]), [])
        return {"deployment_id": e["deployment_id"], "advisory_id": e["advisory_id"],
                "ecosystem": e["ecosystem"], "package": e["package"], "version": e["version"], "opened_day": e["opened_day"],
                "fix_by": e["fix_by"], "via": v,
                "exploited": adv["exploited_day"] is not None and adv["exploited_day"] <= today,
                "overdue": today > e["fix_by"]}

    def exposures_at(self, day=None):
        """Open exposures at the end of `day` (None: now), in deployment and advisory order."""
        if day is None or day >= self.highest:
            return self.all_exposures()
        if self.xcache[0] != self.nops:
            self.xcache = (self.nops, {})
        cache = self.xcache[1]
        if day not in cache:
            out = []
            for x in self.xhist:
                if x["opened_day"] <= day and (x["closed_day"] is None or x["closed_day"] > day):
                    out.append({**x, "version": next(v for d, v in reversed(x["vers"]) if d <= day)})
            out.sort(key=lambda x: (x["deployment_id"], x["advisory_id"]))
            if len(cache) >= 8:
                cache.pop(next(iter(cache)))
            cache[day] = out
        return cache[day]

    def all_exposures(self):
        out = []
        for dep_id in sorted(self.exp):
            for aid in sorted(self.exp[dep_id]):
                out.append(self.exp[dep_id][aid])
        return out

    def weight(self, e, day):
        adv = self.advs[e["advisory_id"]]
        return weight(self.dep_at(e["deployment_id"], day)[0], adv["severity"], adv["exploited_day"], e["fix_by"], day)


STATE = None
JOURNAL_FH = None


def validate_reset(b):
    need_keys(b, ("teams", "deployments", "feed_token", "scanner_token", "ops_token"))
    if not isinstance(b["teams"], list) or not isinstance(b["deployments"], list):
        raise bad("lists expected")
    tokens, team_ids, teams = [], set(), []
    for t in b["teams"]:
        need_keys(t, ("team_id", "token"))
        v_id(t["team_id"])
        v_token(t["token"])
        if t["team_id"] in team_ids:
            raise bad("duplicate team")
        team_ids.add(t["team_id"])
        tokens.append(t["token"])
        teams.append({"team_id": t["team_id"], "token": t["token"]})
    for k in ("feed_token", "scanner_token", "ops_token"):
        tokens.append(v_token(b[k]))
    if len(set(tokens)) != len(tokens):
        raise bad("tokens must be unique")
    seen, deps = set(), []
    for d in b["deployments"]:
        need_keys(d, ("deployment_id", "team_id", "criticality", "windows"))
        v_id(d["deployment_id"])
        if d["deployment_id"] in seen:
            raise bad("duplicate deployment")
        seen.add(d["deployment_id"])
        if not isinstance(d["team_id"], str) or d["team_id"] not in team_ids:
            raise bad("unknown team")
        deps.append({"deployment_id": d["deployment_id"], "team_id": d["team_id"],
                     "criticality": v_crit(d["criticality"]), "windows": v_windows(d["windows"])})
    return {"teams": teams, "deployments": deps, "feed_token": b["feed_token"],
            "scanner_token": b["scanner_token"], "ops_token": b["ops_token"]}


def replay(entries):
    """Build a State from journal entries. Raises on anything malformed."""
    if not entries or entries[0].get("kind") != "reset":
        raise ValueError("no reset")
    st = State(validate_reset(entries[0]["config"]))
    for ent in entries[1:]:
        if ent.get("kind") == "floor":
            st.floor = max(st.floor, ent["day"])
        if ent.get("effect") is not None:
            st.apply(ent["effect"])
        if ent.get("idem") is not None:
            c, k, mp, canon, status, resp = ent["idem"]
            st.idem[(c, k)] = (mp, canon, status, resp)
    return st


def write_journal(entries):
    """Atomically replace the journal file with entries."""
    global JOURNAL_FH
    os.makedirs(DATA_DIR, exist_ok=True)
    tmp = JOURNAL + ".tmp"
    with open(tmp, "w") as f:
        for ent in entries:
            f.write(json.dumps(ent, separators=(",", ":")) + "\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, JOURNAL)
    dfd = os.open(DATA_DIR, os.O_RDONLY)
    try:
        os.fsync(dfd)
    finally:
        os.close(dfd)
    if JOURNAL_FH:
        JOURNAL_FH.close()
    JOURNAL_FH = open(JOURNAL, "a")


def append(ent):
    """Write the line to the OS before the response is sent. A killed process or container keeps
    it (the kernel owns the page cache); a background thread fsyncs for host crashes, so no
    request waits for the disk while holding the global lock."""
    JOURNAL_FH.write(json.dumps(ent, separators=(",", ":")) + "\n")
    JOURNAL_FH.flush()


def sync_loop():
    sync = getattr(os, "fdatasync", os.fsync)
    while True:
        time.sleep(0.5)
        try:
            sync(JOURNAL_FH.fileno())
        except Exception:  # pylint: disable=broad-except
            pass


def load():
    global STATE, JOURNAL_FH
    os.makedirs(DATA_DIR, exist_ok=True)
    entries = []
    if os.path.exists(JOURNAL):
        with open(JOURNAL) as f:
            for line in f:
                try:
                    entries.append(json.loads(line))
                except ValueError:
                    break          # torn final line from a kill
    if entries:
        try:
            STATE = replay(entries)
            # drop any torn tail so later appends start on a clean line
            write_journal(entries)
            return
        except Exception as err:  # pylint: disable=broad-except
            print("journal replay failed, starting empty:", repr(err), file=sys.stderr)
    STATE = None
    JOURNAL_FH = None


def journal_entries():
    with open(JOURNAL) as f:
        return [json.loads(line) for line in f]


def digest(entries):
    return hashlib.sha256(json.dumps(entries, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


# ---------------------------------------------------------------- request handling

def caller_of(headers):
    auth = headers.get("Authorization")
    if not auth:
        raise Api(401, "unauthenticated", "missing token")
    parts = auth.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise Api(401, "unauthenticated", "bad authorization")
    ident = STATE.tokens.get(parts[1].strip())
    if ident is None:
        raise Api(401, "unauthenticated", "unknown token")
    return ident


def need_role(ident, *roles):
    if ident[0] not in roles:
        raise Api(403, "forbidden", "not allowed")


def parse_body(raw):
    try:
        b = json.loads(raw.decode("utf-8")) if raw else None
    except (ValueError, UnicodeDecodeError):
        raise bad("malformed body")
    if not isinstance(b, dict):
        raise bad("object expected")
    return b


def canon(b):
    return json.dumps(b, sort_keys=True, separators=(",", ":"))


def write_flow(ident, method, path, headers, raw, validator, execute):
    """Common flow for state-changing posts: body, key, repeat, stale, state."""
    body = parse_body(raw)
    data = validator(body)
    key = headers.get("Idempotency-Key")
    if key is None or not 1 <= len(key) <= 200 or any(ord(c) < 32 or ord(c) == 127 for c in key):
        raise bad("Idempotency-Key")
    caller = ident[0] if ident[0] != "team" else "team:" + ident[1]
    cb, mp = canon(body), method + " " + path
    prev = STATE.idem.get((caller, key))
    if prev is not None:
        if prev[0] != mp or prev[1] != cb:
            raise Api(409, "idempotency_key_reuse", "key used for a different request")
        return prev[2], prev[3]
    try:
        if data["day"] < STATE.highest:
            raise Api(409, "stale_time", "day is lower than the highest accepted day")
        effect, respond = execute(data)
        STATE.apply(effect)
        status, resp = respond()
        entry = {"effect": effect, "idem": [caller, key, mp, cb, status, resp]}
    except Api as err:
        if err.status == 422:
            raise
        status, resp = err.status, error_body(err)
        entry = {"effect": None, "idem": [caller, key, mp, cb, status, resp]}
    STATE.idem[(caller, key)] = (mp, cb, status, resp)
    append(entry)
    return status, resp


def error_body(err):
    return {"error": {"code": err.code, "message": err.message}}


# -- endpoints

def ep_release(ident, headers, raw):
    def validator(b):
        need_keys(b, ("package", "version", "day"), ("ecosystem", "requires"))
        eco = v_eco(b)
        pkg = v_pkg(b["package"])
        return {"ecosystem": eco, "package": pkg, "version": v_ver(b["version"], eco),
                "day": v_day(b["day"]), "requires": v_requires(b.get("requires", []), eco, pkg)}

    def execute(d):
        if versions.key(d["ecosystem"], d["version"]) in STATE.releases.get((d["ecosystem"], d["package"]), {}):
            raise Api(409, "already_released", "already released")
        return ({"op": "release", **d},
                lambda: (201, {"release": {"ecosystem": d["ecosystem"], "package": d["package"],
                                           "version": d["version"], "day": d["day"],
                                           "requires": d["requires"]}}))
    return write_flow(ident, "POST", "/releases", headers, raw, validator, execute)


def ep_yank(ident, headers, raw):
    def validator(b):
        need_keys(b, ("package", "version", "day"), ("ecosystem",))
        eco = v_eco(b)
        return {"ecosystem": eco, "package": v_pkg(b["package"]), "version": v_ver(b["version"], eco),
                "day": v_day(b["day"])}

    def execute(d):
        eco, k = d["ecosystem"], versions.key(d["ecosystem"], d["version"])
        rel = STATE.releases.get((eco, d["package"]), {}).get(k)
        if rel is None:
            raise Api(409, "unknown_release", "version not released")
        if (eco, d["package"], k) in STATE.yanked:
            raise Api(409, "already_yanked", "already yanked")
        y = {"ecosystem": eco, "package": d["package"], "version": rel[0], "day": d["day"]}
        return ({"op": "yank", **y}, lambda: (200, {"yank": y}))
    return write_flow(ident, "POST", "/yanks", headers, raw, validator, execute)


def ep_freeze(ident, headers, raw):
    def validator(b):
        need_keys(b, ("deployment_id", "from", "until", "day"))
        day = v_day(b["day"])
        f, u = b["from"], b["until"]
        if not is_int(f) or f < day or not is_int(u) or u < f:
            raise bad("from/until")
        return {"deployment_id": v_id(b["deployment_id"]), "from": f, "until": u, "day": day}

    def execute(d):
        dep = STATE.deps.get(d["deployment_id"])
        if dep is None or (ident[0] == "team" and dep["team_id"] != ident[1]):
            raise Api(404, "not_found", "unknown deployment")
        fr = {"deployment_id": d["deployment_id"], "from": d["from"], "until": d["until"], "day": d["day"]}
        return ({"op": "freeze", **fr}, lambda: (201, {"freeze": fr}))
    return write_flow(ident, "POST", "/freezes", headers, raw, validator, execute)


def ep_advisory(ident, headers, raw):
    def validator(b):
        need_keys(b, ("advisory_id", "package", "ranges", "severity", "likelihood", "day"), ("ecosystem",))
        eco = v_eco(b)
        sev, lik = b["severity"], b["likelihood"]
        if not is_int(sev) or not 0 <= sev <= 100 or not is_int(lik) or not 0 <= lik <= 1000:
            raise bad("severity/likelihood")
        return {"advisory_id": v_id(b["advisory_id"]), "ecosystem": eco, "package": v_pkg(b["package"]),
                "ranges": v_ranges(b["ranges"], eco), "severity": sev, "likelihood": lik, "day": v_day(b["day"])}

    def execute(d):
        if d["advisory_id"] in STATE.advs:
            raise Api(409, "already_exists", "advisory exists")
        adv = {"advisory_id": d["advisory_id"], "ecosystem": d["ecosystem"], "package": d["package"], "ranges": d["ranges"],
               "severity": d["severity"], "likelihood": d["likelihood"],
               "published_day": d["day"], "exploited_day": None}
        return ({"op": "advisory", "day": d["day"], "advisory": adv},
                lambda: (201, {"advisory": adv_view(adv["advisory_id"])}))
    return write_flow(ident, "POST", "/advisories", headers, raw, validator, execute)


def adv_view(aid):
    a = STATE.advs[aid]
    return {"advisory_id": aid, "ecosystem": a["ecosystem"], "package": a["package"], "ranges": a["ranges"], "severity": a["severity"],
            "likelihood": a["likelihood"], "published_day": a["published_day"],
            "exploited_day": a["exploited_day"]}


def ep_exploited(ident, aid, headers, raw):
    if aid not in STATE.advs:
        raise Api(404, "not_found", "unknown advisory")

    def validator(b):
        need_keys(b, ("day",))
        return {"day": v_day(b["day"])}

    def execute(d):
        if STATE.advs[aid]["exploited_day"] is not None:
            raise Api(409, "already_exploited", "already exploited")
        return ({"op": "exploited", "advisory_id": aid, "day": d["day"]},
                lambda: (200, {"advisory": adv_view(aid)}))
    return write_flow(ident, "POST", "/advisories/" + aid + "/exploited", headers, raw, validator, execute)


def ep_scan(ident, dep_id, headers, raw):
    if dep_id not in STATE.deps:
        raise Api(404, "not_found", "unknown deployment")

    def validator(b):
        need_keys(b, ("day", "packages"))
        if not isinstance(b["packages"], list):
            raise bad("packages")
        pk, seen = [], set()
        for p in b["packages"]:
            need_keys(p, ("package", "version"), ("ecosystem",))
            eco = v_eco(p)
            v_pkg(p["package"])
            v_ver(p["version"], eco)
            if (eco, p["package"]) in seen:
                raise bad("duplicate package")
            seen.add((eco, p["package"]))
            pk.append({"ecosystem": eco, "package": p["package"], "version": p["version"]})
        return {"day": v_day(b["day"]), "packages": pk}

    def execute(d):
        for p in d["packages"]:
            if versions.key(p["ecosystem"], p["version"]) not in STATE.releases.get((p["ecosystem"], p["package"]), {}):
                raise Api(409, "unknown_release", "package version not released")
        return ({"op": "scan", "deployment_id": dep_id, **d},
                lambda: (200, {"deployment": STATE.dep_view(dep_id)}))
    return write_flow(ident, "POST", "/deployments/" + dep_id + "/scans", headers, raw, validator, execute)


def ep_change(ident, dep_id, headers, raw):
    if dep_id not in STATE.deps:
        raise Api(404, "not_found", "unknown deployment")

    def validator(b):
        need_keys(b, ("day",), ("criticality", "windows"))
        if "criticality" not in b and "windows" not in b:
            raise bad("nothing to change")
        d = {"day": v_day(b["day"])}
        if "criticality" in b:
            d["criticality"] = v_crit(b["criticality"])
        if "windows" in b:
            d["windows"] = v_windows(b["windows"])
        return d

    def execute(d):
        return ({"op": "change", "deployment_id": dep_id, **d},
                lambda: (200, {"deployment": STATE.dep_view(dep_id)}))
    return write_flow(ident, "POST", "/deployments/" + dep_id + "/changes", headers, raw, validator, execute)


def ep_token(ident, headers, raw):
    def validator(b):
        need_keys(b, ("token", "day"), ("role", "team_id"))
        if ("role" in b) == ("team_id" in b):
            raise bad("exactly one of role / team_id")
        d = {"token": v_token(b["token"]), "day": v_day(b["day"])}
        if "role" in b:
            if b["role"] not in ("feed", "scanner"):
                raise bad("role")
            d["role"] = b["role"]
        else:
            d["team_id"] = v_id(b["team_id"])
        return d

    def execute(d):
        if "team_id" in d and d["team_id"] not in STATE.teams:
            raise Api(404, "not_found", "unknown team")
        if d["token"] in STATE.used:
            raise Api(409, "token_taken", "token already held")
        e = {"op": "token", "day": d["day"], "token": d["token"],
             "role": d.get("role"), "team_id": d.get("team_id")}
        return (e, lambda: (200, {"token": {"team_id": d.get("team_id"), "day": d["day"]}}))
    return write_flow(ident, "POST", "/tokens", headers, raw, validator, execute)


class PlanInputs(NamedTuple):
    deployments: dict
    advisories: dict
    releases: dict
    exposures: list
    frozen: set
    requires: dict


def plan_inputs(day):
    """(deployments, advisories, releases, exposures) as plain dicts/lists for select_plan."""
    st = STATE
    deployments = {i: {"criticality": x["criticality"], "windows": x["windows"],
                       "packages": x["packages"]} for i, x in st.deps.items()}
    frozen = {i for i, x in st.deps.items() if any(a <= day <= b for a, b in x["freezes"])}
    advisories = {i: {**a, "pkg": (a["ecosystem"], a["package"])} for i, a in st.advs.items()}
    exposures = [{**e, "pkg": (e["ecosystem"], e["package"])} for e in st.all_exposures()]
    releases = {}
    for (eco, pkg), vs in st.releases.items():
        live = sorted(k for k in vs if (eco, pkg, k) not in st.yanked)
        if live:
            releases[(eco, pkg)] = [vs[k][0] for k in live]
    requires = {}
    for (eco, pkg), vs in st.releases.items():
        rl = [(t, [((eco, r["package"]), r["range"]) for r in reqs]) for t, _day, reqs in vs.values() if reqs]
        if rl:
            requires[(eco, pkg)] = rl
    return PlanInputs(deployments, advisories, releases, exposures, frozen, requires)


def ep_plan(ident, headers, raw):
    def validator(b):
        need_keys(b, ("day", "slots"))
        if not is_int(b["slots"]) or not 0 <= b["slots"] <= 1000:
            raise bad("slots")
        return {"day": v_day(b["day"]), "slots": b["slots"]}

    def execute(d):
        if d["day"] in STATE.plans:
            raise Api(409, "already_planned", "day already planned")
        pi = plan_inputs(d["day"])
        chosen = select_plan(d["day"], d["slots"], *pi[:5], versions.key, pi.requires)
        ups = [{"deployment_id": a, "ecosystem": p[0], "package": p[1], "version": v} for a, p, v in chosen]
        return ({"op": "plan", "day": d["day"], "slots": d["slots"], "upgrades": ups},
                lambda: (201, {"plan": {"day": d["day"], "slots": d["slots"], "upgrades": ups}}))
    return write_flow(ident, "POST", "/plans", headers, raw, validator, execute)


def v_as_of(query):
    """The day to read as (None: the present), validated against what can be read back."""
    if "as_of" not in query:
        return None
    s = query["as_of"][0]
    if not re.fullmatch(r"[0-9]{1,9}", s) or not STATE.floor <= int(s) <= STATE.highest:
        raise bad("as_of")
    return int(s)


def ep_get_deployment(ident, dep_id, query):
    d = STATE.deps.get(dep_id)
    if d is None or (ident[0] == "team" and d["team_id"] != ident[1]):
        raise Api(404, "not_found", "unknown deployment")
    return 200, {"deployment": STATE.dep_view(dep_id, v_as_of(query))}


def ep_exposures(ident, query):
    dep_id = None
    if "deployment_id" in query:
        dep_id = query["deployment_id"][0]
        d = STATE.deps.get(dep_id)
        if d is None or (ident[0] == "team" and d["team_id"] != ident[1]):
            raise Api(404, "not_found", "unknown deployment")
    eco_f = None
    if "ecosystem" in query:
        eco_f = query["ecosystem"][0]
        if eco_f not in ECOSYSTEMS:
            raise bad("ecosystem")
    limit = 100
    if "limit" in query:
        s = query["limit"][0]
        if not re.fullmatch(r"[0-9]{1,6}", s) or not 1 <= int(s) <= 500:
            raise bad("limit")
        limit = int(s)
    after = None
    if "after" in query:
        parts = query["after"][0].split("/")
        if len(parts) != 2 or not ID_RE.fullmatch(parts[0]) or not ID_RE.fullmatch(parts[1]):
            raise bad("after")
        after = (parts[0], parts[1])
    day = v_as_of(query)
    rows = []
    for e in STATE.exposures_at(day):
        if dep_id is not None and e["deployment_id"] != dep_id:
            continue
        if ident[0] == "team" and STATE.deps[e["deployment_id"]]["team_id"] != ident[1]:
            continue
        if eco_f is not None and e["ecosystem"] != eco_f:
            continue
        if after is not None and (e["deployment_id"], e["advisory_id"]) <= after:
            continue
        rows.append(e)
        if len(rows) > limit:
            break
    cache = {}
    return 200, {"exposures": [STATE.exp_view(e, day, cache)
                               for e in rows[:limit]], "has_more": len(rows) > limit}


def ep_summary(query):
    st = STATE
    day = v_as_of(query)
    exps = st.exposures_at(day)
    if day is None:
        day = st.highest
    return 200, {"day": day, "open_exposures": len(exps),
                 "overdue": sum(1 for e in exps if day > e["fix_by"]),
                 "exploited_open": sum(1 for e in exps if st.advs[e["advisory_id"]]["exploited_day"] is not None
                                       and st.advs[e["advisory_id"]]["exploited_day"] <= day),
                 "risk": sum(st.weight(e, day) for e in exps)}


def test_reset(raw):
    global STATE
    b = parse_body(raw)
    cfg = validate_reset(b)
    ent = {"kind": "reset", "stage": 3, "config": cfg}
    write_journal([ent])
    STATE = State(cfg)
    return 204, None


def test_export():
    if STATE is None:
        raise Api(409, "not_ready", "no state")
    entries = journal_entries()
    return 200, {"service": "exposure", "format": 1, "journal": entries, "digest": digest(entries)}


def test_import(raw):
    global STATE
    try:
        doc = json.loads(raw.decode("utf-8"))
        if not isinstance(doc, dict) or set(doc) != {"service", "format", "journal", "digest"} \
                or doc["service"] != "exposure" or doc["format"] != 1 or not isinstance(doc["journal"], list) \
                or doc["digest"] != digest(doc["journal"]):
            raise ValueError("not an export")
        st = replay(doc["journal"])
    except Exception:  # pylint: disable=broad-except
        raise bad("not a document this service produced")
    journal = doc["journal"]
    if not journal[0].get("stage"):       # exported by the stage-2 service: its past cannot be read back
        st.floor = max(st.floor, st.highest)
        journal = [{**journal[0], "stage": 3}] + journal[1:] \
            + [{"kind": "floor", "day": st.highest, "effect": None, "idem": None}]
    write_journal(journal)
    STATE = st
    return 204, None


def route(method, rawpath, headers, raw):
    u = urlsplit(rawpath)
    path, query = u.path, parse_qs(u.query, keep_blank_values=True)
    segs = [s for s in path.split("/")[1:]]
    if path == "/health" and method == "GET":
        return 200, {"status": "ok"}
    if path == "/dashboard" and method == "GET":
        return 200, ("html", dashboard.render_dashboard())
    if path.startswith("/_test/"):
        if method == "POST" and path == "/_test/reset":
            return test_reset(raw)
        if method == "POST" and path == "/_test/import":
            return test_import(raw)
        if STATE is None:
            raise Api(409, "not_ready", "no state; reset first")
        if method == "GET" and path == "/_test/export":
            return test_export()
        raise Api(404, "not_found", "unknown path")
    n = len(segs)
    handler = None
    if method == "POST" and path == "/tokens":
        roles, handler = ("ops",), lambda i: ep_token(i, headers, raw)
    elif method == "POST" and path == "/releases":
        roles, handler = ("feed",), lambda i: ep_release(i, headers, raw)
    elif method == "POST" and path == "/yanks":
        roles, handler = ("feed",), lambda i: ep_yank(i, headers, raw)
    elif method == "POST" and path == "/freezes":
        roles, handler = ("team", "ops"), lambda i: ep_freeze(i, headers, raw)
    elif method == "POST" and path == "/advisories":
        roles, handler = ("feed",), lambda i: ep_advisory(i, headers, raw)
    elif method == "POST" and path == "/plans":
        roles, handler = ("ops",), lambda i: ep_plan(i, headers, raw)
    elif method == "GET" and path == "/summary":
        roles, handler = ("ops",), lambda i: ep_summary(query)
    elif method == "GET" and path == "/exposures":
        roles, handler = ("team", "ops"), lambda i: ep_exposures(i, query)
    elif n == 3 and segs[0] == "advisories" and segs[2] == "exploited" and method == "POST":
        roles, handler = ("feed",), lambda i: ep_exploited(i, segs[1], headers, raw)
    elif n == 2 and segs[0] == "advisories" and method == "GET":
        def get_adv(i):
            if segs[1] not in STATE.advs:
                raise Api(404, "not_found", "unknown advisory")
            return 200, {"advisory": adv_view(segs[1])}
        roles, handler = ("ops",), get_adv
    elif n == 3 and segs[0] == "deployments" and segs[2] == "scans" and method == "POST":
        roles, handler = ("scanner",), lambda i: ep_scan(i, segs[1], headers, raw)
    elif n == 3 and segs[0] == "deployments" and segs[2] == "changes" and method == "POST":
        roles, handler = ("ops",), lambda i: ep_change(i, segs[1], headers, raw)
    elif n == 2 and segs[0] == "deployments" and method == "GET":
        roles, handler = ("team", "ops"), lambda i: ep_get_deployment(i, segs[1], query)
    if handler is None:
        raise Api(404, "not_found", "unknown path")
    if STATE is None:
        raise Api(401, "unauthenticated", "service not configured")
    ident = caller_of(headers)
    need_role(ident, *roles)
    return handler(ident)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _serve(self, method):
        try:
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(n) if n else b""
            with LOCK:
                try:
                    status, obj = route(method, self.path, self.headers, raw)
                except Api as err:
                    status, obj = err.status, error_body(err)
        except Exception as err:  # pylint: disable=broad-except
            status, obj = 500, {"error": {"code": "internal", "message": str(err)}}
        ctype = "application/json"
        if isinstance(obj, tuple):
            ctype, obj = "text/html; charset=utf-8", obj[1]
            data = obj
        else:
            data = b"" if obj is None else json.dumps(obj).encode()
        self.send_response(status)
        if obj is not None:
            self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if data:
            self.wfile.write(data)

    def do_GET(self):
        self._serve("GET")

    def do_POST(self):
        self._serve("POST")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 256
    allow_reuse_address = True


if __name__ == "__main__":
    load()
    threading.Thread(target=sync_loop, daemon=True).start()
    Server(("0.0.0.0", int(os.environ.get("PORT", "8080"))), Handler).serve_forever()
