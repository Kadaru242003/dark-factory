# Timing record, stage 1, candidate 8c34b0a740f0b5154861a311102433fec3d3363d (round 3)

stage-1/, plans/stage-1.md and evidence/stage-1/tools are identical to fa8eece. verify.sh at 8c34b0a: 172/172, PORT and organiser harness pass (8c34b0a7/summary.json).
The harness --mode isolated run (runs/exposure-judged-20261221/stage-1-round-3) passes stage 1.

world_1 play+audit on df-stage-1:8c34b0a7 (--cpus 2 --memory 2g), one quarter at a time, with no fault batch running. Host load average was 5-6 from desktop processes outside the room.
Rows: sim-8c34b0a7.jsonl

| seed | size | slowest s | half-limit (0.5 s) |
|---|---|---|---|
| 2 | default | 0.1995 | ok |
| 31337 | default | 0.5237 | FAIL |
| 9002 | largest | 0.36 | ok |
| 31337 (replay) | default | 0.1673 | ok |
| 2024 | default | 0.2265 | ok |

Every quarter had a clean audit and losses identical to earlier rounds. Across 29 quarter plays of identical service code in rounds 1-3, the slowest response
was 0.52 s once, 0.48 s once and 0.40 s once. Typical quarters peak at 0.12-0.24 s. The tail is intermittent but reaches the 0.5 s line, so this is a FAIL.
