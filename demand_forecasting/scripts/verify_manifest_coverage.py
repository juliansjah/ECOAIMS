from __future__ import annotations

import argparse
import os
import sys
from typing import Any

import requests

from api.registry_builder import fe_required_endpoint_keys
from utils.contract_meta import CONTRACT_HASH, CONTRACT_VERSION


def _request_json(session: requests.Session, method: str, url: str, *, params: dict[str, Any] | None = None, json_body: Any | None = None) -> dict[str, Any]:
    resp = session.request(method=method, url=url, params=params, json=json_body, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    if not isinstance(data, dict):
        raise TypeError(f"expected object JSON from {url}")
    return data


def _must_have_contract_meta(obj: dict[str, Any], expected_manifest_id: str) -> list[str]:
    errors: list[str] = []
    for k in ("contract_manifest_id", "contract_manifest_version", "contract_manifest_hash"):
        if k not in obj:
            errors.append(f"missing:{k}")
    if obj.get("contract_manifest_id") != expected_manifest_id:
        errors.append(f"manifest_id:{obj.get('contract_manifest_id')}:expected:{expected_manifest_id}")
    if obj.get("contract_manifest_version") != CONTRACT_VERSION:
        errors.append(f"manifest_version:{obj.get('contract_manifest_version')}:expected:{CONTRACT_VERSION}")
    if obj.get("contract_manifest_hash") != CONTRACT_HASH:
        errors.append(f"manifest_hash:{obj.get('contract_manifest_hash')}:expected:{CONTRACT_HASH}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default=os.getenv("ECOAIMS_API_BASE_URL", "http://127.0.0.1:8009"))
    args = parser.parse_args()
    base_url = str(args.base_url).rstrip("/")

    session = requests.Session()
    index = _request_json(session, "GET", f"{base_url}/api/contracts/index")
    endpoint_map = index.get("endpoint_map")
    if not isinstance(endpoint_map, dict):
        sys.stdout.write(str({"ok": False, "error": "contracts/index missing endpoint_map"}) + "\n")
        return 1

    missing_keys = [k for k in fe_required_endpoint_keys() if k not in endpoint_map]
    errors: list[str] = []
    if missing_keys:
        errors.append(f"missing_endpoint_keys:{missing_keys}")

    calls: dict[str, tuple[str, str, dict[str, Any] | None, Any | None, bool]] = {
        "GET /api/energy-data": ("GET", "/api/energy-data", {"stream_id": "default", "limit": 12}, None, True),
        "GET /dashboard/state": ("GET", "/dashboard/state", {"stream_id": "default"}, None, True),
        "GET /diag/monitoring": ("GET", "/diag/monitoring", {"stream_id": "default", "required_min_for_comparison": 12}, None, True),
        "GET /dashboard/forecast": ("GET", "/dashboard/forecast", {"stream_id": "default"}, None, True),
        "GET /dashboard/dispatch": ("GET", "/dashboard/dispatch", {"stream_id": "default"}, None, True),
        "GET /dashboard/kpi": ("GET", "/dashboard/kpi", {"stream_id": "default"}, None, True),
        "GET /dashboard/health": ("GET", "/dashboard/health", {"stream_id": "default"}, None, True),
        "POST /dashboard/export": ("POST", "/dashboard/export", None, {"stream_id": "default", "artifact_type": "nze", "user": "doctor"}, True),
        "POST /dashboard/alerts/check": ("POST", "/dashboard/alerts/check", None, {"soc": 0.5, "re_generation": 0.0, "demand": 10.0, "grid_availability": True, "grid_cost": "low"}, True),
        "POST /optimize": ("POST", "/optimize", None, {"renewable_energy_avail": 20.0, "demand_energy": 50.0, "battery_SOC": 0.6, "grid_energy_avail": 100.0, "priority": "renewable"}, True),
        "GET /api/reports/precooling-impact": ("GET", "/api/reports/precooling-impact", {"period": "week"}, None, True),
        "GET /api/reports/precooling-impact/history": ("GET", "/api/reports/precooling-impact/history", {"period": "week", "granularity": "daily"}, None, True),
        "GET /api/reports/precooling-impact/filter-options": ("GET", "/api/reports/precooling-impact/filter-options", None, None, True),
        "GET /api/reports/precooling-impact/session-detail": ("GET", "/api/reports/precooling-impact/session-detail", {"row_id": "test-row", "period": "week"}, None, True),
        "GET /api/reports/precooling-impact/session-timeseries": ("GET", "/api/reports/precooling-impact/session-timeseries", {"row_id": "test-row", "period": "week"}, None, True),
        "GET /api/precooling/settings": ("GET", "/api/precooling/settings", None, None, True),
        "GET /api/precooling/settings/default": ("GET", "/api/precooling/settings/default", None, None, True),
        "POST /api/precooling/settings": ("POST", "/api/precooling/settings", None, {"config": {"general": {"enable_precooling": True}}}, True),
        "POST /api/precooling/settings/validate": ("POST", "/api/precooling/settings/validate", None, {"config": {"general": {"enable_precooling": True}}}, True),
        "POST /api/precooling/settings/reset": ("POST", "/api/precooling/settings/reset", None, {}, True),
        "POST /api/precooling/settings/apply": ("POST", "/api/precooling/settings/apply", None, {}, True),
        "GET /api/precooling/status": ("GET", "/api/precooling/status", {"zone_id": "floor1_a"}, None, True),
        "GET /api/precooling/status_v2": ("GET", "/api/precooling/status_v2", {"zone_id": "floor1_a"}, None, True),
        "GET /api/precooling/zones": ("GET", "/api/precooling/zones", None, None, True),
        "GET /api/precooling/schedule": ("GET", "/api/precooling/schedule", {"zone_id": "floor1_a"}, None, True),
        "GET /api/precooling/scenarios": ("GET", "/api/precooling/scenarios", {"zone_id": "floor1_a"}, None, True),
        "GET /api/precooling/kpi": ("GET", "/api/precooling/kpi", {"zone_id": "floor1_a"}, None, True),
        "GET /api/precooling/alerts": ("GET", "/api/precooling/alerts", {"zone_id": "floor1_a"}, None, True),
        "GET /api/precooling/audit": ("GET", "/api/precooling/audit", {"zone_id": "floor1_a"}, None, True),
        "POST /api/precooling/apply": ("POST", "/api/precooling/apply", None, {"zone_id": "floor1_a", "user": "doctor", "note": ""}, True),
        "POST /api/precooling/simulate": (
            "POST",
            "/api/precooling/simulate",
            None,
            {"zone_id": "floor1_a", "scenario": "optimized", "payload": {}, "objective_weights": {"battery_health": 0.15, "co2": 0.25, "comfort": 0.25, "cost": 0.35}},
            True,
        ),
    }

    for endpoint_key, (method, path, params, body, require_meta) in calls.items():
        if endpoint_key not in endpoint_map:
            continue
        expected_manifest_id = str(endpoint_map[endpoint_key].get("manifest_id") or "")
        try:
            obj = _request_json(session, method, f"{base_url}{path}", params=params, json_body=body)
        except Exception as e:
            errors.append(f"{endpoint_key}:request_error:{type(e).__name__}:{e}")
            continue
        if require_meta:
            errs = _must_have_contract_meta(obj, expected_manifest_id)
            for err in errs:
                errors.append(f"{endpoint_key}:{err}")

    ok = len(errors) == 0
    sys.stdout.write(str({"ok": ok, "base_url": base_url, "errors": errors, "count": len(errors)}) + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
