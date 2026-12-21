# Stage 3 audit: candidate 5b26b11a99d0a6de141f06ad1655e2cab26e22d3

Auditor: seeded faults, one per auditable requirement (REQ-1 to REQ-20), run with
`factory/fault_batch.py 3 evidence/stage-3/audit/faults.txt 5b26b11a...`.
Base check: pass. Batch log: `evidence/stage-3/audit/batch-5b26b11.log`.
Ledger: `evidence/stage-3/faults.csv`. Not auditable: REQ-21 (`evidence/stage-3/not-auditable.csv`).

Summary line printed by the script: `BATCH 5b26b11a: 20 faults: caught 13, caught-build 1, caught-other 6`.
A fault counts as caught only when a test named for its own requirement fails.

| Requirement | Fault broke | Verdict |
|---|---|---|
| REQ-1 | release accepts an 11th requirement (limit 10 not enforced) | caught-other: only tests named for REQ-2 failed. Missed. |
| REQ-2 | release may name its own package | caught |
| REQ-3 | release response drops its last requirement | caught |
| REQ-4 | requirements read from whichever version exists, not the deployed one | caught |
| REQ-5 | top-level test ignores whether a package is required | caught |
| REQ-6 | a top-level package is not listed as reaching itself | caught |
| REQ-7 | requirements of an upgraded package not checked | caught |
| REQ-8 | upgrades of one deployment judged one by one, not as a set | caught-other: only REQ-7 and REQ-9 tests failed. Missed. |
| REQ-9 | exhaustive search for a closing set switched off | caught-other: only REQ-21 and REQ-18 tests failed. Missed. |
| REQ-10 | among equal closing versions the newest is chosen, not the oldest | caught-other: only a REQ-21 timing test failed. Missed. |
| REQ-11 | fewest-upgrades set not chosen; largest set chosen | caught-other: only a REQ-21 timing test failed. Missed. |
| REQ-12 | range upper bound made inclusive in policy (libz 2.0.0 allowed) | caught-build: clone checkout failed on three runs (same error, `unable to read tree`). Not a test result. Not counted. |
| REQ-13 | as_of accepts one day past the highest accepted day | caught |
| REQ-14 | exposures open on the opening day excluded at as_of | caught |
| REQ-15 | overdue uses >= instead of > | caught |
| REQ-16 | summary risk weighted on the latest day, not as_of | caught |
| REQ-17 | deployment filter ignored when as_of is given | caught |
| REQ-18 | last_scan_day shows the latest scan, not the scan up to as_of | caught |
| REQ-19 | the past-day floor from an imported stage-2 export is not kept | caught-other: only a REQ-21 timing test failed. Missed. |
| REQ-20 | as_of floor after import one day below the highest day | caught |
| REQ-21 | umbrella | not auditable |

## Verdict

NOT CAUGHT: 7 of 20 faults. Missed by their own requirement's test: REQ-1, REQ-8, REQ-9, REQ-10, REQ-11, REQ-19 (caught by other tests). REQ-12 is not counted because the fault's check never ran a test (infrastructure failure, three runs). The gate will fail on these until the tester adds tests named for each requirement.

Notes:
- The REQ-12 failure is an environment problem in the local clone checkout. A fresh manual clone and checkout of 5b26b11 succeeds. It must be rerun on a host where the clone checkout works before REQ-12 can be counted.
- No application code or tests were committed by the auditor.

## Round 1 corrections (added after VERIFY FAIL at c1f2ea08)

- The round 1 batch ran from 09:25 to 09:33, which overlapped the verifier's rescore on the same host. `test_req_21_s1_35_volume_timing` failed on every fault run, while the base check passed. Round 1 verdicts that depend on a timing-sensitive run are therefore not reliable. The batch must be run again on a host with no other job running.
- The `REQ-6` row in `evidence/stage-3/faults.csv` contains a line break inside its failing-test field, which splits it into two physical lines. The `REQ-5` row is then read as part of it. The row is left as written by the batch and will be replaced by the round 2 batch rather than hand-edited.
- `REQ-12` has only `caught-build` rows from the clone checkout failure ("unable to read tree"). It is not counted. It needs a clean rerun in round 2.
- Round 2 plan: run all 20 faults on the next candidate named by the verifier, on a host with no other job running, after the verifier's timing record is committed.
