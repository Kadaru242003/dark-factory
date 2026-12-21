# Verifier notes, stage 2

Round 1 candidate 3de4048dfdabfa3a798146473bc30c14efd41c23 (builder claims message; tester suite passes at it).
Done:
- Harness --mode isolated: stage 2 pass (runs/exposure-judged-20261221/stage-2-round-1)
- verify.sh 2 3de4048 with HARNESS_DIR/TRACK: all checks pass (294 spec, 18 browser, PORT, harness). evidence/stage-2/3de4048d/
- Auditor told candidate + plans/stage-2.md; waits for my timing record before batch.
- Timing: vf-s2 container, simplay.py world_2. 16 default seeds pass (1-7,11,13,17,42,99,123,777,1001,2024), slowest 0.29 s.
Next: seeds 13,17,42,99,123,777,1001,2024; then 31337,65535,7777,8888 + largest 9001-9003; restart check (REQ-32); tell auditor; rescore; VERDICT; commit; gate.
