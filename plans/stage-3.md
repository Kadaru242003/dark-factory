# Stage 3 plan

Spec: /Users/kadaru/sf-final/starfield-buildathon-2026/challenges/exposure/spec/stage-3.md (stage-1 and stage-2 requirements continue; §N refers to stage-1.md, "Versions" to stage-2.md)
Starts from: stage-2/ (candidate acb7b30608fccb3f5144ba97ebd5377a5bc0b2ba, evidence c05dccbbf0c5215df9403e8ca9d589ef7ee6deff). Stage code lives in stage-3/ (copy of stage-2/, with Dockerfile and RUN.md).
Seats: builder = everything except plan selection (releases, requires, via, as_of, import, wiring); optimizer = plan selection (REQ-9, REQ-10, REQ-11 and the policy side of REQ-12) in stage-3/planner_policy.py; tester = tests for every requirement; interface = idle (the spec adds no page or screen; the stage-2 dashboard is unchanged and must keep working).
Scored choice: which upgrades a plan contains (quarter's loss, measured with test/world_3.py and held.py; participant-guide Exposure score section).

## Requirements

- REQ-1: A release may carry "requires", a list of up to 10 requirements, each naming a package of the release's own ecosystem and a range ({introduced, fixed} as in §3, compared in the ecosystem's order); a release without it requires nothing.
- REQ-2: A requirement names a package other than the release's own and names each package at most once per release; the named package need not have a release yet; a violation or more than 10 requirements is 422 validation_failed. (Open assumption: a malformed requirement or range is 422 validation_failed as for advisory ranges in §3; nothing else is rejected.)
- REQ-3: The release record always shows "requires", [] when there is none, and keeps each range's versions as written.
- REQ-4: A package requires another on a deployment when the release of the version the deployment runs lists it; the requirement holds when the deployment runs the required package at a version inside the range.
- REQ-5: A package a deployment runs is top-level when no other package the deployment runs requires it.
- REQ-6: Every exposure carries "via": the top-level packages from which the exposure's package can be reached by following requirements between packages the deployment runs, including the package itself when top-level, as package names in package order without repeats; [] when none reaches it.
- REQ-7: Upgrades: after a deployment's upgrades in a plan are carried out together (on one day, at the same time), every requirement of an upgraded package holds and every requirement on an upgraded package holds (rule 3 third sentence).
- REQ-8: Upgrades of one deployment are judged as one set; rule 3 of §1 and the stage-2 rules (ecosystem, yanks, freezes, slots) still apply.
- REQ-9: A plan takes fewer than slots slots only when no set of upgrades of one deployment, which rule 3 allows to be added to the plan together, would close an open exposure (replaces rule 4).
- REQ-10: The served policy must beat or equal the starting policy on the quarter's loss: the §14 policy where an upgrade is added only when rule 3 allows it to be added to the plan, to the oldest version that closes the exposure and that rule 3 allows; an exposure no such version closes is passed over.
- REQ-11: When a walk adds an upgrade, walk the list again; when a walk adds nothing, take the first exposure on the list that a set of upgrades of its deployment (allowed together by rule 3) would close, add such a set with the fewest upgrades, and walk again; stop when there is none.
- REQ-12: Worked example: libz/api/worker at 1.0.0, clients require libz below 1.1.0, api 2.0.0 requires libz >=1.1.0, worker 2.0.0 requires libz 1.1.0..<2.0.0, advisory below 1.1.0: with a window and 3 slots the plan moves api and worker to 2.0.0 and libz to 1.1.0 (never libz 2.0.0); with 2 slots the exposure may stay open.
- REQ-13: GET /exposures and GET /summary accept as_of, an integer from 0 to the highest accepted day; anything else is 422 validation_failed, checked after limit and after.
- REQ-14: With as_of, exposures are those open at the end of that day, after every request whose day was at most as_of and nothing later, with the version and via they had then.
- REQ-15: With as_of, exploited is whether the advisory's exploited_day is at most as_of, and overdue is whether as_of is greater than fix_by.
- REQ-16: With as_of, the summary's day is as_of and its counts and risk are worked out from those exposures with weights on that day (§11).
- REQ-17: Every other query parameter of GET /exposures applies as without as_of.
- REQ-18: GET /deployments/{deployment_id} accepts as_of with the same rule and shows the deployment as at the end of that day: the criticality and windows it had then, what its latest scan up to that day reported, and that scan's day as last_scan_day (null when none).
- REQ-19: POST /_test/import also accepts a document exported by the stage-2 service: its releases require nothing, every package keeps its ecosystem, the quarter continues where the export left it, and a response completed before the export is repeated exactly.
- REQ-20: After such an import, as_of must be at least the highest day the document records; earlier is 422 validation_failed.
- REQ-21: Stage-1 and stage-2 behaviour continues (versions, ecosystems, yanks, freezes, dashboard at GET /dashboard, restart survival, response time within the half-limit) with via added to exposures and the dashboard still working.

## Open assumptions

- The spec does not say whether as_of past the highest accepted day is accepted by upper bound only; the literal reading is used: 0..highest accepted day inclusive.
- Requirement ranges follow §3 validation exactly; no extra rejection.
