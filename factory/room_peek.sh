#!/bin/bash
# Show where a room stands, and restart its local read-only watcher if it stopped.
# Usage: factory/room_peek.sh <room-id> <room-name> <result-name> [lead] [owner-id] [stage]
# Optional environment: WS, the workspace holding band-work/ (default: $HOME/sf-dev).
# Posts nothing in the room.
ROOM=$1; RUN=$2; RESULT_NAME=$3; LEAD=${4:-planner}; OWNER_ID=${5:-}; N=${6:-}
S=$(cd "$(dirname "$0")/.." && pwd); WS=${WS:-$HOME/sf-dev}; W=$WS/band-work; RUNS=$W/runs/$RUN
LOG=$W/$RUN-messages.jsonl; STATUS=$W/$RUN-status.txt
if [ ! -e "$LOG" ]; then   # files from runs named before run_stage.sh used the room name
  P=${RUN#exposure-}; P=$(printf '%s' "$P" | tr -d -)
  [ -e "$W/$P-messages.jsonl" ] && { LOG=$W/$P-messages.jsonl; STATUS=$W/$P-status.txt; }
fi
[ -z "$N" ] && N=$(sed -n 's/^stage=//p' "$RUNS/dispatch.txt" 2>/dev/null | head -1)
SINCE=$(sed -n 's/^dispatched=\(sending at \)\{0,1\}\([0-9TZ:-]*\).*/\2/p' "$RUNS/dispatch.txt" 2>/dev/null | head -1)
echo "== usage"; band usage blocks 2>&1 | tail -4
echo "== seats"; python3 "$S/factory/seat_state.py" ${SINCE:+--since "$SINCE"}
echo "== last room messages"
band room messages "$ROOM" --json 2>/dev/null | python3 -c '
import sys, json
ms = sorted(json.load(sys.stdin).get("messages", []), key=lambda m: m["inserted_at"])
for m in ms[-15:]:
    print(m["inserted_at"][11:19], m.get("sender_name"), m.get("message_type"), (m.get("content") or "")[:140].replace("\n", " "))'
echo "== result commits"; git -C "$W/$RESULT_NAME" log --format='%h %an %ad %s' --date=format:%H:%M -5
if ! pgrep -f "watch_room.py $ROOM" >/dev/null; then
  mkdir -p "$RUNS"
  WATCH_REPO="$W/$RESULT_NAME" WATCH_STAGE="$N" WATCH_SINCE="$SINCE" \
    nohup python3 "$S/factory/watch_room.py" "$ROOM" "$LOG" "$STATUS" "$LEAD" "$OWNER_ID" >> "$RUNS/watcher.log" 2>&1 &
  WPID=$!; echo "== local watcher restarted, pid $WPID"
  echo "== status remains local; no remote push was started"
else
  echo "== watcher already running"
fi
