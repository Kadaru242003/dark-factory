# Stage 2 requirement map

Black-box, standard library only (browser tests use Playwright in df-harness-runner), talk to BASE_URL. Requirement ids restart at REQ-1 in stage 2 (see plans/stage-2.md).
Stage-1 tests are carried forward unchanged except for the new `ecosystem` field and are named `test_req_32_s1_<stage-1 id>_*` so they count for REQ-32.
Files: spec/common.py (helpers), spec/oracle.py (reference version order used only to predict answers), spec/test_ecosystems.py, spec/test_versions2.py, spec/test_plans2.py, spec/test_quarter2.py, spec/test_import.py (+ spec/fixtures/), spec/test_dashboard_http.py, spec/test_concurrency2.py, spec/test_oracle.py, browser/test_dashboard.py, and the carried stage-1 files.

| Req | Tests (name contains) | What they prove |
|---|---|---|
| REQ-1 | `req_1_*` (7 tests; test_ecosystems.py) | Package = ecosystem + name: same name in two ecosystems separate for releases, advisories, scans, exposures, plan upgrades |
| REQ-2 | `req_2_*` (7 tests; test_ecosystems.py) | ecosystem optional (plain default), each of 4 values accepted, any other value 422 in release/advisory/scan/yank |
| REQ-3 | `req_3_*` (4 tests; test_ecosystems.py) | every record (release, advisory, deployment packages, exposure, plan upgrade, yank) carries its ecosystem; export/import keeps it |
| REQ-4 | `req_4_*` (2 tests; test_ecosystems.py) | deployment packages ordered by ecosystem then package name as strings |
| REQ-5 | `req_5_*` (4 tests; test_ecosystems.py) | GET /exposures?ecosystem= filter alone and with limit/after/deployment_id/team; invalid value 422 |
| REQ-6 | `req_6_*` (4 tests; test_versions2.py) | text that is not a version of the ecosystem, or over 64 chars, is 422 in release, range bounds, scan, yank; bounds checked in advisory's ecosystem |
| REQ-7 | `req_7_*` (6 tests; test_versions2.py) | same version = neither older: already_released, unknown_release, range order, scan/yank lookup, upgrades; 40-way concurrency on equal spellings |
| REQ-8 | `req_8_*` (3 tests; test_ecosystems.py) | records keep version text as written (release, ranges, scan, exposure, upgrade, yank answer) |
| REQ-9 | `req_9_*` (2 tests; test_versions2.py) | numbers: 0..9 digits no leading zero; boundary tables in every ecosystem; string comparison |
| REQ-10 | `req_10_*` (4 tests; test_versions2.py) | plain version table + order chain; explicit plain same as default |
| REQ-11 | `req_11_*` (3 tests; test_versions2.py) | wren grammar tables (valid/invalid), numeric identifier rule |
| REQ-12 | `req_12_*` (2 tests; test_versions2.py) | wren order chain (spec ordering, numeric newer than alphanumeric, build ignored) |
| REQ-13 | `req_13_*` (2 tests; test_versions2.py) | heron grammar tables |
| REQ-14 | `req_14_*` (2 tests; test_versions2.py) | heron order chain incl. epoch, padding, suffix order; equal spellings |
| REQ-15 | `req_15_*` (3 tests; test_versions2.py) | crane grammar tables, missing revision = 0 |
| REQ-16 | `req_16_*` (3 tests; test_oracle.py, test_versions2.py) | crane order chain (~ < end < letters < . < +, digit runs, epochs, revisions); oracle self-check |
| REQ-17 | `req_17_*` (6 tests; test_plans2.py) | slot counting: same package+version shares a slot (wren/heron/crane), plain own slot, ecosystems apart, max slots, one per deployment+package; every plan of a random quarter validated |
| REQ-18 | `req_18_*` (6 tests; test_plans2.py) | slots used < slots only when nothing more closes; skipped unclosable exposures |
| REQ-19 | `req_19_*` (7 tests; test_plans2.py) | POST /yanks callers, response, errors, validation, idempotency, stale, check order |
| REQ-20 | `req_20_*` (6 tests; test_plans2.py) | yanked release never an upgrade target; scan may report it; other ecosystems unaffected; survives export/import |
| REQ-21 | `req_21_*` (4 tests; test_plans2.py) | POST /freezes callers, 201 body, 404s, validation, idempotency, stale, check order |
| REQ-22 | `req_22_*` (6 tests; test_plans2.py) | frozen days inclusive, union of freezes, override of windows, per-deployment; survives export/import |
| REQ-23 | `req_23_*` (9 tests; test_import.py) | stage-1 export (fixtures/stage1_export.json, produced by running the stage-1 service) imports, plain packages, state continues, completed responses repeat exactly (stage-1 shape) |
| REQ-24 | `req_24_*` (6 tests; test_dashboard.py, test_dashboard_http.py) | GET /dashboard public, HTML, no other host (HTML analysis and browser request log) |
| REQ-25 | `req_25_*` (6 tests; test_dashboard.py) | controls exist; wrong token shows error and no fleet; good token shows fleet; refresh keeps token and filter |
| REQ-26 | `req_26_*` (2 tests; test_dashboard.py) | five summary fields equal GET /summary as plain integers |
| REQ-27 | `req_27_*` (1 tests; test_dashboard.py) | select with five option values; choosing filters rows like GET /exposures?ecosystem= |
| REQ-28 | `req_28_*` (2 tests; test_dashboard.py) | first 50 exposures in API order (50, 51, 110 exposures) |
| REQ-29 | `req_29_*` (3 tests; test_dashboard.py) | row cells: 'heron libz', version as scanned, due, state (exploited > overdue > open) |
| REQ-30 | `req_30_*` (2 tests; test_dashboard.py) | nothing visible before a successful open (also typing a token, refresh before open) |
| REQ-31 | `req_31_*` (5 tests; test_plans2.py, test_quarter2.py) | starting policy of §14 in ecosystems: random 10-quarter total loss <= reference policy simulation; worked cases for oldest closing, ordering |
| REQ-32 | `req_32_*` (182 tests; test_concurrency.py, test_concurrency2.py, test_contract.py, test_domain.py, test_exposures.py, test_extra.py, test_idempotency.py, test_plans.py, test_plans2.py, test_quarter.py, test_state.py, test_versions.py) | stage-1 requirements carried forward (all 172 stage-1 tests as req_32_s1_N_*, updated for ecosystem fields) plus new endpoints' check order/concurrency (req_32_s2_*) |

## Not testable over HTTP

- REQ-8 of stage 1 (Dockerfile, RUN.md, PORT, no network) and REQ-9 of stage 1 (kill -9 restart): covered by factory/verify.sh (PORT check, build) and the verifier's restart evidence; they are part of stage-2 REQ-32.

## Assumptions (literal readings)

- `ecosystem: null` and `?ecosystem=` (empty) are "any other value" and 422 (test_req_5_empty_ecosystem_query_is_422_assumption, BAD list in req_2 tests).
- A stage-1 document that was altered is 422 on import (test_req_23_tampered_stage_1_document_is_refused_assumption).
- Same-version rule also applies to scan/yank lookups (a scan may write another spelling of a released version) and to already_released.
- A yank or freeze with a later day raises the highest accepted day; refusals never do (as for other state changes).
- Starting-policy exactness is not asserted (the service may choose a better version); validity and total loss are.
- Refreshing before a successful open must show nothing (spec: "Before dashboard-open succeeds, no summary-* or exposure-* element is visible").
