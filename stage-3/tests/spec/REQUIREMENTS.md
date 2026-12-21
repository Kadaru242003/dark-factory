# Stage 3 requirement map

Black-box, standard library only (browser tests use Playwright in df-harness-runner), talk to BASE_URL. Requirement ids restart at REQ-1 in stage 3 (see plans/stage-3.md).
Stage-1 and stage-2 tests are carried forward as `test_req_21_s1_<id>_*` and `test_req_21_s2_<id>_*` so they count for REQ-21 (earlier behaviour continues); only the new `requires` and `via` fields were added to their expectations.
Files: spec/h3.py (helpers and a reference model of rules 3 and 4 that only judges plans the service returns), spec/test_requires3.py, spec/test_plans3.py, spec/test_asof3.py, spec/test_import3.py (+ fixtures/stage2_export.json, stage2_expect.json: made by running the stage-2 service), spec/test_policy3.py, spec/test_scale3.py, browser/test_dashboard.py (carried), and the carried stage-1/2 files.

| Req | Tests (name contains) | What they prove |
|---|---|---|
| REQ-1 | `req_1_*` (test_requires3.py) | requires accepted (0..10 entries, null bounds, every ecosystem's version text, bounds in the release's ecosystem order), required package need not exist, retry/same key, same release with requires sent 30 times at once: one 201, rest 409 already_released |
| REQ-2 | `req_2_*` (test_requires3.py) | own package, duplicate package, 11 entries, malformed/extra-field/wrong-type requirements all 422; refusal releases nothing; 422 before already_released and before stale_time |
| REQ-3 | `req_3_*` (test_requires3.py) | requires always shown ([] when absent), bounds as written, order as given (assumption), survives export/import |
| REQ-4 | `req_4_*` (test_requires3.py) | requires = listed by the running release (via), holds = in range (plans refuse an upgrade whose requirement does not hold), per deployment, only the running release counts |
| REQ-5 | `req_5_*`, `req_6_*` (test_requires3.py) | top-level: a required package is never top-level (so not in its own via) |
| REQ-6 | `req_6_*` (test_requires3.py) | exact exposure fields, via: itself when top-level, chains, diamonds, package order by characters, no repeats, cycles (empty list), requirements on packages not run, per deployment and ecosystem, follows later scans, team/filters/paging |
| REQ-7 | `req_7_*` (test_plans3.py) | requirements of upgraded packages and on upgraded packages must hold after the set is carried out together; mutual requirements move only together; range bounds; random worlds judged by the reference model |
| REQ-8 | `req_8_*` (test_plans3.py) | one deployment's upgrades are one set; per-deployment worlds; sets on many deployments share slots (3 slots for 5 deployments); plain sets take a slot per upgrade; windows, freezes, yanks, released versions, other ecosystems still apply |
| REQ-9 | `req_9_*` (test_plans3.py) | rule 4: a plan with unused slots leaves no closing set (brute-forced by the reference model on random quarters), exact plans when the answer is unique |
| REQ-10 | `req_10_*` (test_policy3.py) | quarter loss over 24 + 36 seeds not above the starting policy implemented in the test, plans valid under rules 3 and 4, loss counted after the plan, heavier exposure first |
| REQ-11 | `req_11_*` (test_policy3.py) | walk again (unlocked by an earlier addition), sets when nothing is allowed alone, heavy set vs light single (policy order matters), many deployments, 40 random one-day worlds |
| REQ-12 | `req_12_*` (test_plans3.py) | the worked example: 3 slots -> api 2.0.0, worker 2.0.0, libz 1.1.0, never libz 2.0.0; 0..2 slots leave it open; every ecosystem; window; one client only |
| REQ-13 | `req_13_*` (test_asof3.py) | as_of 0..highest accepted day (422 outside, non-integers, floats, empty), after token/caller/path ids, with limit/after, refusals do not raise the bound |
| REQ-14 | `req_14_*` (test_asof3.py) | a 15-day history read back with as_of for every day equals what the live service answered that day (gap days too); same-day open+close absent; version and via of that day; export/import keeps history; team view |
| REQ-15 | `req_15_*` (test_asof3.py) | exploited by exploited_day <= as_of; overdue by as_of > fix_by (boundary days) |
| REQ-16 | `req_16_*` (test_asof3.py) | summary day = as_of and counts/risk from that day's exposures with that day's criticality, exploited and overdue weights; empty fleet |
| REQ-17 | `req_17_*` (test_asof3.py) | deployment_id, ecosystem, limit, after (paging), team scope and their errors apply together with as_of |
| REQ-18 | `req_18_*` (test_asof3.py) | GET /deployments/{id}?as_of: criticality/windows/packages/last_scan_day (null before the first scan) as of that day, team scope, check order, export/import |
| REQ-19 | `req_19_*` (test_import3.py) | stage-2 export (fixtures/, made by the stage-2 service) imports; ecosystems kept; releases require nothing; completed responses (also refusals) repeat exactly (release without requires); quarter continues; tampered document refused (assumption); stage-1 document still imports |
| REQ-20 | `req_20_*` (test_import3.py) | after import as_of below the highest day is 422 for exposures, summary, deployments; as_of at the highest day equals the imported state, also after later requests |
| REQ-21 | `req_21_*` (all carried files, test_scale3.py, browser/test_dashboard.py) | stage-1 and stage-2 behaviour (versions, ecosystems, yanks, freezes, import, dashboard, restart evidence by verifier) continues; largest-size response time within half the limit |

Assumptions: requirement ranges validated like advisory ranges (introduced older than fixed); `requires: null` is 422; requirements keep the order given; a requirement that is listed but does not hold still makes the package required (via); "highest day the document records" = the highest accepted day of the export.
Not testable over HTTP: restart survival of history (verifier's kill -9 evidence), PORT.

Audit additions (test_audit3.py): REQ-1 boundary of 10/11 requirements (also per ecosystem), REQ-8 mutual-dependency sets and bound-by-unmoved-package cases, REQ-9 long requirement chains that only a search finds (with decoy versions and a second deployment), REQ-10 forced-oldest case, REQ-11 fewest-upgrade set that leaves a slot for what it unlocks.
Manual (not testable over HTTP): REQ-19 "the past-day limit survives a restart" needs a restart of the container; the verifier's kill -9 evidence covers restarts.
