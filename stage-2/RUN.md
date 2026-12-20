# Exposure stage 2

Build and start (no network needed at run time; the stdlib-only Python service has no dependencies):

    docker build -t exposure-stage2 .
    docker run --rm -e PORT=8080 -p 8080:8080 exposure-stage2

State is a fsynced journal in `/data` (declared as a volume, override with `DATA_DIR`). Each response is sent
only after its journal line is on disk, so a killed container restarts with every answer still true, including
stored Idempotency-Key responses. `GET /_test/export` returns that journal plus a digest; `POST /_test/import`
replays it.

Files: `server.py` (HTTP, validation, state), `versions.py` (versions, ranges), `planner_policy.py` (plan selection).
