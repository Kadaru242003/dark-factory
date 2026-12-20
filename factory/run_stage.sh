#!/bin/bash
# Create the initial room and dispatch stage 1. Judged stages 2–4 use the same room
# and result repository via factory/dispatch_next_stage.sh after each final report.
#
# Usage: factory/run_stage.sh <workspace> <stage> <room-name> <run-name>
#   workspace       absolute path holding starfield-buildathon-2026/ and band-work/
#   stage           stage number N, dispatched only after stage N-1 is final
#   room-name       unique title for this stage's fresh Band room
#   run-name        names this run's seat wrappers folder (band-work/seats/<run-name>)
#
# Optional environment:
#   RESULT_NAME   result repository folder under <workspace>/band-work (default: result)
#   DISPATCH_FILE alternate task file for a practice drill (default: docs/DISPATCH.md)
#   TRACK         challenge track (default: exposure)
#   LEAD          seat that receives the dispatch (default: planner)
#   MIN_LEFT_PCT  refuse to start unless the active 5-hour usage block is fresh (default: 95)
#   FIVE_HOUR_LEFT_PCT current percent remaining on Claude's plan usage page; required for judged stages
#   WEEKLY_LEFT_PCT current percent remaining on Claude's weekly usage page; judged stages require it
#   PRACTICE_WEEKLY_COSTS_FILE optional path to measured weekly costs per practice stage
#   ALLOW_WEEKLY_LIMIT_RISK=<RESULT_NAME> approved exception to the weekly cost comparison (judged-20261220 or judged-20261221, room exposure-<RESULT_NAME>)
#   CONFIRM_STAGE_USAGE=yes  explicitly approve the preflight and seven-seat provider usage
#   FRESH_STAGE_SESSIONS=1  use fresh seat sessions and a compact handoff (stage 1 starts fresh in its new room)
#   WATCH_LOG, WATCH_STATUS  watcher output files (default: <workspace>/band-work/<room-name>-messages.jsonl / -status.txt)
#   WATCH_SILENT, WATCH_LIMIT  watcher stop limits in seconds (default: 1800 and 14400)
#   JUDGED        1 for the judged run, 0 for practice (default: 1 when the workspace path contains sf-final)
#   MAX_ACTIVE_TOKENS  if set, refuse to start when Band's active usage block already shows more tokens than this
#   HF_PLANNER_MODEL   practice-only model pilot; judged runs require the seven configured Claude models.
#
# Safety: a judged run_stage invocation may create only the initial stage-1 room. Stages 2–4 use
# the existing room and require its preceding gate-backed final report. Practice-only tools (factory/prep_pass.sh,
# factory/hf_seat_test.sh) are never copied into the result repository; in a judged run it refuses
# to start if the result repository already holds them.
#
# Steps: usage check; result repository laid out as the participant guide asks (README.md,
# FACTORY.md, mandates/, factory/; the seats add stage-N/); one Claude Code agent per mandates/*.md,
# each with its mandate as live-linked instructions, the model on the mandate's Model: line,
# a wrapper that sets the seat's git author and starts Claude Code with slash commands off;
# a new room with every seat (Band gives each seat a fresh session there) and the account owner; stage N
# dispatch from docs/DISPATCH.md sent to the lead; a background watcher (no model) started with nohup.
# The script writes no secrets. With HF_PLANNER_MODEL set it checks the token file's form, never
# prints or stores the token. It never deletes agents, rooms or files.
# Run it in your own terminal: Band refuses agent, room and template changes that come from a
# coding agent's process ("this change must come from a person").
set -euo pipefail
say() { printf '[run_stage] %s\n' "$*"; }

[ $# -eq 4 ] || { sed -n '2,10p' "$0"; exit 64; }
WS=$(cd "$1" && pwd); N=$2; ROOM=$3; SUF=$4
STARTER=$(cd "$(dirname "$0")/.." && pwd)
DISPATCH_FILE=${DISPATCH_FILE:-$STARTER/docs/DISPATCH.md}
[ -f "$DISPATCH_FILE" ] || { printf '[run_stage] dispatch file not found: %s\n' "$DISPATCH_FILE" >&2; exit 1; }
RESULT_NAME=${RESULT_NAME:-result}
TRACK=${TRACK:-exposure}
LEAD=${LEAD:-planner}
FRESH_STAGE_SESSIONS=${FRESH_STAGE_SESSIONS:-0}
JUDGE_CLAUDE_CONFIG_DIR=${JUDGE_CLAUDE_CONFIG_DIR:-$HOME/.claude-darkfactory-judge}
# Seat command time limits (milliseconds), written into each seat wrapper. Claude Code's own
# 10-minute cap pushed a judged seat to background a 24-seed batch and end its turn (Dec 20).
BASH_DEFAULT_TIMEOUT_MS_SEAT=300000
BASH_MAX_TIMEOUT_MS_SEAT=3600000
MIN_LEFT_PCT=${MIN_LEFT_PCT:-95}
PRACTICE_WEEKLY_COSTS_FILE=${PRACTICE_WEEKLY_COSTS_FILE:-$STARTER/factory/practice_weekly_costs.json}
WEEKLY_STAGE_COST_PCT=""
RESULT=$WS/band-work/$RESULT_NAME
RUNS=$WS/band-work/runs/$ROOM
PRACTICE_ONLY="prep_pass.sh hf_seat_test.sh rehearse_fresh_reset.py"
case "${JUDGED:-auto}" in
  auto) case "$WS" in *sf-final*) JUDGED=1 ;; *) JUDGED=0 ;; esac ;;
  1|0) ;;
  *) echo "JUDGED must be 1, 0 or auto"; exit 64 ;;
esac
case "$FRESH_STAGE_SESSIONS" in 0|1) ;; *) say "FRESH_STAGE_SESSIONS must be 0 or 1"; exit 64 ;; esac
if [ "$FRESH_STAGE_SESSIONS" = 1 ] && [ "$N" != 1 ]; then
  say "FRESH_STAGE_SESSIONS in run_stage.sh is for stage 1; stages 2–4 use dispatch_next_stage.sh. Nothing was created."
  exit 64
fi
HF_PLANNER_MODEL=${HF_PLANNER_MODEL:-}
if [ "$JUDGED" = 1 ] && [ -n "$HF_PLANNER_MODEL" ]; then
  say "HF_PLANNER_MODEL is a practice-only pilot; judged stages must use the seven configured Claude models. Nothing was created."
  exit 64
fi
SEATS_DIR=$WS/band-work/seats/$SUF
WATCH_LOG=${WATCH_LOG:-$WS/band-work/$ROOM-messages.jsonl}
WATCH_STATUS=${WATCH_STATUS:-$WS/band-work/$ROOM-status.txt}
CLAUDE_BIN=${CLAUDE_BIN:-$(command -v claude)}
CHALLENGE=$WS/starfield-buildathon-2026

if [ "$JUDGED" = 1 ]; then
  case "$N" in 1|2|3|4) ;; *) say "judged stages must be numbered 1 through 4"; exit 64 ;; esac
  export PRACTICE_WEEKLY_COSTS_FILE
  python3 "$STARTER/factory/weekly_usage_guard.py" "$N" "$RESULT_NAME" "$ROOM" || exit $?
  if [ -n "${ALLOW_WEEKLY_LIMIT_RISK:-}" ]; then
    WEEKLY_STAGE_COST_PCT=unknown
  else
    WEEKLY_STAGE_COST_PCT=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["stages"][sys.argv[2]]["max_delta_pct"])' "$PRACTICE_WEEKLY_COSTS_FILE" "$N")
  fi
  if [ "$N" -ne 1 ]; then
    say "judged stages 2–4 continue in the same room as stage 1; use factory/dispatch_next_stage.sh after the prior final report. Nothing was created."
    exit 64
  fi
fi
case "$MIN_LEFT_PCT" in ''|*[!0-9]*) say "MIN_LEFT_PCT must be an integer"; exit 64 ;; esac
[ "$MIN_LEFT_PCT" -le 100 ] || { say "MIN_LEFT_PCT must be at most 100; judged stages also require at least 95"; exit 64; }
if [ "$JUDGED" = 1 ] && [ "$MIN_LEFT_PCT" -lt 95 ]; then
  say "a judged stage must start with at least 95% of its five-hour usage window; MIN_LEFT_PCT cannot lower that threshold. Nothing was created."
  exit 64
fi

if [ "$JUDGED" = 1 ]; then
  PREV_COUNT=0
  PREV_DISPATCH=""
  for EXISTING in "$WS"/band-work/runs/*/dispatch.txt; do
    [ -f "$EXISTING" ] || continue
    P_JUDGED=$(sed -n 's/^judged=//p' "$EXISTING" | head -1)
    P_RESULT=$(sed -n 's/^result=//p' "$EXISTING" | head -1)
    P_STAGE=$(sed -n 's/^stage=//p' "$EXISTING" | head -1)
    [ "$P_JUDGED" = 1 ] && [ "$P_RESULT" = "$RESULT" ] || continue
    case "$P_STAGE" in 1|2|3|4) ;; *) continue ;; esac
    if [ "$P_STAGE" = "$N" ]; then
      say "stage $N already has a judged dispatch in $EXISTING; a second attempt is a rerun. Nothing was created."
      exit 3
    fi
    if [ "$P_STAGE" -gt "$N" ]; then
      say "stage $P_STAGE is already recorded before stage $N; stages must run in order. Nothing was created."
      exit 3
    fi
    if [ "$N" -gt 1 ] && [ "$P_STAGE" = "$((N - 1))" ]; then
      PREV_COUNT=$((PREV_COUNT + 1))
      PREV_DISPATCH=$EXISTING
    fi
  done
  if [ "$N" = 1 ]; then
    [ "$PREV_COUNT" -eq 0 ] || { say "stage 1 already has a judged run; use a fresh result repository for a new submitted run. Nothing was created."; exit 3; }
  else
    [ "$PREV_COUNT" -eq 1 ] || { say "stage $((N - 1)) must have exactly one judged dispatch in this result repository before stage $N. Nothing was created."; exit 3; }
    PREV_ROOM=$(sed -n 's/^room=//p' "$PREV_DISPATCH" | head -1)
    PREV_ROOM_ID=$(sed -n 's/^room_id=//p' "$PREV_DISPATCH" | head -1)
    PREV_STATUS=$(sed -n 's/^watch_status=//p' "$PREV_DISPATCH" | head -1)
    [ -n "$PREV_STATUS" ] || PREV_STATUS=$WS/band-work/$PREV_ROOM-status.txt
    [ -f "$RESULT/stage-$((N - 1))/Dockerfile" ] || { say "stage $((N - 1)) is missing from the shared result repository. Nothing was created."; exit 1; }
    [ -f "$PREV_STATUS" ] \
      && grep -Fxq "room: $PREV_ROOM_ID" "$PREV_STATUS" \
      && grep -q '^stage closed: yes, VERIFY PASS backed by GATE PASS,' "$PREV_STATUS" \
      && grep -q '^final report in: yes, ' "$PREV_STATUS" \
      && grep -q '^watcher stopped: final report from planner at ' "$PREV_STATUS" \
      || { say "stage $((N - 1)) has no gate-backed final report in its room status. Nothing was created."; exit 1; }
  fi
fi

# A judged stage 1 is the beginning of a fresh submission. Refuse to seed it from
# any existing repository, even when an earlier setup stopped before recording a dispatch.
if [ "$JUDGED" = 1 ] && [ "$N" = 1 ]; then
  if [ -L "$RESULT" ] || [ -e "$RESULT/.git" ] || \
     { [ -e "$RESULT" ] && [ ! -d "$RESULT" ]; } || \
     { [ -d "$RESULT" ] && [ -n "$(find "$RESULT" -mindepth 1 -maxdepth 1 -print -quit)" ]; }; then
    say "judged stage 1 requires a fresh result repository at $RESULT; choose a new RESULT_NAME. Nothing was created."
    exit 3
  fi
fi

if [ -e "$RUNS/dispatch.txt" ]; then
  say "room $ROOM already dispatched. Do not repeat stage 1; after its final report use dispatch_next_stage.sh for stages 2–4 in the same room. Nothing was created."
  exit 3
fi
HF_PLANNER_MODEL=${HF_PLANNER_MODEL:-}
HF_TOKEN_FILE=${HF_TOKEN_FILE:-$HOME/.config/hf/token}
if [ -n "$HF_PLANNER_MODEL" ]; then
  # Checked before anything is created. The token is tested in a pipe and never kept or printed.
  printf '%s' "$HF_PLANNER_MODEL" | grep -Eq '^[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._-]*(:[a-z-]+)?$' \
    || { say "HF_PLANNER_MODEL '$HF_PLANNER_MODEL' is not a model id of the form owner/name[:policy]. Nothing was created."; exit 64; }
  HF_BAD=""
  if [ ! -e "$HF_TOKEN_FILE" ]; then HF_BAD="does not exist"
  elif [ -L "$HF_TOKEN_FILE" ]; then HF_BAD="is a symlink"
  elif [ ! -f "$HF_TOKEN_FILE" ]; then HF_BAD="is not a regular file"
  elif [ ! -O "$HF_TOKEN_FILE" ]; then HF_BAD="is not owned by you"
  elif [ ! -r "$HF_TOKEN_FILE" ]; then HF_BAD="is not readable"
  elif ! python3 -I -c 'import os,stat,sys; sys.exit(stat.S_IMODE(os.stat(sys.argv[1]).st_mode) & 0o077 != 0)' "$HF_TOKEN_FILE"; then
    HF_BAD="is readable by group or others (chmod 600 it)"
  elif ! tr -d '[:space:]' < "$HF_TOKEN_FILE" | grep -Eq '^hf_[A-Za-z0-9]{20,}$'; then
    HF_BAD="is empty or does not hold a Hugging Face token (hf_ then letters and digits)"
  fi
  [ -z "$HF_BAD" ] || { say "HF_PLANNER_MODEL is set but the token file $HF_TOKEN_FILE $HF_BAD. Nothing was created."; exit 1; }
  say "pilot: planner on $HF_PLANNER_MODEL through the Hugging Face router; the other six seats stay on Claude"
fi
[ -d "$CHALLENGE" ] || { say "no $CHALLENGE"; exit 1; }
[ -x "$CHALLENGE/.venv/bin/python" ] || { say "no harness venv in $CHALLENGE/.venv"; exit 1; }

# 1. Usage: judged runs use the live plan page; Band's block output is an estimated token projection.
if [ "$JUDGED" = 1 ]; then
  case "${FIVE_HOUR_LEFT_PCT:-}" in ''|*[!0-9]*) say "set FIVE_HOUR_LEFT_PCT from the current Claude plan page (remaining %, 0–100). Nothing was created."; exit 2 ;; esac
  [ "$FIVE_HOUR_LEFT_PCT" -le 100 ] || { say "FIVE_HOUR_LEFT_PCT must be at most 100. Nothing was created."; exit 64; }
  LEFT_PCT=$FIVE_HOUR_LEFT_PCT
  if [ "$LEFT_PCT" -lt "$MIN_LEFT_PCT" ]; then
    say "Claude plan page reports ${LEFT_PCT}% of the five-hour limit left; below ${MIN_LEFT_PCT}%. Not starting."
    exit 2
  fi
  say "Claude plan page reports ${LEFT_PCT}% of the five-hour limit left"
else
  LEFT=$(band usage blocks 2>/dev/null | sed -n 's/.*(\([0-9]*\)h \([0-9]*\)m left).*/\1 \2/p' | tail -1)
  if [ -n "$LEFT" ]; then
    LEFT_MIN=$(( ${LEFT% *} * 60 + ${LEFT#* } ))
    LEFT_PCT=$(( LEFT_MIN * 100 / 300 ))
    RESET=$(date -u -v+"${LEFT_MIN}"M +%Y-%m-%dT%H:%MZ 2>/dev/null || date -u -d "+${LEFT_MIN} min" +%Y-%m-%dT%H:%MZ)
    if [ "$LEFT_PCT" -lt "$MIN_LEFT_PCT" ]; then
      say "usage block has ${LEFT_PCT}% left (${LEFT_MIN} min); below ${MIN_LEFT_PCT}%. Block resets about $RESET. Not starting."
      exit 2
    fi
    say "usage block: ${LEFT_PCT}% left (${LEFT_MIN} min), resets about $RESET"
  elif band usage blocks 2>/dev/null | grep -q 'ACTIVE'; then
    say "an active usage block exists, but its remaining time could not be read. Not starting."
    exit 2
  else
    LEFT_PCT=100; say "no active usage block: a fresh window starts with the first seat turn"
  fi
fi
if [ -n "${MAX_ACTIVE_TOKENS:-}" ]; then
  USED=$(band usage blocks 2>/dev/null | awk '/ACTIVE/{f=1} f' | grep -Eio '[0-9][0-9,]* *tokens' | head -1 | tr -dc '0-9')
  if [ -z "$USED" ]; then
    say "could not read a token count from 'band usage blocks'; MAX_ACTIVE_TOKENS not applied"
  elif [ "$USED" -gt "$MAX_ACTIVE_TOKENS" ]; then
    say "active usage block already shows $USED tokens, over MAX_ACTIVE_TOKENS=$MAX_ACTIVE_TOKENS. Not starting; nothing was created."
    exit 2
  else
    say "active usage block shows $USED tokens (limit for starting: $MAX_ACTIVE_TOKENS)"
  fi
fi
# The Claude Code probe and every seat turn consume provider usage; require explicit opt-in.
if [ "${CONFIRM_STAGE_USAGE:-}" != yes ]; then
  say "the preflight and seven-seat stage consume provider usage. After approving that cost, rerun with CONFIRM_STAGE_USAGE=yes. Nothing was created."
  exit 2
fi
PRE=$(printf 'Reply with the single word ok.' | "$CLAUDE_BIN" -p --model haiku 2>&1 | tail -3)
if printf '%s' "$PRE" | grep -qiE "hit your .*limit|usage limit|rate limit"; then
  say "Claude Code says the usage limit is reached: $PRE. Not starting; nothing was created."
  exit 2
fi

# 2. Result repository.
is_practice_only() { case " $PRACTICE_ONLY " in *" $1 "*) return 0 ;; esac; return 1; }
copy_factory() {  # every factory tool except the practice-only ones
  mkdir -p "$RESULT/factory"
  for F in "$STARTER"/factory/*; do
    B=$(basename "$F")
    is_practice_only "$B" && continue
    if [ "$B" = tests ]; then
      python3 -I -c 'import shutil,sys; shutil.copytree(sys.argv[1], sys.argv[2], dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "test_hf_planner.py"))' "$F" "$RESULT/factory/tests"
    else
      cp -R "$F" "$RESULT/factory/"
    fi
  done
}
if [ "$JUDGED" = 1 ] && [ "$N" -gt 1 ]; then
  [ -d "$RESULT/.git" ] || { say "the shared judged result repository is missing at $RESULT; nothing was dispatched"; exit 1; }
  if [ -n "$(git -C "$RESULT" status --porcelain -- README.md FACTORY.md mandates factory)" ]; then
    say "factory files, mandates or root documentation changed after the judged run started; preserve the original setup. Nothing was dispatched."
    exit 1
  fi
  say "reusing the existing judged result repository; factory and mandates stay fixed for the run"
elif [ ! -d "$RESULT/.git" ]; then
  mkdir -p "$RESULT"
  git -C "$RESULT" init -q -b main
  cp -R "$STARTER/README.md" "$STARTER/FACTORY.md" "$STARTER/mandates" "$RESULT/"
  # Python byte-code from test runs must never enter a stage folder: the gate compares
  # stage-N/ between the candidate and the evidence commit.
  printf '__pycache__/\n*.pyc\n' > "$RESULT/.gitignore"
  copy_factory
  say "created $RESULT"
else
  cp -R "$STARTER/mandates/." "$RESULT/mandates/"    # keep mandates in sync with the starter
  copy_factory
fi
for B in $PRACTICE_ONLY; do
  if [ -e "$RESULT/factory/$B" ]; then
    if [ "$JUDGED" = 1 ]; then
      say "the judged result repository holds the practice-only tool factory/$B; remove it from $RESULT first. Nothing was dispatched."
      exit 1
    fi
    say "note: practice result repository still holds factory/$B from an earlier run (practice only, left as is)"
  fi
done
# For the initial setup and practice runs, sync the selected planner model into the result mandate.
if [ -n "$HF_PLANNER_MODEL" ]; then
  PM=$RESULT/mandates/planner.md
  grep -q '^Model:' "$PM" || { say "$PM has no Model: line"; exit 1; }
  CURRENT_MODEL=$(sed -n 's/^Model: *//p' "$PM" | head -1)
  if [ "$JUDGED" = 1 ] && [ "$N" -gt 1 ]; then
    [ "$CURRENT_MODEL" = "$HF_PLANNER_MODEL" ] || { say "the planner model is fixed for a judged run at $CURRENT_MODEL; refusing to change it at stage $N"; exit 1; }
  else
    awk -v m="$HF_PLANNER_MODEL" '!done && /^Model:/ { print "Model: " m; done=1; next } { print }' "$PM" > "$PM.tmp"
    mv "$PM.tmp" "$PM"
  fi
fi
PLANNER_MODEL=$(sed -n 's/^Model: *//p' "$RESULT/mandates/planner.md" | head -1)
case "$PLANNER_MODEL" in
  */*)
    [ "$HF_PLANNER_MODEL" = "$PLANNER_MODEL" ] || { say "planner mandate names $PLANNER_MODEL; use the same HF_PLANNER_MODEL for every stage so the runtime stays fixed. Nothing was dispatched."; exit 1; }
    ;;
esac
python3 "$RESULT/factory/check_mandates.py" "$RESULT"/mandates/*.md >/dev/null || { say "check_mandates.py failed"; exit 1; }
if [ -n "$(git -C "$RESULT" diff --cached --name-only)" ]; then
  say "the result repository already has staged changes; inspect them before starting. Nothing was dispatched."
  exit 1
fi
git -C "$RESULT" add -- README.md FACTORY.md mandates factory
[ ! -f "$RESULT/.gitignore" ] || git -C "$RESULT" add -- .gitignore
if ! git -C "$RESULT" diff --cached --quiet; then
  git -C "$RESULT" -c user.name=setup -c user.email="setup@$ROOM.local" commit -q -m "Factory tools and mandates for $ROOM"
  say "committed setup $(git -C "$RESULT" rev-parse --short HEAD)"
fi
mkdir -p "$RUNS" "$SEATS_DIR"

# 3. Seats: one per mandate file, named after it.
OWNER_LINE=$(band whoami)
OWNER=$(printf '%s' "$OWNER_LINE" | grep -o '@[A-Za-z0-9_.-]*' | head -1 | tr -d @)
OWNER_ID=${OWNER_LINE##* }
SEAT_LIST=()
for M in "$RESULT"/mandates/*.md; do
  SEAT=$(basename "$M" .md); SEAT_LIST+=("$SEAT")
  MODEL=$(sed -n 's/^Model: *//p' "$M" | head -1)
  [ -n "$MODEL" ] || { say "$M has no Model: line"; exit 1; }
  W=$SEATS_DIR/$SEAT.sh
  if [ "$SEAT" = planner ] && [ -n "$HF_PLANNER_MODEL" ]; then
    { cat <<EOF
#!/bin/sh
# Runtime wrapper for the planner seat, HF_PLANNER_MODEL pilot: its own git author, then Claude Code with
# skills and slash commands off, sending its requests to the Hugging Face router. The token is read from
# the file below each time the seat starts; it is never written into this file.
export GIT_AUTHOR_NAME=$SEAT GIT_AUTHOR_EMAIL=$SEAT@$ROOM.local
export GIT_COMMITTER_NAME=$SEAT GIT_COMMITTER_EMAIL=$SEAT@$ROOM.local
export CLAUDE_CONFIG_DIR='$JUDGE_CLAUDE_CONFIG_DIR'
export CLAUDE_CODE_DISABLE_AUTO_MEMORY=1
export BASH_DEFAULT_TIMEOUT_MS=$BASH_DEFAULT_TIMEOUT_MS_SEAT BASH_MAX_TIMEOUT_MS=$BASH_MAX_TIMEOUT_MS_SEAT
HF_MODEL='$HF_PLANNER_MODEL'
HF_TOKEN_FILE='$HF_TOKEN_FILE'
CLAUDE_BIN='$CLAUDE_BIN'
EOF
      cat <<'EOF'
fail() { echo "planner wrapper: $1" >&2; exit 78; }
[ -e "$HF_TOKEN_FILE" ] || fail "no Hugging Face token file at $HF_TOKEN_FILE"
[ ! -L "$HF_TOKEN_FILE" ] && [ -f "$HF_TOKEN_FILE" ] || fail "$HF_TOKEN_FILE is not a regular file"
[ -r "$HF_TOKEN_FILE" ] || fail "$HF_TOKEN_FILE is not readable"
python3 -I -c 'import os,stat,sys; s=os.stat(sys.argv[1]); sys.exit(0 if s.st_uid == os.getuid() and stat.S_IMODE(s.st_mode) & 0o077 == 0 else 1)' "$HF_TOKEN_FILE" \
  || fail "$HF_TOKEN_FILE must be owned by you and not readable by group or others (chmod 600 it)"
HF_TOK=$(tr -d '[:space:]' < "$HF_TOKEN_FILE") || fail "$HF_TOKEN_FILE could not be read"
printf '%s' "$HF_TOK" | grep -Eq '^hf_[A-Za-z0-9]{20,}$' \
  || fail "$HF_TOKEN_FILE is empty or does not hold a valid Hugging Face token"
# Band must hand over the Hugging Face model. Any other model name would go to the router as a Claude
# model, so the seat refuses to start instead. Band's own arguments are passed on unchanged.
prev=
for a in "$@"; do
  [ "$prev" = --model ] && [ "$a" != "$HF_MODEL" ] && fail "Band asked for model $a, but this wrapper serves only $HF_MODEL"
  case "$a" in --model=*) [ "${a#--model=}" = "$HF_MODEL" ] || fail "Band asked for model ${a#--model=}, but this wrapper serves only $HF_MODEL";; esac
  prev=$a
done
unset CLAUDE_CODE_OAUTH_TOKEN CLAUDE_CODE_USE_BEDROCK CLAUDE_CODE_USE_VERTEX CLAUDE_CODE_USE_FOUNDRY
export ANTHROPIC_BASE_URL=https://router.huggingface.co
export ANTHROPIC_AUTH_TOKEN="$HF_TOK" ANTHROPIC_API_KEY="$HF_TOK"
unset HF_TOK
export ANTHROPIC_MODEL="$HF_MODEL" ANTHROPIC_DEFAULT_FABLE_MODEL="$HF_MODEL" ANTHROPIC_DEFAULT_OPUS_MODEL="$HF_MODEL"
export ANTHROPIC_DEFAULT_SONNET_MODEL="$HF_MODEL" ANTHROPIC_DEFAULT_HAIKU_MODEL="$HF_MODEL" CLAUDE_CODE_SUBAGENT_MODEL="$HF_MODEL"
export CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1
# CLAUDE_CODE_SUBPROCESS_ENV_SCRUB stays off: in Claude Code 2.1.346 it forces permission mode to default,
# which overrides Band's --permission-mode auto and would stop the seat on every tool approval.
exec "$CLAUDE_BIN" --disable-slash-commands "$@"
EOF
    } > "$W"
  else
  cat > "$W" <<EOF
#!/bin/sh
# Runtime wrapper for the $SEAT seat: its own git author, then Claude Code with skills and slash commands off.
export GIT_AUTHOR_NAME=$SEAT GIT_AUTHOR_EMAIL=$SEAT@$ROOM.local
export GIT_COMMITTER_NAME=$SEAT GIT_COMMITTER_EMAIL=$SEAT@$ROOM.local
export CLAUDE_CONFIG_DIR='$JUDGE_CLAUDE_CONFIG_DIR'
export CLAUDE_CODE_DISABLE_AUTO_MEMORY=1
# Long checks run in the foreground: 5 minutes per command by default, up to 60 when the seat asks.
export BASH_DEFAULT_TIMEOUT_MS=$BASH_DEFAULT_TIMEOUT_MS_SEAT BASH_MAX_TIMEOUT_MS=$BASH_MAX_TIMEOUT_MS_SEAT
unset CLAUDE_CODE_OAUTH_TOKEN CLAUDE_CODE_USE_BEDROCK CLAUDE_CODE_USE_VERTEX CLAUDE_CODE_USE_FOUNDRY
unset ANTHROPIC_BASE_URL ANTHROPIC_AUTH_TOKEN ANTHROPIC_API_KEY
unset ANTHROPIC_MODEL ANTHROPIC_DEFAULT_OPUS_MODEL ANTHROPIC_DEFAULT_SONNET_MODEL ANTHROPIC_DEFAULT_HAIKU_MODEL ANTHROPIC_DEFAULT_FABLE_MODEL CLAUDE_CODE_SUBAGENT_MODEL

exec "$CLAUDE_BIN" --disable-slash-commands "\$@"
EOF
  fi
  chmod +x "$W"
  RT=(--transport claude-code-cli --spawn-command "$W" --spawn-cwd "$RESULT" --runtime-auth inherit
      --runtime-model "$MODEL" --claude-permission-mode auto --claude-context-mode local_config --claude-strict-mcp-config)
  if ! band list 2>/dev/null | grep -qE "(^|[[:space:]/@])$SEAT([[:space:]]|\$)"; then
    (cd "$RESULT" && band agent create --name "$SEAT" --cwd "$RESULT" --transport claude-code-cli \
      --runtime-model "$MODEL" --instructions-file "$M")
    say "created agent $SEAT ($MODEL)"
  fi
  # Template only: the next session this seat starts (one per new room) uses it. No --apply-and-restart,
  # so rooms from earlier runs stay asleep.
  band runtime template set --as "$OWNER/$SEAT" "${RT[@]}" >/dev/null
  if [ "$SEAT" = planner ] && [ -n "$HF_PLANNER_MODEL" ]; then
    # Read back before relying on it: Band checks models against Claude Code's catalog, and its handling
    # of a Hugging Face id is not proven offline. Stops before the room exists if it is not shown.
    SHOWN=$(band runtime template show --as "$OWNER/$SEAT" 2>&1) \
      || { say "could not read back the planner template: $SHOWN. No room was created; rerun without HF_PLANNER_MODEL to restore Claude."; exit 1; }
    printf '%s\n' "$SHOWN" | grep -qF -- "$HF_PLANNER_MODEL" \
      || { say "Band's planner template does not show $HF_PLANNER_MODEL. No room was created; rerun without HF_PLANNER_MODEL to restore Claude."; exit 1; }
  fi
  band agent instructions set --as "$OWNER/$SEAT" --instructions-file "$M" >/dev/null
  say "seat $SEAT: $MODEL"
done

# 4. Room: created by the lead with every other seat. Band starts a fresh session for each seat
#    in a new room, so no context carries over from earlier rooms. Then the owner is added.
WITH=()
for SEAT in "${SEAT_LIST[@]}"; do [ "$SEAT" = "$LEAD" ] || WITH+=(--with "$OWNER/$SEAT"); done
NEW_OUT=$(band chat new --as "$OWNER/$LEAD" "${WITH[@]}" 2>&1)
ROOM_ID=$(printf '%s\n' "$NEW_OUT" | grep -oE '[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}' | tail -1)
[ -n "$ROOM_ID" ] || { say "band chat new gave no room id:"; printf '%s\n' "$NEW_OUT"; exit 1; }
band room rename "$ROOM_ID" "$ROOM" >/dev/null
band chat add --as "$OWNER/$LEAD" "$ROOM_ID" "$OWNER" >/dev/null
say "room $ROOM: $ROOM_ID"

# 5. Dispatch the full prompt, or a compact handoff to every fresh seat.
MENTIONS=()
if [ "$FRESH_STAGE_SESSIONS" = 1 ]; then
  SEAT_CSV=$(IFS=,; printf '%s' "${SEAT_LIST[*]}")
  python3 "$STARTER/factory/fresh_stage.py" "$N" "$WS" "$RESULT" "$TRACK" "$ROOM" "$ROOM_ID" "$WATCH_LOG" \
    "$OWNER" "$SEAT_CSV" "$RUNS/dispatch.md" "$RUNS/dispatch-mentions.txt" || exit $?
  MSG=$(cat "$RUNS/dispatch.md")
  while IFS= read -r PARTICIPANT_ID; do
    [ -n "$PARTICIPANT_ID" ] && MENTIONS+=(--mention "$PARTICIPANT_ID")
  done < "$RUNS/dispatch-mentions.txt"
  MENTION_COUNT=$((${#MENTIONS[@]} / 2))
  [ "$MENTION_COUNT" -eq "${#SEAT_LIST[@]}" ] || { say "fresh-stage handoff did not resolve every seat mention; nothing was sent"; exit 1; }
else
  MSG=$(awk 'f; /^---$/{f=1}' "$DISPATCH_FILE" | sed \
    -e "s|<WORKSPACE>/band-work/result|$RESULT|g" \
    -e "s|<WORKSPACE>/band-work/runs/stage-N-round-R|$RUNS/stage-$N-round-R|g" \
    -e "s|<WORKSPACE>|$WS|g" -e "s|track exposure|track $TRACK|g" -e "s|Track: exposure|Track: $TRACK|g" \
    -e "s|challenges/exposure/|challenges/$TRACK/|g" \
    -e "s|stage-(N-1)|stage-$((N-1))|g" -e "s|stage N|stage $N|g" -e "s|stage-N|stage-$N|g" \
    -e "s|world_N|world_$N|g" -e "s|--stage N|--stage $N|g")
  if [ "$N" = 1 ]; then
    MSG=$(printf '%s\n' "$MSG" | sed "s|^Start: copy stage-0/ to stage-1/ and build there\.|Start: Create stage-1/ and build there.|")
  fi
  LEAD_ID=$(band room participants "$ROOM_ID" | sed -n "s|^$OWNER/$LEAD .*id=\([0-9a-f-]*\)).*|\1|p")
  [ -n "$LEAD_ID" ] || { say "lead $LEAD not found in room"; exit 1; }
  printf '%s\n' "$MSG" > "$RUNS/dispatch.md"
  MENTIONS=(--mention "$LEAD_ID")
fi
# Mark the dispatch before sending, so even a crash right after the send cannot lead to a second one.
printf 'room=%s\nroom_id=%s\ndispatched=sending at %s\njudged=%s\nresult=%s\nstage=%s\nfresh_stage_sessions=%s\nwatch_status=%s\nwatch_log=%s\n' \
  "$ROOM" "$ROOM_ID" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$JUDGED" "$RESULT" "$N" "$FRESH_STAGE_SESSIONS" "$WATCH_STATUS" "$WATCH_LOG" > "$RUNS/dispatch.txt"
# A failed exit from the send must not stop the script: in practice stage 3 the job reached the
# planner, the send still exited non-zero, and set -e left the room without its local watcher.
# The marker above already prevents a second dispatch, so record the exit status and carry on.
SEND_RC=0
band room send "$ROOM_ID" "$MSG" "${MENTIONS[@]}" >/dev/null || SEND_RC=$?
DISPATCHED=$(date -u +%Y-%m-%dT%H:%M:%SZ)
printf 'room=%s\nroom_id=%s\ndispatched=%s\nusage_left_pct=%s\nweekly_left_pct=%s\nweekly_practice_cost_pct=%s\nweekly_risk_override=%s\njudged=%s\nresult=%s\nstage=%s\nfresh_stage_sessions=%s\nwatch_status=%s\nwatch_log=%s\nsend_exit=%s\n' \
  "$ROOM" "$ROOM_ID" "$DISPATCHED" "$LEFT_PCT" "${WEEKLY_LEFT_PCT:-}" "$WEEKLY_STAGE_COST_PCT" "${ALLOW_WEEKLY_LIMIT_RISK:-none}" "$JUDGED" "$RESULT" "$N" "$FRESH_STAGE_SESSIONS" "$WATCH_STATUS" "$WATCH_LOG" "$SEND_RC" > "$RUNS/dispatch.txt"
[ "$SEND_RC" -eq 0 ] || say "warning: band room send exited $SEND_RC; the job may still have been posted. Look at the room before doing anything, and do not dispatch again. The watcher starts anyway."
say "dispatched to @$LEAD at $DISPATCHED"

# 6. Watcher: no model, survives this shell.
SINCE=$(date -u -v-5M +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || date -u -d '-5 min' +%Y-%m-%dT%H:%M:%SZ)
WATCH_REPO="$RESULT" WATCH_STAGE="$N" WATCH_SINCE="$SINCE" \
  nohup python3 "$STARTER/factory/watch_room.py" "$ROOM_ID" "$WATCH_LOG" "$WATCH_STATUS" "$LEAD" "$OWNER_ID" \
  > "$RUNS/watcher.log" 2>&1 &
WPID=$!
say "watcher pid $WPID -> $WATCH_STATUS"

say "status stays local at $WATCH_STATUS; no remote push was started"
