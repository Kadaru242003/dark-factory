# Lessons

One line per lesson, added by the auditor after each VERIFY FAIL or missed fault. The planner pastes this file into every stage handoff.


- A field the specification calls an integer rejects a whole-number float such as 3.0 with the specified validation error, unless the specification explicitly accepts floats; the tester covers this from round one.
- A requirement visible only after restart or with a non-default port is recorded in not-auditable.csv in round one with that reason; the verifier records the PORT check and kill-and-restart evidence in the round evidence.
- When a rule orders several checks, test a request that fails two of them at once, so the first failing check in the stated order is the one returned.
- A concurrency rule needs a test that sends identical requests at the same time and counts the effects, not only one request at a time.
- An integrity check on imported data needs a test with a tampered document, so skipping the check is detected.
- Every requirement needs a test whose name carries its own id; a requirement covered only by another requirement's test fails the gate, so either name a test for it or record a not-auditable reason.
- A seeded fault must change a status code or a response body that a test can read; a fault that only changes an error message or widens a delay no request can hit proves nothing about the tests.
- A response-time limit must be checked against the slowest measured run of the largest size, run alone on the limited host, before a candidate is named, because a tail just over half the limit fails a round.
- A visibility test must check the containing panel as well as each value, because an empty value can have no box and a panel shown before its first load passes a per-value check.
- A served policy checked against a baseline in aggregate can pass a tie-break or ordering change that alters only a few cases, so add a case where the chosen order is reversed and the loss must still beat the baseline.
- A fault that reports a build failure from a registry timeout is not a test result; rerun it before counting it.
