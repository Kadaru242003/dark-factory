#!/usr/bin/env python3
"""Independent rescore of a scored choice: candidate against the spec's baseline on
fresh seeds the optimizer never saw.

Usage:
  python3 factory/rescore.py --stage N --commit SHA --cmd 'TEMPLATE' [--direction lower|higher]
         [--seeds 24] [--salt TEXT] [--seed-max 2147483647] [--time-limit SECONDS]
         [--timeout 600] [--out evidence/stage-N]

TEMPLATE is a shell command run from a clean clone of the candidate commit, with
{seed} and {policy} filled in; {policy} is "baseline" or "candidate". Its last
output line must be JSON: {"value": number, "rule_breaks": int (optional),
"seconds": number (optional)}. The job's own simulator or scoring tool belongs here.

Seeds are sha256(salt:commit:i) mod seed-max. The salt is random unless given, and is
written to SCORE.json afterwards, so anyone can rerun the same seeds later, while the
optimizer cannot know them while it tunes.

The strict baseline rule: the result is a FAIL if, on any single seed, the candidate
is worse than the baseline, breaks a rule, or fails to run; or if any candidate run
takes more than half the time limit. Writes SCORE.json and SCORE.md to --out.
Exit 0 on pass, 1 on fail. Standard library only.
"""
import argparse
import datetime
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time


def seeds_for(salt, commit, n, seed_max):
    return [int(hashlib.sha256(f"{salt}:{commit}:{i}".encode()).hexdigest(), 16) % seed_max for i in range(n)]


def run_one(template, cwd, seed, policy, timeout):
    cmd = template.replace("{seed}", shlex.quote(str(seed))).replace("{policy}", shlex.quote(policy))
    t0 = time.time()
    try:
        p = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"timed out after {timeout}s", "seconds": round(time.time() - t0, 3)}
    took = time.time() - t0
    lines = [l for l in p.stdout.strip().splitlines() if l.strip()]
    if p.returncode != 0 or not lines:
        return {"ok": False, "error": f"exit {p.returncode}: {(p.stderr or p.stdout).strip()[-200:]}", "seconds": round(took, 3)}
    try:
        data = json.loads(lines[-1])
        value = float(data["value"])
    except (ValueError, KeyError, TypeError):
        return {"ok": False, "error": "last line is not JSON with a numeric value", "seconds": round(took, 3)}
    return {"ok": True, "value": value, "rule_breaks": int(data.get("rule_breaks", 0) or 0),
            "seconds": round(max(took, float(data.get("seconds", 0) or 0)), 3)}


def main(argv):
    ap = argparse.ArgumentParser(description="Rescore a scored choice on fresh seeds.")
    ap.add_argument("--stage", required=True)
    ap.add_argument("--commit", required=True)
    ap.add_argument("--cmd", required=True)
    ap.add_argument("--direction", choices=["lower", "higher"], default="lower")
    ap.add_argument("--seeds", type=int, default=24)
    ap.add_argument("--salt", default=None)
    ap.add_argument("--seed-max", type=int, default=2147483647)
    ap.add_argument("--time-limit", type=float, default=None)
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)

    repo = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True).stdout.strip()
    commit = subprocess.run(["git", "rev-parse", a.commit + "^{commit}"], capture_output=True, text=True, check=True).stdout.strip()
    out = a.out or os.path.join(repo, "evidence", f"stage-{a.stage}")
    os.makedirs(out, exist_ok=True)
    salt = a.salt or os.urandom(16).hex()
    seeds = seeds_for(salt, commit, a.seeds, a.seed_max)

    work = tempfile.mkdtemp(prefix="df-rescore.")
    rows, problems = [], []
    try:
        subprocess.run(["git", "clone", "--quiet", repo, os.path.join(work, "repo")], check=True)
        subprocess.run(["git", "-C", os.path.join(work, "repo"), "checkout", "--quiet", commit], check=True)
        cwd = os.path.join(work, "repo")
        for seed in seeds:
            b = run_one(a.cmd, cwd, seed, "baseline", a.timeout)
            c = run_one(a.cmd, cwd, seed, "candidate", a.timeout)
            row = {"seed": seed, "baseline": b, "candidate": c, "verdict": "ok"}
            if not b["ok"]:
                row["verdict"] = "baseline did not run: " + b["error"]
            elif not c["ok"]:
                row["verdict"] = "candidate did not run: " + c["error"]
            elif c["rule_breaks"] > 0:
                row["verdict"] = f"candidate broke {c['rule_breaks']} rule(s)"
            elif (a.direction == "lower" and c["value"] > b["value"]) or (a.direction == "higher" and c["value"] < b["value"]):
                row["verdict"] = "candidate worse than baseline"
            elif a.time_limit and c["seconds"] > a.time_limit / 2:
                row["verdict"] = f"candidate took {c['seconds']}s, over half the {a.time_limit}s limit"
            if row["verdict"] != "ok":
                problems.append(f"seed {seed}: {row['verdict']}")
            rows.append(row)
    finally:
        shutil.rmtree(work, ignore_errors=True)

    result = "pass" if not problems and rows else "fail"
    good = [r for r in rows if r["baseline"].get("ok") and r["candidate"].get("ok")]
    better = sum(1 for r in good if (r["candidate"]["value"] < r["baseline"]["value"]) == (a.direction == "lower")
                 and r["candidate"]["value"] != r["baseline"]["value"])
    ties = sum(1 for r in good if r["candidate"]["value"] == r["baseline"]["value"])
    score = {
        "stage": int(a.stage) if str(a.stage).isdigit() else a.stage,
        "commit": commit,
        "result": result,
        "reason": "; ".join(problems[:5]) if problems else "never worse than the baseline on any seed",
        "rule": "strict: worse than the baseline on any seed, any rule break, any failed run or a run over half the time limit is a FAIL",
        "direction": a.direction,
        "seed_count": len(seeds),
        "salt": salt,
        "seed_max": a.seed_max,
        "seeds": seeds,
        "time_limit": a.time_limit,
        "cmd": a.cmd,
        "better": better,
        "ties": ties,
        "baseline_total": round(sum(r["baseline"]["value"] for r in good), 6),
        "candidate_total": round(sum(r["candidate"]["value"] for r in good), 6),
        "generated": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "per_seed": rows,
    }
    with open(os.path.join(out, "SCORE.json"), "w") as f:
        json.dump(score, f, indent=1)
        f.write("\n")
    md = [f"# Rescore, stage {a.stage}", "",
          f"Candidate {commit[:8]}, {len(seeds)} fresh seeds (salt {salt}), {a.direction} is better.",
          f"Result: {result.upper()}. {score['reason']}.",
          f"Better on {better}, tied on {ties}. Totals: baseline {score['baseline_total']}, candidate {score['candidate_total']}.", "",
          "| Seed | Baseline | Candidate | Candidate seconds | Verdict |", "|---|---|---|---|---|"]
    for r in rows:
        md.append(f"| {r['seed']} | {r['baseline'].get('value', '-')} | {r['candidate'].get('value', '-')} | "
                  f"{r['candidate'].get('seconds', '-')} | {r['verdict']} |")
    with open(os.path.join(out, "SCORE.md"), "w") as f:
        f.write("\n".join(md) + "\n")
    print(f"RESCORE {result.upper()} stage {a.stage} candidate {commit[:8]} on {len(seeds)} seeds: {score['reason']}")
    return 0 if result == "pass" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
