# Equivalent faults dropped from the batch

Two faults from the fa8eece0 batch are equivalent, not test gaps. They were superseded by corrected faults and are kept
in faults-superseded.txt for the record. Their rows in ../faults.csv (verdict missed, candidate fa8eece0) stay as written.

- REQ-7 (REQ-7.patch, lock removed and a sleep before the key lookup): in write_flow the code from the key lookup to storing
  the response is pure Python with no I/O, so under the GIL the window is effectively atomic. The verifier's probe: 20
  concurrent same-key POST /releases gave one 201 and identical responses; 20 concurrent same-release POSTs with different keys gave 1x201, 19x409.
  Replaced by REQ-7-wide-window.patch (sleep between the exploited check and its effect), caught by test_req_7_same_exploited_exactly_one.
- REQ-17 (REQ-17.patch, body validation moved after the key-format check): both checks return 422 validation_failed, so only the
  message text differs, and the spec does not define that text. Replaced by REQ-17-stale-after-state.patch (state check before stale_time),
  caught by test_req_17_order_stale_before_state.

Verifier check: round 2 verdict (evidence/stage-1/verifier/equivalent-faults-fa8eece0.md).
