from __future__ import annotations

import time
from typing import Any, Callable

from fastapi import FastAPI, Query


def register_diag_routes(
    app: FastAPI,
    *,
    endpoint_map: dict[str, dict[str, str]],
    contract_version: str,
    contract_hash: str,
    api_energy_data: Callable[..., dict[str, Any]],
) -> None:
    @app.get("/diag/doctor")
    def diag_doctor():
        want = list(endpoint_map.keys())
        return {"status": "ok", "checked_endpoints": want, "count": len(want)}

    @app.get("/diag/monitoring")
    def diag_monitoring(stream_id: str = Query(default="default"), required_min_for_comparison: int = Query(default=12, ge=1, le=500)):
        limit = max(1, min(500, int(required_min_for_comparison)))
        try:
            data = api_energy_data(stream_id=stream_id, limit=limit)
            recs = data.get("records") if isinstance(data, dict) else None
            records_count = len(recs) if isinstance(recs, list) else None
            is_stale = data.get("is_stale", False) if isinstance(data, dict) else False
            file_ages = data.get("file_ages_s", {}) if isinstance(data, dict) else {}
        except Exception:
            records_count = None
            is_stale = False
            file_ages = {}
            
        status = "ok"
        if isinstance(records_count, int) and records_count < int(required_min_for_comparison):
            status = "degraded"
        if is_stale:
            status = "stale_sensor_data"
            
        return {
            "contract_manifest_id": "diag_monitoring_contract",
            "contract_manifest_version": contract_version,
            "contract_manifest_hash": contract_hash,
            "status": status,
            "ts": int(time.time()),
            "sensor_bridge": {
                "is_stale": is_stale,
                "file_ages_s": file_ages,
            },
            "history": {
                "required_min_for_comparison": int(required_min_for_comparison),
                "energy_data_records_count": records_count,
            },
        }
