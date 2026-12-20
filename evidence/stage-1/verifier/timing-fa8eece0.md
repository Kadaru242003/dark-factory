# Timing record, stage 1, candidate fa8eece08e0e24a2a5004df5eeaf4cc62504256d (round 2)

Service files (server.py, versions.py, weights.py, planner_policy.py, Dockerfile) and evidence/stage-1/tools are byte-identical to 83334595
(`git diff --quiet 83334595 fa8eece -- ...`). Only stage-1/tests/spec/test_extra.py was added. The full 23-quarter record in timing-83334595.md
therefore applies to the same service. To confirm, I replayed 4 quarters on the image built from fa8eece (df-stage-1:fa8eece0, --cpus 2 --memory 2g, host idle),
including the two slowest seeds from round 1 and one largest() quarter.

| seed | size | loss (same as round 1) | calls | slowest s |
|---|---|---|---|---|
| 1 | default | 40080586 | 5085 | 0.128 |
| 2 | default | 34714233 | 5072 | 0.1434 |
| 31337 | default | 48633495 | 5225 | 0.1566 |
| 9001 | largest | 104502833 | 10676 | 0.1736 |

All 4 played to the end with a clean audit. Every response was under 0.5 s, half the 1 s limit. Losses are identical to round 1, so the service is deterministic.
Rows: sim-fa8eece0.jsonl
