#!/usr/bin/env python3
"""Print what each seat of a room is doing right now, from the Claude Code session logs.

Usage: python3 factory/seat_state.py [--since ISO-TIME] [--active SECONDS]

One line per seat: working, idle or limit (its last turn ended on the usage limit),
then a last line "room state: running | stopped on the usage limit | idle | unknown".
Exit 0 when no seat is working, 3 when at least one seat is working.
Read only. Standard library only.
"""
import argparse
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from watch_room import room_state, seat_states  # noqa: E402


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default=None)
    ap.add_argument("--active", type=int, default=180)
    a = ap.parse_args(argv)
    since = (datetime.fromisoformat(a.since.replace("Z", "+00:00")) if a.since
             else datetime.now(timezone.utc) - timedelta(hours=5))
    states = seat_states(since, active=a.active)
    for seat in sorted(states):
        print(f"seat {seat}: {states[seat][0]} (last activity {states[seat][1]})")
    state = room_state(states)
    print(f"room state: {state}")
    return 3 if state == "running" else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
