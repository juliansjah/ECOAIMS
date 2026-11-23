from __future__ import annotations

from datetime import datetime

from precooling.contracts import PrecoolingCandidate, PrecoolingEngineInput
from precooling.config_service import get_precooling_config_service
from precooling.validator import ValidationIssue, is_valid


def should_fallback(issues: list[ValidationIssue], requested_scenario: str) -> bool:
    if not is_valid(issues):
        return True
    if requested_scenario not in {"baseline", "rule_based", "optimized"}:
        return True
    return False


def default_rule_based_candidate(horizon_start: datetime, zone_id: str | None = None) -> PrecoolingCandidate:
    cfg = get_precooling_config_service().get_active(zone_id)
    parts = None
    try:
        raw = str(cfg.fallback.fallback_start_time).strip()
        if len(raw) == 5 and raw[2] == ":":
            parts = (int(raw[:2]), int(raw[3:]))
    except Exception:
        parts = None
    if parts is None:
        parts = (6, 0)
    start = horizon_start.replace(hour=parts[0], minute=parts[1], second=0, microsecond=0)
    return PrecoolingCandidate(
        scenario="rule_based",
        start_time=start,
        duration_min=int(cfg.fallback.fallback_duration_min),
        temp_setpoint_c=float(cfg.fallback.fallback_temperature_c),
        rh_setpoint_pct=float(cfg.fallback.fallback_rh_pct),
    )


def fallback_candidate(payload: PrecoolingEngineInput) -> PrecoolingCandidate:
    ts = [p.timestamp for p in payload.weather]
    if not ts:
        return PrecoolingCandidate(scenario="baseline")
    return default_rule_based_candidate(ts[0], payload.zone_id)
