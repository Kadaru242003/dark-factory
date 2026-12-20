# Stage 1 requirement map

Tests are black-box, standard library only, talk to BASE_URL. Test method names carry the requirement id (REQ-3 -> `req_3`).
Files: common.py (helpers), test_contract.py, test_versions.py, test_domain.py, test_exposures.py, test_plans.py, test_idempotency.py, test_concurrency.py, test_state.py, test_quarter.py.

| Req | Tests (name contains) | What they prove |
|---|---|---|
| REQ-1 | `req_1_*` (test_domain Scans) | Only a scan changes what runs; plans, changes, advisories, releases, other scans do not |
| REQ-2 | `req_13_*`, `req_28_*`, `req_23_publication_*` | Exposure exists exactly while package runs at a version inside a range |
| REQ-3 | `req_3_*`, `req_11_*`, `req_12_version_ordering_*` | Window filter (mod 7), only running packages, only newer released versions |
| REQ-4 | `req_4_*` | slots cap exact, one upgrade per deployment+package |
| REQ-5 | `req_5_*`, `req_3_5_plan_content_rules` | Fewer than slots only when nothing more closes |
| REQ-6 | `req_6_*`, `req_27_change_affects_weights_and_not_fix_by` | fix_by fixed at open despite scans, exploits, changes |
| REQ-7 | `req_7_*` (test_concurrency) | 40 parallel same-key requests: exactly one success, others the documented conflict; highest day consistent |
| REQ-8 | not testable over HTTP | Dockerfile/RUN.md/PORT/no network/60 s start: verifier (PORT check, build) -> not-auditable.csv |
| REQ-9 | not testable over HTTP in this suite | Kill-and-restart persistence needs container control: verifier evidence; export/import tests cover state completeness |
| REQ-10 | `req_10_*`, `req_17_order_*stale*` | stale_time rule, day validation, refusals do not raise highest day, all 7 POSTs checked |
| REQ-11 | `req_11_windows_mod_7` | day mod 7 window membership incl. days 700-704 |
| REQ-12 | `req_12_*` | valid/invalid version table, numeric ordering (1.10.0 > 1.9.0) |
| REQ-13 | `req_13_*` | range membership table (boundaries, null ends, multiple ranges), introduced<fixed rule |
| REQ-14 | `req_14_*` | package-name and id patterns, string ordering of ids |
| REQ-15 | `req_15_*` | /health 200 without token |
| REQ-16 | `req_16_*` | error shape, malformed/missing/wrong-type/float/bool/extra fields (nested too), 404 |
| REQ-17 | `req_17_*` | token < permission < path < body < key < stale < state order |
| REQ-18 | `req_18_*` | reset 204, clears everything, invalid bodies 422 and change nothing |
| REQ-19 | `req_19_*` | 401 vs 403 and the full caller table |
| REQ-20 | `req_20_*` | other team's deployment is 404 |
| REQ-21 | `req_21_*` | token rotation, token_taken (current/old/other roles), validation, not echoed. ASSUMPTION: only the team form (`team_id`,`token`,`day`) is tested; the role/feed/scanner field wording of the spec is ambiguous |
| REQ-22 | `req_22_*` | release 201 body, already_released |
| REQ-23 | `req_23_*` | advisory 201 body, already_exists, bounds, range count, exposure opened on publication day |
| REQ-24 | `req_24_*` | exploited 200/409, GET advisory, exposure exploited flag |
| REQ-25 | `req_25_*` | scan replace/empty, dup 422, unknown_release atomic, open/close on scan day |
| REQ-26 | `req_26_*` | deployment record shape, package order |
| REQ-27 | `req_27_*` | change validation, partial change, effect on plans/weights |
| REQ-28 | `req_28_*` | fix_by table (all boundaries), overdue boundary, reopen is new exposure, fields |
| REQ-29 | `req_29_*` | ordering (string), paging, has_more, limit/after/deployment_id validation, team scope |
| REQ-30 | `req_30_*` | plan 201 shape, slots validation, already_planned |
| REQ-31 | `req_31_*` | closing = outside all ranges, plan changes nothing, scan then closes, priority by weight |
| REQ-32 | `req_32_*` | weight formula (exploited x10, overdue x5), summary fields |
| REQ-33 | `req_33_*` (test_quarter) | 21-day simulation over 6 seeds: service quarter loss <= S14 policy loss |
| REQ-34 | `req_34_*`, `req_21_*` | key required (1..200), replay of every endpoint incl. refusals and after stale, reuse 409, caller scoping |
| REQ-35 | `req_35_*` | export/import roundtrip, idempotency restored, bad import 422 unchanged, volume timings |

ASSUMPTIONS: unspecified pointless upgrades are tolerated (tests only check validity when nothing closable); exposures-query 404 vs 422 order not tested; `windows` order in responses compared as sets after a change.
