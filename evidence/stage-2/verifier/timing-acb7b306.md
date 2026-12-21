# Timing record, stage 2, candidate acb7b30608fccb3f5144ba97ebd5377a5bc0b2ba (round 2)

The application code is identical to 3de4048: `git diff 3de4048 acb7b30 -- stage-2 ':!stage-2/tests'` is empty. The full 23-quarter record for that code is timing-3de4048d.md (slowest 0.3773 s).
Confirmation on image df-stage-2:vf-acb7b306 (--cpus 2 --memory 2g), one quarter at a time, no fault batch running, host load average about 7.5. world_2 seeds 2, 31337 and 7 at default size, and 9001 at largest size.
4/4 played to the end with a clean audit. Losses are identical to round 1. Slowest single response: 0.4223 s (seed 9001, largest), under the 0.5 s half-limit. PASS.
Rows: sim-acb7b306.jsonl. REQ-32 kill -9 restart: PASS (req32-restart-acb7b306.txt).
