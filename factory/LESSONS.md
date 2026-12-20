# Lessons

One line per lesson, added by the auditor after each VERIFY FAIL or missed fault. The planner pastes this file into every stage handoff.


- A field the specification calls an integer rejects a whole-number float such as 3.0 with the specified validation error, unless the specification explicitly accepts floats; the tester covers this from round one.
- A requirement visible only after restart or with a non-default port is recorded in not-auditable.csv in round one with that reason; the verifier records the PORT check and kill-and-restart evidence in the round evidence.
