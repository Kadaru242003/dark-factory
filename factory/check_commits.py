#!/usr/bin/env python3
"""Check that each seat committed only the files it owns.

Usage: python3 factory/check_commits.py [revision-range]   (default: the whole history)

Seats commit into one shared working tree, so a seat that stages everything sweeps up
other seats' half-finished files. This reads every commit in the range, takes the seat
from the author name, and lists each file a seat committed outside its own paths.
Commits by "setup" (run_stage.sh) and "fault" (throwaway clones) are not checked.
Exit 0 when every commit stays in its lane, 1 otherwise. Read only, standard library only.
"""
import re
import subprocess
import sys

ST = r"stage-\d+/"
NOTES = r"evidence/stage-\d+/notes/{seat}\.md$"
OWN = {
    "planner": [r"plans/", NOTES],
    "tester": [ST + r"tests/", NOTES],
    "builder": [ST + r"(?!tests/)", NOTES],
    "interface": [ST + r"(?!tests/)", r"evidence/stage-\d+/ui/", NOTES],
    "optimizer": [ST + r"(?!tests/)", r"evidence/stage-\d+/OBJECTIVE\.md$", NOTES],
    "verifier": [r"evidence/"],
    "auditor": [r"evidence/stage-\d+/(faults\.csv|faults/|fault-base/|AUDIT\.md|not-auditable\.csv|audit/)",
                r"factory/LESSONS\.md$", NOTES],
}
SKIP = {"setup", "fault"}


def main(argv):
    rng = argv[0] if argv else "HEAD"
    log = subprocess.run(["git", "log", "--no-merges", "--format=@@%H %an", "--name-only", rng],
                         capture_output=True, text=True, check=True).stdout
    bad, checked, sha, seat = [], 0, None, None
    for line in log.splitlines():
        if line.startswith("@@"):
            sha, _, author = line[2:].partition(" ")
            seat = author.strip().lower()
            if seat not in SKIP:
                checked += 1
            continue
        path = line.strip()
        if not path or seat in SKIP:
            continue
        rules = OWN.get(seat)
        if rules is None:
            bad.append(f"{sha[:8]} author '{seat}' is not a seat: {path}")
            continue
        if not any(re.match(r.replace("{seat}", re.escape(seat)), path) for r in rules):
            bad.append(f"{sha[:8]} {seat} committed {path}, which it does not own")
    for b in bad:
        print(b)
    print(f"COMMITS {'OK' if not bad else 'FAIL'}: {checked} seat commits checked, {len(bad)} files outside their seat's paths")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
