#!/bin/bash
# Dispatch a judged stage 2–4 into the same room after the previous stage is final.
#
# Usage: factory/dispatch_next_stage.sh <workspace> <stage> <room-name>
#   workspace   absolute path holding starfield-buildathon-2026/ and band-work/
#   stage       next stage number, 2 through 4
#   room-name   the room name passed to run_stage.sh for stage 1
# Optional environment:
#   RESULT_NAME     result repository folder under <workspace>/band-work (default: result)
#   TRACK           challenge track (default: exposure)
#   LEAD            lead seat (default: planner)
#   FRESH_LEFT_PCT  minimum percent of the active five-hour usage block remaining (default: 95)
#   FIVE_HOUR_LEFT_PCT current percent remaining on Claude's plan usage page; required
#   WEEKLY_LEFT_PCT current percent remaining on Claude's weekly usage page; required
#   PRACTICE_WEEKLY_COSTS_FILE optional path to measured weekly costs per practice stage
#   ALLOW_WEEKLY_LIMIT_RISK=<RESULT_NAME> approved exception (judged-20261220 or judged-20261221) to the weekly cost comparison, fixed to that result and room
#   CONFIRM_STAGE_USAGE=yes  explicitly approve provider usage for this stage
#   FRESH_STAGE_SESSIONS=1  reset every seat's provider conversation and send a compact handoff
#                    (unset: follow the run record's fresh_stage_sessions value)
#   WATCH_LOG, WATCH_STATUS  override the local watcher paths
#
# Sends no reminder or recovery note. The stage dispatch is the only human room
# message; the previous final report must be in the room before this command can run.
# Status remains local. This script never pushes to a remote.
set -euo pipefail

[ $# -eq 3 ] || { sed -n '1,16p' "$0"; exit 64; }
WS=$(cd "$1" && pwd); N=$2; ROOM=$3
STARTER=$(cd "$(dirname "$0")/.." && pwd)
RESULT_NAME=${RESULT_NAME:-result}
TRACK=${TRACK:-exposure}
LEAD=${LEAD:-planner}
FRESH_LEFT_PCT=${FRESH_LEFT_PCT:-95}
PRACTICE_WEEKLY_COSTS_FILE=${PRACTICE_WEEKLY_COSTS_FILE:-$STARTER/factory/practice_weekly_costs.json}
WEEKLY_STAGE_COST_PCT=""
W=$WS/band-work
RESULT=$W/$RESULT_NAME
RUNS=$W/runs/$ROOM
DT=$RUNS/dispatch.txt
WATCH_LOG=${WATCH_LOG:-}
WATCH_STATUS=${WATCH_STATUS:-}
FRESH_STAGE_SESSIONS=${FRESH_STAGE_SESSIONS:-}
say() { printf '[dispatch_next_stage] %s\n' "$*"; }

case "$FRESH_STAGE_SESSIONS" in ''|0|1) ;; *) say "FRESH_STAGE_SESSIONS must be 0 or 1"; exit 64 ;; esac

case "$N" in 2|3|4) ;; *) say "stage must be 2, 3 or 4"; exit 64 ;; esac
export PRACTICE_WEEKLY_COSTS_FILE
python3 "$STARTER/factory/weekly_usage_guard.py" "$N" "$RESULT_NAME" "$ROOM" || exit $?
if [ -n "${ALLOW_WEEKLY_LIMIT_RISK:-}" ]; then
  WEEKLY_STAGE_COST_PCT=unknown
else
  WEEKLY_STAGE_COST_PCT=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["stages"][sys.argv[2]]["max_delta_pct"])' "$PRACTICE_WEEKLY_COSTS_FILE" "$N")
fi
case "$FRESH_LEFT_PCT" in ''|*[!0-9]*) say "FRESH_LEFT_PCT must be an integer"; exit 64 ;; esac
[ "$FRESH_LEFT_PCT" -ge 95 ] || { say "a judged stage requires at least 95% of its five-hour window; FRESH_LEFT_PCT cannot lower that threshold"; exit 64; }
[ "$FRESH_LEFT_PCT" -le 100 ] || { say "FRESH_LEFT_PCT must be at most 100"; exit 64; }
[ -f "$DT" ] || { say "no initial run record at $DT; nothing was sent"; exit 1; }
field() { sed -n "s/^$1=//p" "$DT" | head -1; }
RECORDED_ROOM=$(field room)
ROOM_ID=$(field room_id)
LAST_STAGE=$(field stage)
JUDGED=$(field judged)
RECORDED_RESULT=$(field result)
RECORDED_WATCH_STATUS=$(field watch_status)
RECORDED_WATCH_LOG=$(field watch_log)
# Unset FRESH_STAGE_SESSIONS follows the run record, so a run started with fresh sessions keeps
# them for every stage even when the variable is left out of a later command.
if [ -z "$FRESH_STAGE_SESSIONS" ]; then
  FRESH_STAGE_SESSIONS=$(field fresh_stage_sessions)
  case "$FRESH_STAGE_SESSIONS" in 0|1) ;; *) FRESH_STAGE_SESSIONS=0 ;; esac
  say "FRESH_STAGE_SESSIONS=$FRESH_STAGE_SESSIONS from the run record"
fi
[ -n "$WATCH_STATUS" ] || WATCH_STATUS=${RECORDED_WATCH_STATUS:-$W/$ROOM-status.txt}
[ -n "$WATCH_LOG" ] || WATCH_LOG=${RECORDED_WATCH_LOG:-$W/$ROOM-messages.jsonl}
[ "$RECORDED_ROOM" = "$ROOM" ] || { say "run record names room '$RECORDED_ROOM', not '$ROOM'; nothing was sent"; exit 1; }
[ "$JUDGED" = 1 ] || { say "this command is for the submitted judged run; the initial dispatch is not marked judged=1; nothing was sent"; exit 1; }
[ "$LAST_STAGE" = "$((N - 1))" ] || { say "run record is at stage ${LAST_STAGE:-unknown}; stage $N must follow stage $((N - 1)); nothing was sent"; exit 1; }
[ -n "$ROOM_ID" ] || { say "run record has no room id; nothing was sent"; exit 1; }
[ -z "$RECORDED_WATCH_STATUS" ] || [ "$WATCH_STATUS" = "$RECORDED_WATCH_STATUS" ] || { say "watch status path differs from the initial run; preserve the same run state; nothing was sent"; exit 1; }
[ -z "$RECORDED_WATCH_LOG" ] || [ "$WATCH_LOG" = "$RECORDED_WATCH_LOG" ] || { say "watch log path differs from the initial run; preserve the same run state; nothing was sent"; exit 1; }
[ "$RECORDED_RESULT" = "$RESULT" ] || { say "run uses '$RECORDED_RESULT', not '$RESULT'; preserve the same result repository; nothing was sent"; exit 1; }
[ -d "$RESULT/.git" ] || { say "result repository is missing at $RESULT; nothing was sent"; exit 1; }
[ -f "$RESULT/stage-$((N - 1))/Dockerfile" ] || { say "stage $((N - 1)) is missing from the shared result repository; nothing was sent"; exit 1; }
[ -d "$WS/starfield-buildathon-2026" ] || { say "challenge checkout is missing; nothing was sent"; exit 1; }
[ -f "$WS/starfield-buildathon-2026/challenges/$TRACK/spec/stage-$N.md" ] || { say "stage $N spec is missing; nothing was sent"; exit 1; }

MARKER=$RUNS/stage-$N-dispatch.txt
[ ! -e "$MARKER" ] || { say "stage $N already has a dispatch marker; do not send it again; nothing was sent"; exit 3; }
[ -f "$WATCH_STATUS" ] || { say "no local watcher status at $WATCH_STATUS; the prior stage is not confirmed closed; nothing was sent"; exit 1; }
grep -Fxq "room: $ROOM_ID" "$WATCH_STATUS" \
  || { say "watcher status is for a different room; nothing was sent"; exit 1; }
grep -q '^stage closed: yes, VERIFY PASS backed by GATE PASS,' "$WATCH_STATUS" \
  || { say "the prior stage has no gate-backed VERIFY PASS in the watcher status; nothing was sent"; exit 1; }
grep -q '^final report in: yes, ' "$WATCH_STATUS" \
  || { say "the planner's final report is not in the watcher status; nothing was sent"; exit 1; }
grep -q "^watcher stopped: final report from $LEAD at " "$WATCH_STATUS" \
  || { say "the watcher did not stop on the planner's final report; inspect the room; nothing was sent"; exit 1; }

if [ "${CONFIRM_STAGE_USAGE:-}" != yes ]; then
  say "the seven-seat stage consumes provider usage. After approving that cost, rerun with CONFIRM_STAGE_USAGE=yes. Nothing was sent."
  exit 2
fi

# Keep the user's fresh five-hour-window constraint while reusing the same room.
case "${FIVE_HOUR_LEFT_PCT:-}" in ''|*[!0-9]*) say "set FIVE_HOUR_LEFT_PCT from the current Claude plan page (remaining %, 0–100); nothing was sent"; exit 2 ;; esac
[ "$FIVE_HOUR_LEFT_PCT" -le 100 ] || { say "FIVE_HOUR_LEFT_PCT must be at most 100; nothing was sent"; exit 64; }
LEFT_PCT=$FIVE_HOUR_LEFT_PCT
if [ "$LEFT_PCT" -lt "$FRESH_LEFT_PCT" ]; then
  say "Claude plan page reports ${LEFT_PCT}% of the five-hour limit left, below the fresh-window threshold ${FRESH_LEFT_PCT}%. Wait for reset; nothing was sent."
  exit 2
else
  say "Claude plan page reports ${LEFT_PCT}% of the five-hour limit left"
fi

OWNER_LINE=$(band whoami)
OWNER=$(printf '%s' "$OWNER_LINE" | grep -o '@[A-Za-z0-9_.-]*' | head -1 | tr -d @)
OWNER_ID=${OWNER_LINE##* }
LEAD_ID=$(band room participants "$ROOM_ID" | sed -n "s|^$OWNER/$LEAD .*id=\([0-9a-f-]*\)).*|\1|p")
[ -n "$LEAD_ID" ] || { say "lead $LEAD was not found in the existing room; nothing was sent"; exit 1; }

mkdir -p "$RUNS"
MENTIONS=()
if [ "$FRESH_STAGE_SESSIONS" = 1 ]; then
  SEATS=()
  for M in "$RESULT"/mandates/*.md; do SEATS+=("$(basename "$M" .md)"); done
  [ "${#SEATS[@]}" -gt 0 ] || { say "no seat mandates in $RESULT/mandates; nothing was sent"; exit 1; }
  SEAT_CSV=$(IFS=,; printf '%s' "${SEATS[*]}")
  python3 "$STARTER/factory/fresh_stage.py" "$N" "$WS" "$RESULT" "$TRACK" "$ROOM" "$ROOM_ID" "$WATCH_LOG" \
    "$OWNER" "$SEAT_CSV" "$RUNS/stage-$N-dispatch.md" "$RUNS/stage-$N-mentions.txt" --reset-sessions || exit $?
  MSG=$(cat "$RUNS/stage-$N-dispatch.md")
  while IFS= read -r PARTICIPANT_ID; do
    [ -n "$PARTICIPANT_ID" ] && MENTIONS+=(--mention "$PARTICIPANT_ID")
  done < "$RUNS/stage-$N-mentions.txt"
  MENTION_COUNT=$((${#MENTIONS[@]} / 2))
  [ "$MENTION_COUNT" -eq "${#SEATS[@]}" ] || { say "fresh-stage handoff did not resolve every seat mention; nothing was sent"; exit 1; }
else
  MSG=$(awk 'f; /^---$/{f=1}' "$STARTER/docs/DISPATCH.md" | sed \
    -e "s|<WORKSPACE>/band-work/result|$RESULT|g" \
    -e "s|<WORKSPACE>/band-work/runs/stage-N-round-R|$W/runs/$ROOM/stage-$N-round-R|g" \
    -e "s|<WORKSPACE>|$WS|g" -e "s|track exposure|track $TRACK|g" -e "s|Track: exposure|Track: $TRACK|g" \
    -e "s|challenges/exposure/|challenges/$TRACK/|g" \
    -e "s|stage-(N-1)|stage-$((N - 1))|g" -e "s|stage N|stage $N|g" -e "s|stage-N|stage-$N|g" \
    -e "s|world_N|world_$N|g" -e "s|--stage N|--stage $N|g")
  printf '%s\n' "$MSG" > "$RUNS/stage-$N-dispatch.md"
  MENTIONS=(--mention "$LEAD_ID")
fi
# Mark before sending. A nonzero send result can still mean Band accepted the message;
# this marker prevents a duplicate human dispatch while the room is inspected.
printf 'room=%s\nroom_id=%s\nstage=%s\ndispatched=sending at %s\n' \
  "$ROOM" "$ROOM_ID" "$N" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$MARKER"
SEND_RC=0
band room send "$ROOM_ID" "$MSG" "${MENTIONS[@]}" >/dev/null || SEND_RC=$?
DISPATCHED=$(date -u +%Y-%m-%dT%H:%M:%SZ)
printf 'room=%s\nroom_id=%s\ndispatched=%s\nusage_left_pct=%s\nweekly_left_pct=%s\nweekly_practice_cost_pct=%s\nweekly_risk_override=%s\njudged=1\nresult=%s\nstage=%s\nfresh_stage_sessions=%s\nwatch_status=%s\nwatch_log=%s\nsend_exit=%s\n' \
  "$ROOM" "$ROOM_ID" "$DISPATCHED" "$LEFT_PCT" "$WEEKLY_LEFT_PCT" "$WEEKLY_STAGE_COST_PCT" "${ALLOW_WEEKLY_LIMIT_RISK:-none}" "$RESULT" "$N" "$FRESH_STAGE_SESSIONS" "$WATCH_STATUS" "$WATCH_LOG" "$SEND_RC" > "$MARKER"
printf 'room=%s\nroom_id=%s\ndispatched=%s\nusage_left_pct=%s\nweekly_left_pct=%s\nweekly_practice_cost_pct=%s\nweekly_risk_override=%s\njudged=1\nresult=%s\nstage=%s\nfresh_stage_sessions=%s\nwatch_status=%s\nwatch_log=%s\nsend_exit=%s\n' \
  "$ROOM" "$ROOM_ID" "$DISPATCHED" "$LEFT_PCT" "$WEEKLY_LEFT_PCT" "$WEEKLY_STAGE_COST_PCT" "${ALLOW_WEEKLY_LIMIT_RISK:-none}" "$RESULT" "$N" "$FRESH_STAGE_SESSIONS" "$WATCH_STATUS" "$WATCH_LOG" "$SEND_RC" > "$DT"
[ "$SEND_RC" -eq 0 ] || say "warning: Band returned $SEND_RC; the dispatch may still be posted. Inspect the room and do not resend."
say "dispatched stage $N to @$LEAD in existing room $ROOM_ID at $DISPATCHED"

# Continue the local read-only watcher in the same room; prior messages are already
# in the shared log and are not reclassified for this stage.
SINCE=$(date -u -v-5M +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || date -u -d '-5 min' +%Y-%m-%dT%H:%M:%SZ)
nohup env WATCH_REPO="$RESULT" WATCH_STAGE="$N" WATCH_SINCE="$SINCE" \
  python3 "$STARTER/factory/watch_room.py" "$ROOM_ID" "$WATCH_LOG" "$WATCH_STATUS" "$LEAD" "$OWNER_ID" \
  > "$RUNS/stage-$N-watcher.log" 2>&1 &
WPID=$!
say "watcher pid $WPID -> $WATCH_STATUS"
say "status stays local; no remote push was started"
