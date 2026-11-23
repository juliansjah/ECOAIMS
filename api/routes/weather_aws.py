"""
AWS Realtime Endpoints — FastAPI router for Automatic Weather System.

Phase 1C-B1: Router definition only (not yet registered in app_factory).

Endpoints
---------
POST /api/v1/weather/aws/ingest   — Ingest a single AWS observation
GET  /api/v1/weather/aws/latest   — Get latest observations for a station
GET  /api/v1/weather/aws/range    — Get observations within a time range
GET  /api/v1/weather/aws/daily    — Get daily aggregated data for a station
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Sequence

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from api.database import get_db, sqlite_busy_retry
from api.error_envelope import error_envelope
from api.models import WeatherObservation
from weather.aws_normalizer import normalize_aws_payload
from weather.aws_quality_control import quality_check_weather_observation
from weather.aws_schema import AwsWeatherPayload
from weather.aws_aggregator import aggregate_aws_to_daily
from weather.aws_store import (
    create_weather_observation,
    get_latest_weather_observations,
    get_weather_observations_range,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/weather/aws", tags=["weather-aws"])


# ── Internal helpers ────────────────────────────────────────────────────────


def _observation_to_dict(obs: WeatherObservation) -> dict[str, Any]:
    """Convert a WeatherObservation ORM row to a serialisable dict.

    All datetime values are returned as ISO-8601 strings.
    """
    return {
        "id": obs.id,
        "station_id": obs.station_id,
        "timestamp": obs.timestamp.isoformat() if obs.timestamp else None,
        "source": obs.source,
        "temperature": obs.temperature,
        "humidity": obs.humidity,
        "pressure": obs.pressure,
        "ghi": obs.ghi,
        "wind_speed": obs.wind_speed,
        "wind_direction": obs.wind_direction,
        "rainfall": obs.rainfall,
        "battery_voltage": obs.battery_voltage,
        "quality_flag": obs.quality_flag,
        "quality_messages": obs.quality_messages,
        "created_at": obs.created_at.isoformat() if obs.created_at else None,
    }


def _parse_datetime_query(value: str, label: str) -> datetime:
    """Parse an ISO-8601 datetime string from query parameters.

    Raises HTTPException(422) if the value cannot be parsed.
    """
    try:
        return datetime.fromisoformat(value)
    except (ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=422,
            detail=error_envelope(
                code="INVALID_DATETIME",
                message=f"{label} must be a valid ISO-8601 datetime string",
                details={"field": label, "received": value, "parse_error": str(exc)},
            ),
        ) from exc


# ── POST /ingest ────────────────────────────────────────────────────────────


@router.post(
    "/ingest",
    summary="Ingest a single AWS weather observation",
    description=(
        "Accepts an AWS weather payload, normalises it, runs quality "
        "control checks, and persists it. Duplicate (station, timestamp) "
        "pairs are updated in-place (idempotent)."
    ),
)
def ingest_observation(
    payload: AwsWeatherPayload,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Normalise, validate quality, and store an AWS observation."""
    # ── Normalise ────────────────────────────────────────────────────
    canonical = normalize_aws_payload(payload)

    # ── Quality control ──────────────────────────────────────────────
    qc_result = quality_check_weather_observation(canonical)
    canonical["quality_flag"] = qc_result["quality_flag"]
    canonical["quality_messages"] = qc_result["quality_messages"]

    # ── Attach raw payload for audit trail ───────────────────────────
    canonical["raw_payload"] = payload.model_dump(mode="json")

    # ── Persist with SQLite busy retry ───────────────────────────────
    def _persist() -> WeatherObservation:
        return create_weather_observation(db, canonical)

    try:
        row = sqlite_busy_retry(_persist)
    except Exception as exc:
        logger.exception("Failed to persist weather observation")
        raise HTTPException(
            status_code=500,
            detail=error_envelope(
                code="STORE_ERROR",
                message="Failed to persist weather observation",
                details={"error": str(exc)},
            ),
        ) from exc

    logger.info(
        "AWS observation ingested station=%s timestamp=%s flag=%s id=%d",
        row.station_id,
        row.timestamp,
        row.quality_flag,
        row.id,
    )

    return {
        "ok": True,
        "id": row.id,
        "station_id": row.station_id,
        "timestamp": row.timestamp.isoformat() if row.timestamp else None,
        "quality_flag": row.quality_flag,
        "quality_messages": row.quality_messages or [],
    }


# ── GET /latest ─────────────────────────────────────────────────────────────


@router.get(
    "/latest",
    summary="Get the latest observations for a station",
    description=(
        "Returns the most recent *n* weather observations for a given "
        "station, ordered by timestamp descending."
    ),
)
def latest_observations(
    station_id: str = Query(..., min_length=1, description="Station identifier"),
    limit: int = Query(
        default=1,
        ge=1,
        le=500,
        description="Maximum number of records to return (1–500)",
    ),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return the most recent observations for a station."""
    if not station_id.strip():
        raise HTTPException(
            status_code=422,
            detail=error_envelope(
                code="INVALID_STATION_ID",
                message="station_id must be a non-empty string",
                details={"field": "station_id", "received": station_id},
            ),
        )

    def _query() -> Sequence[WeatherObservation]:
        return get_latest_weather_observations(db, station_id=station_id, limit=limit)

    try:
        rows = sqlite_busy_retry(_query)
    except Exception as exc:
        logger.exception("Failed to query latest observations for station=%s", station_id)
        raise HTTPException(
            status_code=500,
            detail=error_envelope(
                code="QUERY_ERROR",
                message="Failed to query latest observations",
                details={"station_id": station_id, "error": str(exc)},
            ),
        ) from exc

    data = [_observation_to_dict(r) for r in rows]

    return {
        "ok": True,
        "station_id": station_id,
        "count": len(data),
        "data": data,
    }


# ── GET /range ──────────────────────────────────────────────────────────────


@router.get(
    "/range",
    summary="Get observations within a time range",
    description=(
        "Returns all observations for a given station within the "
        "specified time window, ordered by timestamp ascending."
    ),
)
def range_observations(
    station_id: str = Query(..., min_length=1, description="Station identifier"),
    start: str = Query(..., description="Start of time window (ISO-8601, inclusive)"),
    end: str = Query(..., description="End of time window (ISO-8601, inclusive)"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return observations for a station within a time range."""
    # ── Validate station_id ──────────────────────────────────────────
    if not station_id.strip():
        raise HTTPException(
            status_code=422,
            detail=error_envelope(
                code="INVALID_STATION_ID",
                message="station_id must be a non-empty string",
                details={"field": "station_id", "received": station_id},
            ),
        )

    # ── Parse datetime params ────────────────────────────────────────
    start_dt = _parse_datetime_query(start, "start")
    end_dt = _parse_datetime_query(end, "end")

    if start_dt > end_dt:
        raise HTTPException(
            status_code=422,
            detail=error_envelope(
                code="INVALID_RANGE",
                message="start must not be after end",
                details={
                    "start": start,
                    "end": end,
                },
            ),
        )

    # ── Query ────────────────────────────────────────────────────────
    def _query() -> Sequence[WeatherObservation]:
        return get_weather_observations_range(
            db, station_id=station_id, start=start_dt, end=end_dt,
        )

    try:
        rows = sqlite_busy_retry(_query)
    except Exception as exc:
        logger.exception(
            "Failed to query range observations station=%s start=%s end=%s",
            station_id,
            start,
            end,
        )
        raise HTTPException(
            status_code=500,
            detail=error_envelope(
                code="QUERY_ERROR",
                message="Failed to query observations by range",
                details={
                    "station_id": station_id,
                    "start": start,
                    "end": end,
                    "error": str(exc),
                },
            ),
        ) from exc

    data = [_observation_to_dict(r) for r in rows]

    return {
        "ok": True,
        "station_id": station_id,
        "start": start,
        "end": end,
        "count": len(data),
        "data": data,
    }


# ── GET /daily ──────────────────────────────────────────────────────────────


@router.get(
    "/daily",
    summary="Get daily aggregated AWS weather data for a station",
    description=(
        "Aggregates AWS realtime observations for a given station and "
        "calendar date into daily canonical format compatible with "
        "Forecasting Supply PV and WT. Returns daily statistics including "
        "GHI (kWh/m²), temperature, humidity, wind, pressure, and rainfall."
    ),
)
def daily_aggregation(
    date: str = Query(
        ..., description="Target date in YYYY-MM-DD format (UTC)",
    ),
    station_id: str = Query(
        ..., min_length=1, description="Station identifier",
    ),
    include_bad: bool = Query(
        default=False,
        description="If true, include bad-quality data in aggregation statistics",
    ),
    expected_interval_minutes: int | None = Query(
        default=None,
        description=(
            "Expected sampling interval in minutes for coverage ratio "
            "computation (default: 60 = hourly). When the AWS station "
            "transmits every 10 minutes, pass 10 to get a more granular "
            "coverage assessment."
        ),
    ),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return daily aggregated weather data for a station."""
    # ── Validate station_id ──────────────────────────────────────────
    if not station_id.strip():
        raise HTTPException(
            status_code=422,
            detail=error_envelope(
                code="INVALID_STATION_ID",
                message="station_id must be a non-empty string",
                details={"field": "station_id", "received": station_id},
            ),
        )

    # ── Validate date format ─────────────────────────────────────────
    try:
        parsed_date = datetime.strptime(date, "%Y-%m-%d").date()
    except (ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=422,
            detail=error_envelope(
                code="INVALID_DATE",
                message="date must be a valid YYYY-MM-DD format",
                details={"field": "date", "received": date, "parse_error": str(exc)},
            ),
        ) from exc

    # ── Validate expected_interval_minutes ───────────────────────────
    if expected_interval_minutes is not None and expected_interval_minutes <= 0:
        raise HTTPException(
            status_code=422,
            detail=error_envelope(
                code="INVALID_INTERVAL",
                message="expected_interval_minutes must be a positive integer",
                details={"field": "expected_interval_minutes", "received": expected_interval_minutes},
            ),
        )

    # ── Aggregate ────────────────────────────────────────────────────
    def _aggregate() -> dict[str, Any]:
        return aggregate_aws_to_daily(
            db,
            station_id=station_id,
            target_date=parsed_date,
            include_bad=include_bad,
            expected_interval_minutes=expected_interval_minutes,
        )

    try:
        result = sqlite_busy_retry(_aggregate)
    except Exception as exc:
        logger.exception(
            "Failed to aggregate daily data station=%s date=%s",
            station_id,
            date,
        )
        raise HTTPException(
            status_code=500,
            detail=error_envelope(
                code="AGGREGATION_ERROR",
                message="Failed to aggregate daily weather data",
                details={"station_id": station_id, "date": date, "error": str(exc)},
            ),
        ) from exc

    return result
