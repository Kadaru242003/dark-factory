#!/usr/bin/env bash
# The close gate. Usage: factory/gate.sh <stage> <candidate> [evidence-ref]
# Run it from the result repository after the evidence commit. Only a GATE PASS
# line from this script lets the verifier post VERIFY PASS. See factory/gate.py.
set -euo pipefail
exec python3 "$(cd "$(dirname "$0")" && pwd)/gate.py" "$@"
