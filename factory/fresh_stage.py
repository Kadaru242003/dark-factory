#!/usr/bin/env python3
"""Build compact per-stage handoffs and reset the room's seven seat sessions.

The opt-in reset is deliberately separate from the watcher and gate. It starts a
new provider conversation for each existing seat session in one room, then the
operator dispatches one compact handoff to those seats.
"""
import argparse
import json
import pathlib
import re
import subprocess
import sys

import watch_room

UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def prior_final_report(log_path, stage):
    """Return the logged planner report for the gate-backed preceding stage."""
    if stage == 1:
        return None
    try:
        with open(log_path, encoding="utf-8") as stream:
            messages = [json.loads(line) for line in stream if line.strip()]
    except (OSError, ValueError) as exc:
        raise ValueError(f"cannot read previous-stage room log {log_path}: {exc}") from exc

    gate_pass = None
    reports = []
    previous_stage = stage - 1
    for message in sorted(messages, key=watch_room.when):
        kind, _ = watch_room.classify(message, "planner", stage=previous_stage)
        if kind == "pass":
            gate_pass = (watch_room.gate_line(message.get("content", "")), watch_room.when(message))
        if watch_room.is_final_report(message, "planner", gate_pass):
            reports.append(message)
    if not reports:
        raise ValueError(f"no gate-backed Planner final report for stage {previous_stage} in {log_path}")
    return reports[-1].get("content", "").strip()


def stage_handoff(stage, workspace, result, track, room, log_path):
    """Return the compact first-turn brief for one stage."""
    previous = prior_final_report(log_path, stage)
    prior_code = f"{result}/stage-{stage - 1}/" if stage > 1 else "(none; create stage-1/)"
    previous_report = previous if previous is not None else "(none; this is stage 1)"
    return f"""@planner Lead stage {stage} of the Exposure factory. The other seats receive this same handoff and wait for your assignments.

Stage brief: implement the current stage from its spec at {workspace}/starfield-buildathon-2026/challenges/{track}/spec/stage-{stage}.md. Earlier-stage specs apply where the current spec says so. Do not open later-stage specs or material. Use {workspace}/starfield-buildathon-2026/challenges/{track}/test/world_{stage}.py, the neighboring test/held.py, and the Exposure score section in docs/participant-guide.md when measuring the service.

Workspace: {workspace}
Challenge checkout: {workspace}/starfield-buildathon-2026
Result repository: {result}
Previous code: {prior_code}
Stage code: {result}/stage-{stage}/
Stage evidence and notes: {result}/evidence/stage-{stage}/notes/
Round output: {workspace}/band-work/runs/{room}/stage-{stage}-round-R

Start: {f'copy stage-{stage - 1}/ to stage-{stage}/ and build there' if stage > 1 else 'create stage-1/ and build there'}. Keep the stage directory complete with its Dockerfile and RUN.md. From the challenge checkout, verify with: .venv/bin/python -m harness run --track {track} --repo {result} --stage {stage} --out {workspace}/band-work/runs/{room}/stage-{stage}-round-R --mode isolated. Record evidence under evidence/stage-{stage}/.

Previous stage's final report (authoritative):
{previous_report}

Planner coordinates the seats. Finish only after @verifier posts the stage {stage} VERIFY PASS with its GATE PASS line, or records the stage as blocked; then post the final report in one message, first line exactly "Final report (stage {stage} of 4)", then "- Outcome: PASS. Candidate <full candidate hash>, evidence <full evidence hash>." and "- Gate: <the GATE PASS line copied exactly from the verdict>".

Verifier: run verify.sh as HARNESS_DIR={workspace}/starfield-buildathon-2026 HARNESS_TRACK={track} factory/verify.sh {stage} <candidate>, so the organiser harness runs and the gate can pass. Tester: set VERIFY_OUT to a folder outside the repository for your own runs.

Every seat: a command that can take more than 5 minutes runs in the foreground with its time limit set explicitly (up to 3600000 ms); never background a job whose result you need, and never end a turn on a promise to report later."""


def _json_records(stdout):
    """Accept Band's documented JSON array or a named sessions array."""
    try:
        data = json.loads(stdout)
    except ValueError as exc:
        raise ValueError("band sessions --json did not return JSON") from exc
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("sessions", "items"):
            if isinstance(data.get(key), list):
                return data[key]
        if any(key in data for key in ("room_id", "chat_id", "runtime_session_id")):
            return [data]
    raise ValueError("band sessions --json did not contain session records")


def _room_id(record):
    for key in ("room_id", "roomId", "chat_id", "chatId", "room"):
        value = record.get(key)
        if isinstance(value, str):
            return value
        if isinstance(value, dict) and isinstance(value.get("id"), str):
            return value["id"]
    return None


def _runtime_id(record):
    for key in ("runtime_session_id", "runtimeSessionId", "runtime_session", "session_id", "id"):
        value = record.get(key)
        if isinstance(value, str) and UUID_RE.fullmatch(value):
            return value
        if isinstance(value, dict) and isinstance(value.get("id"), str) and UUID_RE.fullmatch(value["id"]):
            return value["id"]
    return None


def _band(args):
    try:
        result = subprocess.run(["band", *args], capture_output=True, text=True, timeout=90)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError(f"band {' '.join(args[:2])} failed: {exc}") from exc
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip() or f"exit {result.returncode}"
        raise ValueError(f"band {' '.join(args[:2])} failed: {detail}")
    return result.stdout


def room_participant_ids(owner, room_id, seats):
    output = _band(["room", "participants", room_id])
    ids = {}
    for line in output.splitlines():
        match = re.match(r"^([^\s]+)\s+.*\bid=([0-9a-fA-F-]{36})\)", line)
        if not match:
            continue
        ids[match.group(1)] = match.group(2)
    missing = [seat for seat in seats if f"{owner}/{seat}" not in ids]
    if missing:
        raise ValueError("room is missing seat participants: " + ", ".join(missing))
    selected = [ids[f"{owner}/{seat}"] for seat in seats]
    if len(set(selected)) != len(selected):
        raise ValueError("room returned duplicate participant IDs for seats")
    return selected


def reset_room_sessions(owner, room_id, seats):
    """Preflight all exact room-session IDs, then start a new provider chat for each."""
    participants = room_participant_ids(owner, room_id, seats)
    runtime_sessions = []
    for seat in seats:
        peer = f"{owner}/{seat}"
        output = _band(["sessions", "--json", "--as", peer])
        try:
            records = _json_records(output)
        except ValueError as exc:
            raise ValueError(f"could not identify {seat}'s room session: {exc}") from exc
        matches = [record for record in records if isinstance(record, dict) and _room_id(record) == room_id]
        ids = [_runtime_id(record) for record in matches]
        ids = [value for value in ids if value]
        if len(ids) != 1:
            raise ValueError(f"expected one runtime session for {seat} in room {room_id}; found {len(ids)}")
        runtime_sessions.append((peer, ids[0]))
    if len({runtime_id for _, runtime_id in runtime_sessions}) != len(runtime_sessions):
        raise ValueError("Band returned a runtime session shared by multiple seats")

    for peer, runtime_id in runtime_sessions:
        try:
            _band(["runtime", "new-conversation", "--as", peer, "--runtime-session", runtime_id,
                   "--confirm-new-conversation"])
        except ValueError as exc:
            raise ValueError(f"fresh-session reset stopped at {peer}; no stage dispatch was sent: {exc}") from exc
    return participants


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=int, choices=range(1, 5))
    parser.add_argument("workspace")
    parser.add_argument("result")
    parser.add_argument("track")
    parser.add_argument("room")
    parser.add_argument("room_id")
    parser.add_argument("watch_log")
    parser.add_argument("owner")
    parser.add_argument("seats", help="comma-separated seat handles")
    parser.add_argument("output")
    parser.add_argument("mentions_output")
    parser.add_argument("--reset-sessions", action="store_true")
    args = parser.parse_args(argv)
    seats = [seat for seat in args.seats.split(",") if seat]
    if not seats or len(seats) != len(set(seats)):
        parser.error("seat handles must be non-empty and unique")
    try:
        message = stage_handoff(args.stage, args.workspace, args.result, args.track, args.room, args.watch_log)
        if args.reset_sessions:
            participant_ids = reset_room_sessions(args.owner, args.room_id, seats)
        else:
            participant_ids = room_participant_ids(args.owner, args.room_id, seats)
    except ValueError as exc:
        print(f"[fresh_stage] {exc}", file=sys.stderr)
        return 1
    pathlib.Path(args.output).write_text(message + "\n", encoding="utf-8")
    pathlib.Path(args.mentions_output).write_text("\n".join(participant_ids) + "\n", encoding="utf-8")
    print(f"[fresh_stage] prepared compact stage {args.stage} handoff for {len(seats)} seats")
    if args.reset_sessions:
        print(f"[fresh_stage] started fresh provider conversations for all {len(seats)} room seats")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
