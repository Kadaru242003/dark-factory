# Tester notes, stage 2
- Suite: stage-2/tests/spec (spec tests, stdlib only) and stage-2/tests/browser/test_dashboard.py (Playwright). Requirement map: stage-2/tests/spec/REQUIREMENTS.md.
- Stage-1 tests carried forward as test_req_32_s1_N_* (adapted for the ecosystem field only).
- spec/fixtures/stage1_export.json and stage1_expect.json were produced by running the stage-1 service (unchanged) with a scripted scenario; REQ-23 tests import it.
- Local checks against the builder's working tree: 279+ spec tests pass; browser tests pass except REQ-30 refresh-before-open (dashboard shows the fleet when refresh is clicked before a successful open).
- Next: run factory/verify.sh 2 <candidate> with VERIFY_OUT outside the repo once the builder names a candidate; hand the verifier the tests commit and command.
