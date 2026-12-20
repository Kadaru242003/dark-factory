# Verifier check of the two faults missed in round 2 (candidate fa8eece0)

REQ-7.patch (lock removed, sleep(0.05) in write_flow before the key lookup): I applied it to a copy of fa8eece and ran server.py on the host.
- test_concurrency + test_extra: 29 tests OK (missed, as the ledger says).
- Probe: 20 concurrent POST /releases with the same key gave a single 201 status, all identical. 20 concurrent POST /advisories with the same key gave 1 distinct response.
  20 concurrent POST /releases of the same release under different keys gave 1x201 and 19x409. The export journal has one effect per release.
- Why: from the key lookup to storing the response, the code is pure Python with no I/O, so under the GIL it runs effectively atomically. The sleep is before that window.
  The race this fault opens is real but not observable in practice, so the fault is effectively equivalent. The auditor's replacement, REQ-7-wide-window.patch,
  sleeps inside execute(), which opens the window, and the suite catches it.
REQ-17.patch (body validation moved after the key-format check): spec §2 makes a bad body and a missing or invalid key both `422 validation_failed`.
  Only the message text differs, and the spec does not define that text. The fault is equivalent. The replacement REQ-17-stale-after-state.patch is caught.
