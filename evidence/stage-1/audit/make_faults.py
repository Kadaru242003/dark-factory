#!/usr/bin/env python3
"""Write one seeded fault per auditable requirement for stage 1 (auditor, candidate 83334595).

Each fault is a text replacement applied to the candidate's stage-1 files, written as a
unified diff under evidence/stage-1/audit/patches/. Every replacement must match exactly once.
Usage: python3 make_faults.py <candidate> <out-dir> <faults-list>
"""
import difflib
import os
import subprocess
import sys

S = "stage-1/"
# (requirement, [(file, old, new), ...]); old must occur exactly once in the candidate file.
EDITS = [
    ("REQ-1", [("server.py",
      '        elif op == "plan":\n            self.plans[day] = {"day": day, "slots": e["slots"], "upgrades": e["upgrades"]}\n',
      '        elif op == "plan":\n            self.plans[day] = {"day": day, "slots": e["slots"], "upgrades": e["upgrades"]}\n'
      '            for u in e["upgrades"]:\n'
      '                self.deps[u["deployment_id"]]["packages"][u["package"]] = u["version"]\n')]),
    ("REQ-2", [("server.py",
      '        return v is not None and in_any(parse_version(v), adv["ranges"])',
      '        return v is not None')]),
    ("REQ-3", [("planner_policy.py",
      '        if day % 7 in deployments[e["deployment_id"]]["windows"]:',
      '        if True:')]),
    ("REQ-4", [("planner_policy.py",
      '    return [(d, p, v) for _, d, p, v in items[:slots]]',
      '    return [(d, p, v) for _, d, p, v in items[:slots + 1]]')]),
    ("REQ-5", [("planner_policy.py",
      '    return [(d, p, v) for _, d, p, v in items[:slots]]',
      '    return [(d, p, v) for _, d, p, v in items[:slots // 2]]')]),
    ("REQ-6", [("server.py",
      '                cur[aid]["version"] = dep["packages"][cur[aid]["package"]]\n',
      '                cur[aid]["version"] = dep["packages"][cur[aid]["package"]]\n'
      '                cur[aid]["fix_by"] = day + sev_window(self.advs[aid]["severity"])\n')]),
    ("REQ-7", [("server.py",
      '            with LOCK:\n',
      '            if True:\n'),
      ("server.py",
      '    prev = STATE.idem.get((caller, key))\n',
      '    __import__("time").sleep(0.05)\n    prev = STATE.idem.get((caller, key))\n')]),
    ("REQ-10", [("server.py",
      '        if data["day"] < STATE.highest:',
      '        if data["day"] <= STATE.highest:')]),
    ("REQ-11", [("planner_policy.py",
      '        if day % 7 in deployments[e["deployment_id"]]["windows"]:',
      '        if (day + 1) % 7 in deployments[e["deployment_id"]]["windows"]:')]),
    ("REQ-12", [("versions.py",
      '_VER = re.compile(r"(0|[1-9][0-9]{0,8})\\.(0|[1-9][0-9]{0,8})\\.(0|[1-9][0-9]{0,8})")',
      '_VER = re.compile(r"([0-9]{1,9})\\.(0|[1-9][0-9]{0,8})\\.(0|[1-9][0-9]{0,8})")')]),
    ("REQ-13", [("versions.py",
      '    if hi is not None and version >= parse(hi):',
      '    if hi is not None and version > parse(hi):')]),
    ("REQ-14", [("server.py",
      'PKG_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")',
      'PKG_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,64}")')]),
    ("REQ-15", [("server.py",
      '        return 200, {"status": "ok"}',
      '        return 503, {"status": "ok"}')]),
    ("REQ-16", [("server.py",
      '    return type(x) is int',
      '    return isinstance(x, int)')]),
    ("REQ-17", [("server.py",
      '    body = parse_body(raw)\n    data = validator(body)\n    key = headers.get("Idempotency-Key")\n'
      '    if key is None or not 1 <= len(key) <= 200 or any(ord(c) < 32 or ord(c) == 127 for c in key):\n'
      '        raise bad("Idempotency-Key")\n',
      '    body = parse_body(raw)\n    key = headers.get("Idempotency-Key")\n'
      '    if key is None or not 1 <= len(key) <= 200 or any(ord(c) < 32 or ord(c) == 127 for c in key):\n'
      '        raise bad("Idempotency-Key")\n    data = validator(body)\n')]),
    ("REQ-18", [("server.py",
      '    write_journal([ent])\n    STATE = State(cfg)\n',
      '    write_journal([ent])\n    _old = STATE\n    STATE = State(cfg)\n    STATE.highest = _old.highest if _old else 0\n')]),
    ("REQ-19", [("server.py",
      '    roles, handler = ("ops",), lambda i: ep_summary()',
      '    roles, handler = ("ops", "scanner"), lambda i: ep_summary()')]),
    ("REQ-20", [("server.py",
      '    if d is None or (ident[0] == "team" and d["team_id"] != ident[1]):\n'
      '        raise Api(404, "not_found", "unknown deployment")\n    return 200, {"deployment": STATE.dep_view(dep_id)}',
      '    if d is None:\n'
      '        raise Api(404, "not_found", "unknown deployment")\n    return 200, {"deployment": STATE.dep_view(dep_id)}')]),
    ("REQ-21", [("server.py",
      '        if d["token"] in STATE.used:',
      '        if False:')]),
    ("REQ-22", [("server.py",
      '        if d["version"] in STATE.releases.get(d["package"], {}):',
      '        if False:')]),
    ("REQ-23", [("server.py",
      '        if d["advisory_id"] in STATE.advs:',
      '        if False:')]),
    ("REQ-24", [("server.py",
      '        if STATE.advs[aid]["exploited_day"] is not None:',
      '        if False:')]),
    ("REQ-25", [("server.py",
      '            if p["version"] not in STATE.releases.get(p["package"], {}):',
      '            if False:')]),
    ("REQ-26", [("server.py",
      '"packages": [{"package": p, "version": d["packages"][p]} for p in sorted(d["packages"])],',
      '"packages": [{"package": p, "version": d["packages"][p]} for p in d["packages"]],')]),
    ("REQ-27", [("server.py",
      '            if "criticality" in e:\n                dep["criticality"] = e["criticality"]',
      '            if False:\n                dep["criticality"] = e["criticality"]')]),
    ("REQ-28", [("server.py",
      '    return 7 if sev >= 90 else 30 if sev >= 70 else 90 if sev >= 40 else 180',
      '    return 7 if sev > 90 else 30 if sev >= 70 else 90 if sev >= 40 else 180')]),
    ("REQ-29", [("server.py",
      '        if after is not None and (e["deployment_id"], e["advisory_id"]) <= after:',
      '        if after is not None and (e["deployment_id"], e["advisory_id"]) < after:')]),
    ("REQ-30", [("server.py",
      '        if d["day"] in STATE.plans:',
      '        if False:')]),
    ("REQ-31", [("planner_policy.py",
      '            closing = [e for e in exps if not in_any(pv, advisories[e["advisory_id"]]["ranges"])]',
      '            closing = [e for e in exps if in_any(pv, advisories[e["advisory_id"]]["ranges"])]')]),
    ("REQ-32", [("weights.py",
      '        w *= 10',
      '        w *= 9')]),
    ("REQ-33", [("planner_policy.py",
      '            top = max(c[0] for c in cands)',
      '            top = min(c[0] for c in cands)')]),
    ("REQ-34", [("server.py",
      '        if prev[0] != mp or prev[1] != cb:',
      '        if prev[0] != mp:')]),
    ("REQ-35", [("server.py",
      '                or doc["digest"] != digest(doc["journal"]):',
      '                or False:')]),
]


# Corrected faults added after the stage 1 batch on fa8eece0 (see AUDIT.md):
#  REQ-7 (wide window): the race window sits between the exploited check and its effect, so
#    two different-key requests can both pass and both return 200. The original REQ-7 fault only
#    widened the window before the idempotency check, which no request can race through.
#  REQ-17 (stale before state): stale_time must come before the state check. The original
#    REQ-17 fault swapped body and key checks, both of which return 422 validation_failed, so
#    no status or code changes and the fault is observably equivalent.
EXTRA = [
    ("REQ-7", "REQ-7-wide-window", [("server.py", '            with LOCK:\n', '            if True:\n'),
      ("server.py",
       '        if STATE.advs[aid]["exploited_day"] is not None:\n            raise Api(409, "already_exploited", "already exploited")\n',
       '        if STATE.advs[aid]["exploited_day"] is not None:\n            raise Api(409, "already_exploited", "already exploited")\n'
       '        __import__("time").sleep(0.05)\n')]),
    ("REQ-17", "REQ-17-stale-after-state", [("server.py",
      '        if data["day"] < STATE.highest:\n            raise Api(409, "stale_time", "day is lower than the highest accepted day")\n'
      '        effect, respond = execute(data)\n',
      '        effect, respond = execute(data)\n'
      '        if data["day"] < STATE.highest:\n            raise Api(409, "stale_time", "day is lower than the highest accepted day")\n')]),
]


def blob(cand, path):
    return subprocess.run(["git", "show", f"{cand}:{S}{path}"], capture_output=True, text=True,
                          check=True).stdout


def main(argv):
    cand, outdir, listfile = argv
    os.makedirs(outdir, exist_ok=True)
    lines = []
    for req, edits in [(r, e) for r, e in EDITS] + [(r, e) for r, _n, e in EXTRA]:
        per_file = {}
        for path, old, new in edits:
            text = per_file.get(path) or blob(cand, path)
            n = text.count(old)
            if n != 1:
                sys.exit(f"{req}: {path}: expected one match, found {n}")
            per_file[path] = text.replace(old, new, 1)
        chunks = []
        for path in sorted(per_file):
            orig = blob(cand, path).splitlines(keepends=True)
            new = per_file[path].splitlines(keepends=True)
            body = "".join(difflib.unified_diff(orig, new, f"a/{S}{path}", f"b/{S}{path}"))
            chunks.append(f"diff --git a/{S}{path} b/{S}{path}\n" + body)
        name = req
        for r, n, e in EXTRA:
            if e is edits:
                name = n
        patch = os.path.join(outdir, f"{name}.patch")
        with open(patch, "w") as f:
            f.write("".join(chunks))
        lines.append(f"{req} {os.path.relpath(patch, os.path.dirname(os.path.abspath(listfile)))}")
    with open(listfile, "w") as f:
        f.write("# requirement and patch path, one fault each; generated by make_faults.py\n")
        f.write("\n".join(lines) + "\n")
    print(f"wrote {len(lines)} faults")


if __name__ == "__main__":
    main(sys.argv[1:])
