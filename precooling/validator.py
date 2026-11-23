from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from precooling.contracts import PrecoolingEngineInput


class ValidationIssue:
    def __init__(self, code: str, message: str, severity: str = "warning") -> None:
        self.code = code
        self.message = message
        self.severity = severity

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "message": self.message, "severity": self.severity}


def validate_input(payload: PrecoolingEngineInput, freshness_minutes: int = 120) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []

    if len(payload.weather) == 0:
        issues.append(ValidationIssue("missing_weather", "weather array is empty", "error"))
    if len(payload.indoor) == 0:
        issues.append(ValidationIssue("missing_indoor", "indoor array is empty", "error"))

    ts_weather = [p.timestamp for p in payload.weather]
    ts_indoor = [p.timestamp for p in payload.indoor]

    if ts_weather and any(ts_weather[i] >= ts_weather[i + 1] for i in range(len(ts_weather) - 1)):
        issues.append(ValidationIssue("weather_not_sorted", "weather timestamps must be strictly increasing", "error"))
    if ts_indoor and any(ts_indoor[i] >= ts_indoor[i + 1] for i in range(len(ts_indoor) - 1)):
        issues.append(ValidationIssue("indoor_not_sorted", "indoor timestamps must be strictly increasing", "error"))

    now = datetime.now(timezone.utc)
    latest = max(ts_weather[-1] if ts_weather else now, ts_indoor[-1] if ts_indoor else now)
    age_minutes = (now - latest).total_seconds() / 60.0
    if age_minutes > freshness_minutes:
        issues.append(ValidationIssue("data_stale", f"latest timestamp is stale: {age_minutes:.0f} minutes", "warning"))

    if payload.hvac.temp_setpoint_min_c > payload.hvac.temp_setpoint_max_c:
        issues.append(ValidationIssue("hvac_temp_range", "hvac temp_setpoint_min_c > temp_setpoint_max_c", "error"))
    if payload.hvac.rh_min_pct > payload.hvac.rh_max_pct:
        issues.append(ValidationIssue("hvac_rh_range", "hvac rh_min_pct > rh_max_pct", "error"))

    if not (0 <= payload.battery_soc_min < payload.battery_soc_max <= 1):
        issues.append(ValidationIssue("battery_soc_range", "battery_soc_min/battery_soc_max invalid", "error"))

    for p in payload.weather[:5]:
        if p.outdoor_rh_pct < 0 or p.outdoor_rh_pct > 100:
            issues.append(ValidationIssue("weather_rh_range", "outdoor_rh_pct out of range", "error"))
            break

    return issues


def is_valid(issues: list[ValidationIssue]) -> bool:
    return all(i.severity != "error" for i in issues)

