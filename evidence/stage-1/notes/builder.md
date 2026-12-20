# Builder notes, stage 1
- Done: stage-1/{server.py,versions.py,planner_policy.py(baseline S14; optimizer owns),Dockerfile,RUN.md} at bc40710.
- Checked: harness isolated run round-B: stage 1 pass. world_1 seeds 1,2 play+audit OK (~6 s). kill -9 restart, idempotent repeat after restart, export/import with real export, bad import 422 checked locally.
- Decisions: /tokens body is {role: feed|scanner} or {team_id}, plus token, day (matches world_1). Refusals past the key check (stale_time, 404/409 state) are stored as idempotent responses.
- Next: wait for optimizer commit of planner_policy.py and tester suite, run both, then send candidate to verifier.
