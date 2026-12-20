# Optimizer notes (stage 1)
Waiting on builder: stage-1/planner_policy.py (S14 policy + signature).
Plan: per (deployment,package) pick closing version v maximising net = closed open-exposure weight - newly opened weight (tie: newest); items independent, so top-`slots` by net (times urgency by gap to next window, tuned); fill remaining slots with any closing item (rule 4). Candidate switch off by default; measure on >=24 seeds, tune on half, report other half, record in OBJECTIVE.md.
