from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from api.rate_limit import limiter

class DashboardExportPayload(BaseModel):
    stream_id: str = Field(default="default")
    artifact_type: str = Field(default="greenship")
    time_range: str | None = None
    user: str = Field(default="anonymous")
    output_dir: str | None = None


class DashboardStreamResetPayload(BaseModel):
    stream_id: str = "default"


class DashboardStreamTrimPayload(BaseModel):
    stream_id: str = "default"
    cutoff_ts: str


def _parse_datetime_like(value: str) -> datetime:
    raw = str(value).strip()
    if raw == "":
        raise ValueError("datetime value cannot be empty")
    if raw.isdigit():
        return datetime.fromtimestamp(float(raw), tz=timezone.utc)
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    return datetime.fromisoformat(raw)


def _normalize_artifact_type(value: str) -> str:
    artifact_type = str(value).strip().lower()
    if artifact_type not in {"greenship", "nze"}:
        raise ValueError("artifact_type must be 'greenship' or 'nze'")
    return artifact_type


def _normalize_time_range(value: str | None) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if text == "":
        return None
    if "/" in text:
        parts = text.split("/", 1)
        start = _parse_datetime_like(parts[0].strip())
        end = _parse_datetime_like(parts[1].strip())
        if start > end:
            raise ValueError("time_range start must be <= end")
        return f"{start.isoformat()}/{end.isoformat()}"
    point = _parse_datetime_like(text)
    return point.isoformat()


def register_dashboard_reporting_routes(app: FastAPI, *, dashboard_service: Any, contract_version: str, contract_hash: str, logger: Any) -> None:
    @app.get("/dashboard/dispatch")
    def dashboard_dispatch(stream_id: str = Query(default="default")):
        logger.info("api_request endpoint=/dashboard/dispatch stream_id=%s", stream_id)
        data = dashboard_service.get_dispatch_payload(stream_id=stream_id)
        data = {"contract_manifest_id": "dashboard_dispatch_contract", "contract_manifest_version": contract_version, "contract_manifest_hash": contract_hash, **data}
        logger.info("api_response endpoint=/dashboard/dispatch stream_id=%s history_size=%s", stream_id, data.get("history_size"))
        return JSONResponse(content=data)

    @app.get("/dashboard/kpi")
    def dashboard_kpi(
        stream_id: str = Query(default="default"),
        period: str | None = Query(default=None),
        tz: str | None = Query(default=None),
        building_area_m2: float | None = Query(default=None),
        include_by_zone: bool = Query(default=False),
    ):
        logger.info("api_request endpoint=/dashboard/kpi stream_id=%s period=%s tz=%s", stream_id, period, tz)
        try:
            data = dashboard_service.get_kpi_payload(
                stream_id=stream_id,
                period=period,
                tz=tz,
                building_area_m2=building_area_m2,
                include_by_zone=include_by_zone,
            )
        except Exception as e:
            logger.exception("dashboard_kpi_failed stream_id=%s err=%s", stream_id, e)
            data = {
                "stream_id": str(stream_id or "default"),
                "window": None,
                "kpi": {},
                "alerts": [],
                "meta": {
                    "status": "degraded",
                    "error": {"error_code": "dashboard_kpi_failed", "message": str(e)},
                },
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
        data = {
            "contract_manifest_id": "dashboard_kpi_contract",
            "contract_manifest_version": contract_version,
            "contract_manifest_hash": contract_hash,
            **data,
        }
        logger.info(
            "api_response endpoint=/dashboard/kpi stream_id=%s kpi_keys=%s",
            stream_id,
            sorted((data.get("kpi") or {}).keys()),
        )
        return JSONResponse(status_code=200, content=data)

    @app.post("/dashboard/stream/reset")
    def dashboard_stream_reset(payload: DashboardStreamResetPayload):
        sid = str(payload.stream_id or "default")
        logger.info("api_request endpoint=/dashboard/stream/reset stream_id=%s", sid)
        out = dashboard_service.reset_stream(sid)
        resp = {
            "contract_manifest_id": "dashboard_stream_reset_contract",
            "contract_manifest_version": contract_version,
            "contract_manifest_hash": contract_hash,
            "ok": True,
            "stream_id": sid,
            **out,
        }
        logger.info("api_response endpoint=/dashboard/stream/reset stream_id=%s removed_buckets=%s", sid, out.get("removed_buckets"))
        return JSONResponse(content=resp)

    @app.post("/dashboard/stream/trim")
    def dashboard_stream_trim(payload: DashboardStreamTrimPayload):
        sid = str(payload.stream_id or "default")
        cutoff = _parse_datetime_like(payload.cutoff_ts)
        logger.info("api_request endpoint=/dashboard/stream/trim stream_id=%s cutoff=%s", sid, cutoff.isoformat())
        out = dashboard_service.trim_stream_before(sid, cutoff_ts=cutoff)
        resp = {
            "contract_manifest_id": "dashboard_stream_trim_contract",
            "contract_manifest_version": contract_version,
            "contract_manifest_hash": contract_hash,
            "ok": True,
            "stream_id": sid,
            "cutoff_ts": cutoff.isoformat(),
            **out,
        }
        logger.info("api_response endpoint=/dashboard/stream/trim stream_id=%s forecast_len=%s dispatch_len=%s", sid, out.get("forecast_len"), out.get("dispatch_len"))
        return JSONResponse(content=resp)

    @app.get("/dashboard/health")
    def dashboard_health(stream_id: str | None = Query(default=None)):
        logger.info("api_request endpoint=/dashboard/health stream_id=%s", stream_id)
        data = dashboard_service.get_health_payload(stream_id=stream_id)
        data = {"contract_manifest_id": "dashboard_health_contract", "contract_manifest_version": contract_version, "contract_manifest_hash": contract_hash, **data}
        logger.info(
            "api_response endpoint=/dashboard/health stream_id=%s active_stream_count=%s has_last_export=%s",
            stream_id,
            data.get("active_stream_count"),
            bool(data.get("last_export_status")),
        )
        return JSONResponse(content=data)

    @app.post("/dashboard/export")
    @limiter.limit("10/minute")
    def dashboard_export(payload: DashboardExportPayload, request: Request):
        request_ts = datetime.now(timezone.utc).isoformat()
        try:
            artifact_type = _normalize_artifact_type(payload.artifact_type)
            time_range = _normalize_time_range(payload.time_range)
        except ValueError as e:
            dashboard_service.record_export_failure(
                stream_id=payload.stream_id,
                error_code="invalid_request",
                message=str(e),
                artifact_type=payload.artifact_type,
                user=payload.user,
                time_range=payload.time_range,
            )
            logger.error(
                "dashboard_export_invalid_input timestamp=%s user=%s stream_id=%s artifact_type=%s status=error message=%s",
                request_ts,
                payload.user,
                payload.stream_id,
                payload.artifact_type,
                e,
            )
            return JSONResponse(
                status_code=400,
                content={
                    "contract_manifest_id": "dashboard_export_contract",
                    "contract_manifest_version": contract_version,
                    "contract_manifest_hash": contract_hash,
                    "status": "error",
                    "error_code": "invalid_request",
                    "message": str(e),
                },
            )
        logger.info(
            "dashboard_export_request timestamp=%s user=%s stream_id=%s artifact_type=%s time_range=%s status=received",
            request_ts,
            payload.user,
            payload.stream_id,
            artifact_type,
            time_range,
        )
        try:
            artifacts = dashboard_service.export_certification_snapshot(
                stream_id=payload.stream_id,
                output_dir=payload.output_dir,
            )
        except Exception as e:
            dashboard_service.record_export_failure(
                stream_id=payload.stream_id,
                error_code="export_failed",
                message=str(e),
                artifact_type=artifact_type,
                user=payload.user,
                time_range=time_range,
            )
            logger.exception(
                "dashboard_export_failed timestamp=%s user=%s stream_id=%s artifact_type=%s status=error err=%s",
                request_ts,
                payload.user,
                payload.stream_id,
                artifact_type,
                e,
            )
            return JSONResponse(
                status_code=400,
                content={
                    "contract_manifest_id": "dashboard_export_contract",
                    "contract_manifest_version": contract_version,
                    "contract_manifest_hash": contract_hash,
                    "status": "error",
                    "error_code": "export_failed",
                    "message": str(e),
                },
            )
        file_path = artifacts.get("snapshot_json") or next(iter(artifacts.values()), "")
        response = {
            "contract_manifest_id": "dashboard_export_contract",
            "contract_manifest_version": contract_version,
            "contract_manifest_hash": contract_hash,
            "status": "success",
            "artifact_type": artifact_type,
            "file_path": file_path,
            "stream_id": payload.stream_id,
            "time_range": time_range,
            "artifacts": artifacts,
        }
        logger.info(
            "dashboard_export_success timestamp=%s user=%s stream_id=%s artifact_type=%s status=success file_path=%s",
            request_ts,
            payload.user,
            payload.stream_id,
            artifact_type,
            file_path,
        )
        return JSONResponse(content=response)
