#!/usr/bin/env python3
"""Run a whole list of seeded faults against one candidate, in one foreground call.

Usage: python3 factory/fault_batch.py <stage> <list-file> [candidate]

The list file has one fault per line, "REQUIREMENT-ID path/to/patch", blank lines
and lines starting with # ignored. The unpatched candidate is checked once first
(factory/fault_check.sh --base-only); if it does not pass, nothing else runs.
Then the faults run FAULT_JOBS at a time (default 2), each with its own clean
clone, network and containers, and each stopped after FAULT_TIMEOUT seconds
(default 900, recorded as "timeout"). Results go to evidence/stage-N/faults.csv
through fault_check.sh; this prints one line per fault and a summary.
Exit 0 only when every fault in the list was "caught".
Standard library only; works with the macOS system Python.
"""
import os
import signal
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

VERDICTS = ("caught-build", "caught-other", "caught", "missed", "refused-base", "refused-patch")


def run(cmd, timeout):
    """Run in its own process group; on timeout send TERM so verify.sh cleans up its containers."""
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         start_new_session=True)
    try:
        out, _ = p.communicate(timeout=timeout)
        return p.returncode, out
    except subprocess.TimeoutExpired:
        for sig, wait in ((signal.SIGTERM, 30), (signal.SIGKILL, 10)):
            try:
                os.killpg(p.pid, sig)
                p.communicate(timeout=wait)
                break
            except (ProcessLookupError, subprocess.TimeoutExpired):
                continue
        return 124, "timeout"


def verdict_of(out):
    for line in reversed(out.splitlines()):
        if line.startswith("FAULT ") and ": " in line:
            v = line.rsplit(": ", 1)[1].strip()
            if v in VERDICTS:
                return v
    return "timeout" if out == "timeout" else "error"


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    stage, listfile = argv[0], argv[1]
    cand = argv[2] if len(argv) > 2 else "HEAD"
    here = os.path.dirname(os.path.abspath(__file__))
    check = os.path.join(here, "fault_check.sh")
    jobs = int(os.environ.get("FAULT_JOBS", "2"))
    timeout = int(os.environ.get("FAULT_TIMEOUT", "900"))
    cand = subprocess.run(["git", "rev-parse", cand + "^{commit}"], capture_output=True,
                          text=True, check=True).stdout.strip()
    faults = []
    for raw in open(listfile):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            print(f"skipping malformed line: {line}")
            continue
        faults.append((parts[0], parts[1]))
    if not faults:
        print("no faults in the list")
        return 2

    rc, out = run(["bash", check, "--base-only", stage, cand], timeout)
    print(out.strip().splitlines()[-1] if out.strip() else f"base check exit {rc}", flush=True)
    if rc != 0:
        print(f"BATCH: the unpatched candidate {cand[:8]} does not pass verify.sh; no fault counts")
        return 2

    def one(item):
        req, patch = item
        code, text = run(["bash", check, stage, patch, req, cand], timeout)
        return req, patch, verdict_of(text)

    results = []
    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        for fut in as_completed([pool.submit(one, f) for f in faults]):
            req, patch, v = fut.result()
            results.append((req, patch, v))
            print(f"{req}\t{os.path.basename(patch)}\t{v}", flush=True)
    counts = {}
    for _, _, v in results:
        counts[v] = counts.get(v, 0) + 1
    summary = ", ".join(f"{k} {counts[k]}" for k in sorted(counts))
    print(f"BATCH {cand[:8]}: {len(results)} faults: {summary}")
    return 0 if counts.get("caught", 0) == len(results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
