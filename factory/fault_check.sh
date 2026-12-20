#!/usr/bin/env bash
# Prove the checks can catch a broken build. Applies one deliberate fault
# (a patch) to a throwaway copy of the candidate, runs verify.sh on it, and
# records whether the test written for that requirement noticed. The real
# branch is never touched.
#
# Usage: factory/fault_check.sh <stage-number> <patch-file> <requirement-id> [candidate]
#        factory/fault_check.sh --base-only <stage-number> [candidate]
#
# candidate defaults to HEAD. Before any fault counts, the unpatched candidate
# must pass verify.sh (cached per commit in evidence/stage-N/fault-base/). A fault
# is "caught" only when that otherwise passing candidate, with the patch applied,
# fails a test whose name carries the requirement id (D.8 -> d_8, REQ-2 -> req_2).
#
# Verdicts written to evidence/stage-N/faults.csv, one line per run:
#   time,requirement,patch,commit8,verdict,patch_sha256,failing_tests,base,commit
#   caught        the requirement's own test failed                    (exit 0)
#   caught-build  the image did not build or start; does not count     (exit 1)
#   caught-other  only tests for other requirements failed; not counted (exit 1)
#   missed        every check still passed                              (exit 1)
#   refused-base  the unpatched candidate does not pass verify.sh       (exit 2)
#   refused-patch the patch does not apply, or touches test files       (exit 2)
# Only "caught" rows count toward the audit coverage that factory/gate.sh checks.
# The organiser harness is left out of fault runs (HARNESS_DIR is unset) so a fault
# is judged by the factory's own tests; gate.sh still requires the harness on the
# candidate itself.
set -euo pipefail

if [ "${1:-}" = "--base-only" ]; then
  MODE=base; STAGE="${2:?stage}"; CAND_ARG="${3:-HEAD}"; PATCH=""; REQ=""
else
  MODE=fault
  STAGE="${1:?usage: fault_check.sh <stage> <patch> <requirement-id> [candidate]}"
  PATCH="$(cd "$(dirname "${2:?patch}")" && pwd)/$(basename "$2")"
  REQ="${3:?requirement id}"; CAND_ARG="${4:-HEAD}"
fi
unset HARNESS_DIR HARNESS_TRACK
REPO="$(git rev-parse --show-toplevel)"
CAND="$(git -C "$REPO" rev-parse "${CAND_ARG}^{commit}")"
SHORT="${CAND:0:8}"
EVID="$REPO/evidence/stage-${STAGE}"
BASEDIR="$EVID/fault-base"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/df-fault.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$EVID" "$BASEDIR" "$EVID/faults"

sha256_of() { if command -v shasum >/dev/null 2>&1; then shasum -a 256 "$1" | cut -d' ' -f1; else sha256sum "$1" | cut -d' ' -f1; fi; }

base_result() {  # prints pass or fail for the unpatched candidate, using the cache
  local cache="$BASEDIR/$CAND.json"
  if [ -f "$cache" ] && grep -q '"result": "pass"' "$cache"; then echo pass; return; fi
  git clone --quiet "$REPO" "$WORK/base"
  git -C "$WORK/base" checkout --quiet "$CAND"
  local r=fail
  if (cd "$WORK/base" && VERIFY_OUT="$WORK/base-out" factory/verify.sh "$STAGE" "$CAND") >"$WORK/base.txt" 2>&1; then r=pass; fi
  printf '{"commit": "%s", "result": "%s", "time": "%s"}\n' "$CAND" "$r" "$(date -u +%FT%TZ)" > "$cache"
  cp "$WORK/base.txt" "$BASEDIR/$CAND.log"
  echo "$r"
}

record() {  # verdict, failing tests, base
  local pname psha
  pname="$(basename "$PATCH")"; psha="$(sha256_of "$PATCH")"
  echo "$(date -u +%FT%TZ),$REQ,$pname,$SHORT,$1,$psha,$2,$3,$CAND" >> "$EVID/faults.csv"
  echo "FAULT $REQ: $1"
}

base="$(base_result)"
if [ "$MODE" = base ]; then
  echo "BASE $SHORT: $base"
  [ "$base" = pass ] && exit 0 || exit 2
fi

if [ "$base" != pass ]; then
  echo "the unpatched candidate $SHORT does not pass verify.sh; see $BASEDIR/$CAND.log"
  record refused-base "" "$base"; exit 2
fi

git clone --quiet "$REPO" "$WORK/repo"
cd "$WORK/repo"
git checkout --quiet "$CAND"
touched="$(git apply --numstat "$PATCH" 2>/dev/null | cut -f3 || true)"
if [ -z "$touched" ] || ! git apply --check "$PATCH" 2>"$WORK/apply.txt"; then
  echo "the patch does not apply to $SHORT"; cat "$WORK/apply.txt" 2>/dev/null || true
  record refused-patch "" "$base"; exit 2
fi
if printf '%s\n' "$touched" | grep -Eq '(^|/)tests?/|(^|/)test_[^/]*\.py$|(^|/)evidence/|(^|/)factory/'; then
  echo "the patch touches tests, evidence or factory tools; a seeded fault must change the product only"
  record refused-patch "" "$base"; exit 2
fi
git apply "$PATCH"
git -c user.name=fault -c user.email=fault@localhost commit --quiet -am "seeded fault for $REQ"

set +e
VERIFY_OUT="$WORK/out" factory/verify.sh "$STAGE" >"$WORK/verify.txt" 2>&1
vrc=$?
set -e
slug="$(printf '%s' "$REQ" | tr 'A-Z' 'a-z' | tr -c 'a-z0-9' '_')"
cp "$WORK/verify.txt" "$EVID/faults/${slug}-$(sha256_of "$PATCH" | cut -c1-8)-${SHORT}.txt"

failing=""
[ -f "$WORK/out/failed-tests.txt" ] && failing="$(cut -d' ' -f3 "$WORK/out/failed-tests.txt" | tr '\n' ';' | tr -d ',' | sed 's/;$//')"
if [ "$vrc" -eq 0 ]; then
  verdict=missed
elif ! grep -q '"build": "pass"' "$WORK/out/summary.json" 2>/dev/null || ! grep -q '"ready": "pass"' "$WORK/out/summary.json" 2>/dev/null; then
  verdict=caught-build
elif python3 - "$REQ" "$WORK/out/failed-tests.txt" <<'PY'
import re, sys
req, path = sys.argv[1], sys.argv[2]
low = req.lower()
tokens = {re.sub(r"[^a-z0-9]+", "_", low).strip("_")}
compact = re.sub(r"[^a-z0-9]", "", low)
if re.search(r"[a-z]", compact) and re.search(r"[0-9]", compact):
    tokens.add(compact)
tokens.discard("")
names = []
for line in open(path):
    parts = line.split()
    if len(parts) >= 3:
        names.append(parts[2].lower())
for name in names:
    for t in tokens:
        if re.search(r"(^|_)" + re.escape(t) + r"(_|$)", name):
            sys.exit(0)
sys.exit(1)
PY
then
  verdict=caught
else
  verdict=caught-other
fi
record "$verdict" "$failing" "$base"
tail -n 3 "$WORK/verify.txt"
[ "$verdict" = caught ] && exit 0 || exit 1
