"""
Supply Weather Manual Upload API.

This route validates manual weather CSV uploads for Supply Forecasting.
It writes uploaded data to staging only and never overwrites production artifacts.

Endpoint
--------
POST /api/v1/forecast/supply/weather/upload/validate
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, HTTPException, UploadFile

from supply_forecasting.loader import (
    load_supply_weather_csv,
    to_daily_weather,
    validate_daily_weather,
)

router = APIRouter(
    prefix="/api/v1/forecast/supply/weather/upload",
    tags=["forecast-supply-weather-upload"],
)

STAGING_ROOT = Path("supply_forecasting/staging/weather_uploads")
RAW_DIR = STAGING_ROOT / "raw"
CANONICAL_HOURLY_DIR = STAGING_ROOT / "canonical_hourly"
DAILY_DIR = STAGING_ROOT / "daily"

MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 20 MB


def _safe_filename(filename: str | None) -> str:
    """Return a filesystem-safe filename."""
    raw = filename or "weather_upload.csv"
    name = Path(raw).name
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._")
    return name or "weather_upload.csv"


def _ensure_staging_dirs() -> None:
    for directory in [RAW_DIR, CANONICAL_HOURLY_DIR, DAILY_DIR]:
        directory.mkdir(parents=True, exist_ok=True)


@router.post(
    "/validate",
    summary="Validate manual weather CSV upload for supply forecasting",
    description=(
        "Accepts a NASA POWER-compatible weather CSV, stores it in staging, "
        "normalises it to canonical hourly weather, aggregates it to daily "
        "weather, and returns a validation report. This endpoint does not "
        "overwrite production artifacts."
    ),
)
async def validate_supply_weather_upload(
    file: UploadFile = File(...),
    station_id: str = "MANUAL_UPLOAD",
) -> dict[str, Any]:
    """Validate and stage a manual weather CSV upload."""
    _ensure_staging_dirs()

    filename = _safe_filename(file.filename)

    if not filename.lower().endswith(".csv"):
        raise HTTPException(
            status_code=400,
            detail={
                "code": "INVALID_FILE_TYPE",
                "message": "Only .csv files are accepted.",
                "filename": filename,
            },
        )

    content = await file.read()

    if not content:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "EMPTY_FILE",
                "message": "Uploaded CSV is empty.",
                "filename": filename,
            },
        )

    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail={
                "code": "FILE_TOO_LARGE",
                "message": "Uploaded CSV exceeds the 20 MB limit.",
                "filename": filename,
                "size_bytes": len(content),
                "max_bytes": MAX_UPLOAD_BYTES,
            },
        )

    uploaded_at = datetime.now(timezone.utc)
    upload_id = uploaded_at.strftime("%Y%m%dT%H%M%SZ")
    sha256 = hashlib.sha256(content).hexdigest()
    short_hash = sha256[:12]

    raw_path = RAW_DIR / f"{upload_id}_{short_hash}_{filename}"
    hourly_path = CANONICAL_HOURLY_DIR / f"{upload_id}_{short_hash}_canonical_hourly.csv"
    daily_path = DAILY_DIR / f"{upload_id}_{short_hash}_daily_weather.csv"

    raw_path.write_bytes(content)

    try:
        canonical_hourly = load_supply_weather_csv(raw_path)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "INVALID_WEATHER_CSV",
                "message": str(exc),
                "raw_staging_path": str(raw_path),
            },
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail={
                "code": "WEATHER_CSV_PROCESSING_ERROR",
                "message": str(exc),
                "raw_staging_path": str(raw_path),
            },
        ) from exc

    canonical_hourly = canonical_hourly.copy()
    canonical_hourly["source"] = "MANUAL_UPLOAD"
    canonical_hourly["station_id"] = station_id or "MANUAL_UPLOAD"

    daily_weather = to_daily_weather(canonical_hourly)
    validation = validate_daily_weather(daily_weather)

    canonical_hourly.to_csv(hourly_path, index=False)
    daily_weather.to_csv(daily_path, index=False)

    ready_for_rolling_30d = validation.get("rows", 0) >= 30

    return {
        "status": "validated",
        "channel": "manual_upload",
        "upload_id": upload_id,
        "filename": filename,
        "file_size_bytes": len(content),
        "sha256": sha256,
        "station_id": station_id or "MANUAL_UPLOAD",
        "staging": {
            "raw": str(raw_path),
            "canonical_hourly": str(hourly_path),
            "daily_weather": str(daily_path),
        },
        "canonical_hourly": {
            "rows": int(len(canonical_hourly)),
            "columns": list(canonical_hourly.columns),
            "start_timestamp": (
                canonical_hourly["timestamp"].min().isoformat()
                if not canonical_hourly.empty
                else None
            ),
            "end_timestamp": (
                canonical_hourly["timestamp"].max().isoformat()
                if not canonical_hourly.empty
                else None
            ),
        },
        "daily_weather": validation,
        "ready_for_rolling_30d": ready_for_rolling_30d,
        "production_artifacts_touched": False,
        "notes": [
            "Uploaded data is stored in staging only.",
            "Production artifacts are not overwritten.",
            "At least 30 daily rows are recommended before inference because rolling 30-day features are used.",
        ],
    }
