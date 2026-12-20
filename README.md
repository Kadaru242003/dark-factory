# Dark Factory

Solo entry for the Exposure track. Seven specialized Claude Code seats build each service stage from one dispatch: Planner coordinates, Tester writes spec-derived checks, Builder implements the service, Optimizer tunes scored choices, Interface owns the user-facing pages, Verifier runs independent checks, and Auditor seeds faults. The final repository records one complete BAND room and the evidence for each stage the factory finishes.

## Judged run status

Preparation for `judged-20261221` is committed before the run starts (the earlier `judged-20261220` attempt stalled in stage 3 and is not submission evidence). No judged stages have run yet, so this repository contains no judged-run score, cost, or stage evidence. After the run closes, replace this status and the pre-run entries in `FACTORY.md` using only the `exposure-judged-20261221` room and its committed evidence. Export steps are in [`docs/JUDGED_RUN_COMMANDS.md`](docs/JUDGED_RUN_COMMANDS.md).

## How to read this repository

- `FACTORY.md`: how the factory works, why, and what it cost.
- `mandates/`: one generic mandate per seat.
- `room.json`: the complete, unedited BAND room log for the single judged run, saved after its final report.
- `usage.json`: usage details for the submitted result, captured from the harness.
- `plans/`: the planner's requirement list for each stage.
- `evidence/`: the verifier's results for every round, plus the auditor's fault ledger.
- `factory/`: the task-agnostic tools the seats and the operator use (`verify.sh`, `fault_check.sh`, `fault_batch.py`, `gate.sh`, `rescore.py`, `check_mandates.py`, `check_commits.py`, `scan_secrets.py`, `runlog.py`, `seat_usage.py`, `watch_room.py`, `run_stage.sh`) and `LESSONS.md`. Practice-only tools are not copied into the result repository.
- `stage-1/` through the highest finished stage: each included folder is a complete service with its own `Dockerfile` and `RUN.md`. Later stage folders are included only if the factory finished them.
