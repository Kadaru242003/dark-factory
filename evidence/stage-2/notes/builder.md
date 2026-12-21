# Builder notes, stage 2
- Done: ecosystems (versions.py), yanks, freezes, dashboard route, stage-1 import, plan inputs per optimizer interface (select_plan(day, slots, deployments, advisories, releases, exposures, frozen, vkey)).
- Harness (isolated) round b1: stage 2 pass on shipped checks (runs/exposure-judged-20261221/stage-2-round-b1).
- Next: planner review, tester suite run, then name candidate.
- Candidate 3de4048: verify.sh all checks passed (runs/builder-s2/c3); world_2 timing at same service code slowest 0.058 s (largest 0.042 s).
