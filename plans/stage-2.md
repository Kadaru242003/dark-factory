# Stage 2 plan

Spec: /Users/kadaru/sf-final/starfield-buildathon-2026/challenges/exposure/spec/stage-2.md
Starts from: stage-1/ (candidate aa7970a75c0ce22e74cc0ad606f359fe7b0ba0b2, evidence 2bfb5c19b63a2d29113356ade614bfc39702f035). Stage code lives in stage-2/ (copy of stage-1/, with Dockerfile and RUN.md).
Seats: builder = everything except plan selection and the dashboard page; optimizer = plan selection (REQ-17, REQ-18, REQ-20, REQ-22, REQ-31 as the policy side); interface = the dashboard page (REQ-24..REQ-30); tester = tests for every requirement.
Scored choice: which upgrades a plan contains (quarter's loss, measured with test/world_2.py and held.py; participant-guide Exposure score section).

## Requirements

- REQ-1: Every package is its ecosystem (plain, wren, heron or crane) and its name together; same name in two ecosystems is two packages with their own releases and advisories, and a deployment may run both.
- REQ-2: A release, an advisory and each entry of a scan's packages may carry "ecosystem"; without it the package is in plain; any other value is 422 validation_failed (also for a yank).
- REQ-3: Every record naming a package carries its ecosystem beside it: release, advisory, deployment packages, exposure, plan upgrade and yank.
- REQ-4: A deployment's packages are in order of ecosystem name, then package name, each compared as a string.
- REQ-5: GET /exposures takes optional query ecosystem and returns only exposures of packages in that ecosystem; any other value is 422 validation_failed.
- REQ-6: Text that is not a version of the package's ecosystem, or is longer than 64 characters, is 422 validation_failed wherever a version is expected (release, range bound in the advisory's ecosystem, scan, yank).
- REQ-7: Two versions are the same version when neither is older than the other even if written differently; every version comparison and every rule about a released version (already_released, unknown_release, ranges, upgrades, yanks) uses the ecosystem order, not the text.
- REQ-8: Records keep a version as the request wrote it: release as released, ranges as published, deployment packages and exposure version as the latest scan wrote them, upgrade as the plan wrote it; a yank answer names the release as it was released.
- REQ-9: A number is a non-negative decimal integer of at most 9 digits with no leading zero (0 allowed); strings compare character by character.
- REQ-10: plain versions are MAJOR.MINOR.PATCH (three numbers) compared component by component.
- REQ-11: wren versions are MAJOR.MINOR.PATCH, optional -pre-release, optional +build; pre-release and build are dot-separated identifiers of [0-9A-Za-z-]; an all-digit pre-release identifier must be a number (so no leading zero, at most 9 digits).
- REQ-12: wren order: MAJOR.MINOR.PATCH first; no pre-release is newer than a pre-release; pre-releases compare identifier by identifier (numeric as numbers, alphanumeric as strings, numeric newer than alphanumeric, a prefix is older than the longer one); build metadata is ignored.
- REQ-13: heron versions are an optional epoch and "!", a release of one to five numbers separated by dots, and at most one suffix (a, b or rc followed by a number, or .post or .dev followed by a number); nothing may follow the release.
- REQ-14: heron order: epoch (default 0) as a number, then release component by component as numbers with the shorter one padded with zeros, then suffix order .dev < a < b < rc < none < .post, then two suffixes of the same kind by their number.
- REQ-15: crane versions are an optional epoch and ":", an upstream part starting with a digit, and an optional "-" and revision; upstream and revision use only [0-9A-Za-z.+~]; a digit run is at most 9 digits and may have leading zeros; a missing revision is 0.
- REQ-16: crane order: epoch as a number, then upstream, then revision; each part is split into alternating non-digit and digit runs compared in turn (digit runs as numbers, empty = 0; non-digit runs character by character with ~ < end of run < letters < . < +, letters as strings).
- REQ-17: In a plan, upgrades of one wren, heron or crane package to the same version take one slot together across any number of deployments; each upgrade of a plain package takes its own slot; a plan's upgrades take at most slots slots with at most one upgrade per deployment and package.
- REQ-18: A plan's upgrades take fewer than slots slots only when no further upgrade allowed by rule 3 would close an open exposure.
- REQ-19: POST /yanks (feed only; other known callers 403) takes ecosystem (optional), package, version, day and Idempotency-Key and returns 200 {"yank":{ecosystem,package,version,day}} naming the release as released; an unreleased version is 409 unknown_release; an already yanked release is 409 already_yanked.
- REQ-20: From the yank on, no plan upgrades to the yanked release (rule 3 allows only released versions that are not yanked); a scan may still report a yanked release.
- REQ-21: POST /freezes (team for own deployments, ops; feed and scanner 403) takes deployment_id, from (>= day), until (>= from), day and Idempotency-Key and returns 201 {"freeze":{deployment_id,from,until,day}}; an unknown deployment, or another team's to a team, is 404 not_found.
- REQ-22: A deployment is frozen on every day from..until of each of its freezes, and on a frozen day a plan has no upgrade of it whatever its windows.
- REQ-23: POST /_test/import also accepts a document exported by the stage-1 service: every package in it is plain, the quarter continues where the export left it, and a response completed before the export is repeated exactly.
- REQ-24: GET /dashboard needs no token, is served by the service itself and loads nothing from any other host.
- REQ-25: data-testid dashboard-token (text input for the ops token), dashboard-open (reads the fleet with that token and shows it) and dashboard-refresh (reads again, keeping token and ecosystem filter) exist; dashboard-error is visible with a message when the token is not the ops token, with no part of the fleet shown, and absent or hidden otherwise.
- REQ-26: summary-day, summary-open-exposures, summary-overdue, summary-exploited-open and summary-risk show the five fields of GET /summary each as a plain decimal integer.
- REQ-27: exposures-ecosystem is a select with five options whose values are "" (every ecosystem) and the four ecosystems; choosing one shows the matching exposures.
- REQ-28: exposures is a container whose children are the exposure rows: the first 50 exposures of GET /exposures in the chosen ecosystem, in that order; each row has data-testid exposure-{deployment_id}/{advisory_id}.
- REQ-29: Each row has -package ("heron libz"), -version (the exposure's version), -due (fix_by as a plain decimal integer) and -state (exploited if exploited, else overdue if overdue, else open) children with data-testid exposure-{deployment_id}/{advisory_id}-package, -version, -due, -state.
- REQ-30: Before dashboard-open succeeds, no summary-* or exposure-* element is visible.
- REQ-31: The starting policy of stage 1 section 14 applies with every package in its ecosystem, every version compared in its ecosystem's order, slots counted as in REQ-17, no deployment frozen on the plan's day and no yanked release; the upgrade version is the oldest that closes the exposure and leaves the plan at most slots slots, an exposure no such version closes is passed over and the walk continues, and the upgrade names the release as released; the served policy must beat or equal that starting policy on the quarter's loss.
- REQ-32: The stage-1 requirements (stage-1 REQ-1..REQ-35, with Dockerfile, RUN.md, restart survival, idempotency, export/import and response-time limits) continue to apply with the changes above, including check order for the new endpoints.

## Open assumptions

- Requirement numbers restart at REQ-1 per stage; stage-1 requirements are covered by REQ-32 and the stage-1 tests carried into stage-2/tests.
- When a spec sentence is silent, accept what the spec allows; reject only what it says to reject.
- A yank or freeze for a day later than the highest accepted day raises the highest day (it is a state change); the stale_time check applies to them like other state-changing requests.
- "Same version" for yank/release lookup uses the ecosystem order; for already_released, the same version in the same package, even if differently written, is 409 already_released.
