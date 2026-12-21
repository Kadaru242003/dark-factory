# Dark Factory

Solo entry for the Exposure track. Seven specialized Claude Code seats build each service stage from one dispatch: Planner coordinates, Tester writes spec-derived checks, Builder implements the service, Optimizer tunes scored choices, Interface owns the user-facing pages, Verifier runs independent checks, and Auditor seeds faults. This repository holds the one judged run, `exposure-judged-20261221`: its complete BAND room log, its usage, and the evidence for every verify round.

**The factory reached stage 2 of 4.** Stages 1 and 2 passed the deterministic gate. Stage 3 failed its first verify round and then stalled, and stage 4 was never dispatched.

## Results

| Stage | Result | Final candidate | Verify rounds | Tests at final candidate | Faults caught at final candidate | Loss vs starting policy (24 fresh seeds) |
|---|---|---|---|---|---|---|
| 1 | passed | `aa7970a` | 4 | 172 spec, 0 browser | 33 of 33 | 48.1% lower, better on 24 of 24 |
| 2 | passed | `acb7b30` | 2 | 294 spec, 19 browser | 31 of 31 | 71.9% lower, better on 24 of 24 |
| 3 | not passed | `5b26b11` (round 1, VERIFY FAIL) | 1 | 459 spec, 19 browser | 13 of 20 by their own test (round 1, later voided by the auditor) | 73.4% lower, better on 24 of 24 (not a passing candidate) |
| 4 | not dispatched | none | 0 | none | none | none |

Loss figures are `1 - candidate_total / baseline_total` from each stage's `evidence/stage-N/SCORE.json`. Test counts come from `evidence/stage-N/<candidate8>/summary.json`, fault counts from `evidence/stage-N/faults.csv` and `evidence/stage-3/VERDICT.md`.

**Stage 3 in detail.** Every product check passed at candidate `5b26b11`: 459 spec tests and 19 browser tests with none skipped, the organiser harness, world_3 timing with a slowest response of 0.4324 s, a kill -9 restart, and a rescore better than the baseline on 24 of 24 seeds, with no false claims. The gate failed (commit `818928b`) on the audit ledger and on test coverage: the REQ-5 and REQ-6 rows in `faults.csv` were merged into one line, the REQ-12 fault runs hit clone checkout errors, the auditor's fault batch overlapped the verifier's rescore on the same host, and the faults for REQ-1, 8, 9, 10 and 11 were caught only by tests named for other requirements. The tester added tests and the auditor planned a clean round 2. At 4:39 AM ET on Dec 21 the verifier marked its task blocked, waiting for a new candidate. No seat owned naming that candidate, so none did, and the room went idle. This was not a usage limit.

**Human input:** 3 human messages in `room.json`, one dispatch per stage (Dec 20 10:21 AM ET, Dec 20 6:55 PM ET, Dec 21 1:25 AM ET). No other human message was posted.

**Usage:** `usage.json` covers the 21 seat sessions of this run, stage 3 included: Sonnet 5.5 691,521 output tokens (15 sessions), Haiku 5.5 143,724 (3 sessions), Opus 5.5 115,155 (3 sessions). Dollar cost was not measured.

## How it works

One person posts the job for each stage once. The planner turns every rule sentence of the spec into a numbered requirement and hands the whole spec to each active seat. The tester writes black-box tests from the spec alone, the builder implements the service, and the optimizer tunes the choice the spec scores. The verifier runs on Opus, a different model from the builder, and checks each candidate in a clean, offline container. The auditor breaks every requirement in a throwaway copy and checks that the test named for it fails. The verifier rescores the scored choice on 24 fresh seeds. A stage closes only when `factory/gate.sh` reads the committed evidence and prints GATE PASS. [`FACTORY.md`](FACTORY.md) has the full design, the cost and timing, and what failed.

## The catch

In stage 1 round 3, candidate `8c34b0a` passed all 172 spec tests and the organiser harness, but the verifier's world_1 timing check found one response of 0.5237 s (seed 31337), over the 0.5 s half-limit the factory sets as a margin. The verifier posted VERIFY FAIL to the builder. The builder moved the journal fsync out of the global lock in `aa7970a`, and the slowest response on the next run was 0.3611 s. Stage 1 then passed. Evidence: `evidence/stage-1/VERDICT.md`, `evidence/stage-1/verifier/timing-8c34b0a7.md` and `evidence/stage-1/verifier/timing-aa7970a7.md`.

## How to read this repository

- `FACTORY.md`: how the factory works, why, what it cost and what failed.
- `mandates/`: one generic mandate per seat.
- `room.json`: the complete, unedited BAND room log for the judged run.
- `usage.json`: per-model token usage for the run's seat sessions, captured from the harness.
- `plans/`: the planner's requirement list for each stage (35, 32 and 21 requirements).
- `evidence/stage-N/`: `VERDICT.md` for every round, `SCORE.json` for the rescore, `faults.csv` and `AUDIT.md` for the fault ledger, one `summary.json` per verified candidate, and the verifier's timing and restart records.
- `factory/`: the task-agnostic tools the seats and the operator use (`verify.sh`, `fault_check.sh`, `fault_batch.py`, `gate.sh`, `rescore.py`, `check_mandates.py`, `check_commits.py`, `scan_secrets.py`, `runlog.py`, `seat_usage.py`, `watch_room.py`, `run_stage.sh`) and `LESSONS.md`.
- `stage-1/`, `stage-2/`: the passed services, each with its own `Dockerfile` and `RUN.md`.
- `stage-3/`: the stage 3 service at the failed round 1 candidate plus the tester's later tests. It did not pass the gate.

## How to run it

The highest passed stage is stage 2:

    cd stage-2
    docker build -t exposure-stage2 .
    docker run --rm -e PORT=8080 -p 8080:8080 exposure-stage2

To recheck a stage from its committed evidence, run `factory/gate.sh <stage> <candidate> [evidence-ref]` from the repository root, for example `factory/gate.sh 2 acb7b30608fccb3f5144ba97ebd5377a5bc0b2ba c05dccbbf0c5215df9403e8ca9d589ef7ee6deff`, which prints GATE PASS. The factory's own offline tests run with `factory/tests/run_all.sh`.
