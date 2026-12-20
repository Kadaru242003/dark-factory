# Stage 1 verdict, round 1

Candidate: 83334595633ee3dea6b69051d13af1f75df0c74c (builder 1cdcb61 service code + tester suite 8333459)
Result: VERIFY FAIL (audit: 3 seeded faults missed by the suite)

| Check | Command | Result |
|---|---|---|
| Job check | `.venv/bin/python -m harness run --track exposure --repo <clean clone at candidate> --stage 1 --out runs/exposure-judged-20261221/stage-1-round-1 --mode isolated` | stage 1 pass |
| verify.sh | `HARNESS_DIR=/Users/kadaru/sf-final/starfield-buildathon-2026 HARNESS_TRACK=exposure factory/verify.sh 1 83334595...` | build, ready, 156/156 spec tests (0 skipped), PORT, organiser harness: pass (83334595/summary.json) |
| Simulator | world_1 play+audit, 23 quarters incl. 3 largest | pass; slowest response 0.4799 s < 0.5 s (verifier/timing-83334595.md) |
| Rescore | `factory/rescore.py --stage 1 --commit <cand> --cmd 'python3 evidence/stage-1/tools/one.py {seed} {policy}'` | PASS 24/24 fresh seeds better than baseline (SCORE.md) |
| REQ-8 | verify.sh: internal network only, PORT=18081 check | pass (not-auditable.csv) |
| REQ-9 | kill -9 + restart, state/export equal, idempotent repeats identical | pass (verifier/req9-restart-83334595.txt) |
| Audit | auditor batch, 33 faults | 28 caught, 2 caught-other (REQ-2, REQ-26), 3 missed (REQ-7, REQ-17, REQ-35) — FAIL |

Per requirement: REQ-1..35 all have passing spec tests at the candidate; REQ-8/9 by recorded observation above.
Audit gaps (owner: tester): REQ-7, REQ-17, REQ-35 faults missed; REQ-2, REQ-26 faults caught only by another requirement's test.

Builder claims audit: every "done" claim has a passing test or recorded observation. REQ-33 was claimed "partial", but the
rescore shows the candidate better on every one of 24 fresh seeds. False claims found: none. The tests for REQ-7, REQ-17 and REQ-35
pass, but they are too weak to catch a seeded fault, so those three claims are not yet proven.
