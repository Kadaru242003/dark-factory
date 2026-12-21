# Stage 3 verdict log

## Round 1: candidate 5b26b11a99d0a6de141f06ad1655e2cab26e22d3. Result: VERIFY FAIL

| Check | Command | Result |
|---|---|---|
| Organiser harness, isolated (job command) | `.venv/bin/python -m harness run --track exposure --repo <repo> --stage 3 --out runs/exposure-judged-20261221/stage-3-round-1 --mode isolated` | stage 3 pass (stage 4 fail, later stage) |
| verify.sh | `HARNESS_DIR=... HARNESS_TRACK=exposure factory/verify.sh 3 5b26b11a...` | pass: 459 spec tests, 19 browser tests, 0 skipped, PORT, harness (5b26b11a/summary.json) |
| Simulator (world_3 play + audit incl. reads of the past), --cpus 2 --memory 2g | verifier/simplay.py, 18 default and 6 largest quarters over the three profiles | pass: 24/24 clean, slowest 0.4324 s < 0.5 s (verifier/timing-5b26b11a.md) |
| kill -9 restart, history and idempotent repeats | verifier/restart_check.py | pass (verifier/restart-5b26b11a.txt) |
| Rescore | factory/rescore.py, 24 fresh seeds, salt e2ae18b7... | PASS, better on 24 of 24; total 1,743,059,485 vs baseline 6,545,973,492 (SCORE.md) |
| Fault audit | auditor, faults.csv at 08ede4a | 20 faults: caught 13, caught-other 6 (REQ-1, 8, 9, 10, 11, 19), caught-build 1 (REQ-12, clone checkout failure, not a test result). Not auditable: REQ-21, REQ-19 (942a9f4) |

Per requirement: REQ-2..7 and REQ-13..18, 20 pass (tests pass, own fault caught). REQ-1, 8, 9, 10, 11 FAIL: own fault not caught by a test named for the requirement. REQ-12 FAIL: no fault result (clone failure). REQ-19 not auditable over HTTP; restart side observed by restart_check (the stage-2 import floor itself is not yet in the restart check). REQ-21 umbrella: suite, timing, restart, PORT observations pass.

Observation: in the batch, test_req_21_s1_35_volume_timing failed on every fault run while the base check passed; the batch overlapped my rescore run on this host (09:25-09:33).

False claims: none. Builder's REQ-10 "partial" is conservative: rescore 24/24 better.
Owners: REQ-1, 8, 9, 10, 11 test gaps -> tester. REQ-12 fault run -> auditor.

Gate (factory/gate.sh 3 5b26b11a... c1f2ea08):
- FAIL stage-3/ changed after the candidate; verify the newer commit instead (tester's tests 1fdabe8, ed4feec)
- FAIL requirements with no caught fault and no not-auditable reason: REQ-1, REQ-5, REQ-6, REQ-8, REQ-9, REQ-10, REQ-11, REQ-12
- GATE FAIL stage 3 candidate 5b26b11a99d0a6de141f06ad1655e2cab26e22d3 at c1f2ea0866ce56917358082b8ec131f78cfe8177 (2 problems)
REQ-5 and REQ-6: their faults.csv rows are interleaved into one line (the REQ-6 row is cut off mid-field and the REQ-5 row starts inside it), so the gate reads neither as caught.
Round 1 of 1 so far.
