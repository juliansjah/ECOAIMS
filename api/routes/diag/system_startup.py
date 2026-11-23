from __future__ import annotations

import os
import sqlite3
import time
from datetime import datetime, timezone

from fastapi import FastAPI, Body, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.database import get_db


def register_system_routes(app: FastAPI, *, contract_version: str, contract_hash: str) -> None:
    @app.get("/api/system/status")
    def system_status():
        live_enabled = str(os.getenv("ECOAIMS_DISABLE_LIVE_ENERGY_FILE", "")).strip().lower() not in {"1", "true", "yes", "y", "on"}
        lane_mode = "live" if live_enabled else "demo"
        recommended_mode = "normal"
        return {
            "overall_status": "healthy",
            "ts": int(time.time()),
            "features": {
                "monitoring": {"status": "healthy", "recommended_mode": recommended_mode},
                "precooling": {"status": "healthy", "recommended_mode": recommended_mode},
                "optimization": {"status": "healthy", "recommended_mode": recommended_mode},
                "reports": {"status": "healthy", "recommended_mode": recommended_mode},
            },
            "lane_mode": lane_mode,
            "sensor_ingest": {
                "enabled": True,
                "stream_id_convention": "floor{1..4}_{a|b|c}",
                "zone_all_semantics": "all means A+B+C (no floorX_all)",
                "endpoints": [
                    {"method": "POST", "path": "/api/sensors/energy-live"},
                    {"method": "POST", "path": "/api/sensors/energy-live/{floor}/{zone}"},
                    {"method": "GET", "path": "/api/sensors/energy-live"},
                    {"method": "GET", "path": "/api/energy-data?stream_id=..."},
                ],
            },
            "backend_identity": {
                "identity_id": "ecoaims_backend.canonical_fastapi",
                "repo_id": "ECO_AIMS",
                "server_role": "canonical_backend",
                "service": "ecoaims_backend",
                "app": "canonical_fastapi_app",
                "git_sha": "dev",
            },
        }

    @app.get("/health/debug")
    def health_debug(db: Session = Depends(get_db)):
        """Debug endpoint that verifies database status and WAL journal mode."""
        try:
            # Check database connection
            result = db.execute(text("SELECT 1")).scalar()
            if result != 1:
                return {
                    "ok": False,
                    "status": "unhealthy",
                    "database": {"connected": False, "error": "Database query failed"},
                    "ts": int(time.time()),
                }, 503

            # Check journal mode
            journal_mode = db.execute(text("PRAGMA journal_mode;")).scalar()
            journal_mode_ok = str(journal_mode).strip().upper() == "WAL"

            # Check synchronous setting
            synchronous = db.execute(text("PRAGMA synchronous;")).scalar()
            
            # Check journal size limit
            journal_size_limit = db.execute(text("PRAGMA journal_size_limit;")).scalar()

            # Check cache size
            cache_size = db.execute(text("PRAGMA cache_size;")).scalar()

            # Check mmap size
            mmap_size = db.execute(text("PRAGMA mmap_size;")).scalar()

            return {
                "ok": journal_mode_ok,
                "status": "healthy" if journal_mode_ok else "degraded",
                "database": {
                    "connected": True,
                    "journal_mode": str(journal_mode).strip().upper() if journal_mode else "UNKNOWN",
                    "journal_mode_ok": journal_mode_ok,
                    "synchronous": synchronous,
                    "journal_size_limit": journal_size_limit,
                    "cache_size": cache_size,
                    "mmap_size": mmap_size,
                },
                "indoor_features": {
                    "sensor_enabled": str(os.getenv("INDOOR_SENSOR_ENABLED", "")).strip().lower() in {"1", "true", "yes", "y", "on"},
                    "csv_enabled": str(os.getenv("INDOOR_CSV_ENABLED", "")).strip().lower() in {"1", "true", "yes", "y", "on"},
                    "precooling_zones": os.getenv("PRECOOOLING_INDOOR_ACTUATION_ZONES", ""),
                },
                "ts": int(time.time()),
            }
        except Exception as e:
            return {
                "ok": False,
                "status": "unhealthy",
                "database": {"connected": False, "error": str(e)},
                "ts": int(time.time()),
            }, 503

    @app.get("/api/system/runtime-config")
    def system_runtime_config():
        live_enabled = str(os.getenv("ECOAIMS_DISABLE_LIVE_ENERGY_FILE", "")).strip().lower() not in {"1", "true", "yes", "y", "on"}
        return {
            "ok": True,
            "ts": int(time.time()),
            "live_energy_file_enabled": bool(live_enabled),
            "sensor_ingest_endpoints": [
                {"method": "POST", "path": "/api/sensors/energy-live"},
                {"method": "POST", "path": "/api/sensors/energy-live/{floor}/{zone}"},
                {"method": "GET", "path": "/api/sensors/energy-live"},
                {"method": "GET", "path": "/api/energy-data?stream_id=..."},
            ],
            "stream_id_convention": "floor{1..4}_{a|b|c}",
            "env": {
                "ECOAIMS_DISABLE_LIVE_ENERGY_FILE": os.getenv("ECOAIMS_DISABLE_LIVE_ENERGY_FILE"),
            },
        }

    class _LiveEnergyFileModePayload(BaseModel):
        enabled: bool

    @app.post("/api/system/runtime-config/live-energy-file")
    def set_live_energy_file_mode(payload: dict = Body(...)):
        try:
            raw_enabled = payload.get("enabled", payload.get("payload", {}).get("enabled"))
            enabled = bool(raw_enabled)
            os.environ["ECOAIMS_DISABLE_LIVE_ENERGY_FILE"] = "0" if enabled else "1"
            return {
                "ok": True,
                "ts": int(time.time()),
                "live_energy_file_enabled": enabled,
                "env": {
                    "ECOAIMS_DISABLE_LIVE_ENERGY_FILE": os.getenv("ECOAIMS_DISABLE_LIVE_ENERGY_FILE"),
                },
            }
        except Exception as e:
            return {
                "ok": False,
                "ts": int(time.time()),
                "error": str(e),
                "env": {
                    "ECOAIMS_DISABLE_LIVE_ENERGY_FILE": os.getenv("ECOAIMS_DISABLE_LIVE_ENERGY_FILE"),
                },
            }


def register_startup_info_route(
    app: FastAPI,
    *,
    contract_version: str,
    contract_hash: str,
    required_endpoints: list[str],
) -> None:
    @app.get("/api/startup-info")
    def api_startup_info():
        checked_at = datetime.now(timezone.utc).isoformat()
        schema_version = "startup_info_v1"
        return {
            "schema_version": schema_version,
            "contract_version": contract_version,
            "contract_manifest_id": "ecoaims-contract-v1",
            "contract_manifest_hash": contract_hash,
            "checked_at": checked_at,
            "backend_ready": True,
            "capabilities": {
                "monitoring": {"ready": True},
                "comparison": {"ready": True},
                "optimization": {"ready": True},
                "reports": {"ready": True},
                "benchmarking": {"ready": True},
                "precooling": {"ready": True},
            },
            "reasons_not_ready": [],
            "backend_identity": {
                "identity_id": "ecoaims_backend.canonical_fastapi",
                "repo": "ECO_AIMS",
                "repo_id": "ECO_AIMS",
                "server_role": "canonical_backend",
                "git_sha": "dev",
                "build_id": "",
                "service": "ecoaims_backend",
                "app": "canonical_fastapi_app",
            },
            "required_endpoints": required_endpoints,
            "server_time": int(datetime.now(timezone.utc).timestamp()),
            "version": "1.0.0",
            "status": "ok",
        }
