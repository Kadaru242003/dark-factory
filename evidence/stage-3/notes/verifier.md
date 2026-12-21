# Verifier notes, stage 3

Round 1 candidate 5b26b11a99d0a6de141f06ad1655e2cab26e22d3 (builder claims; tester r1 suite passes 459+19).
- Image builds from clean clone: df-stage-3:vf-5b26b11a. Auditor told (patches at 00db814), batch held for my timing.
- Timing: containers vf-s3/vf-s3b/vf-s3c (2 CPU, 2g), 3 parallel streams (pessimistic). Rows runs/verifier-s3/sim.jsonl.
  - largest 9001 std, 9002 shared, 9003 staggered: clean, slowest 0.4324 s.
Next: 18 default quarters, seed 2 shared largest, restart check, commit record, tell auditor; then verify.sh, rescore, VERDICT, gate.
- Timing 24 quarters PASS (slowest 0.4324 s), restart PASS. Committing, then auditor batch.
