#!/bin/bash
# Practice rooms only: after a usage-limit stop, tell the lead to pick the stage up where the
# room stopped, then show where the room stands and restart the watcher and status push if they stopped.
# Usage: factory/resume_room.sh <room-id> <room-name> <result-name> <stage> [lead] [owner-id]
#   room-name is the name given to run_stage.sh (runs/<room-name>/ holds dispatch.txt).
# Optional environment:
#   WS           workspace holding band-work/ (default: $HOME/sf-dev)
#   RESUME_IDLE  1 sends the note even when no seat stopped on the usage limit (default 0)
#
# It refuses, and posts nothing, when:
#   - the room is the judged room (runs/<room-name>/dispatch.txt says judged=1): any message
#     there is a second human message. Recovery in the judged room needs the operator's own
#     decision; see "Recovery" in FACTORY.md;
#   - any seat is still working (factory/seat_state.py): a note would interrupt real work;
#   - no seat stopped on the usage limit and RESUME_IDLE is not 1: an idle room may be waiting
#     on a scheduled check, and a note is not needed to wake it.
set -eu
ROOM=$1; RUN=$2; RESULT_NAME=$3; N=$4; LEAD=${5:-planner}; OWNER_ID=${6:-}
S=$(cd "$(dirname "$0")/.." && pwd)
WS=${WS:-$HOME/sf-dev}
W=$WS/band-work
DT=$W/runs/$RUN/dispatch.txt
if [ -f "$DT" ] && grep -q '^judged=1' "$DT"; then
  echo "refused: $RUN is the judged room. Posting in it would be a second human message. Nothing was sent."
  exit 3
fi
case "$WS" in *sf-final*) echo "refused: workspace $WS is the judged workspace. Nothing was sent."; exit 3 ;; esac
SINCE=$(sed -n 's/^dispatched=\(sending at \)\{0,1\}\([0-9TZ:-]*\).*/\2/p' "$DT" 2>/dev/null | head -1)
set +e
STATE=$(python3 "$S/factory/seat_state.py" ${SINCE:+--since "$SINCE"})
SRC=$?
set -e
printf '%s\n' "$STATE"
if [ "$SRC" -eq 3 ]; then
  echo "refused: at least one seat is still working; a note now would interrupt it. Nothing was sent."
  exit 4
fi
if ! printf '%s\n' "$STATE" | grep -q ': limit '; then
  if [ "${RESUME_IDLE:-0}" != 1 ]; then
    echo "refused: no seat stopped on the usage limit. The room may be waiting on a scheduled check; look at it with factory/room_peek.sh. Set RESUME_IDLE=1 to send anyway. Nothing was sent."
    exit 5
  fi
fi
OWNER=$(band whoami | grep -o '@[A-Za-z0-9_.-]*' | head -1 | tr -d @)
LEAD_ID=$(band room participants "$ROOM" | sed -n "s|^$OWNER/$LEAD .*id=\([0-9a-f-]*\)).*|\1|p")
[ -n "$LEAD_ID" ] || { echo "lead $LEAD not found in room"; exit 1; }
if [ ! -d "$W/$RESULT_NAME/evidence/stage-$N/notes" ] && [ -f "$W/runs/$RUN/dispatch.md" ]; then
  # The stage never got going (the first turn hit the limit): send the original dispatch again.
  MSG="The usage window has reset; the first turn of this stage failed on the limit, so here is the dispatch again.
$(cat "$W/runs/$RUN/dispatch.md")"
else
MSG="The usage window has reset. Pick stage $N up where the room stopped: read evidence/stage-$N/notes/ and the last messages in this room, hand each unfinished piece of work back to its seat with the whole task, and carry on to VERIFY PASS and the final report."
fi
band room send "$ROOM" "$MSG" --mention "$LEAD_ID" >/dev/null
echo "== sent resume note to @$LEAD at $(date -u +%H:%MZ)"
WS="$WS" "$S/factory/room_peek.sh" "$ROOM" "$RUN" "$RESULT_NAME" "$LEAD" "$OWNER_ID" "$N"
