"""
AWS Payload Normalizer — transforms AwsWeatherPayload into a canonical dict.

Mapping rules:
  - solar_radiation → ghi
  - All other fields keep their original names.
  - source is set to "automatic_weather_system".

No unit conversions are applied at this stage.
No database writes or forecasting calls are made.
"""

from __future__ import annotations

from typing import Any

from .aws_schema import AwsWeatherPayload


def normalize_aws_payload(payload: AwsWeatherPayload) -> dict[str, Any]:
    """Normalize an AwsWeatherPayload into a canonical observation dict.

    Parameters
    ----------
    payload : AwsWeatherPayload
        The validated AWS weather payload to normalize.

    Returns
    -------
    dict[str, Any]
        Canonical dictionary with the following keys:
            station_id      : str
            timestamp       : datetime
            temperature     : float | None
            humidity        : float | None
            pressure        : float | None
            ghi             : float | None   (mapped from solar_radiation)
            wind_speed      : float | None
            wind_direction  : float | None
            rainfall        : float | None
            battery_voltage : float | None
            source          : str   (always "automatic_weather_system")
    """
    canonical: dict[str, Any] = {
        "station_id": payload.station_id,
        "timestamp": payload.timestamp,
        "temperature": payload.temperature,
        "humidity": payload.humidity,
        "pressure": payload.pressure,
        "ghi": payload.solar_radiation,  # solar_radiation → ghi
        "wind_speed": payload.wind_speed,
        "wind_direction": payload.wind_direction,
        "rainfall": payload.rainfall,
        "battery_voltage": payload.battery_voltage,
        "source": "automatic_weather_system",
    }

    return canonical