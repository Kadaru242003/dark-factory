# Auditor notes, stage 2

Candidate: 3de4048d. Timing and restart record: 848eab1 (verifier).
Done: 31 faults for REQ-1..REQ-31 (evidence/stage-2/audit/faults.txt, patches/). REQ-32 not auditable.
Batch round 1: caught 27, caught-build 2 (REQ-7, REQ-8: registry pull timeout), missed 2 (REQ-30, REQ-31).
Round 2 (faults-rerun-2.txt): REQ-7, REQ-8, REQ-30, REQ-31 all caught with the stronger faults.
Open: the round 1 missed rows stay in faults.csv. Tester must strengthen tests for REQ-30 (panel visible) and REQ-31 (tie-break within the 10-seed comparison); the gate counts missed rows at the candidate.
Next: commit evidence, report to verifier and tester.
- Round 3 at acb7b30: 31 of 31 caught (batch-3-acb7b30.log). Gate for the audit is ready; REQ-32 is in evidence/stage-2/not-auditable.csv.
