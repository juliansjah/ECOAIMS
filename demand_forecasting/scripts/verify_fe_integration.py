from __future__ import annotations

import argparse
import os
import sys
from typing import Any

import requests

from utils.contract_meta import CONTRACT_HASH, CONTRACT_VERSION, REGISTRY_MANIFEST_ID


def _http_get_json(session: requests.Session, url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    resp = session.get(url, params=params, timeout=15)
    resp.raise_for_status()
    obj = resp.json()
    if not isinstance(obj, dict):
        raise TypeError(f"expected object JSON from {url}")
    return obj


def _http_post_json(session: requests.Session, url: str, payload: dict[str, Any]) -> dict[str, Any]:
    resp = session.post(url, json=payload, timeout=30)
    resp.raise_for_status()
    obj = resp.json()
    if not isinstance(obj, dict):
        raise TypeError(f"expected object JSON from {url}")
    return obj


def _require_fields(obj: dict[str, Any], fields: list[str], label: str) -> list[str]:
    missing = [f for f in fields if f not in obj]
    return [f"{label}:missing_field:{m}" for m in missing]


def _require_contract_meta(obj: dict[str, Any], label: str) -> list[str]:
    errors: list[str] = []
    errors.extend(_require_fields(obj, ["contract_manifest_id", "contract_manifest_version", "contract_manifest_hash"], label))
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default=os.getenv("ECOAIMS_API_BASE_URL", "http://127.0.0.1:8009"))
    args = parser.parse_args()

    base_url = str(args.base_url).rstrip("/")
    session = requests.Session()

    errors: list[str] = []

    health = session.get(f"{base_url}/health", timeout=10)
    if health.status_code != 200:
        errors.append(f"health:http_status:{health.status_code}")

    startup = _http_get_json(session, f"{base_url}/api/startup-info")
    errors.extend(_require_fields(startup, ["schema_version", "contract_version", "contract_manifest_hash"], "startup-info"))
    if startup.get("schema_version") != "startup_info_v1":
        errors.append(f"startup-info:schema_version:{startup.get('schema_version')}")
    if startup.get("contract_version") != CONTRACT_VERSION:
        errors.append(f"startup-info:contract_version:{startup.get('contract_version')}:expected:{CONTRACT_VERSION}")
    if startup.get("contract_manifest_hash") != CONTRACT_HASH:
        errors.append(f"startup-info:contract_manifest_hash:{startup.get('contract_manifest_hash')}:expected:{CONTRACT_HASH}")

    index = _http_get_json(session, f"{base_url}/api/contracts/index")
    endpoint_map = index.get("endpoint_map")
    manifests = index.get("manifests")
    if not isinstance(endpoint_map, dict):
        errors.append("contracts-index:missing_endpoint_map")
        endpoint_map = {}
    if not isinstance(manifests, list):
        errors.append("contracts-index:missing_manifests")
        manifests = []
    manifest_hash = None
    for m in manifests:
        if isinstance(m, dict) and m.get("manifest_id") == REGISTRY_MANIFEST_ID:
            manifest_hash = m.get("manifest_hash")
    if manifest_hash != CONTRACT_HASH:
        errors.append(f"contracts-index:manifest_hash:{manifest_hash}:expected:{CONTRACT_HASH}")

    manifest = _http_get_json(session, f"{base_url}/api/contracts/{REGISTRY_MANIFEST_ID}")
    mf_endpoint_map = manifest.get("endpoint_map")
    if not isinstance(mf_endpoint_map, dict):
        errors.append("contracts-manifest:missing_endpoint_map")
        mf_endpoint_map = {}

    checks: list[tuple[str, str, str, dict[str, Any] | None]] = [
        ("GET /api/energy-data", "GET", "/api/energy-data", {"stream_id": "default", "limit": 12}),
        ("GET /dashboard/state", "GET", "/dashboard/state", {"stream_id": "default"}),
        ("GET /diag/monitoring", "GET", "/diag/monitoring", {"stream_id": "default", "required_min_for_comparison": 12}),
        ("GET /api/precooling/status_v2", "GET", "/api/precooling/status_v2", {"zone_id": "floor1_a"}),
        ("GET /api/precooling/scenarios", "GET", "/api/precooling/scenarios", {"zone_id": "floor1_a"}),
        ("GET /api/precooling/kpi", "GET", "/api/precooling/kpi", {"zone_id": "floor1_a"}),
        ("POST /api/precooling/apply", "POST", "/api/precooling/apply", None),
        ("POST /api/precooling/simulate", "POST", "/api/precooling/simulate", None),
        ("GET /api/precooling/settings", "GET", "/api/precooling/settings", None),
        ("POST /api/precooling/settings/validate", "POST", "/api/precooling/settings/validate", None),
        ("GET /api/reports/precooling-impact", "GET", "/api/reports/precooling-impact", {"period": "week"}),
        ("GET /api/reports/precooling-impact/history", "GET", "/api/reports/precooling-impact/history", {"period": "week", "granularity": "daily"}),
        ("GET /api/reports/precooling-impact/filter-options", "GET", "/api/reports/precooling-impact/filter-options", None),
        ("GET /api/reports/precooling-impact/session-detail", "GET", "/api/reports/precooling-impact/session-detail", {"row_id": "test-row", "period": "week"}),
        ("GET /api/reports/precooling-impact/session-timeseries", "GET", "/api/reports/precooling-impact/session-timeseries", {"row_id": "test-row", "period": "week"}),
    ]

    for endpoint_key, method, path, params in checks:
        spec = mf_endpoint_map.get(endpoint_key) if isinstance(mf_endpoint_map, dict) else None
        required_fields: list[str] = []
        if isinstance(spec, dict):
            resp_spec = spec.get("response")
            if isinstance(resp_spec, dict) and isinstance(resp_spec.get("required_fields"), list):
                required_fields = [str(x) for x in resp_spec.get("required_fields") if x is not None]

        try:
            if method == "GET":
                payload = _http_get_json(session, f"{base_url}{path}", params=params if isinstance(params, dict) else None)
            else:
                if path == "/api/precooling/apply":
                    payload = _http_post_json(session, f"{base_url}{path}", {"zone_id": "floor1_a", "user": "doctor", "note": ""})
                elif path == "/api/precooling/simulate":
                    payload = _http_post_json(
                        session,
                        f"{base_url}{path}",
                        {
                            "zone_id": "floor1_a",
                            "scenario": "optimized",
                            "payload": {},
                            "objective_weights": {"battery_health": 0.15, "co2": 0.25, "comfort": 0.25, "cost": 0.35},
                        },
                    )
                elif path == "/api/precooling/settings/validate":
                    payload = _http_post_json(
                        session,
                        f"{base_url}{path}",
                        {"config": {"general": {"enable_precooling": True, "enable_laeopf_mode": True, "default_operation_mode": "advisory", "default_scenario_type": "optimized"}}},
                    )
                else:
                    payload = _http_post_json(session, f"{base_url}{path}", {})
        except Exception as e:
            errors.append(f"{endpoint_key}:request_error:{type(e).__name__}:{e}")
            continue

        errors.extend(_require_contract_meta(payload, endpoint_key))
        if required_fields:
            errors.extend(_require_fields(payload, required_fields, endpoint_key))

    ok = len(errors) == 0
    out = {"ok": ok, "base_url": base_url, "errors": errors, "count": len(errors)}
    sys.stdout.write(str(out) + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
