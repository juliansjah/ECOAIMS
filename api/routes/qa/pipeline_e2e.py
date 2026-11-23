from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime, parsedate_to_datetime
from threading import Thread
from typing import Any, Callable
from uuid import uuid4

from fastapi import FastAPI, Header, HTTPException, Query, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field


class PipelineE2ERunPayload(BaseModel):
    stream_id: str = Field(default="e2e-api")
    max_hist_rows: int = Field(default=24 * 60, ge=48, le=24 * 365)
    steps_per_scenario: int = Field(default=12, ge=2, le=72)
    scenarios: list[str] | None = None
    output_dir: str | None = None


def register_pipeline_e2e_routes(
    app: FastAPI,
    *,
    run_e2e_pipeline: Callable[[Any], dict[str, Any]],
    e2e_pipeline_lock: Any,
    e2e_job_lock: Any,
    e2e_jobs: dict[str, dict[str, Any]],
    e2e_job_ttl_seconds: int,
    e2e_job_max_items: int,
    enable_internal_debug_endpoints: bool,
    qa_internal_debug_token: str | None,
    mask_sensitive_headers: Callable[[dict[str, Any]], dict[str, Any]],
    logger: Any,
) -> None:
    def now_iso_utc() -> str:
        return datetime.now(timezone.utc).isoformat()

    def parse_iso_dt(value: str | None) -> datetime:
        if value is None:
            return datetime.now(timezone.utc)
        text = str(value).strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(text)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except Exception:
            return datetime.now(timezone.utc)

    def cleanup_e2e_jobs() -> int:
        now_dt = datetime.now(timezone.utc)
        removed = 0
        ttl_s = int(e2e_job_ttl_seconds)
        with e2e_job_lock:
            if ttl_s <= 0:
                removed = int(len(e2e_jobs))
                e2e_jobs.clear()
                return removed
            terminal = {"success", "error", "canceled"}
            to_remove: list[str] = []
            for jid, job in e2e_jobs.items():
                if str(job.get("status")) not in terminal:
                    continue
                ref_ts = parse_iso_dt(job.get("completed_at") or job.get("updated_at") or job.get("requested_at"))
                age_sec = (now_dt - ref_ts).total_seconds()
                if age_sec >= float(max(0, ttl_s)):
                    to_remove.append(jid)
            for jid in to_remove:
                del e2e_jobs[jid]
            removed += len(to_remove)
            if len(e2e_jobs) > int(max(1, e2e_job_max_items)):
                items = sorted(
                    e2e_jobs.items(),
                    key=lambda kv: parse_iso_dt(kv[1].get("updated_at") or kv[1].get("requested_at")).timestamp(),
                    reverse=True,
                )
                keep_ids = {jid for jid, _ in items[: int(max(1, e2e_job_max_items))]}
                overflow = [jid for jid in list(e2e_jobs.keys()) if jid not in keep_ids]
                for jid in overflow:
                    del e2e_jobs[jid]
                removed += len(overflow)
        return removed

    def compute_active_jobs_etag(active_jobs: list[dict[str, Any]], include_result: bool, limit: int) -> str:
        payload = {
            "include_result": bool(include_result),
            "limit": int(limit),
            "jobs": active_jobs,
        }
        serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
        digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
        return f"\"{digest}\""

    def compute_active_jobs_last_modified(active_jobs: list[dict[str, Any]]) -> str:
        latest = datetime.fromtimestamp(0, tz=timezone.utc)
        for item in active_jobs:
            dt = parse_iso_dt(item.get("updated_at") or item.get("requested_at"))
            if dt > latest:
                latest = dt
        latest = latest.astimezone(timezone.utc)
        if latest.microsecond:
            latest = latest + timedelta(seconds=1)
        latest = latest.replace(microsecond=0)
        return format_datetime(latest, usegmt=True)

    def get_job_snapshot(job_id: str) -> dict[str, Any] | None:
        with e2e_job_lock:
            job = e2e_jobs.get(job_id)
            if job is None:
                return None
            return dict(job)

    def list_job_snapshots() -> list[dict[str, Any]]:
        with e2e_job_lock:
            return [dict(v) for v in e2e_jobs.values()]

    def update_job(job_id: str, **fields: Any) -> None:
        with e2e_job_lock:
            if job_id not in e2e_jobs:
                return
            e2e_jobs[job_id].update(fields)
            e2e_jobs[job_id]["updated_at"] = now_iso_utc()

    def launch_e2e_async_job(job_id: str, payload: PipelineE2ERunPayload) -> None:
        try:
            snapshot = get_job_snapshot(job_id)
            if snapshot is None:
                return
            if bool(snapshot.get("cancel_requested")) or str(snapshot.get("status")) == "canceled":
                update_job(
                    job_id,
                    status="canceled",
                    completed_at=now_iso_utc(),
                    error={"error_code": "canceled_by_user", "message": "job canceled before execution"},
                )
                return
            update_job(job_id, status="running", started_at=now_iso_utc())
            with e2e_pipeline_lock:
                snapshot = get_job_snapshot(job_id)
                if snapshot is None:
                    return
                if bool(snapshot.get("cancel_requested")):
                    update_job(
                        job_id,
                        status="canceled",
                        completed_at=now_iso_utc(),
                        error={"error_code": "canceled_by_user", "message": "job canceled before execution"},
                    )
                    return
                result = run_e2e_pipeline(payload)
            snapshot = get_job_snapshot(job_id)
            if snapshot is not None and bool(snapshot.get("cancel_requested")):
                update_job(
                    job_id,
                    status="canceled",
                    completed_at=now_iso_utc(),
                    result=None,
                    error={"error_code": "canceled_by_user", "message": "job canceled while running"},
                )
                logger.info("pipeline_e2e_async_canceled job_id=%s stream_id=%s", job_id, payload.stream_id)
                return
            update_job(job_id, status="success", completed_at=now_iso_utc(), result=result, error=None)
            logger.info(
                "pipeline_e2e_async_success job_id=%s stream_id=%s summary_file=%s",
                job_id,
                payload.stream_id,
                result.get("summary_file"),
            )
        except Exception as e:
            update_job(
                job_id,
                status="error",
                completed_at=now_iso_utc(),
                error={
                    "error_code": "pipeline_e2e_run_failed",
                    "message": str(e),
                },
            )
            logger.exception(
                "pipeline_e2e_async_error job_id=%s stream_id=%s error=%s",
                job_id,
                payload.stream_id,
                e,
            )

    @app.post("/pipeline/e2e/run")
    def pipeline_e2e_run(payload: PipelineE2ERunPayload):
        request_ts = datetime.now(timezone.utc).isoformat()
        with e2e_pipeline_lock:
            try:
                result = run_e2e_pipeline(payload)
            except HTTPException:
                raise
            except Exception as e:
                logger.exception(
                    "pipeline_e2e_run_error timestamp=%s stream_id=%s error=%s",
                    request_ts,
                    payload.stream_id,
                    e,
                )
                return JSONResponse(
                    status_code=400,
                    content={
                        "status": "error",
                        "timestamp": request_ts,
                        "error": {
                            "error_code": "pipeline_e2e_run_failed",
                            "message": str(e),
                        },
                    },
                )
        logger.info(
            "pipeline_e2e_run_success timestamp=%s stream_id=%s summary_file=%s",
            request_ts,
            payload.stream_id,
            result.get("summary_file"),
        )
        return JSONResponse(content=result)

    @app.post("/pipeline/e2e/run/async")
    def pipeline_e2e_run_async(payload: PipelineE2ERunPayload):
        request_ts = now_iso_utc()
        cleanup_e2e_jobs()
        job_id = str(uuid4())
        with e2e_job_lock:
            e2e_jobs[job_id] = {
                "job_id": job_id,
                "status": "queued",
                "requested_at": request_ts,
                "updated_at": request_ts,
                "stream_id": payload.stream_id,
                "result": None,
                "error": None,
                "started_at": None,
                "completed_at": None,
                "cancel_requested": False,
            }
        worker = Thread(target=launch_e2e_async_job, args=(job_id, payload), daemon=True)
        worker.start()
        logger.info("pipeline_e2e_async_queued timestamp=%s job_id=%s stream_id=%s", request_ts, job_id, payload.stream_id)
        return JSONResponse(
            status_code=202,
            content={
                "status": "accepted",
                "job_id": job_id,
                "stream_id": payload.stream_id,
                "requested_at": request_ts,
            },
        )

    @app.get("/pipeline/e2e/status/{job_id}")
    def pipeline_e2e_status(job_id: str):
        cleanup_e2e_jobs()
        snapshot = get_job_snapshot(job_id)
        if snapshot is None:
            return JSONResponse(
                status_code=404,
                content={
                    "status": "error",
                    "error": {
                        "error_code": "job_not_found",
                        "message": f"job_id '{job_id}' not found",
                    },
                    "timestamp": now_iso_utc(),
                },
            )
        return JSONResponse(content=snapshot)

    @app.post("/pipeline/e2e/cancel/{job_id}")
    def pipeline_e2e_cancel(job_id: str):
        cleanup_e2e_jobs()
        snapshot = get_job_snapshot(job_id)
        if snapshot is None:
            return JSONResponse(
                status_code=404,
                content={
                    "status": "error",
                    "error": {
                        "error_code": "job_not_found",
                        "message": f"job_id '{job_id}' not found",
                    },
                    "timestamp": now_iso_utc(),
                },
            )
        status = str(snapshot.get("status"))
        if status in {"success", "error", "canceled"}:
            return JSONResponse(
                content={
                    "status": "success",
                    "job_id": job_id,
                    "message": f"job already finished with status '{status}'",
                    "job": snapshot,
                }
            )
        now_ts = now_iso_utc()
        if status == "queued":
            update_job(
                job_id,
                status="canceled",
                cancel_requested=True,
                completed_at=now_ts,
                error={"error_code": "canceled_by_user", "message": "job canceled before execution"},
            )
        else:
            update_job(
                job_id,
                status="cancel_requested",
                cancel_requested=True,
                error={"error_code": "cancel_requested", "message": "cancel request accepted while job is running"},
            )
        updated = get_job_snapshot(job_id)
        return JSONResponse(
            content={
                "status": "success",
                "job_id": job_id,
                "canceled_at": now_ts,
                "job": updated,
            }
        )

    @app.get("/pipeline/e2e/jobs")
    def pipeline_e2e_jobs_list(
        status: str | None = Query(default=None),
        limit: int = Query(default=20, ge=1, le=200),
        include_result: bool = Query(default=False),
    ):
        cleanup_e2e_jobs()
        all_jobs = list_job_snapshots()
        all_jobs = sorted(
            all_jobs,
            key=lambda item: parse_iso_dt(item.get("updated_at") or item.get("requested_at")).timestamp(),
            reverse=True,
        )
        active_statuses = {"queued", "running", "cancel_requested"}
        active_job_count = int(sum(1 for item in all_jobs if str(item.get("status")) in active_statuses))
        terminal_job_count = int(len(all_jobs) - active_job_count)
        if status is not None and str(status).strip() != "":
            status_filter = str(status).strip().lower()
            valid_statuses = {"queued", "running", "cancel_requested", "success", "error", "canceled"}
            if status_filter not in valid_statuses:
                return JSONResponse(
                    status_code=400,
                    content={
                        "status": "error",
                        "timestamp": now_iso_utc(),
                        "error": {
                            "error_code": "invalid_status_filter",
                            "message": "status must be one of queued,running,cancel_requested,success,error,canceled",
                        },
                    },
                )
            filtered = [item for item in all_jobs if str(item.get("status")).lower() == status_filter]
        else:
            status_filter = None
            filtered = all_jobs
        jobs = filtered[: int(limit)]
        if not include_result:
            for item in jobs:
                item["result"] = None
        return JSONResponse(
            content={
                "status": "ok",
                "timestamp": now_iso_utc(),
                "filters": {"status": status_filter, "limit": int(limit), "include_result": bool(include_result)},
                "total_jobs": int(len(all_jobs)),
                "filtered_jobs": int(len(filtered)),
                "active_job_count": active_job_count,
                "terminal_job_count": terminal_job_count,
                "jobs": jobs,
            }
        )

    @app.get("/pipeline/e2e/jobs/active")
    def pipeline_e2e_jobs_active(
        limit: int = Query(default=20, ge=1, le=200),
        include_result: bool = Query(default=False),
        if_none_match: str | None = Header(default=None),
        if_modified_since: str | None = Header(default=None),
    ):
        cleanup_e2e_jobs()
        active_statuses = {"queued", "running", "cancel_requested"}
        all_jobs = list_job_snapshots()
        active_jobs = [item for item in all_jobs if str(item.get("status")) in active_statuses]
        active_jobs = sorted(
            active_jobs,
            key=lambda item: parse_iso_dt(item.get("updated_at") or item.get("requested_at")).timestamp(),
            reverse=True,
        )
        jobs = active_jobs[: int(limit)]
        if not include_result:
            for item in jobs:
                item["result"] = None
        etag = compute_active_jobs_etag(active_jobs=jobs, include_result=bool(include_result), limit=int(limit))
        last_modified = compute_active_jobs_last_modified(active_jobs=jobs)
        if if_none_match is not None:
            candidates = [item.strip() for item in str(if_none_match).split(",") if item.strip() != ""]
            if etag in candidates:
                return Response(
                    status_code=304,
                    headers={
                        "etag": etag,
                        "last-modified": last_modified,
                        "cache-control": "private, no-cache",
                        "vary": "If-None-Match, If-Modified-Since",
                    },
                )
        elif if_modified_since is not None:
            try:
                ims = parsedate_to_datetime(str(if_modified_since))
                if ims.tzinfo is None:
                    ims = ims.replace(tzinfo=timezone.utc)
                lm = parsedate_to_datetime(last_modified)
                if ims >= lm:
                    return Response(
                        status_code=304,
                        headers={
                            "etag": etag,
                            "last-modified": last_modified,
                            "cache-control": "private, no-cache",
                            "vary": "If-None-Match, If-Modified-Since",
                        },
                    )
            except Exception:
                pass
        return JSONResponse(
            content={
                "status": "ok",
                "timestamp": now_iso_utc(),
                "filters": {"limit": int(limit), "include_result": bool(include_result), "active_statuses": sorted(active_statuses)},
                "active_job_count": int(len(active_jobs)),
                "jobs": jobs,
            },
            headers={
                "etag": etag,
                "last-modified": last_modified,
                "cache-control": "private, no-cache",
                "vary": "If-None-Match, If-Modified-Since",
            },
        )

    @app.get("/pipeline/e2e/cache/headers-sample")
    def pipeline_e2e_cache_headers_sample(x_qa_internal_token: str | None = Header(default=None)):
        if not bool(enable_internal_debug_endpoints):
            raise HTTPException(status_code=404, detail="Not Found")
        if qa_internal_debug_token is not None and str(qa_internal_debug_token) != "":
            if str(x_qa_internal_token or "") != str(qa_internal_debug_token):
                logger.warning(
                    "pipeline_e2e_cache_headers_sample_forbidden headers=%s",
                    mask_sensitive_headers({"x-qa-internal-token": x_qa_internal_token}),
                )
                raise HTTPException(status_code=403, detail="Forbidden")
        sample_jobs: list[dict[str, Any]] = []
        sample_limit = 20
        sample_include_result = False
        etag = compute_active_jobs_etag(active_jobs=sample_jobs, include_result=sample_include_result, limit=sample_limit)
        last_modified = compute_active_jobs_last_modified(active_jobs=sample_jobs)
        return JSONResponse(
            content={
                "status": "ok",
                "endpoint": "/pipeline/e2e/jobs/active",
                "sample_filters": {
                    "limit": sample_limit,
                    "include_result": sample_include_result,
                },
                "sample_jobs": sample_jobs,
                "sample_headers": {
                    "etag": etag,
                    "last-modified": last_modified,
                    "cache-control": "private, no-cache",
                    "vary": "If-None-Match, If-Modified-Since",
                },
            },
            headers={
                "etag": etag,
                "last-modified": last_modified,
                "cache-control": "private, no-cache",
                "vary": "If-None-Match, If-Modified-Since",
            },
        )
