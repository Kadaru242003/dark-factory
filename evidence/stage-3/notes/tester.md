# Tester notes, stage 3
- Suite: stage-3/tests/spec (stdlib only) + stage-3/tests/browser (carried). Map: stage-3/tests/spec/REQUIREMENTS.md.
- Carried tests renamed test_req_21_s1_* / test_req_21_s2_*; release records now carry requires [], exposures carry via.
- fixtures/stage2_export.json + stage2_expect.json made by running stage-2 server (highest day 9).
- Local run against working tree (builder 9ee42f9 + optimizer WIP): all REQ-1..9, 12..21 tests pass except policy-quality ones (REQ-8 each_deployment, REQ-10 quarter loss vs starting policy), REQ-21 scale (plan 0.75 s at largest size), stage-1 tie-break and volume timing (plan 1000 slots 2.6 s), export "drop stage" key tests. These depend on optimizer/builder.
- Next: when builder names a candidate run `HARNESS_DIR=... HARNESS_TRACK=exposure VERIFY_OUT=/Users/kadaru/sf-final/band-work/runs/tester-s3/rN factory/verify.sh 3 <candidate>`, hand to verifier.
