# Stage 2 verdict log

## Round 1: candidate 3de4048dfdabfa3a798146473bc30c14efd41c23. Result: VERIFY FAIL

| Check | Command | Result |
|---|---|---|
| Organiser harness, isolated | `.venv/bin/python -m harness run --track exposure --repo <repo> --stage 2 --out runs/exposure-judged-20261221/stage-2-round-1 --mode isolated` | stage 2 pass |
| verify.sh | `HARNESS_DIR=... HARNESS_TRACK=exposure factory/verify.sh 2 3de4048d...` | pass: 294 spec tests, 18 browser tests, 0 skipped, PORT, harness (3de4048d/summary.json) |
| Simulator (world_2), --cpus 2 --memory 2g | verifier/simplay.py, 20 default and 3 largest quarters | pass: audits clean, slowest 0.3773 s < 0.5 s (verifier/timing-3de4048d.md) |
| REQ-32, kill -9 restart and idempotency | verifier/restart_check.py | pass (verifier/req32-restart-3de4048d.txt) |
| Rescore | factory/rescore.py, 24 fresh seeds, salt cdb8568d... | PASS 24/24 better (SCORE.md) |
| Fault audit | auditor, faults.csv at 5bbc070 | 31 faults. Round 1 missed REQ-30 and REQ-31; caught on rerun with stronger faults. 2 build timeouts (REQ-7, REQ-8) caught on rerun. REQ-32 not auditable |

Per requirement: REQ-1..REQ-29 pass (tests pass, faults caught). REQ-30 FAIL (fault missed: fleet panel shown before open with empty values). REQ-31 FAIL (fault missed: zero-gain tie-break min instead of max passes the 10-seed comparison). REQ-32 pass by the suite and verifier observations (restart, PORT, timing).

False claims: none. The builder claimed REQ-31 partial; the rescore shows it better on 24/24 seeds.
Owners: test gaps REQ-30 and REQ-31 go to the tester.

## Round 2: candidate acb7b30608fccb3f5144ba97ebd5377a5bc0b2ba. Result: pass at every check below; the gate result follows

The candidate is 3de4048 plus tests. The application code is unchanged (`git diff 3de4048 acb7b30 -- stage-2 ':!stage-2/tests'` is empty). The test changes name the missed faults REQ-30.patch and REQ-31.patch. The REQ-30 browser check counts only elements that are not hidden (checkVisibility), which matches the spec's "visible".

| Check | Command | Result |
|---|---|---|
| Organiser harness, isolated | `.venv/bin/python -m harness run ... --stage 2 --out runs/exposure-judged-20261221/stage-2-round-2 --mode isolated` | stage 2 pass |
| verify.sh | `HARNESS_DIR=... HARNESS_TRACK=exposure factory/verify.sh 2 acb7b30...` | pass: 294 spec tests, 19 browser tests, 0 skipped, PORT, harness (acb7b306/summary.json) |
| Simulator (world_2), --cpus 2 --memory 2g | verifier/simplay.py, seeds 2, 31337 and 7 at default size, 9001 at largest | pass: audits clean, slowest 0.4223 s < 0.5 s (verifier/timing-acb7b306.md). Full 23-quarter record for the same code: timing-3de4048d.md, slowest 0.3773 s |
| REQ-32, kill -9 restart and idempotency | verifier/restart_check.py | pass (verifier/req32-restart-acb7b306.txt) |
| Rescore | factory/rescore.py, 24 fresh seeds, salt d02a16d8... | PASS, better on 24 of 24 (SCORE.md) |
| Fault audit | auditor, 5e0345e | 31 of 31 caught; REQ-32 not auditable (not-auditable.csv) |

Per requirement: REQ-1 to REQ-31 pass (tests pass and each fault was caught). REQ-32 passes on the carried stage-1 suite (182 tests) and the verifier's observations: PORT check, kill -9 restart, timing.
False claims: none. The builder's "REQ-31 partial" is conservative: the rescore was better on 24 of 24 seeds.
Round 2 of 2.
