# Factory

A seven-seat software factory in BAND Desktop. One person posts the job for each stage once. After that the seats plan, test, build, verify and audit every stage on their own. Nothing is called done until a seat on a different model from the builder has proved it from a clean, offline container, a third seat has shown that the checks catch a deliberately broken build of every requirement, and a deterministic gate (`factory/gate.sh`) has confirmed all of it from committed evidence.

**Judged-run result:** The judged run `exposure-judged-20261221` reached stage 2 of 4. Stages 1 and 2 passed the gate. Stage 3 failed its first verify round (gate commit `818928b`) and then stalled with no seat naming the next candidate, and stage 4 was not dispatched. Earlier attempts (Dec 19 and `judged-20261220`) and practice runs are not submission evidence.

## Seats

| Seat | Harness | Model family | Owns |
|---|---|---|---|
| planner | Claude Code | claude-sonnet-5-5 | requirement list per stage, stage order, closing a stage |
| tester | Claude Code | claude-sonnet-5-5 | black-box acceptance tests written from the spec only |
| builder | Claude Code | claude-sonnet-5-5 | application code, Dockerfile, RUN.md |
| verifier | Claude Code | claude-opus-5-5, a different and stronger model than the builder | the only PASS or FAIL, claims audit, evidence log |
| auditor | Claude Code | claude-haiku-5-5 | seeded faults, fault ledger, lessons ledger |
| interface | Claude Code | claude-sonnet-5-5 | pages a person uses, every state, checked in a browser at desktop and phone widths |
| optimizer | Claude Code | claude-sonnet-5-5 | the decision module the spec scores, measured against the spec's baseline |

`mandates-variants/opencode/` keeps the earlier open-weight practice variants for reference only (see ADR 8); `factory/run_stage.sh` uses `mandates/` alone.

The mandates in `mandates/` are generic: they name roles, handoffs and evidence, never anything from a particular task. `python3 factory/check_mandates.py mandates` checks this offline.

## How work flows

1. Use one fresh result repository and one fresh room for the judged run. `factory/run_stage.sh` starts stage 1 once. After each gate-backed final report, `factory/dispatch_next_stage.sh` sends the next stage dispatch into that same room, with a fresh usage window. Send no other human messages.
2. @planner writes `plans/stage-N.md` with a `## Requirements` list (REQ-1, REQ-2, ...) and gives every active seat a handoff carrying the complete spec text pasted into the handoff, its owned requirements, the stage folder, start commit, plan commit and lessons path. Tester and Builder are active every stage; Optimizer is active only for a scored choice, and Interface only for a page. Seats without matching work stay idle.
3. @tester writes black-box HTTP tests from the spec alone, one or more per requirement. Once a candidate exists, Tester runs its suite against that candidate, checks the summary and failure tails against the spec, fixes test defects and reports any believed service defects to the owner. It gives Verifier the candidate and test commits and command only after this check.
4. @builder implements the stage. Before the first verifier candidate, Builder runs the tester's checked suite and the job's own check command once, fixes failures, and sends a candidate only when both pass. @optimizer implements a decision module only when the spec scores a choice; @interface implements pages only when the spec includes a page. Otherwise those seats stay idle. @planner reviews the code and requests structural or behaviour-preserving changes before the first candidate goes to @verifier. @builder sends @verifier a claims table: every requirement marked done, partial or not done.
5. @verifier starts only after Tester confirms its suite was checked against the candidate and spec. Verifier runs the job's own check command in isolated mode, then `factory/verify.sh`: clean clone, image build, its own internal network with no outbound access, 2 CPUs and 2 GiB, then the tester's suite, the browser suite when the stage has a page, the PORT check and the organiser harness. A suite that skips a test or runs none fails. Each claim is checked against evidence. FAIL goes to each owning seat with failing test names and only the last lines of the output; the owner diagnoses it against the spec.
6. @verifier records the response-time check before handing a candidate to @auditor, or after the fault batch finishes. Timing is never measured while the fault batch runs on the same host. After timing is recorded, @verifier hands the candidate to @auditor, who breaks every requirement in throwaway copies with `factory/fault_batch.py` in one foreground call. A fault counts as caught only when the unpatched candidate passes and the test named for that requirement fails. A requirement that cannot be broken alone goes into `not-auditable.csv` with a written reason. A missed fault goes to @tester as a description, never as the patch, and a new spec-based test follows.
7. When the stage scores a choice, @verifier rescores it with `factory/rescore.py` on 24 fresh seeds the optimizer never saw. The candidate must never be worse than the spec's baseline on any seed.
8. @verifier commits the evidence and runs `factory/gate.sh`. Only a GATE PASS lets it post VERIFY PASS to @planner, with the GATE PASS line in the message. The model-free watcher (`factory/watch_room.py`) re-runs the gate before it records the stage as closed. @planner opens the next stage with the updated lessons.

## Design choices and why

- **ADR 1. The tester writes from the spec, and the builder never edits the tests.** Tests come from the spec, so the build is pulled toward the spec, which is what held-back tests reward. The seats share one working tree, so this is a rule in the mandates, not a wall: the tester is told not to read the builder's code, and `factory/check_commits.py` shows after a run that each seat committed only its own paths.
- **ADR 2. The verifier runs a different model from the builder, and its tests come from a different seat.** A model reviewing its own output shares its blind spots, so the builder's claims are judged by another model against tests the builder never wrote.
- **ADR 3. The checks are themselves checked.** Seeded faults show which requirements the tests would really catch, and every miss turns into a new test before the stage closes.
- **ADR 4. Claims are audited, not just tests.** A requirement claimed done without passing evidence is logged as a false claim. Honest "partial" answers are never punished, so seats have no reason to overstate.
- **ADR 5. Every check runs the way a judge runs it.** No network, resource limits, clean clone.
- **ADR 6. Handoffs carry the whole task, spec included.** A seat only sees messages that mention it, so every delegated handoff pastes the complete spec text and the seat's requirements in full, with the folder, start commit, plan commit and `factory/LESSONS.md`. A path or a pointer to another message is not a handoff: the room log is the record of what each seat was asked to build. Cost: the planner writes the spec once per seat (in practice stage 2, four handoffs of about 20k characters each, written in under four minutes), and each receiving seat holds one copy, which it would hold anyway after reading the spec file.
- **ADR 7. A round limit instead of a person.** After five failed rounds on one requirement the verifier records the stage as blocked with evidence. No one steers the run.
- **ADR 8. Every seat must finish its turn.** One seat that stops mid-turn blocks the whole factory, because nothing closes without a verdict. In practice runs, every free open-weight seat tried (two Flint seats, one Nemotron seat) stopped mid-turn within 20 minutes, so stage 2 never started. With every seat on Claude Code, the same practice track passed both stages and every hidden test in 31 minutes, with no stalls.
- **ADR 9. Match model cost to the seat's remaining work.** All seats use default effort. The planner moved from Opus to Sonnet after the Dec 19 attempt used about 75% of the five-hour window in 25 minutes; the Dec 19 seat-usage report also estimated $14.56 in catalog-priced equivalent usage across logged seats, not Claude Pro quota. The builder, tester, optimizer and interface use Sonnet. The auditor uses Haiku for seeded fault checks. The verifier alone retains Opus: it owns the only verdict and audits evidence at one commit, on a model distinct from the builder. No PASS rests on Haiku. Earlier practice results for the prior lineup are not evidence for this lineup.
- **ADR 10. The organisers' checks run first, in their strictest mode.** The verifier runs the check command the job gives with no network and limited CPU and memory, each round into a new folder so failures are kept. A skipped check, empty suite or missing browser counts as a FAIL.
- **ADR 11. Choices the spec scores are measured, not argued.** When a spec defines a cost for the service's choices and a baseline rule, the optimizer keeps that baseline runnable beside its own logic and compares both with the supplied simulator, tuning on half the seeds and reporting on the other half. A change survives only if it lowers cost on the reporting seeds without breaking a rule.
- **ADR 12. One result repository and room, a fresh usage window per stage.** The participant guide permits one complete room log for a multi-stage run. The lead opens each later spec only after the previous stage is final, and dispatches stages 2–4 into the same room. A stage stopped on a provider limit is recorded as blocked; it is not resumed or rerun.
- **ADR 13. Every rule is a requirement, and every requirement has a test.** The planner turns each rule sentence of the spec into a numbered requirement, the tester maps each to a test, and a requirement with no test fails verification. Most of the organisers' checks are held back, so the factory has to find them in the spec itself.
- **ADR 14. Assign work only where the spec defines that work.** The builder owns the service, the optimizer owns choices the spec scores, and the interface seat owns pages the spec includes. If the spec has no scored choice or no page, the matching seat stays idle. The planner does not split builder requirements among additional seats. Each active seat posts its commits in the room, so the history traces to the discussion.
- **ADR 15. Timing is checked with a margin and apart from fault batching.** The verifier plays the supplied simulator on many seeds and fails any response slower than half the spec's time limit, because the scoring machine may be slower than ours. The timing check is recorded before the auditor starts, or after its batch finishes; both never run concurrently on the same host.
- **ADR 16. Check the candidate before independent verification.** Before the first candidate goes to the verifier, the builder runs the tester-checked suite and the job's check command once and fixes failures. The tester has already run its suite against that candidate and compared failures with the spec. The planner reviews code structure, names and duplication before the first candidate goes to the verifier. Once verification starts, application-code commits are limited to fixes for a named VERIFY FAIL or missed fault. Such a fix starts a new round with full verification and a full fault batch; a behaviour-preserving refactor after the freeze is not allowed unless it fixes a named failure. This keeps later candidates stable.
- **ADR 17. A deterministic gate closes a stage, not a model's word.** `factory/gate.sh` reads only committed files and checks, for the exact candidate commit: a verify summary with tests run, none failed and none skipped, the organiser harness run and passed, browser tests run and passed when the stage has a page, a caught fault or a written not-auditable reason for every requirement in the plan, no missed fault, and a passing rescore. The verifier's VERIFY PASS must carry the gate's GATE PASS line, and the watcher re-runs the gate before it counts the stage as closed.
- **ADR 18. A fault counts only when the right test catches it.** `factory/fault_check.sh` first proves the unpatched candidate passes, refuses patches that touch tests or tools, and records "caught" only when a test named for that requirement fails. A fault that breaks the build, or that only another requirement's test notices, is recorded as such and does not count toward coverage.
- **ADR 19. Scored choices are rescored on seeds nobody tuned on.** `factory/rescore.py` draws 24 seeds from a new random salt at verification time, runs the candidate and the spec's baseline from a clean clone, and fails on any seed where the candidate is worse, breaks a rule or takes more than half the time limit. The salt is written down after scoring, so anyone can rerun the same seeds.
- **ADR 20. Every verify run is isolated.** Each `factory/verify.sh` run gets its own internal network and container names, so the auditor's fault runs and the verifier's own run can go at the same time without reaching each other's service.

## How the factory catches a bad result

- **A response-time failure the tests did not see.** In stage 1 round 3, candidate `8c34b0a` passed all 172 spec tests and the organiser harness, but the verifier's world_1 timing check found one response of 0.5237 s (seed 31337), over the 0.5 s half-limit (ADR 15). The verifier posted VERIFY FAIL to the builder, who moved the journal fsync out of the global lock in `aa7970a`. The slowest response on the next run was 0.3611 s and stage 1 passed. Evidence: `evidence/stage-1/VERDICT.md`, `evidence/stage-1/verifier/timing-8c34b0a7.md`, `evidence/stage-1/verifier/timing-aa7970a7.md`.
- **Missed faults turned into tests.** In stage 1 round 1 the faults for REQ-7, REQ-17 and REQ-35 were not caught; in stage 2 round 1 the faults for REQ-30 and REQ-31 were not caught. Each went to the tester as a description, the tester added spec-based tests, and the final candidates caught 33 of 33 and 31 of 31 faults. Evidence: `evidence/stage-1/VERDICT.md`, `evidence/stage-2/VERDICT.md`, `evidence/stage-N/faults.csv`.
- **False claims.** None in any round of stages 1 to 3. Each builder "partial" claim was conservative: the rescore was better than the baseline on 24 of 24 seeds.

## Reuse on a second problem

Not run. No judged reuse run on the kickoff package's toy track was recorded, so this repository makes no reuse claim.

## What we tried that failed

- **Free open-weight seats.** Three practice seats on free OpenCode models (two Flint, one Nemotron) stopped mid-turn within 20 minutes, one inside a sleep loop it wrote itself. Every seat now ends its turn after a handoff and never waits in a loop.
- **A planner that tightened the spec.** In one rehearsal the planner added an input rule the spec did not state, which hidden tests would have punished. The planner mandate now accepts everything the spec allows.
- **Running out of usage mid-run.** A four-stage rehearsal stopped after stage 1 on a 5-hour provider limit and needed a person to restart it. The submitted workflow keeps all stages in one room, starts each stage in a fresh usage window, and records a stage stopped on a provider limit as blocked (ADR 12).
- **Evidence left uncommitted.** A rehearsal passed every stage but left evidence/ out of git. The verifier now commits evidence before posting PASS.
- **Gaps in our own checks.** A Dec 15 audit of the factory found four ways a bad stage could still close, each reproduced on a scratch copy: a suite whose tests were all skipped counted as passing, a harmless patch counted as a caught fault when an unrelated test was already failing, two verify runs at the same time shared one network name so tests could reach the wrong service, and the watcher read sentences such as "I will post VERIFY PASS once the audit is in" as a pass. ADRs 17 to 20 close each one, and `factory/tests/run_all.sh` keeps an offline test for each.
- **A judged stage that stalled on a promise.** In stage 3 of the earlier Dec 20 attempt (`judged-20261220`) the optimizer started a 24-seed measurement in the background, said it would post when it finished, and ended its turn; every other seat was waiting on that post, so nothing woke anyone. The measurement needed longer than Claude Code's default 10-minute command limit, which is why it went to the background. Seats now never end a turn while their own job runs or on a promise to report later, run long jobs in the foreground with an explicit time limit of up to 60 minutes (each seat's wrapper raises Claude Code's limit to match), and a seat that must end with work open sets a short wakeup and tells the planner. The planner wakes a silent seat once before it marks the task Blocked.
- **A watcher that could miss a good stage.** The planner's final report had no fixed form in the mandate, and the watcher accepted only one wording, so a correct report in other words would have stopped the next dispatch. The planner mandate and every handoff now give the exact form, and the watcher also accepts the copied GATE PASS line, short or full commit ids, and a later PASS for a newer candidate. A planner note that one task was recorded as blocked no longer hides a later stage PASS.
- **A judged stage 3 that stalled after a failed round.** In this run, stage 3 round 1 at candidate `5b26b11` passed every product check (459 spec and 19 browser tests, world_3 timing slowest 0.4324 s, kill -9 restart, rescore better on 24 of 24 seeds, no false claims) but failed the gate on audit-ledger problems and faults caught only by tests named for other requirements. The tester added tests and the auditor planned a clean round 2, both waiting for the verifier to name the next candidate. The verifier marked its task blocked at 4:39 AM ET, waiting for a new candidate. No seat owned naming that candidate, and the mandates told seats not to mention @planner on a VERIFY FAIL, so the planner never woke and the room went idle. It was not a usage limit. The fix: the planner owns re-dispatching the builder after any VERIFY FAIL, naming the next candidate and the open failures, so a failed round always has an owner. This fix is not in the `mandates/` used for this run.
- **A practice stage that needed a human nudge.** In practice stage 2 a person sent a resume note while the room looked quiet but had not stopped: the auditor was waiting on a background wakeup set for later in the stage. Seats now run their checks in the foreground, the auditor runs all faults in one call, and the recovery tools refuse to post while any seat is still working (see Recovery).

## Measured cost and time

Wall time runs from the human dispatch to the planner's final report, read from `room.json` (times in ET). Faults are counted at the final candidate from `evidence/stage-N/faults.csv`.

| Stage | Wall time | Verify rounds | False claims caught | Faults caught / seeded | Model spend |
|---|---|---|---|---|---|
| 1 | 6 h 11 min (Dec 20, 10:21 AM to 4:32 PM) | 4 | 0 | 33 / 33 | not measured per stage |
| 2 | 3 h 28 min (Dec 20, 6:55 PM to 10:23 PM) | 2 | 0 | 31 / 31 | not measured per stage |
| 3 | not passed; 3 h 14 min from dispatch (Dec 21, 1:25 AM) to the last room message (4:39 AM) | 1 | 0 | 13 / 20 by their own test (round 1, voided by the auditor) | not measured per stage |
| 4 | not dispatched | 0 | none | none | none |

Model usage for the whole run, stage 3 included, from `usage.json` (21 seat sessions):

| Model | Sessions | Output tokens | Input tokens | Cache write tokens | Cache read tokens |
|---|---|---|---|---|---|
| claude-sonnet-5-5 | 15 | 691,521 | 1,644 | 3,058,306 | 81,836,761 |
| claude-haiku-5-5 | 3 | 143,724 | 332 | 916,360 | 16,329,928 |
| claude-opus-5-5 | 3 | 115,155 | 554 | 477,003 | 23,245,972 |

`usage.json` is not split by stage, and dollar cost was not measured.

## Recovery

What the factory does when a stage stops early, and what still needs a person:

- `factory/watch_room.py` never posts. It runs for up to 6.5 hours, longer than one usage window, and a stopped watcher can be replayed once from its log with `WATCH_ONCE=1` (command in `docs/JUDGED_RUN_COMMANDS.md`); replaying reads the room and posts nothing. Its status file shows, for each seat, whether it is working, idle, or stopped on the usage limit, read from the Claude Code session logs, and whether the stage closed with a gate-backed VERIFY PASS.
- `factory/run_stage.sh` creates the initial room for stage 1 and requires explicit approval for provider usage. It refuses a second judged stage-1 dispatch and rejects judged stages 2–4; use `factory/dispatch_next_stage.sh` in the same room after the preceding gate-backed VERIFY PASS and planner final report. That helper also requires a fresh usage window and explicit approval for provider usage.
- `factory/push_status.sh` pushes the result history and run status to the configured remote. It refuses by default and requires `CONFIRM_REMOTE_PUSH=yes` after the user approves; neither runner starts it automatically.
- Practice rooms: `factory/resume_room.sh` posts a resume note only after a seat has stopped on the usage limit and no seat is still working. An idle room that is waiting on a scheduled check gets no note.
- Judged room: stage 1 is dispatched once in a fresh room; stages 2–4 are dispatched in that same room only after the preceding gate-backed final report. No reminders or recovery notes are posted. `factory/resume_room.sh` refuses. If a seat stops on the usage limit, the coordinator records the stage as blocked and the run does not resume or rerun it. Each stage starts in a fresh usage window, and the mandates keep turns few and handoffs short.

## Operator actions

The room log holds 3 human messages, all stage dispatches (`room.json`): stage 1 on Dec 20 at 10:21 AM ET, stage 2 on Dec 20 at 6:55 PM ET, stage 3 on Dec 21 at 1:25 AM ET. No reminder, recovery note or other human message was posted. Stage 4 was not dispatched because stage 3 never closed.

## Reproduce it

1. Install BAND Desktop, Claude Code and Docker. Clone the kickoff repository and set up its harness in a Python 3.12 virtual environment, with Playwright's Chromium.
2. Check that Claude Code has no global CLAUDE.md, skills or saved memory, since those would act as unlisted mandates.
3. Create seven agents in BAND Desktop named planner, tester, builder, optimizer, interface, verifier and auditor, runtime Claude Code, with the matching file in `mandates/` as instructions and the result repository as working directory.
4. Start each Claude Code seat with `--disable-slash-commands`, so no personal skills load. Use one fresh result repository and room. Run `factory/run_stage.sh` once for stage 1; after its gate-backed final report, use `factory/dispatch_next_stage.sh` for stages 2–4 in the same room, each in a fresh usage window. Send no other human messages.
