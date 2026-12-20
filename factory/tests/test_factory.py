#!/usr/bin/env python3
"""Offline acceptance tests for the factory's own tools. No model, no Band, no network
at test time (Docker builds the fixture from the local python:3.13-slim image).

Run: factory/tests/run_all.sh   (needs Docker running and python:3.13-slim pulled)

Each test class covers one fix:
  VerifyGate       verify.sh rejects skipped, empty and expected-failure suites, runs the
                   harness and browser suites, and isolates concurrent runs
  FaultLedger      fault_check.sh and fault_batch.py count only requirement-specific catches
                   on an otherwise passing candidate
  CloseGate        gate.py checks complete audit coverage and every other close condition
  Rescore          rescore.py keeps the strict baseline rule on fresh, reproducible seeds
  Watcher          only a first-line VERIFY PASS from the verifier, backed by the gate, closes
  Usage            the usage changes are in the mandates, and seat_usage.py checks planner calls
  Recovery         run_stage.sh and resume_room.sh refuse double dispatch, judged rooms and
                   working seats, and keep practice-only tools out of the result repository
  Docs             docs match the mandates, ADRs are in order, no em dashes, commit lanes
"""
import csv
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone

HERE = pathlib.Path(__file__).resolve().parent
FACTORY = HERE.parent
STARTER = FACTORY.parent
FIXTURE = HERE / "fixture"
ROOT = pathlib.Path(tempfile.mkdtemp(prefix="df-tests."))
sys.path.insert(0, str(FACTORY))

import watch_room  # noqa: E402
import fresh_stage  # noqa: E402
import rescore  # noqa: E402


# Run variables an operator exports in their own shell before a judged stage. Tests set the ones
# they need; inheriting the rest made a test that removes WEEKLY_LEFT_PCT see the operator's 90%.
RUN_VARIABLES = (
    "WEEKLY_LEFT_PCT", "FIVE_HOUR_LEFT_PCT", "ALLOW_WEEKLY_LIMIT_RISK", "CONFIRM_STAGE_USAGE",
    "RESULT_NAME", "JUDGED", "FRESH_STAGE_SESSIONS", "MIN_LEFT_PCT", "FRESH_LEFT_PCT",
    "PRACTICE_WEEKLY_COSTS_FILE", "DISPATCH_FILE", "TRACK", "LEAD", "WATCH_LOG", "WATCH_STATUS",
    "WATCH_SILENT", "WATCH_LIMIT", "WATCH_ONCE", "WATCH_REPO", "WATCH_STAGE", "WATCH_SINCE",
    "MAX_ACTIVE_TOKENS", "HF_PLANNER_MODEL", "HF_TOKEN_FILE", "CONFIRM_REMOTE_PUSH",
    "FAULT_JOBS", "FAULT_TIMEOUT", "JUDGE_CLAUDE_CONFIG_DIR",
)


def sh(cmd, cwd=None, env=None, check=False, timeout=900):
    e = {k: v for k, v in os.environ.items() if k not in RUN_VARIABLES}
    e.update(env or {})
    p = subprocess.run(cmd, cwd=cwd, env=e, shell=isinstance(cmd, str), capture_output=True,
                       text=True, timeout=timeout)
    if check and p.returncode != 0:
        raise AssertionError(f"{cmd} failed ({p.returncode}):\n{p.stdout}\n{p.stderr}")
    return p


def git(repo, *args, author="setup"):
    env = {"GIT_AUTHOR_NAME": author, "GIT_AUTHOR_EMAIL": f"{author}@t.local",
           "GIT_COMMITTER_NAME": author, "GIT_COMMITTER_EMAIL": f"{author}@t.local"}
    return sh(["git", *args], cwd=repo, env=env, check=True).stdout.strip()


PLAN = """# Stage 1 plan

## Requirements
- REQ-1: the health path answers ok.
- REQ-2: an increment adds exactly one.

## Notes
Scored choice: none
"""


def make_repo(name, plan=PLAN):
    """A result repository with the fixture service as stage-1 and this factory's tools."""
    repo = ROOT / name
    if repo.exists():
        shutil.rmtree(repo)
    repo.mkdir(parents=True)
    git(repo, "init", "-q")
    shutil.copytree(FIXTURE / "stage-1", repo / "stage-1")
    (repo / "factory").mkdir()
    for f in FACTORY.iterdir():
        if f.is_file():
            shutil.copy2(f, repo / "factory" / f.name)
    (repo / "plans").mkdir()
    (repo / "plans" / "stage-1.md").write_text(plan)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "setup")
    return repo


def commit_change(repo, path, text, msg, author="builder"):
    p = repo / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    git(repo, "add", path, author=author)
    git(repo, "commit", "-qm", msg, author=author)
    return git(repo, "rev-parse", "HEAD")


def edited_patch(repo, path, old, new, name):
    """A patch file (outside the repo) that replaces old with new in path."""
    src = (repo / path).read_text()
    assert old in src, (path, old)
    tmp = ROOT / f"patchwork-{name}"
    if tmp.exists():
        shutil.rmtree(tmp)
    sh(["git", "clone", "-q", str(repo), str(tmp)], check=True)
    (tmp / path).write_text(src.replace(old, new))
    diff = sh(["git", "diff"], cwd=tmp, check=True).stdout
    out = ROOT / f"{name}.patch"
    out.write_text(diff)
    shutil.rmtree(tmp)
    return out


def verify(repo, commit="HEAD", env=None):
    e = {"VERIFY_OUT": str(ROOT / f"out-{repo.name}-{time.time_ns()}")}
    e.update(env or {})
    p = sh(["bash", "factory/verify.sh", "1", commit], cwd=repo, env=e)
    summary = json.loads((pathlib.Path(e["VERIFY_OUT"]) / "summary.json").read_text())
    failed = (pathlib.Path(e["VERIFY_OUT"]) / "failed-tests.txt").read_text()
    return p, summary, failed


def our_networks():
    out = sh(["docker", "network", "ls", "--format", "{{.Name}}"]).stdout.split()
    return {n for n in out if n.startswith("df-isolated-")}


SPEC = "stage-1/tests/spec/test_counter.py"


class VerifyGate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo = make_repo("verify")
        cls.base = git(cls.repo, "rev-parse", "HEAD")

    def test_clean_pass_records_zero_skips_and_removes_its_network(self):
        before = our_networks()
        p, s, failed = verify(self.repo, self.base)
        self.assertEqual(p.returncode, 0, p.stdout[-800:])
        self.assertEqual((s["spec_tests"], s["spec_tests_run"], s["spec_tests_skipped"]), ("pass", 2, 0))
        self.assertEqual(s["browser_tests"], "absent")
        self.assertEqual(failed, "")
        self.assertEqual(our_networks(), before)

    def test_all_skipped_suite_fails(self):
        src = (self.repo / SPEC).read_text()
        bad = src.replace("    def test_req_1", "    @unittest.skip('later')\n    def test_req_1").replace(
            "    def test_req_2", "    @unittest.skip('later')\n    def test_req_2")
        c = commit_change(self.repo, SPEC, bad, "skip all", author="tester")
        p, s, _ = verify(self.repo, c)
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(s["spec_tests"], "fail")
        self.assertEqual(s["spec_tests_skipped"], 2)
        self.assertIn("skipped 2 test(s)", p.stdout)

    def test_one_skipped_among_passing_fails(self):
        src = (FIXTURE / "stage-1/tests/spec/test_counter.py").read_text()
        bad = src.replace("    def test_req_2", "    @unittest.skip('flaky')\n    def test_req_2")
        c = commit_change(self.repo, SPEC, bad, "skip one", author="tester")
        p, s, _ = verify(self.repo, c)
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual((s["spec_tests_run"], s["spec_tests_skipped"]), (2, 1))

    def test_expected_failure_fails(self):
        src = (FIXTURE / "stage-1/tests/spec/test_counter.py").read_text()
        bad = src.replace("    def test_req_2", "    @unittest.expectedFailure\n    def test_req_2").replace(
            "before[\"value\"] + 1", "before[\"value\"] + 5")
        c = commit_change(self.repo, SPEC, bad, "xfail", author="tester")
        p, s, _ = verify(self.repo, c)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("expected failures", p.stdout)

    def test_empty_suite_fails(self):
        c = commit_change(self.repo, SPEC, "import unittest\n", "empty", author="tester")
        p, s, _ = verify(self.repo, c)
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(s["spec_tests_run"], 0)
        self.assertIn("ran no tests", p.stdout)

    def test_failing_test_names_are_recorded(self):
        src = (FIXTURE / "stage-1/app.py").read_text()
        c = commit_change(self.repo, "stage-1/app.py", src.replace("_count += 1", "_count += 2"), "break")
        commit_change(self.repo, SPEC, (FIXTURE / "stage-1/tests/spec/test_counter.py").read_text(), "restore", author="tester")
        p, s, failed = verify(self.repo)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("spec FAIL test_req_2_increment_adds_one", failed)
        self.assertNotIn("test_req_1", failed)
        commit_change(self.repo, "stage-1/app.py", src, "fix")

    def test_concurrent_runs_are_isolated(self):
        good = make_repo("conc-good")
        bad = make_repo("conc-bad")
        src = (bad / "stage-1/app.py").read_text()
        commit_change(bad, "stage-1/app.py", src.replace("_count += 1", "_count += 2"), "break")
        results = {}

        def go(name, repo):
            results[name] = verify(repo)
        ts = [threading.Thread(target=go, args=(n, r)) for n, r in (("good", good), ("bad", bad))]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertEqual(results["good"][0].returncode, 0, results["good"][0].stdout[-800:])
        self.assertNotEqual(results["bad"][0].returncode, 0)
        self.assertEqual(results["good"][2], "")
        self.assertIn("test_req_2", results["bad"][2])

    def test_browser_suite_without_its_image_fails(self):
        repo = make_repo("browser-missing")
        commit_change(repo, "stage-1/tests/browser/test_page.py",
                      "import unittest\nclass P(unittest.TestCase):\n    def test_req_1_page(self):\n        pass\n",
                      "browser", author="tester")
        p, s, _ = verify(repo, env={"BROWSER_RUNNER_IMAGE": "df-image-that-does-not-exist"})
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(s["browser_tests"], "fail")
        self.assertIn("is missing", p.stdout)

    def test_browser_suite_runs_and_skips_fail(self):
        repo = make_repo("browser-run")
        page = ("import os, unittest, urllib.request\nclass P(unittest.TestCase):\n"
                "    def test_req_1_page(self):\n"
                "        urllib.request.urlopen(os.environ['BASE_URL'] + '/health', timeout=5)\n")
        commit_change(repo, "stage-1/tests/browser/test_page.py", page, "browser", author="tester")
        p, s, _ = verify(repo, env={"BROWSER_RUNNER_IMAGE": "python:3.13-slim"})
        self.assertEqual(p.returncode, 0, p.stdout[-800:])
        self.assertEqual((s["browser_tests"], s["browser_tests_run"], s["browser_tests_skipped"]), ("pass", 1, 0))
        skipped = page.replace("    def test_req_1_page", "    @unittest.skip('no browser')\n    def test_req_1_page")
        commit_change(repo, "stage-1/tests/browser/test_page.py", skipped, "skip", author="tester")
        p, s, _ = verify(repo, env={"BROWSER_RUNNER_IMAGE": "python:3.13-slim"})
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(s["browser_tests"], "fail")

    def test_organiser_harness_runs_and_its_failure_fails(self):
        h = ROOT / "fake-harness"
        (h / "harness").mkdir(parents=True, exist_ok=True)
        (h / "harness" / "__init__.py").write_text("")
        (h / "harness" / "__main__.py").write_text(
            "import os, sys\nprint('fake harness', sys.argv[1:])\nsys.exit(int(open(os.path.join(os.path.dirname(__file__), 'rc')).read()))\n")
        repo = make_repo("harness")
        for rc, want_exit, want in (("0", 0, "pass"), ("1", 1, "fail")):
            (h / "harness" / "rc").write_text(rc)
            p, s, _ = verify(repo, env={"HARNESS_DIR": str(h), "HARNESS_TRACK": "t", "HARNESS_PYTHON": sys.executable})
            self.assertEqual(s["organiser_harness"], want)
            self.assertEqual(p.returncode != 0, want_exit == 1, p.stdout[-600:])


def read_rows(repo):
    f = repo / "evidence/stage-1/faults.csv"
    if not f.exists():
        return []
    with f.open() as fh:
        return list(csv.reader(fh))


class FaultLedger(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo = make_repo("faults")
        r = cls.repo
        cls.req2 = edited_patch(r, "stage-1/app.py", "_count += 1", "_count += 2", "req2")
        cls.req1 = edited_patch(r, "stage-1/app.py", '{"status": "ok"}', '{"status": "down"}', "req1")
        cls.harmless = edited_patch(r, "stage-1/RUN.md", "# Run", "# How to run", "harmless")
        cls.build = edited_patch(r, "stage-1/Dockerfile", 'CMD ["python", "app.py"]', 'CMD ["python", "missing.py"]', "build")
        cls.tests = edited_patch(r, SPEC, "before[\"value\"] + 1", "before[\"value\"] + 2", "tests")

    def check(self, patch, req, cand="HEAD", repo=None):
        repo = repo or self.repo
        p = sh(["bash", "factory/fault_check.sh", "1", str(patch), req, cand], cwd=repo)
        return p, read_rows(repo)[-1]

    def test_requirement_fault_is_caught_by_its_own_test(self):
        p, row = self.check(self.req2, "REQ-2")
        self.assertEqual(p.returncode, 0, p.stdout[-800:])
        self.assertEqual(len(row), 9)
        self.assertEqual(row[4], "caught")
        self.assertIn("test_req_2", row[6])
        self.assertEqual(row[7], "pass")
        self.assertEqual(row[8], git(self.repo, "rev-parse", "HEAD"))

    def test_fault_caught_only_by_another_requirement_does_not_count(self):
        p, row = self.check(self.req2, "REQ-1")
        self.assertEqual(row[4], "caught-other")
        self.assertEqual(p.returncode, 1)

    def test_harmless_patch_is_missed(self):
        p, row = self.check(self.harmless, "REQ-1")
        self.assertEqual(row[4], "missed")

    def test_build_breaking_patch_is_not_a_catch(self):
        p, row = self.check(self.build, "REQ-1")
        self.assertEqual(row[4], "caught-build")

    def test_patch_touching_tests_is_refused(self):
        p, row = self.check(self.tests, "REQ-2")
        self.assertEqual((p.returncode, row[4]), (2, "refused-patch"))

    def test_failing_base_refuses_every_fault(self):
        repo = make_repo("faults-badbase")
        src = (repo / SPEC).read_text()
        commit_change(repo, SPEC, src + "\n\nclass Broken(unittest.TestCase):\n    def test_other_always_fails(self):\n        self.fail('x')\n",
                      "always failing test", author="tester")
        harmless = edited_patch(repo, "stage-1/RUN.md", "# Run", "# How to run", "harmless-badbase")
        p, row = self.check(harmless, "REQ-2", repo=repo)
        self.assertEqual((p.returncode, row[4], row[7]), (2, "refused-base", "fail"))

    def test_batch_runs_every_fault_against_one_candidate(self):
        repo = make_repo("faults-batch")
        lst = ROOT / "faults.txt"
        lst.write_text(f"# all requirements\nREQ-1 {self.req1}\nREQ-2 {self.req2}\n")
        p = sh([sys.executable, "factory/fault_batch.py", "1", str(lst)], cwd=repo, env={"FAULT_JOBS": "2"})
        self.assertEqual(p.returncode, 0, p.stdout[-1200:])
        self.assertIn("caught 2", p.stdout)
        verdicts = sorted((r[1], r[4]) for r in read_rows(repo))
        self.assertEqual(verdicts, [("REQ-1", "caught"), ("REQ-2", "caught")])
        self.assertTrue((repo / "evidence/stage-1/fault-base").is_dir())


def write_evidence(repo, cand, summary=None, rows=None, na=None, score=None, commit=True):
    ev = repo / "evidence/stage-1"
    (ev / cand[:8]).mkdir(parents=True, exist_ok=True)
    s = {"stage": 1, "commit": cand, "build": "pass", "ready": "pass", "spec_tests": "pass",
         "spec_tests_run": 2, "spec_tests_failed": 0, "spec_tests_skipped": 0,
         "browser_tests": "absent", "browser_tests_run": 0, "browser_tests_failed": 0,
         "browser_tests_skipped": 0, "organiser_harness": "pass", "port_env": "pass"}
    s.update(summary or {})
    for k in [k for k, v in s.items() if v is None]:
        del s[k]
    (ev / cand[:8] / "summary.json").write_text(json.dumps(s))
    if rows is None:
        rows = [("REQ-1", "caught"), ("REQ-2", "caught")]
    with open(ev / "faults.csv", "w") as f:
        for req, verdict, *rest in rows:
            c = rest[0] if rest else cand
            f.write(f"2026-12-15T00:00:00Z,{req},{req}.patch,{c[:8]},{verdict},abc,test_x,pass,{c}\n")
    if na is not None:
        (ev / "not-auditable.csv").write_text("requirement,reason\n" + "".join(f"{r},{why}\n" for r, why in na))
    if score is not None:
        (ev / "SCORE.json").write_text(json.dumps(score))
    if commit:
        git(repo, "add", "evidence", author="verifier")
        git(repo, "commit", "-qm", "evidence", author="verifier")
    return git(repo, "rev-parse", "HEAD")


class CloseGate(unittest.TestCase):
    def fresh(self, plan=PLAN):
        repo = make_repo("gate", plan)
        return repo, git(repo, "rev-parse", "HEAD")

    def gate(self, repo, cand, ref="HEAD"):
        return sh([sys.executable, "factory/gate.py", "1", cand, ref], cwd=repo)

    def assertGate(self, p, passed):
        self.assertEqual(p.returncode == 0, passed, p.stdout)
        self.assertTrue(p.stdout.strip().splitlines()[-1].startswith("GATE PASS" if passed else "GATE FAIL"))

    def test_complete_evidence_passes(self):
        repo, cand = self.fresh()
        ref = write_evidence(repo, cand)
        self.assertGate(self.gate(repo, cand, ref), True)

    def test_skipped_tests_fail(self):
        repo, cand = self.fresh()
        self.assertGate(self.gate(repo, cand, write_evidence(repo, cand, {"spec_tests_skipped": 1})), False)

    def test_summary_without_skip_count_fails(self):
        repo, cand = self.fresh()
        self.assertGate(self.gate(repo, cand, write_evidence(repo, cand, {"spec_tests_skipped": None})), False)

    def test_harness_not_run_fails(self):
        repo, cand = self.fresh()
        self.assertGate(self.gate(repo, cand, write_evidence(repo, cand, {"organiser_harness": "skipped"})), False)

    def test_uncovered_requirement_fails_and_reason_covers_it(self):
        repo, cand = self.fresh()
        self.assertGate(self.gate(repo, cand, write_evidence(repo, cand, rows=[("REQ-1", "caught")])), False)
        ref = write_evidence(repo, cand, rows=[("REQ-1", "caught")], na=[("REQ-2", "breaking it stops the whole service from starting")])
        self.assertGate(self.gate(repo, cand, ref), True)
        ref = write_evidence(repo, cand, rows=[("REQ-1", "caught")], na=[("REQ-2", "hard")])
        self.assertGate(self.gate(repo, cand, ref), False)

    def test_caught_other_or_build_does_not_cover(self):
        repo, cand = self.fresh()
        ref = write_evidence(repo, cand, rows=[("REQ-1", "caught"), ("REQ-2", "caught-other"), ("REQ-2", "caught-build")])
        self.assertGate(self.gate(repo, cand, ref), False)

    def test_missed_fault_fails(self):
        repo, cand = self.fresh()
        ref = write_evidence(repo, cand, rows=[("REQ-1", "caught"), ("REQ-2", "caught"), ("REQ-2", "missed")])
        self.assertGate(self.gate(repo, cand, ref), False)

    def test_faults_from_another_commit_do_not_count(self):
        repo, cand = self.fresh()
        other = "0" * 40
        ref = write_evidence(repo, cand, rows=[("REQ-1", "caught", other), ("REQ-2", "caught", other)])
        self.assertGate(self.gate(repo, cand, ref), False)

    def test_product_changed_after_candidate_fails(self):
        repo, cand = self.fresh()
        write_evidence(repo, cand)
        commit_change(repo, "stage-1/RUN.md", "changed\n", "late change")
        self.assertGate(self.gate(repo, cand), False)

    def test_plan_changed_after_candidate_fails(self):
        repo, cand = self.fresh()
        write_evidence(repo, cand)
        reduced = PLAN.replace("- REQ-2: an increment adds exactly one.\n", "")
        commit_change(repo, "plans/stage-1.md", reduced, "late plan change", author="planner")
        p = self.gate(repo, cand)
        self.assertGate(p, False)
        self.assertIn("changed after the candidate", p.stdout)

    def test_uncommitted_evidence_fails(self):
        repo, cand = self.fresh()
        write_evidence(repo, cand, commit=False)
        self.assertGate(self.gate(repo, cand), False)

    def test_browser_suite_required_when_present(self):
        repo = make_repo("gate-browser")
        cand = commit_change(repo, "stage-1/tests/browser/test_page.py", "import unittest\n", "browser", author="tester")
        self.assertGate(self.gate(repo, cand, write_evidence(repo, cand)), False)
        ref = write_evidence(repo, cand, {"browser_tests": "pass", "browser_tests_run": 3})
        self.assertGate(self.gate(repo, cand, ref), True)

    def test_plan_without_requirements_fails(self):
        repo, cand = self.fresh(plan="# Stage 1\n\nScored choice: none\n")
        self.assertGate(self.gate(repo, cand, write_evidence(repo, cand)), False)

    def test_scored_stage_needs_a_passing_rescore(self):
        plan = PLAN.replace("Scored choice: none", "Scored choice: REQ-2")
        repo, cand = self.fresh(plan)
        self.assertGate(self.gate(repo, cand, write_evidence(repo, cand)), False)
        good = {"commit": cand, "result": "pass", "seed_count": 24}
        self.assertGate(self.gate(repo, cand, write_evidence(repo, cand, score=good)), True)
        self.assertGate(self.gate(repo, cand, write_evidence(repo, cand, score=dict(good, result="fail"))), False)
        self.assertGate(self.gate(repo, cand, write_evidence(repo, cand, score=dict(good, seed_count=8))), False)

    def test_end_to_end_real_verify_faults_and_gate(self):
        repo, cand = self.fresh()
        sh(["bash", "factory/verify.sh", "1", cand], cwd=repo, check=True,
           env={"VERIFY_OUT": str(repo / "evidence/stage-1" / cand[:8])})
        s = json.loads((repo / "evidence/stage-1" / cand[:8] / "summary.json").read_text())
        s["organiser_harness"] = "pass"  # the fake-harness case is covered in VerifyGate; here only the flow
        (repo / "evidence/stage-1" / cand[:8] / "summary.json").write_text(json.dumps(s))
        req1 = edited_patch(repo, "stage-1/app.py", '{"status": "ok"}', '{"status": "down"}', "e2e-req1")
        req2 = edited_patch(repo, "stage-1/app.py", "_count += 1", "_count += 2", "e2e-req2")
        lst = ROOT / "e2e.txt"
        lst.write_text(f"REQ-1 {req1}\nREQ-2 {req2}\n")
        sh([sys.executable, "factory/fault_batch.py", "1", str(lst), cand], cwd=repo, check=True)
        git(repo, "add", "evidence", author="verifier")
        git(repo, "commit", "-qm", "evidence", author="verifier")
        self.assertGate(self.gate(repo, cand), True)


SIM = '''import json, sys, time
seed, policy = int(sys.argv[1]), sys.argv[2]
MODE = "{mode}"
base = 100 + seed % 37
value = base if policy == "baseline" else base - 3
breaks = 0
if policy == "candidate" and MODE == "worse_sometimes" and seed % 5 == 0:
    value = base + 1
if policy == "candidate" and MODE == "breaks":
    breaks = 1
if policy == "candidate" and MODE == "slow":
    time.sleep(0.4)
print(json.dumps({{"value": value, "rule_breaks": breaks}}))
'''


class Rescore(unittest.TestCase):
    def run_mode(self, mode, salt="fixed-salt", extra=(), repo=None):
        if repo is None:
            repo = make_repo(f"rescore-{mode}")
            commit_change(repo, "stage-1/sim.py", SIM.format(mode=mode), "sim", author="optimizer")
        c = git(repo, "rev-parse", "HEAD")
        out = ROOT / f"score-{mode}-{salt}-{time.time_ns()}"
        p = sh([sys.executable, "factory/rescore.py", "--stage", "1", "--commit", c,
                "--cmd", f"{sys.executable} stage-1/sim.py {{seed}} {{policy}}", "--salt", salt,
                "--out", str(out), *extra], cwd=repo)
        return p, json.loads((out / "SCORE.json").read_text())

    def test_better_on_every_seed_passes(self):
        p, s = self.run_mode("better")
        self.assertEqual((p.returncode, s["result"], s["seed_count"]), (0, "pass", 24))
        self.assertTrue(any(ROOT.glob("score-better-fixed-salt-*/SCORE.md")))

    def test_worse_on_any_seed_fails(self):
        # Seeds depend on the commit hash, which changes with the clock and the git setup, so a
        # fixed salt drew no seed divisible by 5 about once in 200 runs. Choose the salt here.
        repo = make_repo("rescore-worse_sometimes")
        commit_change(repo, "stage-1/sim.py", SIM.format(mode="worse_sometimes"), "sim", author="optimizer")
        c = git(repo, "rev-parse", "HEAD")
        salt = next(f"salt-{i}" for i in range(1000)
                    if any(x % 5 == 0 for x in rescore.seeds_for(f"salt-{i}", c, 24, 2147483647)))
        p, s = self.run_mode("worse_sometimes", salt=salt, repo=repo)
        self.assertTrue(any(x % 5 == 0 for x in s["seeds"]))
        self.assertEqual((p.returncode, s["result"]), (1, "fail"))
        self.assertIn("worse than baseline", s["reason"])

    def test_rule_break_fails(self):
        p, s = self.run_mode("breaks")
        self.assertEqual(s["result"], "fail")

    def test_over_half_the_time_limit_fails(self):
        p, s = self.run_mode("slow", extra=("--time-limit", "0.5", "--seeds", "3"))
        self.assertEqual(s["result"], "fail")
        self.assertIn("over half", s["reason"])

    def test_seeds_are_reproducible_from_the_salt_and_fresh_without_it(self):
        repo = make_repo("rescore-salt")
        commit_change(repo, "stage-1/sim.py", SIM.format(mode="better"), "sim", author="optimizer")
        _, a = self.run_mode("better", salt="s1", repo=repo)
        _, b = self.run_mode("better", salt="s1", repo=repo)
        _, c = self.run_mode("better", salt="s2", repo=repo)
        self.assertEqual(a["seeds"], b["seeds"])
        self.assertNotEqual(a["seeds"], c["seeds"])
        repo = make_repo("rescore-random")
        cm = commit_change(repo, "stage-1/sim.py", SIM.format(mode="better"), "sim", author="optimizer")
        salts = set()
        for i in range(2):
            out = ROOT / f"score-random-{i}"
            sh([sys.executable, "factory/rescore.py", "--stage", "1", "--commit", cm, "--seeds", "2",
                "--cmd", f"{sys.executable} stage-1/sim.py {{seed}} {{policy}}", "--out", str(out)], cwd=repo, check=True)
            salts.add(json.loads((out / "SCORE.json").read_text())["salt"])
        self.assertEqual(len(salts), 2)


def msg(i, sender, body, minute=0):
    return {"id": f"m{i}", "sender_name": sender, "message_type": "text", "content": body,
            "inserted_at": f"2026-12-15T01:{minute:02d}:00Z"}


class Watcher(unittest.TestCase):
    SHA = "a" * 40
    REF = "b" * 40

    def test_audit_false_positives_do_not_close(self):
        bodies = [
            "VERIFY FAIL stage 3. Previous round was VERIFY PASS at abc but now fails",
            "I will post VERIFY PASS for stage 3 once the audit is in",
            "Not a VERIFY PASS yet",
            "@planner status: VERIFY PASS pending the rescore",
            "VERIFY PASS",  # no gate line
            "@planner VERIFY PASS\nstage 3",  # no gate line
        ]
        for b in bodies:
            kind, _ = watch_room.classify(msg(1, "verifier", b), "planner")
            self.assertNotEqual(kind, "pass", b)

    def test_only_the_verifier_closes(self):
        body = f"VERIFY PASS\nGATE PASS stage 1 candidate {self.SHA} at {self.REF}"
        self.assertEqual(watch_room.classify(msg(1, "builder", body), "planner")[0], None)
        self.assertEqual(watch_room.classify(msg(1, "verifier", body), "planner")[0], "pass")
        body2 = f"@planner VERIFY PASS\nstage 1, candidate {self.SHA}\nGATE PASS stage 1 candidate {self.SHA} at {self.REF}"
        self.assertEqual(watch_room.classify(msg(1, "verifier", body2), "planner")[0], "pass")
        self.assertEqual(watch_room.classify(msg(1, "verifier", body2), "planner", stage="2")[0], "rejected")

    def test_real_planner_report_matches_only_its_prior_gate_pass(self):
        gate_body = (
            "VERIFY PASS\nStage 1, candidate 6c5c48e, evidence b909c12.\n"
            "GATE PASS stage 1 candidate 6c5c48e814b229b1c9b16970869fd2a8e6147d5e at "
            "b909c1229c195a4ccd4cd60361553a1b7d333e27"
        )
        report_body = """@[[0315452d-abd3-468b-bd8b-4f3849e751ec]] Stage 1 closed: VERIFY PASS, gate re-run by me. The report is below; it asks nothing.

Final report (stage 1 of 1)
- Outcome: PASS. Candidate commit 6c5c48e814b229b1c9b16970869fd2a8e6147d5e, evidence commit b909c1229c195a4ccd4cd60361553a1b7d333e27, plan d9dfeb0 (plans/stage-1.md).
- Gate: GATE PASS stage 1 candidate 6c5c48e814b229b1c9b16970869fd2a8e6147d5e at b909c1229c195a4ccd4cd60361553a1b7d333e27. I re-ran factory/gate.sh and it passed.
- Verify rounds: 2. Round 1 at 1603fd9 failed because the tests missed planted faults for REQ-3, REQ-13 and REQ-61. The tester fixed the tests in 6c5c48e, with no application change.
- Checks at 6c5c48e: verify.sh 145/145 with 0 skipped; PORT check and organiser harness passed. Fault audit: 60 of 60 caught, 57 plan requirements covered by a caught fault. REQ-9 and REQ-10 are not auditable by a fault patch; they rest on the verify.sh build and port checks and a kill -9 restart observation. 22 simulator quarters, including 2 of 180 days, had no rule breaks. Slowest response was 0.148 s on the largest quarter.
- Optimizer's measured result: on 24 fresh rescore seeds the candidate was better than the starting policy on every seed, total loss 1.66e9 to 0.82e9, about 50% lower. The optimizer's own tune and report halves closed 48.8% and 50.3% of baseline loss. Evidence is in evidence/stage-1/SCORE.json and OBJECTIVE.md.
- Seats: builder (service), tester (140 black-box tests plus the fixes), optimizer (plan selection), auditor (fault audit), verifier (verdict). Interface stayed idle because the spec has no page.
- Blockers: none."""
        gate_message = msg(1, "verifier", gate_body)
        gate_message["inserted_at"] = "2026-12-19T21:55:35.357122Z"
        final_message = msg(2, "planner", report_body)
        final_message["inserted_at"] = "2026-12-19T21:55:43.914194Z"
        gate_pass = (watch_room.gate_line(gate_body), watch_room.when(gate_message))

        self.assertNotIn("c233c8d0-ca6e-467b-b84d-e42e184aa107", report_body)
        self.assertTrue(watch_room.is_final_report(final_message, "planner", gate_pass))
        self.assertFalse(watch_room.is_final_report(final_message, "verifier", gate_pass))
        wrong_stage = dict(final_message, content=report_body.replace("stage 1 of 1", "stage 2 of 2"))
        self.assertFalse(watch_room.is_final_report(wrong_stage, "planner", gate_pass))
        wrong_candidate = dict(final_message, content=report_body.replace("6c5c48e814b229b1c9b16970869fd2a8e6147d5e", self.SHA))
        self.assertFalse(watch_room.is_final_report(wrong_candidate, "planner", gate_pass))
        before_gate = dict(final_message, inserted_at="2026-12-19T21:55:35.000000Z")
        self.assertFalse(watch_room.is_final_report(before_gate, "planner", gate_pass))

    def test_actual_stage_two_planner_report_matches_only_its_prior_gate_pass(self):
        candidate = "f39f7fd0edddb58967a2e4232543951780ea8592"
        evidence = "e58e302d73c7f73748651f95326e0dbf6843df78"
        gate_body = (
            "VERIFY PASS\n"
            "Stage 2, candidate f39f7fd, evidence e58e302.\n"
            f"GATE PASS stage 2 candidate {candidate} at {evidence}\n"
            "@[[c712c4cb-2048-4511-889e-c4ae556555da]] Rounds: 6.\n"
            "- Rounds 1, 2, 4 and 5 failed on test gaps: REQ-S2-40/45, then REQ-S2-28, then REQ-S2-40 twice.\n"
            "- Round 3 failed on a service defect: the full-volume plan took 2.9 s. The optimizer fixed it in 5344846 (REQ-S2-41 had been claimed done at a8e9e48, so that claim was false).\n"
            "Faults at f39f7fd: 43 of 43 caught, 0 missed (the REQ-S2-27 latency fault timed out in the batch and was caught when rerun alone).\n"
            "Checks:\n"
            "- Tests: verify.sh 239/239 HTTP and 19/19 browser, 0 skipped; PORT check passed; job check round V4 passed (stages 1 and 2).\n"
            "- Simulator: 22 world_2 quarters, including 2 of the largest, with no rule breaks.\n"
            "- Timing in Docker at 2 CPUs and 2 GiB: full-volume plan request 0.29-0.39 s; largest-quarter slowest response 0.197 s.\n"
            "- kill -9 restart: passed.\n"
            "- Rescore on 24 fresh seeds: better than the baseline on every seed, total loss 1.35e9 to 0.51e9.\n"
            "Evidence: evidence/stage-2/VERDICT.md, SCORE.json/SCORE.md, faults.csv, AUDIT.md, f39f7fd0/summary.json, verifier/TIMING.md."
        )
        report_body = """@[[0315452d-abd3-468b-bd8b-4f3849e751ec]] Stage 2 closed: VERIFY PASS, gate re-run by me. The report is below; it asks nothing.

Final report (stage 2 of 2 run so far)
- Outcome: PASS. Candidate f39f7fd0edddb58967a2e4232543951780ea8592, evidence e58e302d73c7f73748651f95326e0dbf6843df78, plan f65a1f9 (plans/stage-2.md, REQ-S2-1..47).
- Gate: GATE PASS stage 2 candidate f39f7fd0edddb58967a2e4232543951780ea8592 at e58e302d73c7f73748651f95326e0dbf6843df78 (I re-ran factory/gate.sh and it passed).
- Verify rounds: 6. Rounds 1, 2, 4 and 5 failed on test gaps (REQ-S2-40/45, REQ-S2-28, REQ-S2-40 twice), fixed by the tester. Round 3 failed on a service defect: a full-volume plan took 2.9 s against the 1 s limit; the optimizer fixed it in 5344846, and the earlier REQ-S2-41 claim at a8e9e48 was logged as false.
- Checks at f39f7fd: 239/239 HTTP and 19/19 browser tests, 0 skipped; PORT check, job check (stages 1 and 2), kill -9 restart passed. Fault audit 43 of 43 caught, 0 missed. 22 simulator quarters with no rule breaks. Docker timing at 2 CPUs: full-volume plan 0.29-0.39 s, slowest response on the largest quarter 0.197 s.
- Optimizer's measured result: on 24 fresh rescore seeds the candidate beat the starting policy on every seed, total loss 1.35e9 to 0.51e9 (about 62% lower). Evidence in evidence/stage-2/SCORE.json.
- Seats: builder (service), tester (239 HTTP + 19 browser tests), optimizer (plan choice and its speed fix), interface (dashboard, checked at desktop and phone widths), auditor (faults), verifier (verdict).
- Blockers: none."""
        gate_message = msg(10, "verifier", gate_body)
        gate_message["inserted_at"] = "2026-12-20T02:03:48.706720Z"
        final_message = msg(11, "planner", report_body)
        final_message["inserted_at"] = "2026-12-20T02:03:59.803505Z"
        gate_pass = (watch_room.gate_line(gate_body), watch_room.when(gate_message))

        self.assertTrue(watch_room.is_final_report(final_message, "planner", gate_pass))
        self.assertFalse(watch_room.is_final_report(final_message, "verifier", gate_pass))
        wrong_stage = dict(
            final_message,
            content=report_body.replace("stage 2 of 2 run so far", "stage 3 of 3 run so far"),
        )
        self.assertFalse(watch_room.is_final_report(wrong_stage, "planner", gate_pass))
        wrong_candidate = dict(
            final_message,
            content=report_body.replace(
                "Candidate f39f7fd0edddb58967a2e4232543951780ea8592",
                f"Candidate {self.SHA}",
                1,
            ),
        )
        self.assertFalse(watch_room.is_final_report(wrong_candidate, "planner", gate_pass))
        wrong_evidence = dict(
            final_message,
            content=report_body.replace(
                "evidence e58e302d73c7f73748651f95326e0dbf6843df78",
                f"evidence {self.REF}",
                1,
            ),
        )
        self.assertFalse(watch_room.is_final_report(wrong_evidence, "planner", gate_pass))
        before_gate = dict(final_message, inserted_at="2026-12-20T02:03:48.000000Z")
        self.assertFalse(watch_room.is_final_report(before_gate, "planner", gate_pass))

    def test_stage_three_and_four_report_forms_match_the_planner_mandate(self):
        for stage in (3, 4):
            candidate = str(stage) * 40
            evidence = str(stage + 1) * 40
            gate_body = f"VERIFY PASS\nGATE PASS stage {stage} candidate {candidate} at {evidence}"
            report_body = (
                f"Final report (stage {stage} of {stage} run so far)\n"
                f"- Outcome: PASS. Candidate {candidate}, evidence {evidence}.\n"
                f"- Gate: GATE PASS stage {stage} candidate {candidate} at {evidence}\n"
                "- Blockers: none."
            )
            gate_message = msg(20 + stage, "verifier", gate_body)
            gate_message["inserted_at"] = f"2026-12-20T03:0{stage}:00Z"
            final_message = msg(30 + stage, "planner", report_body)
            final_message["inserted_at"] = f"2026-12-20T03:0{stage}:01Z"
            gate_pass = (watch_room.gate_line(gate_body), watch_room.when(gate_message))
            with self.subTest(stage=stage):
                self.assertTrue(watch_room.is_final_report(final_message, "planner", gate_pass))

    def test_blocked_is_not_a_pass(self):
        kind, _ = watch_room.classify(msg(1, "planner", "Stage 2 recorded as blocked after five rounds"), "planner")
        self.assertEqual(kind, "blocked")

    def test_gate_recheck_decides(self):
        repo = make_repo("watch-gate")
        cand = git(repo, "rev-parse", "HEAD")
        ref = write_evidence(repo, cand)
        body = f"VERIFY PASS\nGATE PASS stage 1 candidate {cand} at {ref}"
        self.assertEqual(watch_room.classify(msg(1, "verifier", body), "planner", str(repo), "1")[0], "pass")
        bad_ref = write_evidence(repo, cand, {"spec_tests_skipped": 3})
        body = f"VERIFY PASS\nGATE PASS stage 1 candidate {cand} at {bad_ref}"
        kind, why = watch_room.classify(msg(1, "verifier", body), "planner", str(repo), "1")
        self.assertEqual(kind, "rejected")
        self.assertIn("gate re-check failed", why)

    def write_session(self, home, name, seat_sign, last_ts, last_text):
        d = home / ".claude" / "projects" / "proj"
        d.mkdir(parents=True, exist_ok=True)
        lines = [{"type": "user", "timestamp": "2026-12-15T00:00:00Z", "message": {"content": seat_sign}},
                 {"type": "assistant", "timestamp": last_ts, "message": {"content": [{"type": "text", "text": last_text}]}}]
        (d / f"{name}.jsonl").write_text("\n".join(json.dumps(x) for x in lines) + "\n")

    def test_seat_states_tell_working_idle_and_limit_apart(self):
        home = ROOT / "home-states"
        now = datetime.now(timezone.utc)
        iso = lambda dt: dt.isoformat().replace("+00:00", "Z")
        self.write_session(home, "a", watch_room.SIGNS["builder"], iso(now - timedelta(seconds=30)), "running tests")
        self.write_session(home, "b", watch_room.SIGNS["auditor"], iso(now - timedelta(minutes=20)), "handed off")
        self.write_session(home, "c", watch_room.SIGNS["planner"], iso(now - timedelta(minutes=5)),
                           "You've hit your limit. Your limit resets at 3am")
        st = watch_room.seat_states(now - timedelta(hours=1), now, homes=[home / ".claude"])
        self.assertEqual({k: v[0] for k, v in st.items()}, {"builder": "working", "auditor": "idle", "planner": "limit"})
        self.assertEqual(watch_room.room_state(st), "running")
        del st["builder"]
        self.assertEqual(watch_room.room_state(st), "stopped on the usage limit")

    def test_silence_only_ends_watch_when_no_seat_is_active(self):
        home = ROOT / "home-silence-window"
        now = datetime.now(timezone.utc)
        iso = lambda dt: dt.isoformat().replace("+00:00", "Z")
        self.write_session(home, "recent", watch_room.SIGNS["builder"], iso(now - timedelta(minutes=20)), "working")
        states = watch_room.seat_states(now - timedelta(hours=1), now, homes=[home / ".claude"], active=1800)
        self.assertFalse(watch_room.silence_ends_watch(states))
        old_home = ROOT / "home-silence-window-old"
        self.write_session(old_home, "old", watch_room.SIGNS["tester"], iso(now - timedelta(minutes=40)), "finished")
        states = watch_room.seat_states(now - timedelta(hours=1), now, homes=[old_home / ".claude"], active=1800)
        self.assertTrue(watch_room.silence_ends_watch(states))
        self.assertTrue(watch_room.silence_ends_watch({}))

    def test_five_hour_limit_and_operator_sessions(self):
        # Practice stage 3 stopped with "You've hit your 5-hour limit", which the watcher read as idle,
        # and an operator session that quoted every mandate was counted as the auditor.
        home = ROOT / "home-states-2"
        now = datetime.now(timezone.utc)
        iso = lambda dt: dt.isoformat().replace("+00:00", "Z")
        self.write_session(home, "a", watch_room.SIGNS["builder"], iso(now - timedelta(minutes=9)),
                           "You've hit your 5-hour limit \u00b7 resets 3:30pm (America/New_York)")
        self.write_session(home, "op", " ".join(watch_room.SIGNS.values()), iso(now - timedelta(seconds=10)), "reading mandates")
        st = watch_room.seat_states(now - timedelta(hours=1), now, homes=[home / ".claude"])
        self.assertEqual({k: v[0] for k, v in st.items()}, {"builder": "limit"})
        self.assertEqual(watch_room.room_state(st), "stopped on the usage limit")

    def test_watcher_writes_status_and_never_posts(self):
        repo = make_repo("watch-main")
        cand = git(repo, "rev-parse", "HEAD")
        ref = write_evidence(repo, cand)
        bindir = ROOT / "bin-watch"
        bindir.mkdir(exist_ok=True)
        calls = ROOT / "band-calls-watch.txt"
        final_body = (f"Final report (stage 1 of 1)\n- Outcome: PASS. Candidate commit {cand}, "
                      f"evidence commit {ref}.\n- Gate: GATE PASS stage 1 candidate {cand} at {ref}")
        msgs = {"messages": [msg(1, "verifier", "I will post VERIFY PASS once the audit is in", 1),
                             msg(2, "verifier", f"VERIFY PASS\nGATE PASS stage 1 candidate {cand} at {ref}", 2),
                             msg(3, "planner", final_body, 3)]}
        (ROOT / "msgs.json").write_text(json.dumps(msgs))
        fake = bindir / "band"
        fake.write_text(f"#!/bin/sh\necho \"$@\" >> {calls}\ncase \"$1 $2\" in\n  'room messages') cat {ROOT / 'msgs.json'} ;;\n  *) echo none ;;\nesac\n")
        fake.chmod(0o755)
        status = ROOT / "watch-status.txt"
        log = ROOT / "watch-log.jsonl"
        log.write_text("".join(json.dumps(m) + "\n" for m in msgs["messages"]))
        p = sh([sys.executable, str(FACTORY / "watch_room.py"), "room1", str(log), str(status), "planner", "OWNER-1"],
               env={"PATH": f"{bindir}:{os.environ['PATH']}", "WATCH_ONCE": "1", "WATCH_REPO": str(repo),
                    "WATCH_STAGE": "1", "HOME": str(ROOT / "home-empty")})
        self.assertEqual(p.returncode, 0, p.stderr)
        text = status.read_text()
        self.assertIn("stage closed: yes, VERIFY PASS backed by GATE PASS", text)
        self.assertIn("final report in: yes", text)
        self.assertIn("watcher stopped: final report from planner at", text)
        self.assertNotIn("send", calls.read_text())

    def test_same_room_watcher_does_not_reuse_stage_one_final_for_stage_two(self):
        old_pass = msg(1, "verifier", f"VERIFY PASS\nGATE PASS stage 1 candidate {self.SHA} at {self.REF}", 1)
        old_final = msg(2, "planner", "Final report for OWNER-1: stage 1 passed", 2)
        next_dispatch = msg(3, "planner", "@owner Stage 2 dispatch", 3)
        (ROOT / "msgs-stage2.json").write_text(json.dumps({"messages": [old_pass, old_final, next_dispatch]}))
        bindir = ROOT / "bin-watch-stage2"
        bindir.mkdir(exist_ok=True)
        calls = ROOT / "band-calls-watch-stage2.txt"
        fake = bindir / "band"
        fake.write_text(
            f"#!/bin/sh\necho \"$@\" >> {calls}\n"
            f"case \"$1 $2\" in\n"
            f"  'room messages') cat {ROOT / 'msgs-stage2.json'} ;;\n"
            "  *) echo 'no blocks' ;;\n"
            "esac\n"
        )
        fake.chmod(0o755)
        log = ROOT / "watch-log-stage2.jsonl"
        old_final["content"] = (
            f"Final report (stage 1 of 1)\n- Outcome: PASS. Candidate commit {self.SHA}, "
            f"evidence commit {self.REF}.\n- Gate: GATE PASS stage 1 candidate {self.SHA} at {self.REF}"
        )
        old_final["inserted_at"] = "2026-12-15T01:02:00Z"
        old_pass["inserted_at"] = "2026-12-15T01:01:00Z"
        log.write_text(json.dumps(old_pass) + "\n" + json.dumps(old_final) + "\n")
        status = ROOT / "watch-status-stage2.txt"
        p = sh([sys.executable, str(FACTORY / "watch_room.py"), "room1", str(log), str(status), "planner", "OWNER-1"],
               env={"PATH": f"{bindir}:{os.environ['PATH']}", "WATCH_ONCE": "1", "WATCH_REPO": str(ROOT),
                    "WATCH_STAGE": "2", "HOME": str(ROOT / "home-empty")})
        self.assertEqual(p.returncode, 0, p.stderr)
        text = status.read_text()
        self.assertIn("stage closed: no", text)
        self.assertIn("final report in: no", text)


class Usage(unittest.TestCase):
    def test_no_seat_ends_a_turn_on_a_running_job_or_a_promise(self):
        # Judged stage 3 (Dec 20) stalled: the optimizer started its loss batch in the
        # background, said it would post when it finished, and ended its turn; nothing woke it.
        for f in (STARTER / "mandates").glob("*.md"):
            t = f.read_text()
            self.assertIn("Never ends a turn while a job it started is still running", t, f.name)
            self.assertIn("never ends one on a promise to report when something finishes", t, f.name)
            self.assertIn("@mentions @planner in its last message", t, f.name)
        planner = (STARTER / "mandates/planner.md").read_text()
        self.assertIn("checks in the same turn whether that seat's job is still running", planner)
        with tempfile.TemporaryDirectory() as d:
            src = (STARTER / "mandates/optimizer.md").read_text()
            bad = "\n".join(l for l in src.split("\n") if not l.startswith("- Never ends a turn while a job"))
            for f in (STARTER / "mandates").glob("*.md"):
                shutil.copy(f, d)
            pathlib.Path(d, "optimizer.md").write_text(bad)
            p = sh([sys.executable, str(FACTORY / "check_mandates.py"), d])
            self.assertNotEqual(p.returncode, 0)
            self.assertIn("Never ends a turn while a job it started is still running", p.stdout)

    def test_mandates_lint_and_handoffs_carry_the_spec(self):
        # The participant guide: a coordinator must paste the complete task and spec into each delegated handoff.
        p = sh([sys.executable, str(FACTORY / "check_mandates.py"), str(STARTER / "mandates")])
        self.assertEqual(p.returncode, 0, p.stdout)
        planner = (STARTER / "mandates/planner.md").read_text()
        self.assertIn("the complete text of the stage spec pasted into the message", planner)
        self.assertIn("Every delegated handoff carries the spec", planner)
        self.assertNotIn("The spec is not pasted into the room", planner)
        factory = (STARTER / "FACTORY.md").read_text()
        self.assertNotIn("spec is not pasted", factory)
        self.assertIn("the complete spec text pasted in", factory)
        for f in (STARTER / "mandates").glob("*.md"):
            t = f.read_text()
            self.assertIn("never stages everything", t, f.name)
            self.assertIn("An idle seat has no task", t, f.name)
            self.assertIn("compare its deliverable with this mandate's Owns section", t, f.name)
            self.assertIn("acceptance message that @mentions both the task creator and @planner before starting work", t, f.name)
            self.assertIn("verify that its assignee's Owns section includes the deliverable", t, f.name)
            self.assertIn("Never leave accepted work silently In Progress.", t, f.name)
            self.assertIn("Do not use no-reply while accepted work lacks an outcome.", t, f.name)
        self.assertIn("one foreground call", (STARTER / "mandates/auditor.md").read_text())
        self.assertNotIn("up to twelve", (STARTER / "mandates/auditor.md").read_text())
        planner = (STARTER / "mandates/planner.md").read_text()
        self.assertIn("After every assignment-acceptance @mention", planner)
        self.assertIn("@mention that seat once to resume, naming the missing result", planner)
        self.assertIn("If its next turn also ends with no result, mark that task Blocked and record the missing result", planner)
        self.assertIn("post the final report once all assigned tasks are Done or Blocked", planner)
        self.assertIn("Do not depend on another @mention to wake you", planner)

    def test_stage_work_and_preverification_rules_are_explicit(self):
        mandates = STARTER / "mandates"
        planner = (mandates / "planner.md").read_text()
        self.assertIn("Model: claude-sonnet-5-5", planner)
        self.assertIn("Model: claude-opus-5-5", (mandates / "verifier.md").read_text())
        self.assertIn("Assign the optimizer only when the spec scores a choice", planner)
        self.assertIn("assign the interface seat only when the spec includes a page or screen", planner)
        self.assertIn("never divide the builder's requirements among extra seats", planner)
        tester = (mandates / "tester.md").read_text()
        self.assertIn("run the completed suite against it", tester)
        self.assertIn("Compare each failure with the spec and fix test defects", tester)
        verifier = (mandates / "verifier.md").read_text()
        self.assertIn("Start verification only after the tester reports", verifier)
        self.assertIn("list failing test names and only the last lines", verifier)
        self.assertIn("Do not accept changes to the test suite unless the tester names", verifier)
        builder = (mandates / "builder.md").read_text()
        self.assertIn("run the tester's checked suite against the candidate", builder)
        self.assertIn("run the job's own check command once", builder)

    def test_mentions_candidate_freeze_and_timing_policy_are_explicit(self):
        mandates = STARTER / "mandates"
        for f in mandates.glob("*.md"):
            text = f.read_text()
            self.assertIn("Messages @mention only the seats that must act", text, f.name)
            self.assertIn("Cross-seat messages about verification, faults or fixes do not mention @planner", text, f.name)
        for name in ("builder", "optimizer", "interface", "tester", "planner"):
            text = (mandates / f"{name}.md").read_text()
            self.assertIn("Candidate freeze", text, name)
            self.assertIn("named VERIFY FAIL or missed fault", text, name)
        verifier = (mandates / "verifier.md").read_text()
        auditor = (mandates / "auditor.md").read_text()
        self.assertIn("Never measure timing concurrently with the batch", verifier)
        self.assertIn("only after the verifier confirms the candidate timing check is recorded", auditor)
        for name in ("auditor", "builder", "interface", "optimizer", "tester", "verifier"):
            text = (mandates / f"{name}.md").read_text()
            self.assertIn("@planner only when @planner created the task", text, name)

    def test_all_seats_use_default_effort(self):
        mandates = STARTER / "mandates"
        self.assertIn("Model: claude-sonnet-5-5", (mandates / "optimizer.md").read_text())
        for mandate in mandates.glob("*.md"):
            self.assertIn("Effort: default", mandate.read_text(), mandate.name)
        runner = (FACTORY / "run_stage.sh").read_text()
        self.assertNotIn("--effort", runner)
        self.assertNotIn("EFFORT=", runner)

    def test_auditor_commits_all_evidence_before_reporting(self):
        auditor = (STARTER / "mandates/auditor.md").read_text()
        self.assertIn("Before posting any audit result, commit every audit ledger and evidence file", auditor)
        self.assertIn("including `faults.csv`, its fault batch logs", auditor)
        self.assertIn("Name the evidence commit hash in the result post", auditor)
        self.assertIn("do not post until the commit succeeds", auditor)

    def test_tester_has_same_key_concurrency_test_in_first_suite(self):
        tester = (STARTER / "mandates/tester.md").read_text()
        self.assertIn("concurrent requests, locking or uniqueness", tester)
        self.assertIn("same-key concurrency case in the first test suite", tester)
        self.assertIn("release many requests in parallel against that key", tester)
        self.assertIn("exactly one succeeds", tester)
        self.assertIn("conflict response documented by the specification", tester)
        self.assertIn("before the first fault batch", tester)

    def test_seats_report_outcomes_not_progress(self):
        # Every @mention starts a turn for the seat it names. Progress-only checkpoints to @planner were
        # the main source of planner turns, so seats report once per task, on Done or Blocked.
        for f in (STARTER / "mandates").glob("*.md"):
            t = f.read_text()
            self.assertNotIn("post a checkpoint or outcome", t, f.name)
            if f.stem != "planner":
                self.assertIn("Ends an assigned-work turn only on an outcome", t, f.name)
                self.assertIn("posts no progress-only checkpoint", t, f.name)
                self.assertIn("wakeup of 5 minutes or less", t, f.name)
        planner = (STARTER / "mandates/planner.md").read_text()
        self.assertIn("In that turn it posts nothing unless it marks a task Blocked", planner)
        self.assertIn("It asks no seat for a progress update", planner)

    def test_practice_drill_has_a_silent_acceptance_that_wakes_planner(self):
        drill = (STARTER / "docs/DISPATCH_BLOCKER_DRILL.md").read_text()
        self.assertIn("assigned to @tester", drill)
        self.assertIn("acceptance message that @mentions both the task creator and @planner", drill)
        self.assertIn("end the turn without doing the task or sending another message", drill)
        self.assertIn("@planner is woken by that acceptance", drill)
        self.assertIn("assigned to @auditor", drill)
        self.assertIn("Stage 1 recorded as blocked", drill)

    def test_seat_usage_checks_planner_calls(self):
        home = ROOT / "home-usage"
        d = home / ".claude" / "projects" / "p"
        d.mkdir(parents=True, exist_ok=True)
        rows = [{"type": "user", "timestamp": "2026-12-15T00:00:00Z", "message": {"content": watch_room.SIGNS["planner"]}}]
        for i in range(50):
            rows.append({"type": "assistant", "timestamp": f"2026-12-15T00:{i:02d}:30Z",
                         "message": {"id": f"x{i}", "model": "claude-sonnet-5-5",
                                     "usage": {"input_tokens": 10, "output_tokens": 5}}})
        (d / "s.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
        base = [sys.executable, str(FACTORY / "seat_usage.py"), "--since", "2026-12-15T00:00:00Z"]
        over = sh(base + ["--until", "2026-12-15T00:59:59Z", "--planner-max", "45"], env={"HOME": str(home)})
        self.assertEqual(over.returncode, 1, over.stdout)
        self.assertIn("planner calls 50, target at most 45: OVER", over.stdout)
        ok = sh(base + ["--until", "2026-12-15T00:39:59Z", "--planner-max", "45"], env={"HOME": str(home)})
        self.assertEqual(ok.returncode, 0, ok.stdout)
        self.assertIn("planner calls 40", ok.stdout)


FAKE_BAND = r'''#!/bin/sh
echo "$@" >> "$BAND_CALLS"
case "$1 $2" in
  "usage blocks") echo "no blocks" ;;
  "whoami"*) echo "Owner @owner id-owner" ;;
  "list "*|"list") echo "" ;;
  "chat new") echo "created room 11111111-2222-3333-4444-555555555555" ;;
  "room participants")
    i=1
    for seat in planner builder tester optimizer verifier auditor interface; do
      printf 'owner/%s (agent, id=99999999-aaaa-bbbb-cccc-%012d)\n' "$seat" "$i"
      i=$((i + 1))
    done
    ;;
  "sessions --json")
    seat=${4#owner/}
    if [ "${MISSING_SEAT:-}" = "$seat" ]; then echo '{"sessions": []}'; exit 0; fi
    case "$seat" in
      planner) sid=11111111-aaaa-bbbb-cccc-dddddddddd01 ;;
      builder) sid=11111111-aaaa-bbbb-cccc-dddddddddd02 ;;
      tester) sid=11111111-aaaa-bbbb-cccc-dddddddddd03 ;;
      optimizer) sid=11111111-aaaa-bbbb-cccc-dddddddddd04 ;;
      verifier) sid=11111111-aaaa-bbbb-cccc-dddddddddd05 ;;
      auditor) sid=11111111-aaaa-bbbb-cccc-dddddddddd06 ;;
      interface) sid=11111111-aaaa-bbbb-cccc-dddddddddd07 ;;
      *) echo '{"sessions": []}'; exit 0 ;;
    esac
    printf '{"sessions":[{"room_id":"room-id","runtime_session_id":"%s"}]}\n' "$sid"
    ;;
  "room messages") echo '{"messages": []}' ;;
  *) echo ok ;;
esac
'''


class FreshStage(unittest.TestCase):
    def test_stage_one_handoff_is_compact_and_names_code_and_notes_paths(self):
        text = fresh_stage.stage_handoff(
            1, "/workspace", "/workspace/band-work/result", "exposure", "room-one", "/no/log"
        )
        self.assertIn("Stage brief:", text)
        self.assertIn("challenges/exposure/spec/stage-1.md", text)
        self.assertIn("Previous stage's final report (authoritative):\n(none; this is stage 1)", text)
        self.assertIn("/workspace/band-work/result/stage-1/", text)
        self.assertIn("/workspace/band-work/result/evidence/stage-1/notes/", text)

    def test_stage_two_handoff_uses_the_real_gate_backed_report(self):
        candidate = "f39f7fd0edddb58967a2e4232543951780ea8592"
        evidence = "e58e302d73c7f73748651f95326e0dbf6843df78"
        gate = (
            "VERIFY PASS\nStage 2, candidate f39f7fd, evidence e58e302.\n"
            f"GATE PASS stage 2 candidate {candidate} at {evidence}"
        )
        report = (
            "@[[0315452d-abd3-468b-bd8b-4f3849e751ec]] Stage 2 closed: VERIFY PASS, gate re-run by me. "
            "The report is below; it asks nothing.\n\n"
            "Final report (stage 2 of 2 run so far)\n"
            f"- Outcome: PASS. Candidate {candidate}, evidence {evidence}, plan f65a1f9 (plans/stage-2.md).\n"
            f"- Gate: GATE PASS stage 2 candidate {candidate} at {evidence}. I re-ran factory/gate.sh and it passed.\n"
            "- Checks: verify.sh 239/239 HTTP and 19/19 browser, 0 skipped; PORT, job and restart checks passed.\n"
            "- Fault audit 43 of 43 caught, 0 missed. Blockers: none."
        )
        log = ROOT / "fresh-stage-two-log.jsonl"
        gate_message = msg(90, "verifier", gate)
        gate_message["inserted_at"] = "2026-12-20T02:03:48.706720Z"
        final_message = msg(91, "planner", report)
        final_message["inserted_at"] = "2026-12-20T02:03:59.803505Z"
        log.write_text(json.dumps(gate_message) + "\n" + json.dumps(final_message) + "\n")

        text = fresh_stage.stage_handoff(
            3, "/workspace", "/workspace/band-work/result", "exposure", "room-two", str(log)
        )
        self.assertIn("challenges/exposure/spec/stage-3.md", text)
        self.assertIn("/workspace/band-work/result/stage-3/", text)
        self.assertIn("/workspace/band-work/result/evidence/stage-3/notes/", text)
        self.assertIn(report, text)


class Recovery(unittest.TestCase):
    def setUp(self):
        self.bin = ROOT / f"bin-{self._testMethodName}"
        self.bin.mkdir(exist_ok=True)
        (self.bin / "band").write_text(FAKE_BAND)
        (self.bin / "claude").write_text("#!/bin/sh\necho ok\n")
        for f in ("band", "claude"):
            (self.bin / f).chmod(0o755)
        self.calls = ROOT / f"calls-{self._testMethodName}.txt"
        self.calls.write_text("")
        self.home = ROOT / f"home-{self._testMethodName}"
        self.home.mkdir(exist_ok=True)
        self.costs = ROOT / f"practice-weekly-costs-{self._testMethodName}.json"
        self.costs.write_text(json.dumps({
            "stages": {str(n): {"max_delta_pct": 20, "runs": 1} for n in range(1, 5)}
        }))

    def sends(self):
        return sum(1 for l in self.calls.read_text().splitlines() if l.startswith("room send "))

    def env(self, **kw):
        e = {"PATH": f"{self.bin}:{os.environ['PATH']}", "BAND_CALLS": str(self.calls), "HOME": str(self.home),
             "CLAUDE_BIN": str(self.bin / "claude"), "WATCH_LIMIT": "1", "WATCH_POLL": "1",
             "CONFIRM_STAGE_USAGE": "yes", "WEEKLY_LEFT_PCT": "100", "FIVE_HOUR_LEFT_PCT": "100",
             "PRACTICE_WEEKLY_COSTS_FILE": str(self.costs)}
        e.update(kw)
        return e

    def workspace(self, name):
        ws = ROOT / name
        if ws.exists():
            shutil.rmtree(ws)
        (ws / "starfield-buildathon-2026" / ".venv" / "bin").mkdir(parents=True)
        py = ws / "starfield-buildathon-2026" / ".venv" / "bin" / "python"
        py.write_text("#!/bin/sh\nexit 0\n")
        py.chmod(0o755)
        (ws / "band-work").mkdir()
        spec = ws / "starfield-buildathon-2026" / "challenges" / "exposure" / "spec" / "stage-2.md"
        spec.parent.mkdir(parents=True, exist_ok=True)
        spec.write_text("# Stage 2\n")
        return ws

    def run_stage(self, ws, room, **kw):
        return sh(["bash", str(FACTORY / "run_stage.sh"), str(ws), "1", room, "t1"], env=self.env(**kw))

    def make_stage1_record(self, ws, room="room-a", closed=True):
        work = ws / "band-work"
        result = work / "result"
        (result / ".git").mkdir(parents=True, exist_ok=True)
        (result / "mandates").mkdir(exist_ok=True)
        for seat in ("planner", "builder", "tester", "optimizer", "verifier", "auditor", "interface"):
            (result / "mandates" / f"{seat}.md").write_text(f"# {seat}\n")
        (result / "stage-1").mkdir(exist_ok=True)
        (result / "stage-1" / "Dockerfile").write_text("FROM scratch\n")
        runs = work / "runs" / room
        runs.mkdir(parents=True, exist_ok=True)
        status = work / f"{room}-status.txt"
        if closed:
            status.write_text(
                "room: room-id\n"
                "stage closed: yes, VERIFY PASS backed by GATE PASS, candidate abc evidence def\n"
                "final report in: yes, 2026-12-17T12:00:00Z\n"
                "watcher stopped: final report from planner at 2026-12-17T12:00:00Z\n"
            )
        else:
            status.write_text("room: room-id\nstage closed: no\nfinal report in: no\n")
        log = work / f"{room}-messages.jsonl"
        if closed:
            candidate, evidence = "a" * 40, "b" * 40
            gate_message = msg(80, "verifier", f"VERIFY PASS\nGATE PASS stage 1 candidate {candidate} at {evidence}")
            gate_message["inserted_at"] = "2026-12-17T12:00:00Z"
            final_message = msg(81, "planner", (
                "Stage 1 closed: VERIFY PASS, gate re-run by me. The report is below; it asks nothing.\n\n"
                "Final report (stage 1 of 1)\n"
                f"- Outcome: PASS. Candidate commit {candidate}, evidence commit {evidence}, plan abc1234.\n"
                f"- Gate: GATE PASS stage 1 candidate {candidate} at {evidence}.\n- Blockers: none."
            ))
            final_message["inserted_at"] = "2026-12-17T12:00:03Z"
            log.write_text(json.dumps(gate_message) + "\n" + json.dumps(final_message) + "\n")
        dispatch = runs / "dispatch.txt"
        dispatch.write_text(
            f"room={room}\nroom_id=room-id\ndispatched=2026-12-17T11:00:00Z\n"
            f"judged=1\nresult={result}\nstage=1\nwatch_status={status}\nwatch_log={log}\n"
        )
        return result, runs, status, log

    def test_practice_dispatch_file_is_selected_without_touching_live_band(self):
        ws = self.workspace("ws-custom-dispatch")
        custom = ROOT / "practice-dispatch.md"
        custom.write_text("# Practice\n\n---\n\n@planner DRILL-MARKER.\n")
        p = self.run_stage(ws, "room-custom", DISPATCH_FILE=str(custom), WATCH_ONCE="1")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        sent = (ws / "band-work" / "runs" / "room-custom" / "dispatch.md").read_text()
        self.assertIn("DRILL-MARKER", sent)

    def test_judged_stage_one_refuses_an_existing_result_repo_without_dispatch(self):
        ws = self.workspace("ws-stage1-existing-result")
        result = ws / "band-work" / "result"
        (result / ".git").mkdir(parents=True)
        p = self.run_stage(ws, "room-reuse", JUDGED="1")
        self.assertEqual(p.returncode, 3, p.stdout + p.stderr)
        self.assertIn("requires a fresh result repository", p.stdout + p.stderr)
        self.assertEqual(self.calls.read_text(), "")
        self.assertEqual(self.sends(), 0)

    def test_judged_stage_one_allows_an_empty_fresh_result_directory(self):
        ws = self.workspace("ws-stage1-empty-result")
        (ws / "band-work" / "result").mkdir()
        p = self.run_stage(ws, "room-fresh", JUDGED="1", WATCH_ONCE="1")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue((ws / "band-work" / "result" / ".git").is_dir())

    def test_fresh_stage_one_sends_compact_handoff_to_every_new_seat(self):
        ws = self.workspace("ws-stage1-fresh-sessions")
        p = self.run_stage(ws, "room-fresh-handoff", FRESH_STAGE_SESSIONS="1", WATCH_ONCE="1")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        runs = ws / "band-work/runs/room-fresh-handoff"
        handoff = (runs / "dispatch.md").read_text()
        self.assertIn("Stage brief:", handoff)
        self.assertIn("evidence/stage-1/notes/", handoff)
        self.assertIn("Previous stage's final report (authoritative):\n(none; this is stage 1)", handoff)
        send = next(line for line in self.calls.read_text().splitlines() if line.startswith("room send "))
        self.assertIn("room send ", send)
        self.assertEqual(self.calls.read_text().count("--mention"), 7)
        self.assertFalse(any(line.startswith("runtime new-conversation ") for line in self.calls.read_text().splitlines()))
        self.assertIn("fresh_stage_sessions=1", (runs / "dispatch.txt").read_text())

    def test_judged_stage_one_requires_measured_weekly_practice_cost(self):
        ws = self.workspace("sf-final-weekly-cost-unknown")
        self.costs.write_text(json.dumps({"stages": {"1": {"max_delta_pct": None, "runs": 0}}}))
        p = self.run_stage(ws, "room-weekly-unknown", JUDGED="1")
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn("no measured full-stage weekly cost", p.stdout + p.stderr)
        self.assertFalse((ws / "band-work" / "result").exists())
        self.assertEqual(self.sends(), 0)

    def test_judged_stage_one_refuses_insufficient_weekly_budget_before_setup(self):
        ws = self.workspace("sf-final-weekly-low")
        p = self.run_stage(ws, "room-weekly-low", JUDGED="1", WEEKLY_LEFT_PCT="24")
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn("stage 1 used up to 20%", p.stdout + p.stderr)
        self.assertIn("requires 25%", p.stdout + p.stderr)
        self.assertFalse((ws / "band-work" / "result").exists())
        self.assertEqual(self.sends(), 0)

    def test_judged_stage_one_requires_current_weekly_snapshot(self):
        ws = self.workspace("sf-final-weekly-missing")
        env = self.env(JUDGED="1")
        env.pop("WEEKLY_LEFT_PCT")
        p = sh(["bash", str(FACTORY / "run_stage.sh"), str(ws), "1", "room-weekly-missing", "t1"], env=env)
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn("set WEEKLY_LEFT_PCT", p.stdout + p.stderr)
        self.assertFalse((ws / "band-work" / "result").exists())
        self.assertEqual(self.sends(), 0)

    def test_weekly_risk_override_is_scoped_to_the_named_judged_run(self):
        ws = self.workspace("sf-final-weekly-risk-oneoff")
        self.costs.write_text(json.dumps({"stages": {"1": {"max_delta_pct": None, "runs": 0}}}))
        env = {
            "JUDGED": "1",
            "RESULT_NAME": "judged-20261220",
            "ALLOW_WEEKLY_LIMIT_RISK": "judged-20261220",
            "WEEKLY_LEFT_PCT": "10",
        }
        p = self.run_stage(ws, "exposure-judged-20261220", **env)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        dispatch = (ws / "band-work/runs/exposure-judged-20261220/dispatch.txt").read_text()
        self.assertIn("weekly_risk_override=judged-20261220", dispatch)
        self.assertIn("weekly_practice_cost_pct=unknown", dispatch)
        self.assertEqual(self.sends(), 1)

    def test_weekly_risk_override_does_not_bypass_five_hour_guard(self):
        ws = self.workspace("sf-final-weekly-risk-five-hour-low")
        p = self.run_stage(
            ws,
            "exposure-judged-20261220",
            JUDGED="1",
            RESULT_NAME="judged-20261220",
            ALLOW_WEEKLY_LIMIT_RISK="judged-20261220",
            WEEKLY_LEFT_PCT="10",
            FIVE_HOUR_LEFT_PCT="94",
        )
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn("five-hour limit left; below 95%", p.stdout + p.stderr)
        self.assertFalse((ws / "band-work" / "judged-20261220").exists())
        self.assertEqual(self.sends(), 0)

    def test_weekly_risk_override_cannot_be_reused_for_another_run(self):
        ws = self.workspace("sf-final-weekly-risk-wrong-room")
        p = self.run_stage(
            ws,
            "another-room",
            JUDGED="1",
            RESULT_NAME="judged-20261220",
            ALLOW_WEEKLY_LIMIT_RISK="judged-20261220",
        )
        self.assertEqual(p.returncode, 64, p.stdout + p.stderr)
        self.assertIn("limited to the judged run", p.stdout + p.stderr)
        self.assertFalse((ws / "band-work/judged-20261220").exists())
        self.assertEqual(self.sends(), 0)

    def test_weekly_risk_override_covers_later_stages_of_that_run_only(self):
        guard = [sys.executable, str(FACTORY / "weekly_usage_guard.py")]
        env = {**os.environ, "WEEKLY_LEFT_PCT": "60", "ALLOW_WEEKLY_LIMIT_RISK": "judged-20261220",
               "PRACTICE_WEEKLY_COSTS_FILE": str(self.costs)}
        for n in ("2", "3", "4"):
            p = sh(guard + [n, "judged-20261220", "exposure-judged-20261220"], env=env)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        for override, result, room in (("judged-attempt-20261217", "judged-attempt-20261217", "exposure-judged-attempt-20261217"),
                                       ("judged-20261220", "judged-20261220", "another-room"),
                                       ("judged-20261220", "result", "exposure-judged-20261220")):
            p = sh(guard + ["2", result, room], env={**env, "ALLOW_WEEKLY_LIMIT_RISK": override})
            self.assertEqual(p.returncode, 64, (override, result, room, p.stdout))

    def test_judged_stage_one_refuses_five_hour_window_below_95(self):
        ws = self.workspace("sf-final-five-hour-low")
        p = self.run_stage(ws, "room-five-hour-low", JUDGED="1", FIVE_HOUR_LEFT_PCT="94")
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn("five-hour limit left; below 95%", p.stdout + p.stderr)
        self.assertFalse((ws / "band-work" / "result").exists())
        self.assertEqual(self.sends(), 0)

    def test_judged_stage_two_cannot_create_a_new_room(self):
        ws = self.workspace("sf-final-stage2-guard")
        p = sh(["bash", str(FACTORY / "run_stage.sh"), str(ws), "2", "room-stage2", "t2"],
               env=self.env(JUDGED="1"))
        self.assertEqual(p.returncode, 64, p.stdout + p.stderr)
        self.assertIn("same room", p.stdout + p.stderr)
        self.assertFalse(any(line.startswith("chat new") for line in self.calls.read_text().splitlines()))
        self.assertEqual(self.sends(), 0)

    def test_next_stage_refuses_while_stage_one_is_open(self):
        ws = self.workspace("ws-stage1-open")
        _, _, status, _ = self.make_stage1_record(ws, closed=False)
        p = sh(["bash", str(FACTORY / "dispatch_next_stage.sh"), str(ws), "2", "room-a"],
               env=self.env(CONFIRM_STAGE_USAGE="yes"))
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("no gate-backed VERIFY PASS", p.stdout + p.stderr)
        self.assertEqual(self.sends(), 0)
        self.assertTrue(status.exists())

    def test_next_stage_refuses_weekly_budget_below_practice_cost_before_sending(self):
        ws = self.workspace("ws-stage2-weekly-low")
        self.make_stage1_record(ws, closed=True)
        p = sh(["bash", str(FACTORY / "dispatch_next_stage.sh"), str(ws), "2", "room-a"],
               env=self.env(WEEKLY_LEFT_PCT="24"))
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn("requires 25%", p.stdout + p.stderr)
        self.assertEqual(self.sends(), 0)

    def test_next_stage_requires_cost_opt_in_before_sending(self):
        ws = self.workspace("ws-stage2-no-consent")
        self.make_stage1_record(ws, closed=True)
        env = self.env()
        env.pop("CONFIRM_STAGE_USAGE")
        p = sh(["bash", str(FACTORY / "dispatch_next_stage.sh"), str(ws), "2", "room-a"],
               env=env)
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn("consumes provider usage", p.stdout + p.stderr)
        self.assertEqual(self.sends(), 0)

    def test_next_stage_sends_in_existing_room_only_after_final_report(self):
        ws = self.workspace("ws-stage2-same-room")
        result, runs, _, _ = self.make_stage1_record(ws, closed=True)
        p = sh(["bash", str(FACTORY / "dispatch_next_stage.sh"), str(ws), "2", "room-a"],
               env=self.env(CONFIRM_STAGE_USAGE="yes", WATCH_ONCE="1"))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        calls = self.calls.read_text().splitlines()
        self.assertTrue(any(line.startswith("room send room-id") for line in calls), calls)
        self.assertFalse(any(line.startswith("chat new") for line in calls), calls)
        self.assertIn("stage=2", (runs / "stage-2-dispatch.txt").read_text())
        self.assertIn("stage=2", (runs / "dispatch.txt").read_text())
        self.assertTrue((result / "stage-1" / "Dockerfile").exists())

    def test_next_stage_fresh_sessions_reset_all_seats_and_send_the_previous_report(self):
        ws = self.workspace("ws-stage2-fresh-sessions")
        result, runs, _, log = self.make_stage1_record(ws, closed=True)
        candidate = "a" * 40
        evidence = "b" * 40
        gate_message = msg(92, "verifier", f"VERIFY PASS\nGATE PASS stage 1 candidate {candidate} at {evidence}")
        gate_message["inserted_at"] = "2026-12-17T12:00:00Z"
        report = (
            "Stage 1 closed: VERIFY PASS, gate re-run by me. The report is below; it asks nothing.\n\n"
            "Final report (stage 1 of 1)\n"
            f"- Outcome: PASS. Candidate commit {candidate}, evidence commit {evidence}, plan abc1234.\n"
            f"- Gate: GATE PASS stage 1 candidate {candidate} at {evidence}.\n- Blockers: none."
        )
        final_message = msg(93, "planner", report)
        final_message["inserted_at"] = "2026-12-17T12:00:03Z"
        log.write_text(json.dumps(gate_message) + "\n" + json.dumps(final_message) + "\n")

        p = sh(["bash", str(FACTORY / "dispatch_next_stage.sh"), str(ws), "2", "room-a"],
               env=self.env(FRESH_STAGE_SESSIONS="1", CONFIRM_STAGE_USAGE="yes", WATCH_ONCE="1"))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        calls = self.calls.read_text().splitlines()
        self.assertEqual(sum(line.startswith("runtime new-conversation ") for line in calls), 7, calls)
        self.assertEqual(sum(line.startswith("sessions --json ") for line in calls), 7, calls)
        send = next(line for line in calls if line.startswith("room send room-id "))
        self.assertIn("room send room-id ", send)
        self.assertEqual(self.calls.read_text().count("--mention"), 7)
        handoff = (runs / "stage-2-dispatch.md").read_text()
        self.assertIn(report, handoff)
        self.assertIn("evidence/stage-2/notes/", handoff)
        self.assertIn("stage-2/", handoff)

    def test_fresh_stage_reset_preflights_every_seat_before_resetting_or_sending(self):
        ws = self.workspace("ws-stage2-fresh-session-missing")
        self.make_stage1_record(ws, closed=True)
        p = sh(["bash", str(FACTORY / "dispatch_next_stage.sh"), str(ws), "2", "room-a"],
               env=self.env(FRESH_STAGE_SESSIONS="1", MISSING_SEAT="auditor", CONFIRM_STAGE_USAGE="yes"))
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("expected one runtime session for auditor", p.stdout + p.stderr)
        calls = self.calls.read_text().splitlines()
        self.assertFalse(any(line.startswith("runtime new-conversation ") for line in calls), calls)
        self.assertEqual(self.sends(), 0)
        self.assertFalse((ws / "band-work/runs/room-a/stage-2-dispatch.txt").exists())

    def test_dispatch_once_and_practice_tools_excluded(self):
        ws = self.workspace("ws-practice")
        p = self.run_stage(ws, "room-a")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        res = ws / "band-work" / "result"
        self.assertTrue((res / "factory" / "gate.sh").exists())
        for b in ("prep_pass.sh", "hf_seat_test.sh"):
            self.assertFalse((res / "factory" / b).exists(), b)
        self.assertNotIn("prep_pass.sh", git(res, "ls-files"))
        dt = (ws / "band-work/runs/room-a/dispatch.txt").read_text()
        self.assertIn("judged=0", dt)
        self.assertEqual(self.sends(), 1)
        p2 = self.run_stage(ws, "room-a")
        self.assertEqual(p2.returncode, 3, p2.stdout)
        self.assertIn("already dispatched", p2.stdout)
        self.assertEqual(self.sends(), 1)

    def test_judged_workspace_refuses_a_reused_result_containing_practice_tools(self):
        ws = self.workspace("sf-final-ws")
        res = ws / "band-work" / "result"
        (res / "factory").mkdir(parents=True)
        git(res, "init", "-q")
        (res / "factory" / "prep_pass.sh").write_text("#!/bin/sh\n")
        p = self.run_stage(ws, "room-j")
        self.assertEqual(p.returncode, 3, p.stdout + p.stderr)
        self.assertIn("requires a fresh result repository", p.stdout + p.stderr)
        self.assertEqual(self.calls.read_text(), "")
        self.assertEqual(self.sends(), 0)

    def test_judged_flag_is_recorded(self):
        ws = self.workspace("sf-final-ok")
        p = self.run_stage(ws, "room-k")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("judged=1", (ws / "band-work/runs/room-k/dispatch.txt").read_text())

    def resume(self, ws, run, **kw):
        return sh(["bash", str(FACTORY / "resume_room.sh"), "room-id", run, "result", "1"],
                  env=self.env(WS=str(ws), **kw))

    def runs_dir(self, ws, run, judged):
        d = ws / "band-work" / "runs" / run
        d.mkdir(parents=True, exist_ok=True)
        (d / "dispatch.txt").write_text(f"room={run}\ndispatched=2026-12-15T00:00:00Z\njudged={judged}\nstage=1\n")
        (d / "dispatch.md").write_text("dispatch\n")

    def session(self, seat, minutes_ago, text):
        d = self.home / ".claude" / "projects" / "p"
        d.mkdir(parents=True, exist_ok=True)
        ts = (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).isoformat().replace("+00:00", "Z")
        rows = [{"type": "user", "timestamp": ts, "message": {"content": watch_room.SIGNS[seat]}},
                {"type": "assistant", "timestamp": ts, "message": {"content": [{"type": "text", "text": text}]}}]
        (d / f"{seat}.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")

    def test_resume_refuses_judged_room(self):
        ws = self.workspace("ws-resume-j")
        self.runs_dir(ws, "room-j", 1)
        self.session("planner", 30, "You've hit your limit")
        p = self.resume(ws, "room-j")
        self.assertEqual(p.returncode, 3, p.stdout)
        self.assertEqual(self.sends(), 0)

    def test_resume_refuses_while_a_seat_works(self):
        ws = self.workspace("ws-resume-w")
        self.runs_dir(ws, "room-w", 0)
        self.session("planner", 30, "You've hit your limit")
        self.session("builder", 0, "building")
        p = self.resume(ws, "room-w")
        self.assertEqual(p.returncode, 4, p.stdout)
        self.assertEqual(self.sends(), 0)

    def test_resume_refuses_idle_room_without_limit(self):
        ws = self.workspace("ws-resume-i")
        self.runs_dir(ws, "room-i", 0)
        self.session("auditor", 20, "fault runs scheduled, waking in 20 minutes")
        p = self.resume(ws, "room-i")
        self.assertEqual(p.returncode, 5, p.stdout)
        self.assertEqual(self.sends(), 0)

    def test_resume_sends_once_after_a_limit_stop(self):
        ws = self.workspace("ws-resume-l")
        self.runs_dir(ws, "room-l", 0)
        self.session("planner", 30, "You've hit your limit")
        p = self.resume(ws, "room-l")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.sends(), 1)


class Docs(unittest.TestCase):
    CHANGED = ["FACTORY.md", "README.md", "docs/DISPATCH.md", "mandates-variants/README.md"]

    def test_no_em_dashes(self):
        files = [STARTER / f for f in self.CHANGED] + list((STARTER / "mandates").glob("*.md")) + \
            [f for f in FACTORY.rglob("*") if f.is_file() and f.suffix in (".py", ".sh", ".md")]
        for f in files:
            self.assertFalse(chr(0x2014) in f.read_text(), f"em dash in {f}")

    def test_seat_table_matches_mandates(self):
        text = (STARTER / "FACTORY.md").read_text()
        for f in (STARTER / "mandates").glob("*.md"):
            model = [l for l in f.read_text().splitlines() if l.startswith("Model:")][0].split(":", 1)[1].strip()
            row = [l for l in text.splitlines() if l.startswith(f"| {f.stem} |")]
            self.assertTrue(row and model in row[0], f"{f.stem}: {model}")

    def test_adrs_in_order(self):
        import re
        nums = [int(n) for n in re.findall(r"\*\*ADR (\d+)\.", (STARTER / "FACTORY.md").read_text())]
        self.assertEqual(nums, list(range(1, len(nums) + 1)))

    def test_readme_names_only_tools_that_exist(self):
        import re
        line = [l for l in (STARTER / "README.md").read_text().splitlines() if l.startswith("- `factory/`")][0]
        for name in re.findall(r"`([a-z_]+\.(?:sh|py|md))`", line):
            self.assertTrue((FACTORY / name).exists(), name)

    def test_commit_lanes(self):
        repo = make_repo("lanes")
        commit_change(repo, "stage-1/app.py", "x = 1\n", "code", author="builder")
        commit_change(repo, "stage-1/tests/spec/test_more.py", "import unittest\n", "test", author="tester")
        p = sh([sys.executable, "factory/check_commits.py"], cwd=repo)
        self.assertEqual(p.returncode, 0, p.stdout)
        commit_change(repo, "stage-1/tests/spec/test_more.py", "import os\n", "sweep", author="builder")
        p = sh([sys.executable, "factory/check_commits.py"], cwd=repo)
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertIn("builder committed stage-1/tests/spec/test_more.py", p.stdout)


class FreshRunHardening(unittest.TestCase):
    """Dec 20 review before the fresh judged run (judged-20261221)."""
    SHA = "1234567890abcdef1234567890abcdef12345678"
    REF = "abcdef1234567890abcdef1234567890abcdef12"

    setUp = Recovery.setUp
    sends = Recovery.sends
    env = Recovery.env
    workspace = Recovery.workspace
    run_stage = Recovery.run_stage
    make_stage1_record = Recovery.make_stage1_record

    def gate_pass(self, stage=3, cand=None, ref=None, at="2026-12-20T10:00:00Z"):
        cand, ref = cand or self.SHA, ref or self.REF
        g = msg(1, "verifier", f"VERIFY PASS\nGATE PASS stage {stage} candidate {cand} at {ref}")
        g["inserted_at"] = at
        return (watch_room.gate_line(g["content"]), watch_room.when(g))

    def report(self, body, at="2026-12-20T10:00:05Z"):
        m = msg(2, "planner", body)
        m["inserted_at"] = at
        return m

    def test_final_report_in_the_planner_mandate_form_is_recognized(self):
        gp = self.gate_pass()
        body = (f"Final report (stage 3 of 4)\n- Outcome: PASS. Candidate {self.SHA}, evidence {self.REF}.\n"
                f"- Gate: GATE PASS stage 3 candidate {self.SHA} at {self.REF}\n- Blockers: none.")
        self.assertTrue(watch_room.is_final_report(self.report(body), "planner", gp))
        planner = (STARTER / "mandates/planner.md").read_text()
        self.assertIn("First line: Final report (stage N of 4)", planner)
        self.assertIn("- Outcome: PASS. Candidate followed by the full candidate hash", planner)
        self.assertIn("- Gate: and the GATE PASS line copied exactly", planner)

    def test_final_report_with_short_ids_and_a_mention_before_the_heading(self):
        gp = self.gate_pass()
        body = (f"@[[0315452d-abd3-468b-bd8b-4f3849e751ec]] Final report (stage 3 of 4)\n"
                f"- Outcome: PASS. Candidate `{self.SHA[:7]}`, evidence `{self.REF[:8]}`.\n- Blockers: none.")
        self.assertTrue(watch_room.is_final_report(self.report(body), "planner", gp))

    def test_final_report_carrying_only_the_gate_line_is_recognized(self):
        gp = self.gate_pass()
        body = (f"**Stage 3 final report.** Everything passed.\nGATE PASS stage 3 candidate {self.SHA} at {self.REF}\n"
                "Rounds: 2. Blockers: none.")
        self.assertTrue(watch_room.is_final_report(self.report(body), "planner", gp))

    def test_relay_without_final_report_words_is_not_the_report(self):
        gp = self.gate_pass()
        body = f"Thanks, VERIFY PASS noted.\nGATE PASS stage 3 candidate {self.SHA} at {self.REF}"
        self.assertFalse(watch_room.is_final_report(self.report(body), "planner", gp))

    def test_final_report_naming_another_commit_or_stage_is_refused(self):
        gp = self.gate_pass()
        other = "f" * 40
        for body in (f"Final report (stage 3 of 4)\n- Outcome: PASS. Candidate {other}, evidence {self.REF}.",
                     f"Final report (stage 2 of 4)\n- Outcome: PASS. Candidate {self.SHA}, evidence {self.REF}.",
                     f"Final report\nGATE PASS stage 2 candidate {self.SHA} at {self.REF}",
                     f"Final report\nGATE PASS stage 3 candidate {self.SHA} at {other}"):
            with self.subTest(body=body):
                self.assertFalse(watch_room.is_final_report(self.report(body), "planner", gp))

    def run_watcher(self, name, messages, stage="3"):
        bindir = ROOT / f"bin-{name}"
        bindir.mkdir(exist_ok=True)
        data = ROOT / f"{name}.json"
        data.write_text(json.dumps({"messages": messages}))
        (bindir / "band").write_text(f"#!/bin/sh\ncase \"$1 $2\" in\n  'room messages') cat {data} ;;\n  *) echo none ;;\nesac\n")
        (bindir / "band").chmod(0o755)
        status, log = ROOT / f"{name}-status.txt", ROOT / f"{name}-log.jsonl"
        for f in (status, log):
            if f.exists():
                f.unlink()
        p = sh([sys.executable, str(FACTORY / "watch_room.py"), "room1", str(log), str(status), "planner", "OWNER-1"],
               env={"PATH": f"{bindir}:{os.environ['PATH']}", "WATCH_ONCE": "1", "WATCH_STAGE": stage,
                    "HOME": str(ROOT / "home-empty")})
        self.assertEqual(p.returncode, 0, p.stderr)
        return status.read_text()

    def test_a_task_recorded_as_blocked_does_not_hide_a_later_pass(self):
        final = (f"Final report (stage 3 of 4)\n- Outcome: PASS. Candidate {self.SHA}, evidence {self.REF}.\n"
                 f"- Gate: GATE PASS stage 3 candidate {self.SHA} at {self.REF}")
        text = self.run_watcher("watch-blocked-then-pass", [
            msg(1, "planner", "Task #12 recorded as blocked: optimizer ended its turn with no result.", 1),
            msg(2, "verifier", f"VERIFY PASS\nGATE PASS stage 3 candidate {self.SHA} at {self.REF}", 2),
            msg(3, "planner", final, 3)])
        self.assertIn("stage closed: yes, VERIFY PASS backed by GATE PASS", text)
        self.assertIn("final report in: yes", text)
        self.assertIn("watcher stopped: final report from planner at", text)

    def test_the_latest_pass_is_the_one_the_final_report_must_name(self):
        newer = "9" * 40
        final = (f"Final report (stage 3 of 4)\n- Outcome: PASS. Candidate {newer}, evidence {self.REF}.\n"
                 f"- Gate: GATE PASS stage 3 candidate {newer} at {self.REF}")
        text = self.run_watcher("watch-two-passes", [
            msg(1, "verifier", f"VERIFY PASS\nGATE PASS stage 3 candidate {self.SHA} at {self.REF}", 1),
            msg(2, "verifier", f"VERIFY PASS\nGATE PASS stage 3 candidate {newer} at {self.REF}", 2),
            msg(3, "planner", final, 3)])
        self.assertIn("final report in: yes", text)

    def test_watcher_outlasts_a_long_foreground_command(self):
        src = (FACTORY / "watch_room.py").read_text()
        self.assertIn('os.environ.get("WATCH_SILENT", 18000)', src)
        self.assertIn('os.environ.get("WATCH_LIMIT", 23400)', src)

    def test_weekly_override_accepts_the_fresh_run_and_only_in_its_room(self):
        guard = [sys.executable, str(FACTORY / "weekly_usage_guard.py")]
        env = {"WEEKLY_LEFT_PCT": "55", "PRACTICE_WEEKLY_COSTS_FILE": str(self.costs)}
        for n in ("1", "2", "3", "4"):
            p = sh(guard + [n, "judged-20261221", "exposure-judged-20261221"],
                   env={**env, "ALLOW_WEEKLY_LIMIT_RISK": "judged-20261221"})
            self.assertEqual(p.returncode, 0, p.stdout)
        for override, result, room in (("judged-20261221", "judged-20261221", "exposure-judged-20261220"),
                                       ("judged-20261221", "judged-20261220", "exposure-judged-20261220"),
                                       ("judged-20261222", "judged-20261222", "exposure-judged-20261222")):
            p = sh(guard + ["2", result, room], env={**env, "ALLOW_WEEKLY_LIMIT_RISK": override})
            self.assertEqual(p.returncode, 64, (override, result, room, p.stdout))

    def test_fresh_run_stage_one_command_starts_with_the_new_names(self):
        ws = self.workspace("sf-final-fresh-20261221")
        p = sh(["bash", str(FACTORY / "run_stage.sh"), str(ws), "1", "exposure-judged-20261221",
                "exposure-judged-20261221"],
               env=self.env(JUDGED="1", RESULT_NAME="judged-20261221", ALLOW_WEEKLY_LIMIT_RISK="judged-20261221",
                            FRESH_STAGE_SESSIONS="1", WEEKLY_LEFT_PCT="55", WATCH_ONCE="1"))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        runs = ws / "band-work/runs/exposure-judged-20261221"
        record = (runs / "dispatch.txt").read_text()
        self.assertIn("fresh_stage_sessions=1", record)
        self.assertIn("weekly_risk_override=judged-20261221", record)
        handoff = (runs / "dispatch.md").read_text()
        self.assertIn('first line exactly "Final report (stage 1 of 4)"', handoff)
        self.assertIn("time limit set explicitly (up to 3600000 ms)", handoff)
        wrapper = (ws / "band-work/seats/exposure-judged-20261221/optimizer.sh").read_text()
        self.assertIn("BASH_MAX_TIMEOUT_MS=3600000", wrapper)
        self.assertIn("BASH_DEFAULT_TIMEOUT_MS=300000", wrapper)
        result = ws / "band-work/judged-20261221"
        self.assertEqual((result / ".gitignore").read_text(), "__pycache__/\n*.pyc\n")
        tracked = git(result, "ls-files", ".gitignore")
        self.assertEqual(tracked, ".gitignore")

    def test_later_stages_keep_fresh_sessions_when_the_variable_is_left_out(self):
        ws = self.workspace("ws-stage2-fresh-inherited")
        _, runs, _, _ = self.make_stage1_record(ws, closed=True)
        with open(runs / "dispatch.txt", "a") as f:
            f.write("fresh_stage_sessions=1\n")
        env = self.env(CONFIRM_STAGE_USAGE="yes", WATCH_ONCE="1")
        env.pop("FRESH_STAGE_SESSIONS", None)
        p = sh(["bash", str(FACTORY / "dispatch_next_stage.sh"), str(ws), "2", "room-a"], env=env)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("FRESH_STAGE_SESSIONS=1 from the run record", p.stdout)
        calls = self.calls.read_text().splitlines()
        self.assertEqual(sum(line.startswith("runtime new-conversation ") for line in calls), 7, calls)
        self.assertIn("fresh_stage_sessions=1", (runs / "dispatch.txt").read_text())
        self.assertIn('first line exactly "Final report (stage 2 of 4)"', (runs / "stage-2-dispatch.md").read_text())

    def test_explicit_zero_still_sends_the_full_dispatch_to_the_lead(self):
        ws = self.workspace("ws-stage2-fresh-off")
        _, runs, _, _ = self.make_stage1_record(ws, closed=True)
        with open(runs / "dispatch.txt", "a") as f:
            f.write("fresh_stage_sessions=1\n")
        p = sh(["bash", str(FACTORY / "dispatch_next_stage.sh"), str(ws), "2", "room-a"],
               env=self.env(FRESH_STAGE_SESSIONS="0", CONFIRM_STAGE_USAGE="yes", WATCH_ONCE="1"))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertFalse(any(l.startswith("runtime new-conversation ") for l in self.calls.read_text().splitlines()))
        self.assertIn("Final report (stage 2 of 4)", (runs / "stage-2-dispatch.md").read_text())

    def test_every_mandate_runs_long_jobs_in_the_foreground(self):
        for f in (STARTER / "mandates").glob("*.md"):
            t = f.read_text()
            self.assertIn("runs in the foreground with its command time limit set explicitly, up to 60 minutes", t, f.name)
            self.assertIn("is never started with &, nohup or a background option", t, f.name)
            self.assertNotIn("10 minutes without new output", t, f.name)
        with tempfile.TemporaryDirectory() as d:
            for f in (STARTER / "mandates").glob("*.md"):
                shutil.copy(f, d)
            bad = pathlib.Path(d, "builder.md")
            bad.write_text(bad.read_text().replace("is never started with &, nohup or a background option", "may run anywhere"))
            p = sh([sys.executable, str(FACTORY / "check_mandates.py"), d])
            self.assertNotEqual(p.returncode, 0)

    def test_planner_wakes_a_silent_seat_before_blocking_its_task(self):
        planner = (STARTER / "mandates/planner.md").read_text()
        self.assertIn("does not mark the task Blocked for that alone", planner)
        self.assertIn("If the job is still running, the planner sets a wakeup of 5 minutes or less", planner)
        self.assertIn("The words recorded as blocked appear only in that stage-level report", planner)

    def test_one_seat_names_each_candidate_so_no_seat_waits_on_the_planner(self):
        # Judged stage 3 (Dec 20): builder and tester both waited for the planner to name a
        # frozen commit while the planner waited for them; no mandate said who names a candidate.
        m = {f.stem: f.read_text() for f in (STARTER / "mandates").glob("*.md")}
        self.assertIn("The builder is the one seat that names each verifier candidate.", m["builder"])
        self.assertIn("No seat waits for the planner to name a candidate or a freeze.", m["builder"])
        self.assertIn("The planner never names a candidate or a freeze", m["planner"])
        for seat in ("optimizer", "interface", "tester"):
            self.assertIn("It never waits for the planner to name a candidate or a freeze.", m[seat], seat)
        for seat in ("optimizer", "interface"):
            self.assertIn("one message to @builder and @tester with the commit", m[seat], seat)

    def test_rehearsal_is_practice_only(self):
        script = FACTORY / "rehearse_fresh_reset.py"
        p = sh([sys.executable, str(script), str(ROOT / "sf-final-x")], env={"CONFIRM_STAGE_USAGE": "yes"})
        self.assertEqual(p.returncode, 64, p.stdout)
        self.assertIn("judged workspace", p.stdout)
        p = sh([sys.executable, str(script), str(ROOT / "sf-dev-x")], env={"CONFIRM_STAGE_USAGE": ""})
        self.assertEqual(p.returncode, 2, p.stdout)
        ws = self.workspace("sf-final-no-rehearsal")
        r = self.run_stage(ws, "room-no-rehearsal", JUDGED="1", WATCH_ONCE="1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse((ws / "band-work/result/factory/rehearse_fresh_reset.py").exists())

    def test_verifier_runs_the_organiser_harness_and_tester_keeps_out_of_its_evidence(self):
        # The gate requires organiser_harness=pass, which verify.sh records only with HARNESS_DIR set.
        verifier = (STARTER / "mandates/verifier.md").read_text()
        self.assertIn("sets HARNESS_DIR to the organisers' challenge checkout", verifier)
        tester = (STARTER / "mandates/tester.md").read_text()
        self.assertIn("own runs set VERIFY_OUT to a folder outside the repository", tester)
        text = fresh_stage.stage_handoff(1, "/ws", "/ws/band-work/r", "exposure", "room", "/nonexistent")
        self.assertIn("HARNESS_DIR=/ws/starfield-buildathon-2026 HARNESS_TRACK=exposure factory/verify.sh 1 <candidate>", text)
        self.assertIn("HARNESS_DIR=<WORKSPACE>/starfield-buildathon-2026", (STARTER / "docs/DISPATCH.md").read_text())
        self.assertIn('os.environ.get("WATCH_POLL", 15)', (FACTORY / "watch_room.py").read_text())

    def test_stages_two_to_four_dispatch_in_order_in_one_room(self):
        # Offline walk through the judged chain: each later stage needs the previous stage's
        # gate-backed final report in the watcher status and log, then sends one handoff.
        ws = self.workspace("ws-chain-2-4")
        result, runs, status, log = self.make_stage1_record(ws, closed=True)
        with open(runs / "dispatch.txt", "a") as f:
            f.write("fresh_stage_sessions=1\n")
        lines = log.read_text()
        for n in (2, 3, 4):
            env = self.env(CONFIRM_STAGE_USAGE="yes", WATCH_ONCE="1")
            env.pop("FRESH_STAGE_SESSIONS", None)
            spec = ws / "starfield-buildathon-2026/challenges/exposure/spec" / f"stage-{n}.md"
            spec.write_text(f"# Stage {n}\n")
            early = sh(["bash", str(FACTORY / "dispatch_next_stage.sh"), str(ws), str(n + 1), "room-a"], env=env)
            self.assertNotEqual(early.returncode, 0, f"stage {n + 1} must not jump ahead")
            p = sh(["bash", str(FACTORY / "dispatch_next_stage.sh"), str(ws), str(n), "room-a"], env=env)
            self.assertEqual(p.returncode, 0, f"stage {n}: " + p.stdout + p.stderr)
            handoff = (runs / f"stage-{n}-dispatch.md").read_text()
            self.assertIn(f'first line exactly "Final report (stage {n} of 4)"', handoff)
            again = sh(["bash", str(FACTORY / "dispatch_next_stage.sh"), str(ws), str(n), "room-a"], env=env)
            self.assertNotEqual(again.returncode, 0, f"stage {n} resend: " + again.stdout)
            self.assertIn("nothing was sent", again.stdout)
            (result / f"stage-{n}").mkdir(exist_ok=True)
            (result / f"stage-{n}" / "Dockerfile").write_text("FROM scratch\n")
            cand, ev = str(n) * 40, chr(ord("a") + n) * 40
            g = msg(100 + n, "verifier", f"VERIFY PASS\nGATE PASS stage {n} candidate {cand} at {ev}")
            g["inserted_at"] = f"2026-12-2{n}T12:00:00Z"
            fr = msg(200 + n, "planner", f"Final report (stage {n} of 4)\n- Outcome: PASS. Candidate {cand}, "
                                         f"evidence {ev}.\n- Gate: GATE PASS stage {n} candidate {cand} at {ev}")
            fr["inserted_at"] = f"2026-12-2{n}T12:00:05Z"
            lines += json.dumps(g) + "\n" + json.dumps(fr) + "\n"
            log.write_text(lines)
            status.write_text("room: room-id\nstage closed: yes, VERIFY PASS backed by GATE PASS, x\n"
                              f"final report in: yes, {fr['inserted_at']}\n"
                              f"watcher stopped: final report from planner at {fr['inserted_at']}\n")
        calls = self.calls.read_text().splitlines()
        self.assertEqual(sum(l.startswith("room send room-id ") for l in calls), 3)
        self.assertEqual(sum(l.startswith("runtime new-conversation ") for l in calls), 21)
        self.assertIn("stage=4", (runs / "dispatch.txt").read_text())

    def test_judged_commands_doc_names_the_fresh_run(self):
        doc = (STARTER / "docs/JUDGED_RUN_COMMANDS.md").read_text()
        self.assertIn("RESULT_NAME=judged-20261221 ALLOW_WEEKLY_LIMIT_RISK=judged-20261221", doc)
        self.assertIn("exposure-judged-20261221", doc)
        self.assertGreaterEqual(doc.count("FRESH_STAGE_SESSIONS=1 CONFIRM_STAGE_USAGE=yes"), 4)
        self.assertNotIn("RESULT_NAME=judged-20261220", doc)



def tearDownModule():
    if os.environ.get("KEEP_TEST_DIR") != "1":
        shutil.rmtree(ROOT, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
