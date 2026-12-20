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
