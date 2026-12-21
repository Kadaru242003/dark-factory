#!/usr/bin/env python3
"""Write one seeded fault per auditable stage 2 requirement (auditor, candidate 3de4048d).

Each fault is a text replacement applied to the candidate's stage-2 files, written as a unified
diff under evidence/stage-2/audit/patches/. Every replacement must match exactly once in the
candidate blob, or the script stops.
Usage: python3 evidence/stage-2/audit/make_faults.py <candidate> <out-dir> <faults-list>
Run from the repository root so the list paths are repository-relative.
"""
import difflib
import os
import subprocess
import sys

S = "stage-2/"
SERVER, VERSIONS, POLICY, DASH = "server.py", "versions.py", "planner_policy.py", "dashboard.py"

# (requirement, fault name, [(file, old, new), ...]); old must occur exactly once in the candidate file.
FAULTS = [
    ("REQ-1", "REQ-1", [(SERVER,
      '{(p.get("ecosystem", "plain"), p["package"]): p["version"] for p in e["packages"]}',
      '{("plain", p["package"]): p["version"] for p in e["packages"]}')]),
    ("REQ-2", "REQ-2", [(SERVER,
      '    eco = b.get("ecosystem", "plain")\n    if not isinstance(eco, str)',
      '    eco = b.get("ecosystem", "wren")\n    if not isinstance(eco, str)')]),
    ("REQ-3", "REQ-3", [(SERVER,
      '"packages": [{"ecosystem": p[0], "package": p[1], "version": d["packages"][p]}',
      '"packages": [{"package": p[1], "version": d["packages"][p]}')]),
    ("REQ-4", "REQ-4", [(SERVER,
      '                             for p in sorted(d["packages"])],',
      '                             for p in sorted(d["packages"], key=lambda q: q[1])],')]),
    ("REQ-5", "REQ-5", [(SERVER,
      '        if eco_f is not None and e["ecosystem"] != eco_f:',
      '        if False:')]),
    ("REQ-6", "REQ-6", [(VERSIONS,
      'or len(text) > 64:',
      'or len(text) > 9999:')]),
    ("REQ-7", "REQ-7", [(SERVER,
      '        if versions.key(d["ecosystem"], d["version"]) in STATE.releases.get((d["ecosystem"], d["package"]), {}):',
      '        if d["version"] in [v[0] for v in STATE.releases.get((d["ecosystem"], d["package"]), {}).values()]:')]),
    ("REQ-8", "REQ-8", [(SERVER,
      '"version": rel[0], "day": d["day"]}',
      '"version": d["version"], "day": d["day"]}')]),
    ("REQ-9", "REQ-9", [(VERSIONS,
      '_NUM = r"(?:0|[1-9][0-9]{0,8})"',
      '_NUM = r"(?:0|[1-9][0-9]{0,9})"')]),
    ("REQ-10", "REQ-10", [(VERSIONS,
      '    return tuple(int(g) for g in m.groups()) if m else None',
      '    return tuple(int(g) for g in m.groups()[:2]) if m else None')]),
    ("REQ-11", "REQ-11", [(VERSIONS,
      '            if not _NUMONLY.fullmatch(ident):',
      '            if False:')]),
    ("REQ-12", "REQ-12", [(VERSIONS,
      '        return core + ((1,),)',
      '        return core + ((-1,),)')]),
    ("REQ-13", "REQ-13", [(VERSIONS,
      '    m = _HERON.fullmatch(t)',
      '    m = _HERON.match(t)')]),
    ("REQ-14", "REQ-14", [(VERSIONS,
      '_SUFFIX_RANK = {"dev": 0, "a": 1, "b": 2, "rc": 3, "post": 5}',
      '_SUFFIX_RANK = {"dev": 0, "a": 2, "b": 1, "rc": 3, "post": 5}')]),
    ("REQ-15", "REQ-15", [(VERSIONS,
      '_CRANE_PART = re.compile(r"[0-9A-Za-z.+~]+")',
      '_CRANE_PART = re.compile(r"[0-9A-Za-z.+~_]+")')]),
    ("REQ-16", "REQ-16", [(VERSIONS,
      '    if c == "~":\n        return -1',
      '    if c == "~":\n        return 300')]),
    ("REQ-17", "REQ-17", [(POLICY,
      '(dep_id, pkg) if eco == "plain" else None)',
      '(dep_id, pkg))')]),
    ("REQ-18", "REQ-18", [(POLICY,
      '        m = marginal(top[4])\n',
      '        m = marginal(top[4])\n        if m is not None and m <= 0:\n            break\n')]),
    ("REQ-19", "REQ-19", [(SERVER,
      'roles, handler = ("feed",), lambda i: ep_yank(i, headers, raw)',
      'roles, handler = ("feed", "scanner"), lambda i: ep_yank(i, headers, raw)')]),
    ("REQ-20", "REQ-20", [(SERVER,
      '        live = sorted(k for k in vs if (eco, pkg, k) not in st.yanked)',
      '        live = sorted(vs)')]),
    ("REQ-21", "REQ-21", [(SERVER,
      '        if not is_int(f) or f < day or not is_int(u) or u < f:',
      '        if not is_int(f) or f < day - 1 or not is_int(u) or u < f:')]),
    ("REQ-22", "REQ-22", [(SERVER,
      'any(a <= day <= b for a, b in x["freezes"])',
      'any(a <= day < b for a, b in x["freezes"])')]),
    ("REQ-23", "REQ-23", [(SERVER,
      '    STATE = st\n    return 204, None',
      '    st.highest = 0\n    STATE = st\n    return 204, None')]),
    ("REQ-24", "REQ-24", [(DASH,
      '<html lang="en">',
      '<html lang="en">\n<link rel="stylesheet" href="https://cdn.example.test/style.css">')]),
    ("REQ-25", "REQ-25", [(DASH,
      '    errorBox.textContent = message;\n    errorBox.hidden = false;',
      '    errorBox.textContent = message;\n    errorBox.hidden = true;')]),
    ("REQ-26", "REQ-26", [(DASH,
      '    field("summary-risk", summary.risk);',
      '    field("summary-risk", summary.risk + ".0");')]),
    ("REQ-27", "REQ-27", [(DASH,
      '          <option value="crane">crane</option>\n',
      '')]),
    ("REQ-28", "REQ-28", [(DASH,
      '  var ROWS = 50;',
      '  var ROWS = 49;')]),
    ("REQ-29", "REQ-29", [(DASH,
      '"exposure-" + key + "-state"',
      '"exposure-" + key + "-status"')]),
    ("REQ-30", "REQ-30", [(DASH,
      '<div id="fleet" hidden>',
      '<div id="fleet">'),
      (DASH,
      '  var opened = false, ticket = 0;',
      '  var opened = false, ticket = 0;\n  document.querySelector(\'[data-testid="summary-day"]\').textContent = "0";')]),
    ("REQ-31", "REQ-31", [(POLICY,
      '    return pos if pos > 0 else max(gains)',
      '    return -pos if pos > 0 else max(gains)')]),
]


def blob(cand, path):
    return subprocess.run(["git", "show", f"{cand}:{S}{path}"], capture_output=True, text=True,
                          check=True).stdout


def main(argv):
    cand, outdir, listfile = argv
    os.makedirs(outdir, exist_ok=True)
    lines = []
    for req, name, edits in FAULTS:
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
        patch = os.path.join(outdir, f"{name}.patch")
        with open(patch, "w") as f:
            f.write("".join(chunks))
        lines.append(f"{req} {patch}")
    with open(listfile, "w") as f:
        f.write(f"# requirement and patch path, one fault each; generated by make_faults.py at {cand}\n")
        f.write("\n".join(lines) + "\n")
    print(f"wrote {len(lines)} faults")


if __name__ == "__main__":
    main(sys.argv[1:])
