#!/usr/bin/env python3
"""Watch one Band room without any model: log every message and write a status file.

Usage: watch_room.py <room-id> <messages.jsonl> <status.txt> [lead-handle] [owner-id]

Every POLL seconds it reads the newest room messages and appends unseen ones to the
JSONL log. Every STATUS seconds it rewrites the status file: last message time and
sender, whether the stage closed and how, whether the lead's final report is in,
what each seat is doing (working, idle or stopped on the usage limit, read from the
Claude Code session logs), and the active 5-hour usage block.

The stage counts as closed only by a verifier message whose first line is exactly
VERIFY PASS (after any @mentions) and which carries the line
"GATE PASS stage N candidate <sha> at <sha>" printed by factory/gate.sh. When
WATCH_REPO is set, the watcher runs factory/gate.py itself in that repository on the
named candidate and evidence commit, and only a GATE PASS there closes the stage.
A lead message saying the stage was "recorded as blocked" is logged as blocked, not
as a pass.

It stops after the lead's final report, after SILENT seconds (default 5 h) with no message and
no seat session activity in the same window, or after LIMIT seconds (default 6.5 h). A seat in a
long foreground command writes nothing to its session log, so a short silence limit could stop
the watcher before the final report; both defaults outlast one five-hour usage window. A stopped
watcher can be replayed from its log with WATCH_ONCE=1. Every Band call has a timeout,
so a stalled call cannot hang the watcher.
Read-only: it never posts. Tunables come from the environment (seconds):
WATCH_POLL, WATCH_STATUS_EVERY, WATCH_SILENT, WATCH_LIMIT, WATCH_STALL, WATCH_ACTIVE
(a seat whose session log moved within this many seconds is working, default 180),
WATCH_REPO and WATCH_STAGE (gate re-check), WATCH_SINCE (ISO time; session logs older
than this are ignored, default: watcher start minus 15 minutes), WATCH_ONCE=1 (one pass).
"""
import json
import os
import pathlib
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

SIGNS = {
    "planner": "Turning the job message into an ordered list of stages",
    "tester": "Black-box acceptance tests written from the stage spec",
    "builder": "The application source for each stage, inside stage-N/",
    "interface": "Every page or screen a person uses in the stage",
    "optimizer": "The decision module the planner assigns",
    "verifier": "The only VERIFY PASS or VERIFY FAIL for each stage",
    "auditor": "Proving that the checks can catch a broken build",
}
LIMIT_RE = re.compile(r"hit your ([\w-]+ )?limit|usage limit (reached|exceeded)|limit reached|rate_limit_error", re.I)
FIRST_LINE_RE = re.compile(r"^(?:@[\w./-]+[\s,:]*)*VERIFY PASS[\s.!]*$")
GATE_RE = re.compile(r"GATE PASS stage (\S+) candidate ([0-9a-f]{7,40}) at ([0-9a-f]{7,40})")
FINAL_REPORT_STAGE_RE = re.compile(
    r"(?im)^[#*\s]*Final report \(stage ([1-4])(?: of [1-4])?(?: run so far)?\)"
)
FINAL_WORDS_RE = re.compile(r"\bfinal report\b", re.I)
FINAL_REPORT_OUTCOME_RE = re.compile(
    r"(?im)^\s*[-*]?\s*\**Outcome:?\**:?\s*PASS\.?\s*Candidate(?: commit)?:? `?([0-9a-f]{7,40})`?,?"
    r"\s*(?:and\s+)?evidence(?: commit)?:? `?([0-9a-f]{7,40})`?\b"
)


def first_line(body):
    for line in (body or "").splitlines():
        if line.strip():
            return line.strip().strip("*`").strip()
    return ""


def gate_line(body):
    m = GATE_RE.search(body or "")
    return (m.group(1), m.group(2), m.group(3)) if m else None


def same_sha(a, b):
    """Two commit ids name the same commit when one is a prefix of the other (7+ hex)."""
    a, b = (a or "").lower(), (b or "").lower()
    return len(a) >= 7 and len(b) >= 7 and (a.startswith(b) or b.startswith(a))


def is_final_report(m, lead, gate_pass):
    """Accept only the lead's PASS report for the preceding gate result.

    The report must come from the lead after the gate-backed VERIFY PASS, say it is a final
    report, and name the same stage, candidate and evidence commits as that PASS, either in a
    copied GATE PASS line or in an Outcome line. Short and full commit ids both match, so a
    planner that copies the ids in another length is not missed."""
    if not gate_pass or m.get("message_type") != "text" or m.get("sender_name") != lead:
        return False
    body = m.get("content", "") or ""
    expected_gate, passed_at = gate_pass
    try:
        report_at = when(m)
    except (KeyError, TypeError, ValueError):
        return False
    if report_at <= passed_at or not FINAL_WORDS_RE.search(body):
        return False
    heading = FINAL_REPORT_STAGE_RE.search(body)
    if heading and heading.group(1) != str(expected_gate[0]):
        return False
    gstage, gcand, gref = expected_gate
    outcome = FINAL_REPORT_OUTCOME_RE.search(body)
    if outcome and not (same_sha(outcome.group(1), gcand) and same_sha(outcome.group(2), gref)):
        return False
    gate_match = False
    for found in GATE_RE.finditer(body):
        if str(found.group(1)) != str(gstage):
            return False
        if same_sha(found.group(2), gcand) and same_sha(found.group(3), gref):
            gate_match = True
        else:
            return False
    return gate_match or bool(outcome)


def run_gate(repo, stage, cand, ref, timeout=300):
    gate = os.path.join(repo, "factory", "gate.py")
    if not os.path.exists(gate):
        gate = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gate.py")
    try:
        p = subprocess.run([sys.executable, gate, str(stage), cand, ref], cwd=repo,
                           capture_output=True, text=True, timeout=timeout)
    except Exception as e:
        return False, f"gate re-check could not run: {e.__class__.__name__}"
    last = (p.stdout.strip().splitlines() or [""])[-1]
    return p.returncode == 0 and last.startswith("GATE PASS"), last


def classify(m, lead, repo=None, stage=None):
    """Return ('pass', detail), ('blocked', detail), ('rejected', why) or (None, '')."""
    if m.get("message_type") != "text":
        return None, ""
    body = m.get("content", "") or ""
    sender = m.get("sender_name")
    if sender == "verifier" and "VERIFY PASS" in body:
        if not FIRST_LINE_RE.match(first_line(body)):
            return "rejected", "VERIFY PASS is not the whole first line"
        g = gate_line(body)
        if not g:
            return "rejected", "no GATE PASS line from factory/gate.sh in the verdict"
        gstage, cand, ref = g
        if stage is not None and str(gstage) != str(stage):
            return "rejected", f"GATE PASS is for stage {gstage}, not {stage}"
        if repo:
            good, last = run_gate(repo, gstage, cand, ref)
            if not good:
                return "rejected", f"gate re-check failed: {last}"
            return "pass", f"candidate {cand[:8]}, evidence {ref[:8]}, gate re-checked"
        return "pass", f"candidate {cand[:8]}, evidence {ref[:8]}"
    if sender == lead and "recorded as blocked" in body.lower():
        return "blocked", "the lead recorded the stage as blocked"
    return None, ""


def seat_of(path, head_lines=60):
    """The seat a session log belongs to, or "" when it is not a seat's session.

    A seat's mandate is loaded at the start of its session, so the first line that carries a
    mandate sign carries exactly one, near the top. An operator session that only reads the
    mandates (several signs on one line, or far down the log) is not counted as a seat."""
    try:
        with open(path, errors="replace") as f:
            for i, line in enumerate(f):
                if i >= head_lines:
                    break
                hits = [name for name, s in SIGNS.items() if s in line]
                if hits:
                    return hits[0] if len(hits) == 1 else ""
    except OSError:
        pass
    return ""


def seat_states(since, now=None, homes=None, active=180, cache=None):
    """Seat -> (state, last ISO time). state is working, idle or limit."""
    now = now or datetime.now(timezone.utc)
    cache = {} if cache is None else cache
    homes = homes if homes is not None else [h for h in pathlib.Path.home().glob(".claude*") if h.is_dir()]
    best = {}
    for home in homes:
        for path in pathlib.Path(home).glob("projects/*/*.jsonl"):
            try:
                st = path.stat()
            except OSError:
                continue
            mtime = datetime.fromtimestamp(st.st_mtime, timezone.utc)
            if mtime < since:
                continue
            seat = cache.get(str(path))
            if seat is None:
                seat = seat_of(path)
                cache[str(path)] = seat
            if not seat:
                continue
            try:
                with open(path, "rb") as f:
                    f.seek(max(0, st.st_size - 65536))
                    tail = f.read().decode("utf-8", "replace").splitlines()
            except OSError:
                continue
            last_ts, last_assistant = None, ""
            for line in tail:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                ts = r.get("timestamp")
                if ts:
                    last_ts = ts
                if r.get("type") == "assistant":
                    msg = r.get("message") or {}
                    parts = msg.get("content") or []
                    if isinstance(parts, list):
                        text = " ".join(p.get("text", "") for p in parts if isinstance(p, dict))
                    else:
                        text = str(parts)
                    last_assistant = text + " " + str(r.get("error", "") or "")
            try:
                seen_at = datetime.fromisoformat(last_ts.replace("Z", "+00:00")) if last_ts else mtime
            except ValueError:
                seen_at = mtime
            if LIMIT_RE.search(last_assistant):
                state = "limit"
            elif (now - seen_at).total_seconds() <= active:
                state = "working"
            else:
                state = "idle"
            prev = best.get(seat)
            if prev is None or seen_at > prev[1]:
                best[seat] = (state, seen_at)
    return {k: (v[0], v[1].isoformat(timespec="seconds")) for k, v in best.items()}


def room_state(states):
    vals = [s for s, _ in states.values()]
    if any(v == "working" for v in vals):
        return "running"
    if any(v == "limit" for v in vals):
        return "stopped on the usage limit"
    return "idle" if vals else "unknown (no seat session logs found)"


def silence_ends_watch(recent_states):
    return room_state(recent_states) != "running"


def band(*args, timeout=90):
    try:
        return subprocess.run(["band", *args], capture_output=True, text=True, timeout=timeout).stdout
    except Exception as e:  # timeout or missing binary: report, keep going
        return f"(band {' '.join(args[:2])} failed: {e.__class__.__name__})"


def newest(room):
    try:
        return json.loads(band("room", "messages", room, "--json")).get("messages", [])
    except Exception:
        return []


def when(m):
    return datetime.fromisoformat(m["inserted_at"].replace("Z", "+00:00"))


def usage_block():
    out = band("usage", "blocks", timeout=120).splitlines()
    for i, line in enumerate(out):
        if "ACTIVE" in line:
            return " | ".join(s.strip() for s in out[i:i + 3])
    return "no active block"


def closed_text(closed, detail):
    if closed == "pass":
        return "yes, VERIFY PASS backed by GATE PASS, " + detail
    if closed == "blocked":
        return "blocked, " + detail
    return "no"


def main(argv):
    room, log, status = argv[0], argv[1], argv[2]
    lead = argv[3] if len(argv) > 3 else "planner"
    owner_id = argv[4] if len(argv) > 4 else ""
    poll = int(os.environ.get("WATCH_POLL", 15))  # seven busy seats can post 50+ room events a minute
    status_every = int(os.environ.get("WATCH_STATUS_EVERY", 300))
    silent = int(os.environ.get("WATCH_SILENT", 18000))
    limit = int(os.environ.get("WATCH_LIMIT", 23400))
    stall = int(os.environ.get("WATCH_STALL", 600))
    active = int(os.environ.get("WATCH_ACTIVE", 180))
    repo = os.environ.get("WATCH_REPO") or None
    stage = os.environ.get("WATCH_STAGE") or None
    once = os.environ.get("WATCH_ONCE") == "1"
    since_env = os.environ.get("WATCH_SINCE")
    since = (datetime.fromisoformat(since_env.replace("Z", "+00:00")) if since_env
             else datetime.now(timezone.utc) - timedelta(minutes=15))

    seen, last, final = set(), None, None
    closed, closed_detail, rejected, gate_pass = None, "", [], None
    cache = {}
    history = []
    if os.path.exists(log):
        for line in open(log):
            m = json.loads(line)
            seen.add(m["id"])
            last = m
            history.append(m)

    def process(m):
        nonlocal closed, closed_detail, final, gate_pass
        kind, detail = classify(m, lead, repo, stage)
        # A gate-backed PASS closes the stage even after a message that used the words
        # "recorded as blocked" (a planner can say that of one task); a blocked note never
        # replaces a PASS. The latest PASS wins, so a re-verified newer candidate is the one
        # the final report must name.
        if kind == "pass":
            closed, closed_detail = kind, detail
            gate_pass = (gate_line(m.get("content", "")), when(m))
        elif kind == "blocked" and not closed:
            closed, closed_detail = kind, detail
        elif kind == "rejected":
            rejected.append(f"{m['inserted_at']}: {detail}")
        if is_final_report(m, lead, gate_pass):
            final = m

    # Rebuild the watcher's decision from its append-only local log after a restart.
    # An earlier stage's messages in the same room cannot close this stage: its verdicts name
    # another stage and are rejected, and a blocked note from it is replaced by this stage's PASS.
    for m in sorted(history, key=when):
        process(m)
    start = time.time()
    next_status = 0.0
    reason = ""
    while True:
        for m in sorted(newest(room), key=when):
            if m["id"] in seen:
                continue
            seen.add(m["id"])
            with open(log, "a") as f:
                f.write(json.dumps(m) + "\n")
            last = m
            process(m)
        now = datetime.now(timezone.utc)
        quiet = (now - when(last)).total_seconds() if last else 0
        if final:
            reason = f"final report from {lead} at {final['inserted_at']}"
        elif last and quiet > silent and silence_ends_watch(
                seat_states(since, now, active=silent, cache=cache)):
            reason = f"silent for {int(quiet // 60)} min with no seat session activity"
        elif time.time() - start > limit:
            reason = f"time limit {limit // 3600} h"
        if reason or once or time.time() >= next_status:
            states = seat_states(since, now, active=active, cache=cache)
            lines = [
                f"updated: {now.isoformat(timespec='seconds')}",
                f"room: {room}",
                f"messages logged: {len(seen)}",
                f"last message: {last['inserted_at'] if last else '-'} from {last.get('sender_name') if last else '-'} ({last.get('message_type') if last else '-'})",
                f"stage closed: {closed_text(closed, closed_detail)}",
                f"final report in: {'yes, ' + final['inserted_at'] if final else 'no'}",
                f"room state: {room_state(states)}",
            ]
            for seat in sorted(states):
                lines.append(f"seat {seat}: {states[seat][0]} (last activity {states[seat][1]})")
            if rejected:
                lines.append(f"verdicts not accepted: {len(rejected)}; latest {rejected[-1]}")
            lines.append(f"usage block: {usage_block()}")
            if last and not final and quiet > stall:
                lines.insert(0, f"STALL: no room message for {int(quiet // 60)} min, last from {last.get('sender_name')}; room state {room_state(states)}")
            if reason:
                lines.append(f"watcher stopped: {reason}")
            tmp = status + ".tmp"
            with open(tmp, "w") as f:
                f.write("\n".join(lines) + "\n")
            os.replace(tmp, status)
            next_status = time.time() + status_every
        if reason or once:
            break
        time.sleep(poll)


if __name__ == "__main__":
    main(sys.argv[1:])
