"""
AWS Store Layer — CRUD operations for WeatherObservation records.

This module provides the store (data-access) functions for persisting
and querying Automatic Weather System observations via SQLAlchemy.

Deduplication strategy
----------------------
``create_weather_observation`` implements **upsert‑by‑return**:

1. Query for an existing row matching ``station_id`` + ``timestamp``.
2. If found → update its columns with the incoming data and return it.
3. If not found → insert a new row.

This ensures idempotent ingestion: re‑submitting the same
``(station_id, timestamp)`` will never create a duplicate row.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Sequence

from sqlalchemy.orm import Session

from api.models import WeatherObservation


def create_weather_observation(
    db: Session,
    observation: dict[str, Any],
) -> WeatherObservation:
    """Persist a weather observation, deduplicating by (station_id, timestamp).

    Parameters
    ----------
    db : Session
        Active SQLAlchemy database session.
    observation : dict
        Canonical observation dict. Expected keys include:

        - station_id      (str)
        - timestamp       (datetime)
        - source          (str)
        - temperature     (float | None)
        - humidity        (float | None)
        - pressure        (float | None)
        - ghi             (float | None)
        - wind_speed      (float | None)
        - wind_direction  (float | None)
        - rainfall        (float | None)
        - battery_voltage (float | None)

        Optional keys:

        - quality_flag     (str)         — default "good"
        - quality_messages (list[str])   — default None
        - raw_payload      (dict | None) — default None

    Returns
    -------
    WeatherObservation
        The newly created or updated row.

    Notes
    -----
    Deduplication strategy: **update‑existing**.  If a row with the same
    ``station_id`` and ``timestamp`` already exists, all observation
    columns (temperature, humidity, etc.) are overwritten with the new
    values, while ``created_at`` keeps its original value.
    """
    station_id: str = observation["station_id"]
    ts: datetime = observation["timestamp"]

    # ── Check for existing row ──────────────────────────────────────
    existing: WeatherObservation | None = (
        db.query(WeatherObservation)
        .filter(
            WeatherObservation.station_id == station_id,
            WeatherObservation.timestamp == ts,
        )
        .first()
    )

    if existing is not None:
        # ── Update existing row ──────────────────────────────────────
        _apply_fields(existing, observation)
        db.flush()
        return existing

    # ── Insert new row ──────────────────────────────────────────────
    row = WeatherObservation(
        station_id=station_id,
        timestamp=ts,
        source=observation.get("source", "automatic_weather_system"),
        temperature=observation.get("temperature"),
        humidity=observation.get("humidity"),
        pressure=observation.get("pressure"),
        ghi=observation.get("ghi"),
        wind_speed=observation.get("wind_speed"),
        wind_direction=observation.get("wind_direction"),
        rainfall=observation.get("rainfall"),
        battery_voltage=observation.get("battery_voltage"),
        quality_flag=observation.get("quality_flag", "good"),
        quality_messages=observation.get("quality_messages"),
        raw_payload=observation.get("raw_payload"),
    )
    db.add(row)
    db.flush()
    return row


def _apply_fields(row: WeatherObservation, observation: dict[str, Any]) -> None:
    """Apply observation fields onto an existing WeatherObservation row."""
    row.source = observation.get("source", "automatic_weather_system")
    row.temperature = observation.get("temperature")
    row.humidity = observation.get("humidity")
    row.pressure = observation.get("pressure")
    row.ghi = observation.get("ghi")
    row.wind_speed = observation.get("wind_speed")
    row.wind_direction = observation.get("wind_direction")
    row.rainfall = observation.get("rainfall")
    row.battery_voltage = observation.get("battery_voltage")
    row.quality_flag = observation.get("quality_flag", "good")
    row.quality_messages = observation.get("quality_messages")
    row.raw_payload = observation.get("raw_payload")


def get_latest_weather_observations(
    db: Session,
    station_id: str,
    limit: int = 1,
) -> Sequence[WeatherObservation]:
    """Return the most recent *n* observations for a station.

    Parameters
    ----------
    db : Session
        Active SQLAlchemy database session.
    station_id : str
        The station to query.
    limit : int
        Maximum number of records to return (default 1).

    Returns
    -------
    Sequence[WeatherObservation]
        Rows ordered by ``timestamp`` descending.
    """
    return (
        db.query(WeatherObservation)
        .filter(WeatherObservation.station_id == station_id)
        .order_by(WeatherObservation.timestamp.desc())
        .limit(limit)
        .all()
    )


def get_weather_observations_range(
    db: Session,
    station_id: str,
    start: datetime,
    end: datetime,
) -> Sequence[WeatherObservation]:
    """Return observations for a station within a time range (inclusive).

    Parameters
    ----------
    db : Session
        Active SQLAlchemy database session.
    station_id : str
        The station to query.
    start : datetime
        Start of the time window (inclusive).
    end : datetime
        End of the time window (inclusive).

    Returns
    -------
    Sequence[WeatherObservation]
        Rows ordered by ``timestamp`` ascending.
    """
    return (
        db.query(WeatherObservation)
        .filter(
            WeatherObservation.station_id == station_id,
            WeatherObservation.timestamp >= start,
            WeatherObservation.timestamp <= end,
        )
        .order_by(WeatherObservation.timestamp.asc())
        .all()
    )