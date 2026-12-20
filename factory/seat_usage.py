#!/usr/bin/env python3
"""Tokens each seat used in one practice room, read from the Claude Code session logs.

Usage: python3 factory/seat_usage.py --since 2026-12-15T00:23:00Z --until 2026-12-15T01:05:00Z [--push]

Read only. Counts every assistant message whose timestamp falls in the window, once per
message id, and names the seat by the first line of its mandate that appears in the session
(earliest one wins). Prints, per seat: model, turns, the first turn's context size, tokens by
kind and the dollar equivalent at first-party prices. No transcript text is printed or pushed.
With --push it writes the table to the run-status branch as seat-usage.txt.
With --planner-max N it ends with a line saying whether the planner made N calls or fewer
in the window, and exits 1 when it made more (the usage target is under 45 planner calls).
"""
import argparse, json, pathlib, subprocess, sys

SIGNS = {
    "planner": "Turning the job message into an ordered list of stages",
    "tester": "Black-box acceptance tests written from the stage spec",
    "builder": "The application source for each stage, inside stage-N/",
    "interface": "Every page or screen a person uses in the stage",
    "optimizer": "The decision module the planner assigns",
    "verifier": "The only VERIFY PASS or VERIFY FAIL for each stage",
    "auditor": "Proving that the checks can catch a broken build",
}
# Dollars per million tokens, copied from the official harness/usage.py PRICES.
PRICES = {
    "claude-opus-5-5": (4.0, 5.0, 0.20, 20.0),
    "claude-sonnet-5-5": (2.0, 2.5, 0.10, 10.0),
    "claude-haiku-5-5": (0.10, 0.125, 0.01, 0.50),
    "claude-fable-5-2": (8.0, 10.0, 0.20, 40.0),
}
FIELDS = ("input", "cache_write", "cache_read", "output")


def seat_of(text):
    hits = [(text.find(sign), seat) for seat, sign in SIGNS.items() if sign in text]
    return min(hits)[1] if hits else "other"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", required=True)
    ap.add_argument("--until", required=True)
    ap.add_argument("--push", action="store_true")
    ap.add_argument("--planner-max", type=int, default=None)
    a = ap.parse_args()
    rows = {}
    homes = [h for h in pathlib.Path.home().glob(".claude*") if h.is_dir()]
    for home in homes:
        for path in home.glob("projects/*/*.jsonl"):
            text = path.read_text(errors="replace")
            seen, sess = set(), None
            for line in text.splitlines():
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                m = r.get("message") or {}
                u, model, ts = m.get("usage"), m.get("model"), r.get("timestamp", "")
                if r.get("type") != "assistant" or not u or not model or model.startswith("<"):
                    continue
                if not (a.since <= ts <= a.until) or m.get("id") in seen:
                    continue
                seen.add(m.get("id"))
                t = (u.get("input_tokens") or 0, u.get("cache_creation_input_tokens") or 0,
                     u.get("cache_read_input_tokens") or 0, u.get("output_tokens") or 0)
                if sess is None:
                    seat = seat_of(text)
                    sess = rows.setdefault((seat, model), {"sessions": 0, "turns": 0,
                                                            "first_ctx": [], **dict.fromkeys(FIELDS, 0)})
                    sess["sessions"] += 1
                    sess["first_ctx"].append(t[0] + t[1] + t[2])
                sess["turns"] += 1
                for f, v in zip(FIELDS, t):
                    sess[f] += v
    out = [f"window {a.since} to {a.until}",
           f"{'seat':10} {'model':18} {'sess':>4} {'turns':>5} {'1st ctx':>8} {'input':>8} "
           f"{'cache_wr':>9} {'cache_rd':>10} {'output':>8} {'$ equiv':>8}"]
    total = 0.0
    for (seat, model), r in sorted(rows.items(), key=lambda kv: -sum(kv[1][f] for f in FIELDS)):
        p = PRICES.get(model)
        cost = sum(r[f] * p[i] for i, f in enumerate(FIELDS)) / 1e6 if p else float("nan")
        total += cost if p else 0
        out.append(f"{seat:10} {model[:18]:18} {r['sessions']:>4} {r['turns']:>5} "
                   f"{max(r['first_ctx']):>8} {r['input']:>8} {r['cache_write']:>9} "
                   f"{r['cache_read']:>10} {r['output']:>8} {cost:>8.2f}")
    out.append(f"total $ equiv {total:.2f} (first-party API prices; a plan's limit is not dollars)")
    over = False
    if a.planner_max is not None:
        calls = sum(r["turns"] for (seat, _), r in rows.items() if seat == "planner")
        over = calls > a.planner_max
        out.append(f"planner calls {calls}, target at most {a.planner_max}: {'OVER' if over else 'OK'}")
    report = "\n".join(out) + "\n"
    print(report, end="")
    if a.push:
        d = pathlib.Path.home() / "sf-dev/band-work/status-repo"
        if not (d / ".git").is_dir():
            sys.exit("no status repo at " + str(d))
        (d / "seat-usage.txt").write_text(report)
        sh = lambda *c: subprocess.run(["git", "-C", str(d), *c], check=False)
        sh("add", "seat-usage.txt")
        sh("-c", "user.name=status", "-c", "user.email=status@local", "commit", "-qm", "seat usage")
        sh("push", "-qf", "origin", "HEAD:run-status")
    if over:
        sys.exit(1)


if __name__ == "__main__":
    main()
