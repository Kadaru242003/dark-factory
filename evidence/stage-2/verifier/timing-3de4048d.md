# Timing record, stage 2, candidate 3de4048dfdabfa3a798146473bc30c14efd41c23 (round 1)

world_2 play+audit (challenge test/world_2.py, World(..., stage 2)) against df-stage-2:vf-3de4048d run with --cpus 2 --memory 2g, one quarter at a time, no fault batch running. Host load average about 9 from other processes.
23 quarters: 20 default size (seeds 1, 2, 3, 4, 5, 6, 7, 11, 13, 17, 42, 99, 123, 777, 1001, 2024, 31337, 65535, 7777, 8888) and 3 largest() (seeds 9001, 9002, 9003; 300 deployments, 180 days).
Played to the end with a clean audit: 23/23. Slowest single response: 0.3773 s (seed 9001, largest), limit 1 s, half-limit 0.5 s. Bad quarters: 0. PASS.
Rows: sim-3de4048d.jsonl. Tool: simplay.py. REQ-32 kill -9 restart (with yank, freeze, ecosystem release): PASS, req32-restart-3de4048d.txt. PORT check: verify.sh port_env pass.
