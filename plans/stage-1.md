# Stage 1 plan

Spec: /Users/kadaru/sf-final/starfield-buildathon-2026/challenges/exposure/spec/stage-1.md
Seats: builder = everything except plan selection; optimizer = plan selection (REQ-30..REQ-33); interface = idle (no page or screen).
Scored choice: which upgrades a plan contains (the quarter's loss, spec 11, REQ-33).

## Requirements

- REQ-1: S1 What a deployment runs is exactly what its latest scan reported; nothing else changes it (plans and changes do not).
- REQ-2: S1 A deployment is exposed to an advisory exactly while it runs the advisory's package at a version inside one of its ranges.
- REQ-3: S1 A plan upgrades only deployments whose windows include the plan's day, only packages the deployment runs, only to a released version newer than the one it runs.
- REQ-4: S1 A plan makes at most slots upgrades and at most one per deployment and package.
- REQ-5: S1 A plan makes fewer than slots upgrades only when no further allowed upgrade would close an open exposure.
- REQ-6: S1 An exposure's fix-by day is set when it opens and never changes (including after deployment changes).
- REQ-7: S1 All rules hold under concurrent requests and retries.
- REQ-8: S2 Dockerfile and RUN.md exist; image starts with -e PORT=<port>, healthy within 60 s, no outbound network at run time.
- REQ-9: S2 State (including idempotency responses) survives container restart, even a kill with no shutdown; every response sent stays true.
- REQ-10: S3 Every state-changing request carries integer day >= 0; day lower than the highest accepted day is 409 stale_time and changes nothing; highest day rises only with a 200/201.
- REQ-11: S3 Day d is in a deployment's windows when d mod 7 is in its windows.
- REQ-12: S3 Versions are MAJOR.MINOR.PATCH, each 0..9 digits, no leading zero, nothing else; compared numerically; any other text is 422 validation_failed.
- REQ-13: S3 A range is {introduced, fixed} each version or null; v inside when introduced null or v>=introduced, and fixed null or v<fixed; when both are versions introduced must be older than fixed (else 422).
- REQ-14: S3 Package names match ^[a-z0-9][a-z0-9-]{0,63}$; ids match ^[A-Za-z0-9_.:-]{1,64}$; orderings compare as strings character by character.
- REQ-15: S4 GET /health returns 200 once ready.
- REQ-16: S4 Errors are {"error":{"code","message"}}; malformed body, missing field, wrong type (incl. whole-number floats for integers, bools) or out-of-range value is 422 validation_failed; unknown extra field in a body or nested object is 422 validation_failed; unknown path id is 404 not_found.
- REQ-17: S4 Check order: token, caller permission, path ids, body, repeated key, stale_time, then required state; first failure is the response.
- REQ-18: S4 POST /_test/reset replaces all state, returns 204, resets highest day to 0 and clears releases, advisories, scans, plans; invalid body is 422 and changes nothing (ids/tokens unique non-empty, criticality 1..5, windows non-empty distinct 0..6, every team_id listed).
- REQ-19: S5 Every endpoint except /health and /_test/* needs Bearer token; missing or unknown is 401 unauthenticated; known but not allowed is 403 forbidden, per the caller table (feed, scanner, team, ops).
- REQ-20: S5 Another team's deployment is 404 not_found to a team.
- REQ-21: S5 POST /tokens (ops): body names exactly one of role/feed/scanner plus team_id (else 422); unknown team 404; token held now or ever by any caller 409 token_taken; old token becomes unknown, new acts as that caller; response {"token":{"team_id","day"}} without the token.
- REQ-22: S6 POST /releases (feed) returns 201 {"release":{package,version,day}}; a package exists once released; repeat package+version is 409 already_released.
- REQ-23: S7 POST /advisories (feed): 1..10 ranges, severity int 0..100, likelihood int 0..1000, package need not be released; known advisory_id is 409 already_exists; 201 body with published_day and exploited_day null; opens exposures for deployments already running vulnerable versions on its publication day.
- REQ-24: S7 POST /advisories/{id}/exploited (feed) sets exploited_day=day, 200; already flagged is 409 already_exploited; GET /advisories/{id} (ops) returns {"advisory":{...}}.
- REQ-25: S8 POST /deployments/{id}/scans (scanner): list replaces everything the deployment runs (empty allowed); duplicate package is 422; unreleased package+version is 409 unknown_release; returns 200 {"deployment"}; opens and closes exposures on the scan day.
- REQ-26: S8 GET /deployments/{id} (team own, ops) returns deployment_id, team_id, criticality, windows, packages in package order, last_scan_day (null before first scan).
- REQ-27: S8 POST /deployments/{id}/changes (ops): day plus at least one of criticality/windows validated as in S4; from that day the deployment's record, weights and later plans use the new values; open exposures' fix_by unchanged.
- REQ-28: S9 Exposures open on the day rule 2 starts to hold (scan or advisory publication) and close the day it stops; an exposure that closes and holds again is new (new opened_day and fix_by); fields deployment_id, advisory_id, package, version(running), opened_day, fix_by, exploited, overdue; fix_by = opened_day + 7/30/90/180 for severity >=90/70-89/40-69/<40; overdue when highest accepted day > fix_by.
- REQ-29: S9 GET /exposures returns {"exposures","has_more"}: open exposures ordered by deployment_id then advisory_id (string order), team sees own only, ops all; query deployment_id (unknown or other team's is 404), limit 1..500 default 100, after "<deployment_id>/<advisory_id>" continues strictly after; bad limit or after is 422.
- REQ-30: S10 POST /plans (ops): slots int 0..1000, 201 {"plan":{day,slots,upgrades:[{deployment_id,package,version}]}}; one plan per day, repeat day (new key) is 409 already_planned.
- REQ-31: S10 An upgrade closes an exposure when the advisory's ranges do not contain the upgrade's version; a plan changes nothing a deployment runs; the next scan reports the upgrade's result.
- REQ-32: S11 weight on day d = criticality(on d) x severity x (10 if exploited_day <= d else 1) x (5 if d > fix_by else 1); GET /summary (ops) returns day, open_exposures, overdue, exploited_open, risk (sum of weights) as of highest accepted day.
- REQ-33: S11/S14 Plan selection minimises the quarter's loss (sum over days of weights of exposures holding after that day's plan is carried out); must beat or equal the S14 starting policy (rank by weight, lower deployment_id, lower advisory_id; oldest released version outside every range) while obeying REQ-3..REQ-5.
- REQ-34: S12 POST releases, advisories, exploited, scans, changes, tokens, plans require Idempotency-Key of 1..200 chars (missing or invalid is 422); same caller+key+body returns the first response (status and body, including refusals) and changes nothing; same key with different body or path is 409 idempotency_key_reuse; keys scoped to the caller not its token; repeat recognised before stale_time and after restart.
- REQ-35: S13 GET /_test/export returns a JSON document and POST /_test/import restores everything (reset config, releases, advisories, scans, changes, new tokens, exposures, plans, highest day, idempotency responses) returning 204 with identical behaviour afterwards; a document the service did not produce is 422 and changes nothing; per-request timeout 1 s (10 s for reset/import) at the stated data volumes.

## Open assumptions

- Scored choice is measured by harness test/world_1.py and held.py; optimizer works inside the builder's plan module, a separate file.
- When a spec sentence is silent (e.g. validation of unspecified fields), accept what the spec allows; reject only what it says to reject.
- A plan for a day later than the highest accepted day raises the highest day (it is a 201 state change).
