from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field


class CalibrationExportPayload(BaseModel):
    stream_id: str = Field(default="default")
    artifact_type: str = Field(default="greenship")
    user: str = Field(default="anonymous")
    output_dir: str | None = None
    request_source: str = Field(default="api")


def register_calibration_routes(
    app: FastAPI,
    *,
    calibration_service: Any,
    calibration_health_rate_limit: int,
    calibration_health_window_seconds: float,
    calibration_health_hits: Any,
    calibration_health_lock: Any,
    logger: Any,
) -> None:
    @app.post("/calibration/export")
    def calibration_export(payload: CalibrationExportPayload):
        request_ts = datetime.now(timezone.utc).isoformat()
        logger.info(
            "calibration_export_request timestamp=%s user=%s stream_id=%s artifact_type=%s source=%s",
            request_ts,
            payload.user,
            payload.stream_id,
            payload.artifact_type,
            payload.request_source,
        )
        response = calibration_service.export_certification_artifacts(
            stream_id=payload.stream_id,
            artifact_type=payload.artifact_type,
            user=payload.user,
            output_dir=payload.output_dir,
            request_source=payload.request_source,
        )
        if response.get("status") == "error":
            logger.error(
                "calibration_export_error timestamp=%s user=%s stream_id=%s artifact_type=%s error=%s",
                request_ts,
                payload.user,
                payload.stream_id,
                payload.artifact_type,
                response.get("error"),
            )
            return JSONResponse(status_code=400, content=response)
        logger.info(
            "calibration_export_success timestamp=%s user=%s stream_id=%s artifact_type=%s file_path=%s",
            request_ts,
            payload.user,
            payload.stream_id,
            payload.artifact_type,
            response.get("file_path"),
        )
        return JSONResponse(content=response)

    @app.get("/calibration/health")
    def calibration_health(stream_id: str | None = Query(default=None)):
        request_ts = datetime.now(timezone.utc).isoformat()
        now_mono = time.monotonic()
        with calibration_health_lock:
            while calibration_health_hits and (now_mono - calibration_health_hits[0]) > calibration_health_window_seconds:
                calibration_health_hits.popleft()
            oldest_age = (now_mono - calibration_health_hits[0]) if calibration_health_hits else 0.0
            reset_seconds = int(max(1, calibration_health_window_seconds - oldest_age))
            if len(calibration_health_hits) >= calibration_health_rate_limit:
                logger.warning(
                    "calibration_health_rate_limited timestamp=%s stream_id=%s window_seconds=%s max_requests=%s",
                    request_ts,
                    stream_id,
                    calibration_health_window_seconds,
                    calibration_health_rate_limit,
                )
                return JSONResponse(
                    status_code=429,
                    content={
                        "status": "error",
                        "timestamp": request_ts,
                        "error": {
                            "error_code": "rate_limited",
                            "message": "too many requests for calibration health endpoint",
                        },
                        "retry_after_seconds": reset_seconds,
                    },
                    headers={
                        "x-rate-limit-remaining": "0",
                        "x-rate-limit-reset": str(reset_seconds),
                    },
                )
            calibration_health_hits.append(now_mono)
            remaining = int(max(0, calibration_health_rate_limit - len(calibration_health_hits)))
            oldest_age = (now_mono - calibration_health_hits[0]) if calibration_health_hits else 0.0
            reset_seconds = int(max(1, calibration_health_window_seconds - oldest_age))
        response = calibration_service.get_health_snapshot(stream_id=stream_id, emit_alert=True)
        logger.info(
            "calibration_health_response stream_id=%s sensor_count=%s test_case_count=%s has_last_export=%s",
            response.get("stream_id"),
            response["calibration_summary"]["sensor_count"],
            response["test_summary"]["test_case_count"],
            bool(response["last_export_status"]),
        )
        return JSONResponse(
            content=response,
            headers={
                "x-rate-limit-remaining": str(remaining),
                "x-rate-limit-reset": str(reset_seconds),
            },
        )

