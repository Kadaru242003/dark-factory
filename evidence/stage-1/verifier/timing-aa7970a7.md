# Timing record, stage 1, candidate aa7970a75c0ce22e74cc0ad606f359fe7b0ba0b2 (round 4)

world_1 play+audit on df-stage-1:aa7970a7 (--cpus 2 --memory 2g), one quarter at a time, with no fault batch running. Host load average was 4-11 from desktop processes.
23 quarters: 20 default-size (seeds 1-7, 11, 13, 17, 42, 99, 123, 777, 1001, 2024, 31337, 65535, 7777, 8888) and 3 largest() (seeds 9001-9003).
All played to the end with a clean audit. Losses are identical to rounds 1-3. Slowest single response: 0.3611 s (seed 2), under the 0.5 s half-limit. PASS.
Rows: sim-aa7970a7.jsonl. REQ-9 kill -9 restart on this image: PASS (req9-restart-aa7970a7.txt).
