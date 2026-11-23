"""
AWS Quality Control — validates canonical weather observations.

Each observation is inspected against a set of physical range rules.
The result is a quality flag (good / suspect / bad) together with
descriptive messages explaining any issues found.

Principles:
  - Missing (None) fields are not penalised — only present values are checked.
  - Extreme values are flagged suspect or bad according to severity.
  - No observations are discarded at this stage.
"""

from __future__ import annotations

from typing import Any


def quality_check_weather_observation(obs: dict[str, Any]) -> dict[str, Any]:
    """Run quality-control rules on a canonical weather observation dict.

    Parameters
    ----------
    obs : dict
        A canonical observation dict as produced by
        ``normalize_aws_payload()``. Must contain at minimum the keys
        ``station_id`` and ``timestamp``.

    Returns
    -------
    dict
        ``quality_flag`` : "good" | "suspect" | "bad"
            Overall data quality.
        ``quality_messages`` : list[str]
            Human-readable descriptions of any issues found (empty if good).
    """
    messages: list[str] = []

    # --- Structural checks (always performed) ---

    station_id = obs.get("station_id")
    if not station_id or (isinstance(station_id, str) and not station_id.strip()):
        messages.append("station_id is missing or empty")

    timestamp = obs.get("timestamp")
    if timestamp is None:
        messages.append("timestamp is missing")

    # --- Field-level range checks (only when value is not None) ---

    ghi = obs.get("ghi")
    if ghi is not None:
        if ghi < 0:
            messages.append(f"ghi is negative ({ghi:.2f} W/m²) — bad")

    humidity = obs.get("humidity")
    if humidity is not None:
        if humidity < 0 or humidity > 100:
            messages.append(
                f"humidity out of range 0-100% ({humidity:.2f}%) — bad"
            )

    wind_speed = obs.get("wind_speed")
    if wind_speed is not None:
        if wind_speed < 0:
            messages.append(f"wind_speed is negative ({wind_speed:.2f} m/s) — bad")

    wind_direction = obs.get("wind_direction")
    if wind_direction is not None:
        if wind_direction < 0 or wind_direction > 360:
            messages.append(
                f"wind_direction out of range 0-360° ({wind_direction:.2f}°) — bad"
            )

    pressure = obs.get("pressure")
    if pressure is not None:
        if pressure < 800 or pressure > 1100:
            messages.append(
                f"pressure out of plausible range 800-1100 hPa ({pressure:.2f} hPa)"
            )
            if pressure < 500 or pressure > 1200:
                messages[-1] += " — bad"
            else:
                messages[-1] += " — suspect"

    temperature = obs.get("temperature")
    if temperature is not None:
        if temperature < -50 or temperature > 60:
            messages.append(
                f"temperature out of plausible range -50..60°C ({temperature:.2f}°C)"
            )
            if temperature < -70 or temperature > 80:
                messages[-1] += " — bad"
            else:
                messages[-1] += " — suspect"

    rainfall = obs.get("rainfall")
    if rainfall is not None:
        if rainfall < 0:
            messages.append(f"rainfall is negative ({rainfall:.2f} mm) — bad")

    # --- Determine overall quality flag ---

    quality_flag: str = "good"
    if messages:
        # If any message ends with "— bad", the overall flag is "bad".
        bad_issues = [m for m in messages if m.endswith(" — bad")]
        if bad_issues:
            quality_flag = "bad"
        else:
            quality_flag = "suspect"

    return {
        "quality_flag": quality_flag,
        "quality_messages": messages,
    }