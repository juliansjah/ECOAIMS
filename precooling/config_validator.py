from __future__ import annotations

from precooling.config_models import PrecoolingSettings


def _parse_hhmm(value: str) -> tuple[int, int] | None:
    try:
        s = str(value).strip()
        if len(s) != 5 or s[2] != ":":
            return None
        hh = int(s[:2])
        mm = int(s[3:])
        if not (0 <= hh <= 23 and 0 <= mm <= 59):
            return None
        return hh, mm
    except Exception:
        return None


def validate_settings(settings: PrecoolingSettings) -> list[str]:
    errors: list[str] = []

    tw = settings.time_window
    h1 = _parse_hhmm(tw.earliest_allowed_start_time)
    h2 = _parse_hhmm(tw.latest_allowed_start_time)
    if h1 is None:
        errors.append("earliest_allowed_start_time invalid (expected HH:MM)")
    if h2 is None:
        errors.append("latest_allowed_start_time invalid (expected HH:MM)")
    if h1 is not None and h2 is not None:
        if (h1[0], h1[1]) >= (h2[0], h2[1]):
            errors.append("earliest_allowed_start_time must be earlier than latest_allowed_start_time")

    if tw.minimum_precooling_duration_min <= 0:
        errors.append("minimum_precooling_duration_min must be > 0")
    if tw.maximum_precooling_duration_min <= 0:
        errors.append("maximum_precooling_duration_min must be > 0")
    if tw.minimum_precooling_duration_min > tw.maximum_precooling_duration_min:
        errors.append("minimum_precooling_duration_min must be <= maximum_precooling_duration_min")

    c = settings.comfort
    if c.minimum_indoor_temperature_c >= c.maximum_indoor_temperature_c:
        errors.append("minimum_indoor_temperature_c must be < maximum_indoor_temperature_c")
    if c.minimum_rh_pct >= c.maximum_rh_pct:
        errors.append("minimum_rh_pct must be < maximum_rh_pct")

    e = settings.energy
    if e.battery_soc_min_for_precooling >= e.battery_soc_max_for_precooling:
        errors.append("battery_soc_min_for_precooling must be < battery_soc_max_for_precooling")

    hv = settings.hvac
    if hv.setpoint_lower_bound_c >= hv.setpoint_upper_bound_c:
        errors.append("setpoint_lower_bound_c must be < setpoint_upper_bound_c")
    if hv.rh_lower_bound_pct >= hv.rh_upper_bound_pct:
        errors.append("rh_lower_bound_pct must be < rh_upper_bound_pct")

    fb = settings.fallback
    if fb.enable_fallback:
        fb_t = _parse_hhmm(fb.fallback_start_time)
        if fb_t is None:
            errors.append("fallback_start_time invalid (expected HH:MM)")
        if fb.fallback_duration_min <= 0:
            errors.append("fallback_duration_min must be > 0")
        if not (hv.setpoint_lower_bound_c <= fb.fallback_temperature_c <= hv.setpoint_upper_bound_c):
            errors.append("fallback_temperature_c must be within HVAC setpoint bounds")
        if not (hv.rh_lower_bound_pct <= fb.fallback_rh_pct <= hv.rh_upper_bound_pct):
            errors.append("fallback_rh_pct must be within HVAC RH bounds")

    return errors


def is_valid_settings(settings: PrecoolingSettings) -> bool:
    return len(validate_settings(settings)) == 0
