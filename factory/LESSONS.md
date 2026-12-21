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
- A limit on the number of items in a list needs a test at exactly the limit and one above it, and that test must carry the id of the requirement that sets the limit.
- When several candidates tie, a test must check which one is chosen, not only that the result is valid, because a wrong tie-break passes any check that only reads the outcome.
- A search with a node budget needs a case where only the exhaustive search finds an answer, so that switching the search off is visible to a test.
- Restart and import state that decides what can be read back must be tested after a restart, not only in the same process, because an in-memory value can hide a value that was never saved.
- A set of choices judged as one set needs a case where each choice alone passes and the set fails, or the per-choice check goes unnoticed.
- A fault whose clean clone checkout fails on repeated runs is an environment failure; record it as not counted and rerun on a host where the checkout works, rather than counting it as caught.
- A fault batch must not run while another job is measuring timing on the same host, even one that started after the timing record was committed, because a timing-sensitive test then fails on every run and the verdicts are void.
