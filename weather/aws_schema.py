"""
AWS Weather Payload Schema — Pydantic model for Automatic Weather System data.

This model defines the expected structure of incoming AWS observations.
All meteorological fields are optional (None = missing) to allow partial
payloads, but station_id is required and must be a non-empty string.
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class AwsWeatherPayload(BaseModel):
    """Payload representing a single Automatic Weather System observation.

    Fields
    ------
    station_id : str
        Unique identifier for the weather station (must be non-empty).
    timestamp : datetime
        Observation timestamp. Should be timezone-aware when possible;
        naive datetimes are accepted but should be treated as UTC.
    temperature : float | None
        Air temperature in degrees Celsius.
    humidity : float | None
        Relative humidity in percent.
    pressure : float | None
        Atmospheric pressure in hPa.
    solar_radiation : float | None
        Global horizontal irradiance (GHI) in W/m².
    wind_speed : float | None
        Horizontal wind speed in m/s.
    wind_direction : float | None
        Wind direction in degrees from true north (0-360).
    rainfall : float | None
        Rainfall accumulation in mm.
    battery_voltage : float | None
        Station battery voltage in volts.
    """

    station_id: str = Field(..., min_length=1, description="Station identifier (must be non-empty)")
    timestamp: datetime = Field(..., description="Observation timestamp (prefer timezone-aware)")
    temperature: Optional[float] = Field(None, description="Air temperature (°C)")
    humidity: Optional[float] = Field(None, description="Relative humidity (%)")
    pressure: Optional[float] = Field(None, description="Atmospheric pressure (hPa)")
    solar_radiation: Optional[float] = Field(None, description="Solar radiation / GHI (W/m²)")
    wind_speed: Optional[float] = Field(None, description="Wind speed (m/s)")
    wind_direction: Optional[float] = Field(None, description="Wind direction (degrees)")
    rainfall: Optional[float] = Field(None, description="Rainfall (mm)")
    battery_voltage: Optional[float] = Field(None, description="Battery voltage (V)")

    @field_validator("station_id")
    @classmethod
    def station_id_must_not_be_blank(cls, v: str) -> str:
        """Ensure station_id is a non-empty string after stripping whitespace."""
        stripped = v.strip()
        if not stripped:
            raise ValueError("station_id must not be blank or whitespace-only")
        return stripped

    model_config = {
        "json_schema_extra": {
            "example": {
                "station_id": "AWS001",
                "timestamp": "2026-05-13T08:00:00+07:00",
                "temperature": 28.5,
                "humidity": 78.0,
                "pressure": 1009.3,
                "solar_radiation": 650.0,
                "wind_speed": 3.2,
                "wind_direction": 180.0,
                "rainfall": 0.0,
                "battery_voltage": 12.5,
            }
        }
    }