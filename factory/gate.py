#!/usr/bin/env python3
"""The close gate: decide from committed evidence alone whether a stage may close.

Usage: python3 factory/gate.py <stage> <candidate> [evidence-ref]
       (factory/gate.sh is the same thing)

Reads files as committed at evidence-ref (default HEAD), never the working tree, and
checks, for the candidate commit:
  1. the candidate is an ancestor of evidence-ref, and stage-N/ is identical in both,
     so the evidence commit adds evidence and nothing else to the product;
  2. evidence/stage-N/<candidate8>/summary.json is for that exact commit, and shows
     build, start and spec tests passing with tests run, none failed, none skipped,
     the organiser harness run and passed, and the PORT check not failed;
  3. browser tests ran and passed with none skipped, whenever stage-N/tests/browser
     exists at the candidate or the requirement map mentions a browser;
  4. every requirement listed under "## Requirements" in plans/stage-N.md has a
     "caught" fault at the candidate in evidence/stage-N/faults.csv, or a line in
     evidence/stage-N/not-auditable.csv with a written reason (15+ characters);
     no fault at the candidate was "missed"; at least one fault was caught;
  5. evidence/stage-N/SCORE.json (factory/rescore.py) passed for the candidate on
     20 or more fresh seeds, unless the plan says "Scored choice: none".
Prints one line per check and ends with "GATE PASS stage N candidate <sha> at <ref>"
(exit 0) or "GATE FAIL stage N ..." (exit 1). Standard library only.
"""
import csv
import io
import json
import re
import subprocess
import sys

MIN_REASON = 15
MIN_SEEDS = 20
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def git(*args, check=True):
    p = subprocess.run(["git", *args], capture_output=True, text=True)
    if check and p.returncode != 0:
        raise RuntimeError(p.stderr.strip() or f"git {' '.join(args)} failed")
    return p


def show(ref, path):
    p = git("show", f"{ref}:{path}", check=False)
    return p.stdout if p.returncode == 0 else None


def requirement_ids(plan):
    """IDs listed under the '## Requirements' heading: '- ID: text', '- **ID**: text' or '| ID | text |'."""
    ids, inside = [], False
    for line in plan.splitlines():
        if re.match(r"^#{1,6}\s", line):
            inside = bool(re.match(r"^##\s+Requirements\b", line, re.I))
            continue
        if not inside:
            continue
        m = re.match(r"^\s*(?:[-*]\s+|\|\s*)(?:\*\*|`)?([^\s:|*`]+)(?:\*\*|`)?\s*[:|]", line)
        if m:
            rid = m.group(1).strip()
            if ID_RE.match(rid) and re.search(r"\d", rid) and not set(rid) <= set("-:"):
                if rid not in ids:
                    ids.append(rid)
    return ids


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    stage = argv[0]
    ref_arg = argv[2] if len(argv) > 2 else "HEAD"
    fails, notes = [], []

    def ok(msg):
        print(f"ok   {msg}")

    def bad(msg):
        print(f"FAIL {msg}")
        fails.append(msg)

    try:
        cand = git("rev-parse", argv[1] + "^{commit}").stdout.strip()
        ref = git("rev-parse", ref_arg + "^{commit}").stdout.strip()
    except RuntimeError as e:
        print(f"FAIL unknown commit: {e}")
        print(f"GATE FAIL stage {stage} candidate {argv[1]}")
        return 1
    short = cand[:8]
    sdir = f"stage-{stage}"
    edir = f"evidence/stage-{stage}"

    # 1. ancestry and an unchanged product
    if git("merge-base", "--is-ancestor", cand, ref, check=False).returncode == 0:
        ok(f"candidate {short} is in the history of {ref[:8]}")
    else:
        bad(f"candidate {short} is not an ancestor of {ref[:8]}")
    if git("diff", "--quiet", cand, ref, "--", sdir + "/", check=False).returncode == 0:
        ok(f"{sdir}/ is the same at the candidate and at {ref[:8]}")
    else:
        bad(f"{sdir}/ changed after the candidate; verify the newer commit instead")

    # 2. verify.sh summary for the exact commit
    raw = show(ref, f"{edir}/{short}/summary.json")
    s = {}
    if raw is None:
        bad(f"no committed {edir}/{short}/summary.json")
    else:
        try:
            s = json.loads(raw)
        except ValueError:
            bad(f"{edir}/{short}/summary.json is not valid JSON")
    if s:
        checks = [
            (s.get("commit") == cand, "summary is for the exact candidate commit"),
            (s.get("build") == "pass", "image builds from a clean clone"),
            (s.get("ready") == "pass", "service starts with no network"),
            (s.get("spec_tests") == "pass", "spec tests pass"),
            (int(s.get("spec_tests_run", 0) or 0) > 0, f"spec tests ran ({s.get('spec_tests_run', 0)})"),
            (int(s.get("spec_tests_failed", 1) or 0) == 0, "no spec test failed"),
            ("spec_tests_skipped" in s and int(s.get("spec_tests_skipped") or 0) == 0,
             "no spec test skipped (the summary must record skips)"),
            (s.get("organiser_harness") == "pass", f"organiser harness ran and passed ({s.get('organiser_harness', 'absent')})"),
            (s.get("port_env") != "fail", f"PORT check not failed ({s.get('port_env', 'absent')})"),
            (s.get("browser_tests") != "fail", f"browser suite not failed ({s.get('browser_tests', 'absent')})"),
        ]
        for good, msg in checks:
            (ok if good else bad)(msg)

    # 3. browser tests, when the stage has a page
    has_browser_dir = bool(git("ls-tree", "-d", "--name-only", cand, f"{sdir}/tests/browser", check=False).stdout.strip())
    reqmap = show(cand, f"{sdir}/tests/spec/REQUIREMENTS.md") or ""
    needs_browser = has_browser_dir or bool(re.search(r"\bbrowser\b", reqmap, re.I))
    if needs_browser:
        if not has_browser_dir:
            bad(f"the requirement map mentions a browser but {sdir}/tests/browser is missing")
        elif s and not (s.get("browser_tests") == "pass" and int(s.get("browser_tests_run", 0) or 0) > 0
                        and int(s.get("browser_tests_skipped", 1) or 0) == 0):
            bad(f"browser tests did not run and pass with none skipped ({s.get('browser_tests', 'absent')}, "
                f"run {s.get('browser_tests_run', 0)}, skipped {s.get('browser_tests_skipped', '?')})")
        elif s:
            ok(f"browser tests ran and passed ({s.get('browser_tests_run')})")
    else:
        ok("no browser suite needed for this stage")

    # 4. audit coverage. Bind the plan to the candidate, so a later evidence commit
    # cannot reduce the requirements or change whether the scored choice needs a rescore.
    plan_path = f"plans/stage-{stage}.md"
    plan_at_candidate = show(cand, plan_path)
    plan = show(ref, plan_path)
    if plan_at_candidate is None:
        bad(f"no committed {plan_path} at the candidate")
    elif plan is None:
        bad(f"no committed {plan_path} at evidence ref {ref[:8]}")
    elif plan != plan_at_candidate:
        bad(f"{plan_path} changed after the candidate; verify a newer candidate instead")
    else:
        ok(f"{plan_path} is unchanged from candidate {short} to evidence {ref[:8]}")
    plan = plan_at_candidate
    ids = requirement_ids(plan) if plan else []
    if plan is not None:
        if not ids:
            bad(f"plans/stage-{stage}.md has no '## Requirements' list with requirement IDs")
        else:
            ok(f"{len(ids)} requirements in the plan: {', '.join(ids)}")
    caught, missed = set(), []
    fc = show(ref, f"{edir}/faults.csv") or ""
    for row in csv.reader(io.StringIO(fc)):
        if len(row) < 9 or row[8].strip() != cand:
            continue
        verdict, req = row[4].strip(), row[1].strip()
        if verdict == "caught":
            caught.add(req)
        elif verdict == "missed":
            missed.append(f"{req} ({row[2].strip()})")
    na = {}
    nac = show(ref, f"{edir}/not-auditable.csv") or ""
    for row in csv.reader(io.StringIO(nac)):
        if len(row) >= 2 and row[0].strip() and row[0].strip().lower() not in ("requirement", "req", "id"):
            na[row[0].strip()] = ",".join(row[1:]).strip()
    if not caught:
        bad(f"no fault was caught at {short}; run factory/fault_batch.py for this candidate")
    if missed:
        bad(f"faults missed at {short}: {'; '.join(missed)}; the tests for those requirements are too weak")
    uncovered, weak = [], []
    for rid in ids:
        if rid in caught:
            continue
        if rid in na:
            if len(na[rid]) < MIN_REASON:
                weak.append(rid)
            continue
        uncovered.append(rid)
    if ids:
        if uncovered:
            bad(f"requirements with no caught fault and no not-auditable reason: {', '.join(uncovered)}")
        if weak:
            bad(f"not-auditable reasons too short (under {MIN_REASON} characters): {', '.join(weak)}")
        if not uncovered and not weak:
            n_na = sum(1 for r in ids if r not in caught)
            ok(f"audit covers every requirement: {len(ids) - n_na} caught, {n_na} not auditable with a reason")
            if n_na * 2 > len(ids):
                notes.append(f"note: more than half the requirements are marked not auditable ({n_na} of {len(ids)})")

    # 5. independent rescore of the scored choice
    if plan is not None and re.search(r"Scored choice:\s*none\b", plan, re.I):
        ok("the plan says this stage has no scored choice")
    else:
        raw = show(ref, f"{edir}/SCORE.json")
        if raw is None:
            bad(f"no committed {edir}/SCORE.json (factory/rescore.py), and the plan does not say 'Scored choice: none'")
        else:
            try:
                sc = json.loads(raw)
            except ValueError:
                sc = {}
                bad(f"{edir}/SCORE.json is not valid JSON")
            if sc:
                if sc.get("commit") != cand:
                    bad(f"SCORE.json is for {str(sc.get('commit'))[:8]}, not the candidate")
                elif sc.get("result") != "pass":
                    bad(f"rescore failed: {sc.get('reason', 'see SCORE.md')}")
                elif int(sc.get("seed_count", 0) or 0) < MIN_SEEDS:
                    bad(f"rescore used {sc.get('seed_count')} seeds, fewer than {MIN_SEEDS}")
                else:
                    ok(f"rescore passed on {sc.get('seed_count')} fresh seeds, never worse than the baseline")

    for n in notes:
        print(n)
    if fails:
        print(f"GATE FAIL stage {stage} candidate {cand} at {ref} ({len(fails)} problems)")
        return 1
    print(f"GATE PASS stage {stage} candidate {cand} at {ref}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
