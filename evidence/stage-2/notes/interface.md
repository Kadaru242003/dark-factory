# Interface seat, stage 2
- Done: stage-2/dashboard.py (REQ-24..30). Exposes DASHBOARD_HTML and render_dashboard() -> bytes. Builder serves GET /dashboard as text/html; charset=utf-8, no token.
- Page reads GET /summary and GET /exposures?limit=50[&ecosystem=X] with Authorization: Bearer <typed token>. 401/403 -> dashboard-error, fleet hidden.
- Check: evidence/stage-2/notes/ui_check.py (run in df-harness-runner, repo mounted at /repo) -> FAILS: none. Screenshots (desktop 1280, phone 390; before-open, error, many-rows, filtered-refreshed, empty) in evidence/stage-2/ui/.
- Next: re-run against the real service once builder serves /dashboard; fix any VERIFY FAIL on the page.
- Real-service check: evidence/stage-2/notes/ui_check_real.py passes (bad token error, 2 seeded exposures across plain/heron, ecosystem filter, no overflow at 1280/390); screenshots real-desktop.png, real-phone.png in evidence/stage-2/ui/.
