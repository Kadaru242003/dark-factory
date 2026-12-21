# Verifier notes, stage 2

Round 1 candidate 3de4048dfdabfa3a798146473bc30c14efd41c23 (builder claims message; tester suite passes at it).
Done:
- Harness --mode isolated: stage 2 pass (runs/exposure-judged-20261221/stage-2-round-1)
- verify.sh 2 3de4048 with HARNESS_DIR/TRACK: all checks pass (294 spec, 18 browser, PORT, harness). evidence/stage-2/3de4048d/
- Auditor told candidate + plans/stage-2.md; waits for my timing record before batch.
- Timing: vf-s2 container, simplay.py world_2. 16 default seeds pass (1-7,11,13,17,42,99,123,777,1001,2024), slowest 0.29 s.
- Timing 23 quarters PASS (slowest 0.377 s), REQ-32 restart PASS, committed 848eab1; auditor told to run batch.
- Rescore salt cdb8568d...: PASS 24/24 (baseline 1954864151, candidate 556105845).
Next: auditor faults.csv at 3de4048 -> VERDICT.md, commit, gate.sh 2 3de4048 <evidence>.

Round 1 result: VERIFY FAIL (evidence a3e12a8). Gate: REQ-30, REQ-31 faults missed (tester); not-auditable.csv at wrong path audit/ (auditor). Next round: full round on the new candidate (harness, verify.sh, timing, restart, auditor batch, rescore, VERDICT, gate).

Round 2, candidate acb7b30 (tests only over 3de4048): harness pass (stage-2-round-2); verify.sh pass 294+19; restart PASS; timing confirm 4 quarters slowest 0.4223 s. Next: auditor batch, rescore, VERDICT, gate.

Round 2: auditor 31/31 at 5e0345e. VERDICT written; committing and running the gate.
