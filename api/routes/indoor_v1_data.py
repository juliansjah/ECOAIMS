from __future__ import annotations

import hashlib
import json
import os
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, AliasChoices
from sqlalchemy.orm import Session

from api.database import get_db, sqlite_busy_retry
from api.error_envelope import error_envelope
from api.models import IndoorIngestIdempotency, IndoorReading, IndoorReadingRejected
from api.rate_limit import limiter


def _is_truthy(value: str | None) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "y", "on"}


def _indoor_enabled() -> bool:
    return _is_truthy(os.getenv("INDOOR_SENSOR_ENABLED")) or _is_truthy(os.getenv("INDOOR_CSV_ENABLED"))


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _parse_int(value: str | None, default: int) -> int:
    try:
        return int(str(value or "").strip())
    except Exception:
        return int(default)


def _parse_float(value: str | None, default: float) -> float:
    try:
        return float(str(value or "").strip())
    except Exception:
        return float(default)


def _hash_json(value: Any) -> str:
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)
    h = hashlib.sha256()
    h.update(text.encode("utf-8"))
    return h.hexdigest()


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


class _CircuitBreaker:
    def __init__(self) -> None:
        self._failures = 0
        self._open_until_s: float | None = None

    def allow(self) -> tuple[bool, int]:
        now = time.time()
        if self._open_until_s is None:
            return True, 0
        if now >= self._open_until_s:
            self._open_until_s = None
            self._failures = 0
            return True, 0
        return False, max(1, int(self._open_until_s - now))

    def record_success(self) -> None:
        self._failures = 0
        self._open_until_s = None

    def record_failure(self) -> None:
        threshold = max(1, _parse_int(os.getenv("INDOOR_V1_DB_CB_FAIL_THRESHOLD"), 6))
        open_s = max(1, _parse_int(os.getenv("INDOOR_V1_DB_CB_OPEN_S"), 30))
        self._failures += 1
        if self._failures >= threshold:
            self._open_until_s = time.time() + float(open_s)


_db_cb = _CircuitBreaker()


class _ZoneRateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = {}

    def check(self, zone_id: str) -> tuple[bool, int]:
        limit = max(1, _parse_int(os.getenv("INDOOR_V1_ZONE_RATE_LIMIT_PER_MIN"), 60))
        window_s = 60.0
        now = time.time()
        dq = self._hits.get(zone_id)
        if dq is None:
            dq = deque()
            self._hits[zone_id] = dq
        cutoff = now - window_s
        while dq and dq[0] < cutoff:
            dq.popleft()
        if len(dq) >= limit:
            retry_after = max(1, int(window_s - (now - dq[0])))
            return False, retry_after
        dq.append(now)
        return True, 0


_zone_rl = _ZoneRateLimiter()


def _admin_bypass(admin_key: str | None) -> bool:
    expected = str(os.getenv("INDOOR_ADMIN_API_KEY") or "").strip()
    if not expected:
        return False
    return str(admin_key or "").strip() == expected


class IndoorRawRecord(BaseModel):
    zone_id: str
    timestamp_utc: datetime | None = Field(default=None, validation_alias=AliasChoices("timestamp_utc", "timestamp"))
    timestamp_local: datetime | None = None
    utc_offset_minutes: int | None = None
    zone_temp_c: float = Field(validation_alias=AliasChoices("zone_temp_c", "temp_c", "temp", "temperature"))
    zone_rh_pct: float = Field(validation_alias=AliasChoices("zone_rh_pct", "rh_pct", "rh", "humidity"))
    co2_ppm: float | None = Field(default=None, validation_alias=AliasChoices("co2_ppm", "co2"))


class IndoorRawPayload(BaseModel):
    records: list[IndoorRawRecord]
    source: str = "api_v1_raw"


def register_indoor_v1_data_routes(app: FastAPI) -> None:
    @app.post("/api/v1/data/indoor/raw")
    @limiter.limit("30/minute")
    def indoor_v1_raw(
        payload: IndoorRawPayload,
        request: Request,
        stream_id: str = Query(default="default"),
        x_request_id: str | None = Header(default=None, alias="X-Request-ID"),
        admin_key: str | None = Header(default=None, alias="X-Indoor-Admin-Key"),
        db: Session = Depends(get_db),
    ):
        if not _indoor_enabled():
            raise HTTPException(status_code=503, detail=error_envelope(code="feature_disabled", message="INDOOR feature is disabled"))

        cb_ok, cb_retry = _db_cb.allow()
        if not cb_ok:
            return JSONResponse(
                status_code=503,
                headers={"Retry-After": str(cb_retry)},
                content=error_envelope(code="db_circuit_open", message="DB circuit breaker is open", details={"retry_after_s": cb_retry}),
            )

        req_id = str(x_request_id or "").strip()
        if not req_id:
            raise HTTPException(status_code=400, detail=error_envelope(code="missing_request_id", message="X-Request-ID is required"))

        max_batch = max(1, _parse_int(os.getenv("INDOOR_V1_MAX_BATCH"), 200))
        if len(payload.records) < 1 or len(payload.records) > max_batch:
            raise HTTPException(
                status_code=400,
                detail=error_envelope(code="invalid_batch_size", message="invalid batch size", details={"max_batch": max_batch}),
            )

        is_admin = _admin_bypass(admin_key)
        drift_min = max(1.0, _parse_float(os.getenv("INDOOR_V1_DRIFT_MINUTES"), 15.0))
        drift_td = timedelta(minutes=float(drift_min))
        now = _now_utc()

        normalized_records: list[dict[str, Any]] = []
        rejected: list[dict[str, Any]] = []
        accepted = 0

        for rec in payload.records:
            raw = rec.model_dump(mode="json")
            try:
                zid = str(rec.zone_id or "").strip()
                if not zid:
                    raise ValueError("zone_id is required")
                ts_utc: datetime | None = None
                if rec.timestamp_utc is not None:
                    ts_utc = _parse_timestamp_utc(rec.timestamp_utc)
                elif rec.timestamp_local is not None and rec.utc_offset_minutes is not None:
                    local = _parse_timestamp_utc(rec.timestamp_local)
                    ts_utc = local - timedelta(minutes=int(rec.utc_offset_minutes))
                    ts_utc = ts_utc.replace(tzinfo=timezone.utc)
                else:
                    raise ValueError("timestamp_utc or (timestamp_local + utc_offset_minutes) is required")

                temp_c = float(rec.zone_temp_c)
                rh_pct = float(rec.zone_rh_pct)
                co2_ppm = None if rec.co2_ppm is None else float(rec.co2_ppm)

                if not (-50.0 <= temp_c <= 80.0):
                    raise ValueError("zone_temp_c out of range")
                if not (0.0 <= rh_pct <= 100.0):
                    raise ValueError("zone_rh_pct out of range")
                if co2_ppm is not None and not (200.0 <= co2_ppm <= 20000.0):
                    raise ValueError("co2_ppm out of range")

                drift = ts_utc - now
                if abs(drift) > drift_td and not is_admin:
                    raise ValueError(f"timestamp drift exceeds {drift_min} minutes")

                rl_ok, retry_after = _zone_rl.check(zid)
                if not rl_ok and not is_admin:
                    raise HTTPException(
                        status_code=429,
                        detail=error_envelope(code="rate_limited", message="rate limit exceeded", details={"zone_id": zid}),
                        headers={"Retry-After": str(retry_after)},
                    )

                normalized_records.append(
                    {
                        "zone_id": zid,
                        "timestamp_utc": ts_utc.isoformat(),
                        "zone_temp_c": temp_c,
                        "zone_rh_pct": rh_pct,
                        "co2_ppm": co2_ppm,
                    }
                )
            except HTTPException:
                raise
            except Exception as e:
                rejected.append({"raw": raw, "reason": str(e)})

        request_hash = _hash_json({"stream_id": stream_id, "source": payload.source, "records": normalized_records})
        window_h = max(1, _parse_int(os.getenv("INDOOR_V1_IDEMPOTENCY_WINDOW_H"), 24))
        window_td = timedelta(hours=int(window_h))

        def _get_idem():
            return db.get(IndoorIngestIdempotency, req_id)

        existing = sqlite_busy_retry(_get_idem)
        if existing is not None:
            age = now - (existing.created_at.replace(tzinfo=timezone.utc) if isinstance(existing.created_at, datetime) else now)
            if age <= window_td:
                if str(existing.request_sha256) != request_hash:
                    raise HTTPException(status_code=409, detail=error_envelope(code="idempotency_conflict", message="X-Request-ID reused with different payload"))
                resp = dict(existing.response_json or {})
                resp["replayed"] = True
                return resp
            def _delete_old():
                db.delete(existing)
                db.commit()
            sqlite_busy_retry(_delete_old)

        def _write():
            db.add(IndoorIngestIdempotency(ingest_key=req_id, source="api_v1_raw", request_sha256=request_hash, status="in_progress"))
            db.flush()
            nonlocal accepted
            for item in normalized_records:
                db.add(
                    IndoorReading(
                        zone_id=item["zone_id"],
                        timestamp_utc=_parse_timestamp_utc(item["timestamp_utc"]),
                        zone_temp_c=float(item["zone_temp_c"]),
                        zone_rh_pct=float(item["zone_rh_pct"]),
                        co2_ppm=item["co2_ppm"],
                        source="api_v1_raw",
                        ingest_key=req_id,
                    )
                )
                accepted += 1
            for rej in rejected:
                db.add(
                    IndoorReadingRejected(
                        zone_id=str(rej.get("raw", {}).get("zone_id") or "") or None,
                        timestamp_utc=None,
                        raw_payload=rej.get("raw"),
                        reason=str(rej.get("reason") or "rejected"),
                        source="api_v1_raw",
                        ingest_key=req_id,
                    )
                )
            resp = {
                "ok": True,
                "replayed": False,
                "request_id": req_id,
                "request_sha256": request_hash,
                "stream_id": stream_id,
                "accepted": int(accepted),
                "rejected": int(len(rejected)),
                "drift_minutes": float(drift_min),
            }
            idem = db.get(IndoorIngestIdempotency, req_id)
            if idem is not None:
                idem.status = "ok"
                idem.response_json = dict(resp)
            db.commit()
            return resp

        try:
            out = sqlite_busy_retry(_write)
        except Exception as e:
            _db_cb.record_failure()
            db.rollback()
            raise HTTPException(status_code=503, detail=error_envelope(code="db_error", message=str(e)))
        _db_cb.record_success()
        return out

    @app.get("/api/v1/data/indoor/latest")
    @limiter.limit("60/minute")
    def indoor_v1_latest(
        request: Request,
        zone_id: str = Query(...),
        db: Session = Depends(get_db),
    ):
        if not _indoor_enabled():
            raise HTTPException(status_code=503, detail=error_envelope(code="feature_disabled", message="INDOOR feature is disabled"))

        cb_ok, cb_retry = _db_cb.allow()
        if not cb_ok:
            return JSONResponse(
                status_code=503,
                headers={"Retry-After": str(cb_retry)},
                content=error_envelope(code="db_circuit_open", message="DB circuit breaker is open", details={"retry_after_s": cb_retry}),
            )

        zid = str(zone_id or "").strip()
        if not zid:
            raise HTTPException(status_code=400, detail=error_envelope(code="validation_error", message="zone_id is required"))

        def _read():
            return (
                db.query(IndoorReading)
                .filter(IndoorReading.zone_id == zid)
                .order_by(IndoorReading.timestamp_utc.desc())
                .limit(1)
                .first()
            )

        try:
            row = sqlite_busy_retry(_read)
        except Exception as e:
            _db_cb.record_failure()
            raise HTTPException(status_code=503, detail=error_envelope(code="db_error", message=str(e)))
        _db_cb.record_success()

        if row is None:
            return {"ok": True, "zone_id": zid, "latest": None}
        ts = row.timestamp_utc
        ts_iso = ts.replace(tzinfo=timezone.utc).isoformat() if isinstance(ts, datetime) else None
        return {
            "ok": True,
            "zone_id": zid,
            "latest": {
                "timestamp_utc": ts_iso,
                "zone_temp_c": float(row.zone_temp_c),
                "zone_rh_pct": float(row.zone_rh_pct),
                "co2_ppm": None if row.co2_ppm is None else float(row.co2_ppm),
                "source": str(row.source),
                "ingest_key": str(row.ingest_key) if row.ingest_key is not None else None,
            },
        }

    @app.get("/api/v1/data/indoor/timeseries")
    @limiter.limit("30/minute")
    def indoor_v1_timeseries(
        request: Request,
        zone_id: str = Query(...),
        hours: int = Query(default=24, ge=1, le=168, description="Number of hours to look back (1-168, default 24)"),
        max_points: int = Query(default=500, ge=10, le=5000, description="Maximum points after downsampling (10-5000, default 500)"),
        db: Session = Depends(get_db),
    ):
        """
        Get timeseries data for a specific zone within the given time window.
        Downsampled to max 500 points by default.
        
        Parameters:
        - zone_id: Zone identifier (required)
        - hours: Number of hours to look back (1-168, default 24)
        - max_points: Maximum points after downsampling (10-5000, default 500)
        
        Returns: Zone ID and ordered points array sorted by timestamp ascending.
        Returns 503 if INDOOR_SENSOR_ENABLED=false.
        """
        # Strict check: only INDOOR_SENSOR_ENABLED (not CSV mode)
        if not _is_truthy(os.getenv("INDOOR_SENSOR_ENABLED")):
            raise HTTPException(status_code=503, detail=error_envelope(code="feature_disabled", message="INDOOR_SENSOR feature is disabled"))

        cb_ok, cb_retry = _db_cb.allow()
        if not cb_ok:
            return JSONResponse(
                status_code=503,
                headers={"Retry-After": str(cb_retry)},
                content=error_envelope(code="db_circuit_open", message="DB circuit breaker is open", details={"retry_after_s": cb_retry}),
            )

        zid = str(zone_id or "").strip()
        if not zid:
            raise HTTPException(status_code=400, detail=error_envelope(code="validation_error", message="zone_id is required"))

        cutoff = _now_utc() - timedelta(hours=int(hours))

        def _read():
            return (
                db.query(IndoorReading)
                .filter(
                    IndoorReading.zone_id == zid,
                    IndoorReading.timestamp_utc >= cutoff,
                )
                .order_by(IndoorReading.timestamp_utc.asc())
                .all()
            )

        try:
            rows = sqlite_busy_retry(_read)
        except Exception as e:
            _db_cb.record_failure()
            raise HTTPException(status_code=503, detail=error_envelope(code="db_error", message=str(e)))
        _db_cb.record_success()

        # Build full points list
        all_points = []
        for row in rows:
            ts = row.timestamp_utc
            ts_iso = ts.replace(tzinfo=timezone.utc).isoformat() if isinstance(ts, datetime) else None
            all_points.append({
                "timestamp": ts_iso,
                "temp_c": float(row.zone_temp_c),
                "rh_pct": float(row.zone_rh_pct),
            })

        # Downsample to max_points if needed
        total = len(all_points)
        if total > max_points:
            step = total / max_points
            points = []
            for i in range(max_points):
                idx = min(int(i * step), total - 1)
                points.append(all_points[idx])
        else:
            points = all_points

        return {
            "zone_id": zid,
            "points": points,
        }
