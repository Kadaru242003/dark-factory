# Verifier notes, stage 3

Round 1 candidate 5b26b11a99d0a6de141f06ad1655e2cab26e22d3 (builder claims; tester r1 suite passes 459+19).
- Image builds from clean clone: df-stage-3:vf-5b26b11a. Auditor told (patches at 00db814), batch held for my timing.
- Timing: containers vf-s3/vf-s3b/vf-s3c (2 CPU, 2g), 3 parallel streams (pessimistic). Rows runs/verifier-s3/sim.jsonl.
  - largest 9001 std, 9002 shared, 9003 staggered: clean, slowest 0.4324 s.
Next: 18 default quarters, seed 2 shared largest, restart check, commit record, tell auditor; then verify.sh, rescore, VERDICT, gate.
- Timing 24 quarters PASS (slowest 0.4324 s), restart PASS. Committing, then auditor batch.
- verify.sh 3 5b26b11a PASS (459+19, PORT, harness); job harness stage-3-round-1 pass; rescore PASS 24/24 (SCORE.json). Waiting on auditor faults.csv.
- Round 1 VERDICT written: FAIL (missed REQ-1,8,9,10,11; REQ-12 clone failure). Next: commit, gate, post FAIL. Round 2: extend restart check with stage-2 import floor (REQ-19).
