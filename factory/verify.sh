#!/usr/bin/env bash
# Verify one stage the way a judge would: clean clone, image build,
# no outbound network, 2 CPUs and 2 GiB, black-box tests over HTTP.
#
# Usage: factory/verify.sh <stage-number> [commit]
#
# Optional environment:
#   VERIFY_PORT      port the service listens on inside the container (default 8080)
#   READY_PATH       path polled until the service answers (default /)
#   READY_TIMEOUT    seconds to wait for the service (default 90)
#   VERIFY_MEMORY    memory limit (default 2g)
#   VERIFY_CPUS      CPU limit (default 2)
#   RUNNER_IMAGE     image that runs the tests (default python:3.13-slim, pull it once beforehand)
#   HARNESS_DIR      path to an organiser harness checkout; if set, its isolated run is added
#   HARNESS_TRACK    track name passed to that harness
#   VERIFY_OUT       evidence folder (default evidence/stage-N/<commit>)
#   SPEC_TESTS_DIR   absolute path of a test folder to run in place of stage-N/tests/spec (used to grade practice runs)
#   PORT_CHECK       1 (default) also starts the image with a different PORT and checks it answers there; 0 skips
#   PASS_PORT_ENV    0 (default) runs the main container without PORT set, so the default port is tested; 1 passes PORT=VERIFY_PORT
#   HARNESS_PYTHON   python used to run the organiser harness (default HARNESS_DIR/.venv/bin/python, else python3)
#   BROWSER_RUNNER_IMAGE  image that runs stage-N/tests/browser (default df-harness-runner, which has Playwright and Chromium)
#
# Every run gets its own internal network and container names, so two runs at the same
# time never reach each other's service. A suite that ran no tests, skipped a test or had
# an expected failure counts as failed. Names of failing tests go to failed-tests.txt.
set -euo pipefail

STAGE="${1:?usage: verify.sh <stage-number> [commit]}"
REPO="$(git rev-parse --show-toplevel)"
COMMIT="$(git -C "$REPO" rev-parse "${2:-HEAD}")"
SHORT="${COMMIT:0:8}"
PORT="${VERIFY_PORT:-8080}"
READY_PATH="${READY_PATH:-/}"
READY_TIMEOUT="${READY_TIMEOUT:-90}"
MEMORY="${VERIFY_MEMORY:-2g}"
CPUS="${VERIFY_CPUS:-2}"
RUNNER_IMAGE="${RUNNER_IMAGE:-python:3.13-slim}"
RUN_ID="${SHORT}-$$-$(date +%s)"
NET="df-isolated-${RUN_ID}"
SVC="df-svc-s${STAGE}-${RUN_ID}"
IMAGE="df-stage-${STAGE}:${SHORT}"
OUT="${VERIFY_OUT:-$REPO/evidence/stage-${STAGE}/${SHORT}}"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/df-verify.XXXXXX")"

mkdir -p "$OUT"
started=$(date +%s)
status_build=fail; status_ready=fail; status_tests=fail; status_harness=skipped; status_port=skipped; status_browser=absent
tests_run=0; tests_failed=0; tests_skipped=0
browser_run=0; browser_failed=0; browser_skipped=0
: > "$OUT/failed-tests.txt"

cleanup() {
  docker rm -f "$SVC" "${SVC}-port" >/dev/null 2>&1 || true
  docker network rm "$NET" >/dev/null 2>&1 || true
  rm -rf "$WORK"
}
trap cleanup EXIT

write_summary() {
  local finished; finished=$(date +%s)
  cat > "$OUT/summary.json" <<JSON
{
  "stage": $STAGE,
  "commit": "$COMMIT",
  "build": "$status_build",
  "ready": "$status_ready",
  "spec_tests": "$status_tests",
  "spec_tests_run": $tests_run,
  "spec_tests_failed": $tests_failed,
  "spec_tests_skipped": $tests_skipped,
  "browser_tests": "$status_browser",
  "browser_tests_run": $browser_run,
  "browser_tests_failed": $browser_failed,
  "browser_tests_skipped": $browser_skipped,
  "organiser_harness": "$status_harness",
  "port_env": "$status_port",
  "network": "internal only, no outbound, own network per run",
  "limits": {"cpus": "$CPUS", "memory": "$MEMORY"},
  "seconds": $((finished - started))
}
JSON
  echo "evidence: $OUT/summary.json"
}

echo "== clean clone of $COMMIT"
git clone --quiet "$REPO" "$WORK/repo"
git -C "$WORK/repo" checkout --quiet "$COMMIT"
STAGE_DIR="$WORK/repo/stage-${STAGE}"
if [ ! -f "$STAGE_DIR/Dockerfile" ]; then
  echo "FAIL: stage-${STAGE}/Dockerfile missing at $SHORT" | tee "$OUT/build.txt"
  write_summary; exit 1
fi
if [ ! -f "$STAGE_DIR/RUN.md" ]; then
  echo "FAIL: stage-${STAGE}/RUN.md missing at $SHORT" | tee "$OUT/build.txt"
  write_summary; exit 1
fi

echo "== build $IMAGE (network allowed only while building, as in a normal image build)"
if docker build -t "$IMAGE" "$STAGE_DIR" >"$OUT/build.txt" 2>&1; then
  status_build=pass
else
  echo "FAIL: image build failed, last lines:"; tail -n 30 "$OUT/build.txt"
  write_summary; exit 1
fi

docker network create --internal "$NET" >/dev/null

PORT_ENV_ARGS=""
[ "${PASS_PORT_ENV:-0}" = 1 ] && PORT_ENV_ARGS="-e PORT=$PORT"
echo "== run with no outbound network, $CPUS CPUs, $MEMORY, PORT env ${PORT_ENV_ARGS:-unset (default port $PORT)}"
docker run -d --name "$SVC" --network "$NET" --network-alias svc \
  --cpus "$CPUS" --memory "$MEMORY" $PORT_ENV_ARGS "$IMAGE" >/dev/null

BASE_URL="http://svc:${PORT}"
probe="import sys,urllib.request,urllib.error
try:
    urllib.request.urlopen(sys.argv[1], timeout=3); sys.exit(0)
except urllib.error.HTTPError:
    sys.exit(0)
except Exception:
    sys.exit(1)"
deadline=$(( $(date +%s) + READY_TIMEOUT ))
until docker run --rm --network "$NET" "$RUNNER_IMAGE" python -c "$probe" "${BASE_URL}${READY_PATH}" >/dev/null 2>&1; do
  if [ "$(date +%s)" -ge "$deadline" ] || [ "$(docker inspect -f '{{.State.Running}}' "$SVC" 2>/dev/null)" != "true" ]; then
    echo "FAIL: service did not answer at ${READY_PATH} within ${READY_TIMEOUT}s with no network"
    docker logs "$SVC" >"$OUT/service.log" 2>&1 || true
    tail -n 30 "$OUT/service.log"
    write_summary; exit 1
  fi
  sleep 2
done
status_ready=pass
echo "service answered"

# run_suite <label> <image> <folder> <output-file>
# Sets SUITE_RC, SUITE_RUN, SUITE_FAILED, SUITE_SKIPPED and appends failing test names
# to failed-tests.txt. A suite passes only with exit 0, at least one test run, nothing
# skipped and no expected failures or unexpected successes.
run_suite() {
  local label="$1" image="$2" dir="$3" out="$4" rc skip_line skip_sum xfail
  set +e
  docker run --rm --network "$NET" -e BASE_URL="$BASE_URL" \
    -v "$dir:/tests:ro" -w /tests "$image" \
    python -m unittest discover -s /tests -p 'test_*.py' -v >"$out" 2>&1
  rc=$?
  set -e
  SUITE_RUN=$(grep -Eo '^Ran [0-9]+' "$out" | grep -Eo '[0-9]+' | tail -n 1 || true)
  SUITE_RUN=${SUITE_RUN:-0}
  SUITE_FAILED=$(grep -Ec '^(FAIL|ERROR): ' "$out" || true)
  skip_line=$(grep -Ec ' \.\.\. skipped' "$out" || true)
  skip_sum=$(grep -Eo 'skipped=[0-9]+' "$out" | grep -Eo '[0-9]+' | tail -n 1 || true)
  skip_sum=${skip_sum:-0}
  SUITE_SKIPPED=$skip_line; [ "$skip_sum" -gt "$SUITE_SKIPPED" ] && SUITE_SKIPPED=$skip_sum
  xfail=$(grep -Ec ' \.\.\. (expected failure|unexpected success)$|(expected failures|unexpected successes)=[0-9]' "$out" || true)
  grep -E '^(FAIL|ERROR): ' "$out" | sed -E "s/^(FAIL|ERROR): /${label} \1 /" >>"$OUT/failed-tests.txt" || true
  SUITE_RC=$rc
  if [ "$rc" -eq 0 ] && [ "$SUITE_RUN" -gt 0 ] && [ "$SUITE_SKIPPED" -eq 0 ] && [ "$xfail" -eq 0 ]; then
    return 0
  fi
  [ "$SUITE_RUN" -eq 0 ] && echo "FAIL: $label suite ran no tests"
  [ "$SUITE_SKIPPED" -gt 0 ] && echo "FAIL: $label suite skipped $SUITE_SKIPPED test(s); a skipped test counts as a failure"
  [ "$xfail" -gt 0 ] && echo "FAIL: $label suite has expected failures or unexpected successes"
  return 1
}

TESTS="${SPEC_TESTS_DIR:-$STAGE_DIR/tests/spec}"
if [ -d "$TESTS" ]; then
  echo "== spec tests (written from the spec, black box over HTTP)"
  if run_suite spec "$RUNNER_IMAGE" "$TESTS" "$OUT/spec-tests.txt"; then status_tests=pass; fi
  tests_run=$SUITE_RUN; tests_failed=$SUITE_FAILED; tests_skipped=$SUITE_SKIPPED
  tail -n 5 "$OUT/spec-tests.txt"
else
  echo "no stage-${STAGE}/tests/spec folder"; status_tests=missing
fi

BROWSER_TESTS="$STAGE_DIR/tests/browser"
BROWSER_IMAGE="${BROWSER_RUNNER_IMAGE:-df-harness-runner}"
if [ -d "$BROWSER_TESTS" ]; then
  echo "== browser tests in $BROWSER_IMAGE"
  status_browser=fail; SUITE_RUN=0; SUITE_FAILED=0; SUITE_SKIPPED=0
  if ! docker image inspect "$BROWSER_IMAGE" >/dev/null 2>&1; then
    echo "FAIL: browser tests exist but the image $BROWSER_IMAGE is missing, so they cannot run" | tee "$OUT/browser-tests.txt"
  elif run_suite browser "$BROWSER_IMAGE" "$BROWSER_TESTS" "$OUT/browser-tests.txt"; then
    status_browser=pass
  fi
  browser_run=${SUITE_RUN:-0}; browser_failed=${SUITE_FAILED:-0}; browser_skipped=${SUITE_SKIPPED:-0}
  tail -n 5 "$OUT/browser-tests.txt"
fi
docker logs "$SVC" >"$OUT/service.log" 2>&1 || true

if [ "${PORT_CHECK:-1}" = 1 ]; then
  ALT_PORT=$(( PORT == 18081 ? 18082 : 18081 ))
  echo "== PORT check: same image with PORT=$ALT_PORT"
  docker run -d --name "${SVC}-port" --network "$NET" --network-alias svc-port \
    --cpus "$CPUS" --memory "$MEMORY" -e PORT="$ALT_PORT" "$IMAGE" >/dev/null
  status_port=fail
  pdeadline=$(( $(date +%s) + READY_TIMEOUT ))
  until docker run --rm --network "$NET" "$RUNNER_IMAGE" python -c "$probe" "http://svc-port:${ALT_PORT}${READY_PATH}" >/dev/null 2>&1; do
    if [ "$(date +%s)" -ge "$pdeadline" ] || [ "$(docker inspect -f '{{.State.Running}}' "${SVC}-port" 2>/dev/null)" != "true" ]; then
      echo "FAIL: service ignores the PORT environment variable (no answer on $ALT_PORT)"
      break
    fi
    sleep 2
  done
  [ "$(date +%s)" -lt "$pdeadline" ] && docker inspect -f '{{.State.Running}}' "${SVC}-port" 2>/dev/null | grep -q true && status_port=pass
  docker rm -f "${SVC}-port" >/dev/null 2>&1 || true
  echo "port_env: $status_port"
fi

if [ -n "${HARNESS_DIR:-}" ]; then
  echo "== organiser harness, isolated mode"
  set +e
  HPY="${HARNESS_PYTHON:-}"
  if [ -z "$HPY" ]; then
    if [ -x "$HARNESS_DIR/.venv/bin/python" ]; then HPY="$HARNESS_DIR/.venv/bin/python"; else HPY=python3; fi
  fi
  (cd "$HARNESS_DIR" && "$HPY" -m harness run --track "${HARNESS_TRACK:?set HARNESS_TRACK}" \
     --repo "$WORK/repo" --stage "$STAGE" --mode isolated --out "$OUT/harness-run") >"$OUT/harness.txt" 2>&1
  hrc=$?
  set -e
  [ "$hrc" -eq 0 ] && status_harness=pass || status_harness=fail
  tail -n 8 "$OUT/harness.txt"
fi

write_summary
if [ "$status_tests" = pass ] && [ "$status_harness" != fail ] && [ "$status_port" != fail ] && [ "$status_browser" != fail ]; then
  echo "RESULT: all checks passed for stage $STAGE at $SHORT"; exit 0
fi
echo "RESULT: checks failed for stage $STAGE at $SHORT"; exit 1
