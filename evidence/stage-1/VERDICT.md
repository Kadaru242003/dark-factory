# Stage 1 verdict, round 4

Candidate: aa7970a75c0ce22e74cc0ad606f359fe7b0ba0b2. It is fa8eece's code and tests plus a server.py change: the journal fsync is moved out of the global lock, the line is flushed before the response, and a background fdatasync runs every 0.5 s.

| Check | Command / evidence | Result |
|---|---|---|
| Job check | harness run --track exposure --stage 1 --mode isolated on a clean clone (runs/exposure-judged-20261221/stage-1-round-4) | stage 1 pass |
| verify.sh | HARNESS_DIR=... HARNESS_TRACK=exposure factory/verify.sh 1 aa7970a7... (aa7970a7/summary.json) | build, ready, 172/172 spec tests, 0 skipped, PORT, organiser harness: pass |
| Simulator and timing | world_1 play+audit, 23 quarters (20 default, 3 largest), one at a time (verifier/timing-aa7970a7.md) | pass, slowest 0.3611 s < 0.5 s |
| Rescore | factory/rescore.py, 24 fresh seeds, one.py command from OBJECTIVE.md (SCORE.md) | PASS, better than baseline on 24/24 |
| REQ-8 | verify.sh: own internal network, no outbound; PORT=18081 check | pass (not-auditable.csv) |
| REQ-9 | docker kill -s KILL + start: state, export and idempotent repeats identical (verifier/req9-restart-aa7970a7.txt) | pass |
| Audit | auditor batch ea2201e, 33 faults | 33 caught, 0 missed; REQ-8 and REQ-9 not auditable with reasons |

REQ-9 note: spec §2 asks that state survive "a restart of the container, including one that gives the process no chance to shut down".
The journal line reaches the OS before each response, so a process or container kill loses nothing; the restart check above confirms this. Host power loss is outside that sentence.

Builder claims: every "done" claim has a passing test or a recorded observation. REQ-33 was claimed "partial", but the rescore shows it better than the baseline on every seed. False claims: none.

Rounds:
1. 83334595: VERIFY FAIL. The audit missed the faults for REQ-7, REQ-17 and REQ-35 (tester).
2. fa8eece: GATE FAIL. Two faults were still ledgered as missed; both were verified equivalent (auditor).
3. 8c34b0a: VERIFY FAIL. One response took 0.5237 s, over the 0.5 s half-limit (builder).
4. aa7970a: see the gate result below.

Fault counts at the final candidate: 33 caught, 0 missed. Across all rounds, 5 requirements' faults were missed (round 1: 3, round 2: 2 equivalent).
