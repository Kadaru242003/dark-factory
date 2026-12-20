# Verifier notes, stage 1

Candidate: 83334595633ee3dea6b69051d13af1f75df0c74c (builder 1cdcb61 + tester tests 8333459). Round 1.

Done:
- Job check: harness run --mode isolated on a clean clone -> stage 1 pass. Out: runs/exposure-judged-20261221/stage-1-round-1
- factory/verify.sh 1 (HARNESS_DIR/TRACK set): build/ready/156 spec tests/PORT/organiser harness all pass. evidence/stage-1/83334595/summary.json
- Rescore 24 fresh seeds (salt fb9d5e0a...): PASS, better on 24/24. evidence/stage-1/SCORE.{json,md}. Command is the optimizer's offline mirror (osim), not HTTP.
- REQ-9 kill -9 restart + idempotent repeats: PASS. evidence/stage-1/verifier/req9-restart-83334595.txt
- Handed candidate to auditor; auditor runs fault batch (faults at 75ae47f).

- HTTP simulator timing: 23 quarters (3 largest) PASS, slowest 0.4799 s. evidence/stage-1/verifier/timing-83334595.md. Auditor told to start fault batch.

Next:
- Wait for auditor's faults.csv/not-auditable.csv at 83334595.
- not-auditable.csv rows for REQ-8/9 (auditor), VERDICT.md, commit evidence, gate.sh.

Round 1 result: VERIFY FAIL sent to tester (+auditor copy). Evidence commit 8747e32. Gate: missed REQ-7/17/35; caught-other only REQ-2/26.
Round 2 todo on new candidate: harness isolated run (stage-1-round-2), verify.sh, timing sim (simplay.py, one quarter at a time, before batch), tell auditor, rescore, VERDICT.md, commit, gate.

Round 2, candidate fa8eece08e0e24a2a5004df5eeaf4cc62504256d (tests only added, service identical):
- harness isolated run stage-1-round-2: stage 1 pass
- verify.sh: 172/172, PORT, organiser harness pass (evidence/stage-1/fa8eece0/summary.json)
- timing confirm, 4 quarters incl. largest: slowest 0.17 s (verifier/timing-fa8eece0.md)
- rescore salt 601c1075...: PASS 24/24
- Waiting: auditor batch on fa8eece. Then VERDICT.md round 2, commit, gate.

Round 3 (8c34b0a): verify.sh pass, harness pass; timing FAIL 0.5237 s seed 31337 (replay 0.167). VERIFY FAIL to builder. Next: builder's new candidate -> full round 4 (verify, timing, auditor batch with replacement faults, rescore, gate).
