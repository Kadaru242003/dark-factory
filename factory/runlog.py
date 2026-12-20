"""Build the measured time and results table for FACTORY.md from evidence/.
Standard library only.

Usage: python3 factory/runlog.py [evidence_dir]
Reads every evidence/stage-N/<commit>/summary.json and evidence/stage-N/faults.csv,
and prints a Markdown table: rounds, last result, seconds spent verifying,
spec tests run and failed, faults caught and missed (a fault that only broke
the build or another requirement's test counts as missed for its own requirement).
"""
import csv
import json
import pathlib
import sys


def main(argv):
    root = pathlib.Path(argv[0] if argv else "evidence")
    rows = []
    for stage_dir in sorted(root.glob("stage-*"), key=lambda p: int(p.name.split("-")[1])):
        sums = []
        for f in stage_dir.glob("*/summary.json"):
            try:
                sums.append((f.stat().st_mtime, json.loads(f.read_text())))
            except (OSError, ValueError):
                continue
        sums.sort(key=lambda x: x[0])
        caught = missed = 0
        fc = stage_dir / "faults.csv"
        if fc.exists():
            for r in csv.reader(fc.open()):
                if len(r) >= 5:
                    caught += r[4] == "caught"
                    missed += r[4] in ("missed", "caught-other", "caught-build")
        last = sums[-1][1] if sums else {}
        passed = (last.get("spec_tests") == "pass" and last.get("organiser_harness") != "fail"
                  and last.get("browser_tests") != "fail" and not last.get("spec_tests_skipped"))
        rows.append((
            stage_dir.name, len(sums), "pass" if passed else ("fail" if sums else "none"),
            sum(s.get("seconds", 0) for _, s in sums),
            last.get("spec_tests_run", 0), last.get("spec_tests_failed", 0), caught, missed,
        ))
    print("| Stage | Verify rounds | Last result | Seconds verifying | Spec tests | Failed | Faults caught | Faults missed |")
    print("|---|---|---|---|---|---|---|---|")
    for r in rows:
        print("| " + " | ".join(str(x) for x in r) + " |")


if __name__ == "__main__":
    main(sys.argv[1:])
