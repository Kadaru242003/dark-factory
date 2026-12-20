# Stage 1 verdict, round 3: VERIFY FAIL (timing) at 8c34b0a740f0b5154861a311102433fec3d3363d

Round 3 candidate 8c34b0a (stage-1/ identical to fa8eece; picked so the auditor's batch can run without the two equivalent faults).
Result: one response 0.5237 s (seed 31337), over half the 1 s limit. Owner: builder. See verifier/timing-8c34b0a7.md.
Audit batch at 8c34b0a: on hold until a new candidate.

# Stage 1 verdict, round 2 (kept)

Candidate: fa8eece08e0e24a2a5004df5eeaf4cc62504256d (service code identical to 83334595; adds stage-1/tests/spec/test_extra.py)
Round 1 (83334595, evidence 8747e32): VERIFY FAIL, the suite missed the faults for REQ-7, REQ-17 and REQ-35.

| Check | Result |
|---|---|
| Job check, harness --mode isolated (runs/exposure-judged-20261221/stage-1-round-2) | stage 1 pass |
| verify.sh with HARNESS_DIR/HARNESS_TRACK | build, ready, 172/172 spec tests (0 skipped), PORT, organiser harness: pass (fa8eece0/summary.json) |
| Simulator + timing | 4 quarters incl. largest on the fa8eece image, slowest 0.17 s; round 1: 23 quarters on identical service, slowest 0.48 s (verifier/timing-*.md) |
| Rescore, 24 fresh seeds, salt 601c1075... | PASS, better on 24/24 (SCORE.md) |
| REQ-8 | internal network only + PORT check pass (not-auditable.csv) |
| REQ-9 | kill -9 restart, state/export equal, idempotent repeats identical (verifier/req9-restart-83334595.txt, same service code) |
| Audit, round 2 (8c34b0a) | 31 caught, 2 missed (REQ-7.patch, REQ-17.patch); replacement faults caught |

The verifier checked both missed faults and found them effectively equivalent (verifier/equivalent-faults-fa8eece0.md).
The ledger still marks them `missed` at this candidate, so the gate fails until the auditor records them as equivalent.
False claims: none.
