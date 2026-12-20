#!/usr/bin/env python3
"""Fail closed unless Claude's weekly UI budget covers a complete practice stage."""
from __future__ import annotations

import json
import os
import re
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path


BUFFER_PCT = Decimal("5")
DEFAULT_COSTS = Path(__file__).with_name("practice_weekly_costs.json")
# The submitted run the user approved (Dec 19) to start without a measured practice weekly
# cost: all four stages, in its one room. judged-20261220 stalled in stage 3 and stays a
# fallback; judged-20261221 is its fresh replacement. The override must name the result
# repository, and the room must be exposure-<result>. The five-hour guard still applies.
RISK_RESULTS = ("judged-20261220", "judged-20261221")


def report(message: str) -> None:
    print(f"[weekly_guard] {message}")


def percent(value: str, name: str, *, allow_zero: bool = True) -> Decimal:
    if not re.fullmatch(r"(?:100|[0-9]{1,2})(?:\.[0-9]{1,2})?", value):
        raise ValueError(f"{name} must be a percentage from 0 to 100")
    try:
        result = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(f"{name} must be a percentage from 0 to 100") from exc
    if result > 100 or (not allow_zero and result <= 0):
        raise ValueError(f"{name} must be a percentage from 0 to 100")
    return result


def main() -> int:
    if len(sys.argv) != 4 or sys.argv[1] not in {"1", "2", "3", "4"}:
        report("usage: weekly_usage_guard.py <stage 1..4> <result-name> <room-name>")
        return 64

    stage, result_name, room_name = sys.argv[1:]
    left_text = os.environ.get("WEEKLY_LEFT_PCT", "").strip()
    if not left_text:
        report("set WEEKLY_LEFT_PCT to the current percent remaining on Claude's weekly usage page. Nothing started.")
        return 2
    try:
        weekly_left = percent(left_text, "WEEKLY_LEFT_PCT")
    except ValueError as exc:
        report(f"{exc}. Nothing started.")
        return 64

    risk_override = os.environ.get("ALLOW_WEEKLY_LIMIT_RISK", "")
    if risk_override:
        if not (risk_override in RISK_RESULTS and result_name == risk_override
                and room_name == f"exposure-{risk_override}"):
            allowed = ", ".join(f"{r} in room exposure-{r}" for r in RISK_RESULTS)
            report(
                f"ALLOW_WEEKLY_LIMIT_RISK is limited to the judged runs {allowed}, "
                "named the same as RESULT_NAME; no other run may use it. Nothing started."
            )
            return 64
        report(
            f"weekly cost gate explicitly bypassed for {result_name} stage {stage}; current weekly display is "
            f"{weekly_left}% left. The five-hour guard still applies."
        )
        return 0

    costs_path = Path(os.environ.get("PRACTICE_WEEKLY_COSTS_FILE", str(DEFAULT_COSTS)))
    try:
        data = json.loads(costs_path.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        report(f"cannot read practice weekly cost data at {costs_path}: {exc}. Nothing started.")
        return 2

    stage_data = data.get("stages", {}).get(stage) if isinstance(data, dict) else None
    cost_text = stage_data.get("max_delta_pct") if isinstance(stage_data, dict) else None
    if cost_text is None or not isinstance(stage_data, dict) or stage_data.get("runs", 0) < 1:
        report(
            f"no measured full-stage weekly cost for stage {stage} in {costs_path}; "
            "record the largest isolated practice-stage weekly-percent delta first. "
            "Band's catalog USD estimate is not Claude plan usage. Nothing started."
        )
        return 2
    try:
        stage_cost = percent(str(cost_text), "practice max_delta_pct", allow_zero=False)
    except ValueError as exc:
        report(f"invalid practice cost for stage {stage} in {costs_path}: {exc}. Nothing started.")
        return 2

    required = stage_cost + BUFFER_PCT
    if weekly_left < required:
        report(
            f"weekly allowance has {weekly_left}% left; stage {stage} used up to "
            f"{stage_cost}% in isolated practice, plus a {BUFFER_PCT}% reserve requires "
            f"{required}%. Wait for the weekly reset or a lower-usage window. Nothing started."
        )
        return 2

    report(
        f"weekly allowance has {weekly_left}% left; stage {stage} practice maximum "
        f"{stage_cost}% plus {BUFFER_PCT}% reserve fits."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
