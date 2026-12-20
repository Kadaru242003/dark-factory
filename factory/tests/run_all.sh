#!/bin/bash
# Run the factory's offline acceptance tests (no model, no Band, no network at test time).
# Needs Docker running and the python:3.13-slim image pulled once (docker pull python:3.13-slim).
# Usage: factory/tests/run_all.sh [output-file]   (default: ${TMPDIR:-/tmp}/df-factory-tests.txt, outside the repository)
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
OUT=${1:-${TMPDIR:-/tmp}/df-factory-tests.txt}
docker info >/dev/null 2>&1 || { echo "Docker is not running; start it and try again."; exit 2; }
docker image inspect python:3.13-slim >/dev/null 2>&1 || { echo "python:3.13-slim is missing: docker pull python:3.13-slim"; exit 2; }
cd "$HERE/../.."
{
  echo "factory tests at $(date -u +%Y-%m-%dT%H:%M:%SZ), python $(python3 -c 'import sys; print(sys.version.split()[0])')"
  PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s factory/tests -p 'test_*.py' -v 2>&1
} | tee "$OUT"
grep -q '^OK$' "$OUT"
