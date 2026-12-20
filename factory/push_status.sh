#!/bin/bash
# Copy one run's watcher status to the private repo's run-status branch every 10 minutes,
# so the run can be followed without opening the Mac. Stops after the watcher stops.
# Usage: factory/push_status.sh <watcher-pid> <status.txt> <messages.jsonl> <result-repo> [runs-dir]
# Uses a separate clone in ~/sf-dev/band-work/status-repo; only reads the result repo and pushes
# a copy of its history to the private branch backup-<result-name>.
set -u
if [ "${CONFIRM_REMOTE_PUSH:-}" != "yes" ]; then
  echo "refused: this script pushes the result history and run status to the configured remote. Get approval before running it; after approval, set CONFIRM_REMOTE_PUSH=yes."
  exit 3
fi
PID=$1; STATUS=$2; MSGS=$3; RESULT=$4; RUNS=${5:-}
ORIGIN=$(git -C "$(dirname "$0")/.." remote get-url origin)
D=$HOME/sf-dev/band-work/status-repo
if [ ! -d "$D/.git" ]; then
  git clone -q "$ORIGIN" "$D" && cd "$D" && git checkout -q --orphan run-status && git rm -rqf . >/dev/null
fi
cd "$D" || exit 1
push() {
  cp "$STATUS" status.txt 2>/dev/null
  tail -n 60 "$MSGS" > messages-tail.jsonl 2>/dev/null
  git -C "$RESULT" log --format='%h %an %ad %s' --date=iso -40 > result-log.txt 2>/dev/null
  if [ -n "$RUNS" ] && [ -d "$RUNS" ]; then
    find "$RUNS" -maxdepth 3 -type f \( -name '*.json' -o -name '*.txt' -o -name '*.md' \) -size -100k \
      -exec sh -c 'for f; do printf "== %s\n" "$f"; tail -n 40 "$f"; done' _ {} + > runs-tail.txt 2>/dev/null
  fi
  # Back up the result repository to a private branch, so the work survives a lost Mac.
  git -C "$RESULT" push -qf "$ORIGIN" "HEAD:refs/heads/backup-$(basename "$RESULT")" 2>/dev/null
  date -u +%Y-%m-%dT%H:%M:%SZ > pushed-at.txt
  git add -A && git -c user.name=status -c user.email=status@local commit -qm "status $(cat pushed-at.txt)" \
    && git push -qf origin HEAD:run-status
}
while kill -0 "$PID" 2>/dev/null; do push; sleep 600; done
push
