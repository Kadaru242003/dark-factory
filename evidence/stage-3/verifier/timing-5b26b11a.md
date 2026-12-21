# Timing record, stage 3, candidate 5b26b11a99d0a6de141f06ad1655e2cab26e22d3 (round 1)

world_3 play + audit including reads of the past (challenge test/world_3.py, World(..., stage=3), audit(world)) against image df-stage-3:vf-5b26b11a built from a clean clone, run with --cpus 2 --memory 2g. No fault batch running. To be pessimistic, three quarters ran at once against three containers (6 of the host's 8 CPUs reserved), host load average 4 to 5 from other processes.
24 quarters: 18 default size (seeds 1 shared, 123 standard, 7 standard, 2 standard, 777 shared, 11 shared, 3 staggered, 1001 staggered, 13 staggered, 2024 standard, 4 standard, 17 standard, 5 shared, 31337 shared, 42 shared, 65535 staggered, 99 staggered, 6 staggered) and 6 largest(profile) (seeds 9003 staggered, 9001 standard, 9002 shared, 9004 staggered, 31337 standard, 2 shared; 180 days, about 24,000 calls each). Seed 2 shared largest is the case the builder found slow.
Played to the end with a clean audit: 24/24. Slowest single response: 0.4324 s (seed 9003 staggered largest), limit 1 s, half-limit 0.5 s. Bad quarters: 0. PASS.
Seed 2 shared largest loss 455,536,988, matching the builder's and optimizer's 455.5M.
Rows: sim-5b26b11a.jsonl. Tool: simplay.py.
Restart: kill -9 then start keeps live reads, as_of reads of days 0-2, the export and every idempotent repeat (releases with requires, scan, advisory, freeze, plan) identical: PASS, restart-5b26b11a.txt (tool restart_check.py).
