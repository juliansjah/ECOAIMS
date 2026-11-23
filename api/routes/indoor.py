from __future__ import annotations

import csv
import hashlib
import os
from datetime import datetime, timezone
from io import StringIO
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field, AliasChoices
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.database import get_db, sqlite_busy_retry
from api.error_envelope import error_envelope
from api.models import IndoorIngestIdempotency, IndoorReading, IndoorReadingRejected
from api.rate_limit import limiter


def _is_truthy(value: str | None) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "y", "on"}


def _require_flag(flag: str) -> None:
    if not _is_truthy(os.getenv(flag)):
        raise HTTPException(status_code=503, detail=error_envelope(code="feature_disabled", message=f"{flag} is disabled"))


def _parse_timestamp_utc(value: Any) -> datetime:
    if isinstance(value, datetime):
        dt = value
    else:
        text = str(value or "").strip()
        if not text:
            raise ValueError("timestamp_utc is required")
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _sha256_text(value: str) -> str:
    h = hashlib.sha256()
    h.update(value.encode("utf-8"))
    return h.hexdigest()


class IndoorSensorRecord(BaseModel):
    timestamp_utc: datetime = Field(validation_alias=AliasChoices("timestamp_utc", "timestamp", "ts"))
    zone_id: str
    zone_temp_c: float = Field(validation_alias=AliasChoices("zone_temp_c", "temp_c", "temp", "temperature"))
    zone_rh_pct: float = Field(validation_alias=AliasChoices("zone_rh_pct", "rh_pct", "rh", "humidity"))
    co2_ppm: float | None = Field(default=None, validation_alias=AliasChoices("co2_ppm", "co2"))


class IndoorLivePayload(BaseModel):
    records: list[IndoorSensorRecord]
    source: str = "sensor_push"


class IndoorCsvUploadPayload(BaseModel):
    csv_text: str
    zone_id: str | None = None
    source: str = "csv_upload"


def register_indoor_routes(app: FastAPI) -> None:
    @app.post("/api/sensors/indoor-live")
    @limiter.limit("30/minute")
    def indoor_live_ingest(
        payload: IndoorLivePayload,
        request: Request,
        stream_id: str = Query(default="default"),
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
        db: Session = Depends(get_db),
    ):
        _require_flag("INDOOR_SENSOR_ENABLED")
        if not payload.records:
            raise HTTPException(status_code=400, detail=error_envelope(code="validation_error", message="records must not be empty"))

        normalized: list[dict[str, Any]] = []
        for rec in payload.records:
            zone_id = str(rec.zone_id or "").strip()
            if not zone_id:
                raise HTTPException(status_code=400, detail=error_envelope(code="validation_error", message="zone_id is required"))
            dt = _parse_timestamp_utc(rec.timestamp_utc)
            temp_c = float(rec.zone_temp_c)
            rh_pct = float(rec.zone_rh_pct)
            co2_ppm = None if rec.co2_ppm is None else float(rec.co2_ppm)
            if not (-50.0 <= temp_c <= 80.0):
                raise HTTPException(status_code=400, detail=error_envelope(code="validation_error", message="zone_temp_c out of range"))
            if not (0.0 <= rh_pct <= 100.0):
                raise HTTPException(status_code=400, detail=error_envelope(code="validation_error", message="zone_rh_pct out of range"))
            if co2_ppm is not None and not (200.0 <= co2_ppm <= 20000.0):
                raise HTTPException(status_code=400, detail=error_envelope(code="validation_error", message="co2_ppm out of range"))
            normalized.append(
                {
                    "zone_id": zone_id,
                    "timestamp_utc": dt,
                    "zone_temp_c": temp_c,
                    "zone_rh_pct": rh_pct,
                    "co2_ppm": co2_ppm,
                }
            )

        per_zone_last: dict[str, datetime] = {}
        for item in normalized:
            zid = str(item["zone_id"])
            ts = item["timestamp_utc"]
            prev = per_zone_last.get(zid)
            if prev is not None and ts <= prev:
                raise HTTPException(
                    status_code=400,
                    detail=error_envelope(code="validation_error", message="timestamps must be strictly increasing per zone within request"),
                )
            per_zone_last[zid] = ts

        request_fingerprint = _sha256_text(f"{stream_id}:{payload.source}:{[(x['zone_id'], x['timestamp_utc'].isoformat()) for x in normalized]}")
        ingest_key = str(idempotency_key or "").strip() or None
        if ingest_key is not None:
            existing = db.get(IndoorIngestIdempotency, ingest_key)
            if existing is not None:
                return {
                    "ok": True,
                    "ingest_key": ingest_key,
                    "replayed": True,
                    "source": "sensor_push",
                    "stream_id": stream_id,
                    "accepted": 0,
                    "request_sha256": existing.request_sha256,
                }

        def _write():
            if ingest_key is not None:
                row = IndoorIngestIdempotency(ingest_key=ingest_key, source="sensor_push", request_sha256=request_fingerprint, status="in_progress")
                db.add(row)
                db.flush()
            accepted = 0
            for item in normalized:
                db.add(
                    IndoorReading(
                        zone_id=item["zone_id"],
                        timestamp_utc=item["timestamp_utc"],
                        zone_temp_c=item["zone_temp_c"],
                        zone_rh_pct=item["zone_rh_pct"],
                        co2_ppm=item["co2_ppm"],
                        source="sensor_push",
                        ingest_key=ingest_key,
                    )
                )
                accepted += 1
            if ingest_key is not None:
                idem = db.get(IndoorIngestIdempotency, ingest_key)
                if idem is not None:
                    idem.status = "ok"
                    idem.response_json = {
                        "ok": True,
                        "ingest_key": ingest_key,
                        "replayed": False,
                        "source": "sensor_push",
                        "stream_id": stream_id,
                        "accepted": accepted,
                        "request_sha256": request_fingerprint,
                    }
            db.commit()
            return {"accepted": accepted}

        try:
            out = sqlite_busy_retry(_write)
        except IntegrityError:
            if ingest_key is not None:
                db.rollback()
                existing = db.get(IndoorIngestIdempotency, ingest_key)
                if existing is not None:
                    return {
                        "ok": True,
                        "ingest_key": ingest_key,
                        "replayed": True,
                        "source": "sensor_push",
                        "stream_id": stream_id,
                        "accepted": 0,
                        "request_sha256": existing.request_sha256,
                    }
            raise
        except Exception:
            db.rollback()
            raise

        return {
            "ok": True,
            "ingest_key": ingest_key,
            "replayed": False,
            "source": "sensor_push",
            "stream_id": stream_id,
            "accepted": int(out["accepted"]),
            "request_sha256": request_fingerprint,
        }

    @app.post("/api/indoor/csv/upload")
    @limiter.limit("10/minute")
    def indoor_csv_upload(
        request: Request,
        payload: IndoorCsvUploadPayload,
        stream_id: str = Query(default="default"),
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
        db: Session = Depends(get_db),
    ):
        _require_flag("INDOOR_CSV_ENABLED")
        text = str(payload.csv_text or "")
        if len(text.encode("utf-8", errors="ignore")) > 5_000_000:
            raise HTTPException(status_code=413, detail=error_envelope(code="payload_too_large", message="csv_text too large"))

        reader = csv.DictReader(StringIO(text))
        if reader.fieldnames is None:
            raise HTTPException(status_code=400, detail=error_envelope(code="validation_error", message="CSV header is required"))
        header = [str(h or "").strip() for h in reader.fieldnames]
        header_lc = {h.lower(): h for h in header if h}

        def _col(*names: str) -> str | None:
            for n in names:
                if n.lower() in header_lc:
                    return header_lc[n.lower()]
            return None

        ts_col = _col("timestamp_utc", "timestamp", "ts")
        zid_col = _col("zone_id", "zone")
        temp_col = _col("zone_temp_c", "temp_c", "temp", "temperature")
        rh_col = _col("zone_rh_pct", "rh_pct", "rh", "humidity")
        co2_col = _col("co2_ppm", "co2")

        missing = [k for k, v in {"timestamp": ts_col, "temp": temp_col, "rh": rh_col}.items() if v is None]
        if missing:
            raise HTTPException(status_code=400, detail=error_envelope(code="missing_columns", message="missing required columns", details={"missing": missing, "header": header}))

        rows: list[dict[str, Any]] = []
        rejected = 0
        zone_id = str(payload.zone_id or "").strip()
        for idx, row in enumerate(reader, start=2):
            try:
                zid = str((row.get(zid_col) if zid_col else None) or (zone_id or "")).strip()
                if not zid:
                    raise ValueError("zone_id is required")
                dt = _parse_timestamp_utc(row.get(ts_col))
                temp_c = float(row.get(temp_col) or "")
                rh_pct = float(row.get(rh_col) or "")
                co2_val = None
                if co2_col is not None and str(row.get(co2_col) or "").strip() != "":
                    co2_val = float(row.get(co2_col) or "")
                rows.append({"zone_id": zid, "timestamp_utc": dt, "zone_temp_c": temp_c, "zone_rh_pct": rh_pct, "co2_ppm": co2_val})
            except Exception as e:
                rejected += 1
                db.add(
                    IndoorReadingRejected(
                        zone_id=str(zone_id or "") or None,
                        timestamp_utc=None,
                        raw_payload={"row_number": idx, "row": row},
                        reason=str(e),
                        source="csv_upload",
                        ingest_key=idempotency_key,
                    )
                )

        if not rows:
            db.commit()
            raise HTTPException(status_code=400, detail=error_envelope(code="validation_error", message="no valid rows"))

        payload_fingerprint = _sha256_text(f"{stream_id}:{zone_id or ''}:{_sha256_text(text)}")
        ingest_key = str(idempotency_key or "").strip() or None
        if ingest_key is not None:
            existing = db.get(IndoorIngestIdempotency, ingest_key)
            if existing is not None:
                return {"ok": True, "ingest_key": ingest_key, "replayed": True, "source": "csv_upload", "stream_id": stream_id, "accepted": 0, "rejected": rejected}

        def _write():
            if ingest_key is not None:
                db.add(IndoorIngestIdempotency(ingest_key=ingest_key, source="csv_upload", request_sha256=payload_fingerprint, status="in_progress"))
                db.flush()
            accepted = 0
            for item in rows:
                db.add(
                    IndoorReading(
                        zone_id=item["zone_id"],
                        timestamp_utc=item["timestamp_utc"],
                        zone_temp_c=item["zone_temp_c"],
                        zone_rh_pct=item["zone_rh_pct"],
                        co2_ppm=item["co2_ppm"],
                        source="csv_upload",
                        ingest_key=ingest_key,
                    )
                )
                accepted += 1
            if ingest_key is not None:
                idem = db.get(IndoorIngestIdempotency, ingest_key)
                if idem is not None:
                    idem.status = "ok"
                    idem.response_json = {"ok": True, "ingest_key": ingest_key, "replayed": False, "source": "csv_upload", "stream_id": stream_id, "accepted": accepted, "rejected": rejected}
            db.commit()
            return {"accepted": accepted}

        try:
            out = sqlite_busy_retry(_write)
        except Exception:
            db.rollback()
            raise

        return {"ok": True, "ingest_key": ingest_key, "replayed": False, "source": "csv_upload", "stream_id": stream_id, "accepted": int(out["accepted"]), "rejected": int(rejected)}

    @app.get("/api/indoor/latest")
    @limiter.limit("60/minute")
    def indoor_latest(request: Request, zone_id: str = Query(...), db: Session = Depends(get_db)):
        if not (_is_truthy(os.getenv("INDOOR_SENSOR_ENABLED")) or _is_truthy(os.getenv("INDOOR_CSV_ENABLED"))):
            raise HTTPException(status_code=503, detail=error_envelope(code="feature_disabled", message="INDOOR feature is disabled"))
        zid = str(zone_id or "").strip()
        if not zid:
            raise HTTPException(status_code=400, detail=error_envelope(code="validation_error", message="zone_id is required"))

        def _read():
            row = (
                db.query(IndoorReading)
                .filter(IndoorReading.zone_id == zid)
                .order_by(IndoorReading.timestamp_utc.desc())
                .limit(1)
                .first()
            )
            return row

        row = sqlite_busy_retry(_read)
        if row is None:
            return {"ok": True, "zone_id": zid, "latest": None}
        return {
            "ok": True,
            "zone_id": zid,
            "latest": {
                "timestamp_utc": row.timestamp_utc.replace(tzinfo=timezone.utc).isoformat() if isinstance(row.timestamp_utc, datetime) else None,
                "zone_temp_c": float(row.zone_temp_c),
                "zone_rh_pct": float(row.zone_rh_pct),
                "co2_ppm": None if row.co2_ppm is None else float(row.co2_ppm),
                "source": str(row.source),
            },
        }
