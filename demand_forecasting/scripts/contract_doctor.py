from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from dataclasses import dataclass
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from api.qa_scorecard_fastapi import create_app

try:
    from fastapi.testclient import TestClient
except Exception as e:  # pragma: no cover
    raise RuntimeError("fastapi testclient is required to run contract_doctor") from e

from precooling.config_service import get_precooling_config_service


@dataclass(frozen=True)
class CheckResult:
    endpoint_key: str
    ok: bool
    details: dict[str, Any]


def _precooling_simulate_payload() -> dict[str, Any]:
    payload = {
        "zone_id": "office_a",
        "scenario": "optimized",
        "weather": [
            {"timestamp": "2026-03-15T05:00:00+00:00", "outdoor_temp_c": 30, "outdoor_rh_pct": 75, "ghi_w_m2": 0, "wind_speed_m_s": 2},
            {"timestamp": "2026-03-15T05:15:00+00:00", "outdoor_temp_c": 31, "outdoor_rh_pct": 78, "ghi_w_m2": 50, "wind_speed_m_s": 2},
            {"timestamp": "2026-03-15T05:30:00+00:00", "outdoor_temp_c": 32, "outdoor_rh_pct": 80, "ghi_w_m2": 120, "wind_speed_m_s": 2},
            {"timestamp": "2026-03-15T05:45:00+00:00", "outdoor_temp_c": 33, "outdoor_rh_pct": 82, "ghi_w_m2": 200, "wind_speed_m_s": 2},
        ],
        "indoor": [{"timestamp": "2026-03-15T05:00:00+00:00", "zone_temp_c": 26, "zone_rh_pct": 60, "co2_ppm": 600}],
        "energy": [
            {"timestamp": "2026-03-15T05:00:00+00:00", "pv_forecast_kw": 2, "wt_forecast_kw": 1, "battery_soc": 0.6, "battery_power_limit_kw": 20, "grid_tariff_rp_per_kwh": 1600, "grid_emission_factor_kg_per_kwh": 0.68},
            {"timestamp": "2026-03-15T05:15:00+00:00", "pv_forecast_kw": 3, "wt_forecast_kw": 1, "battery_soc": 0.6, "battery_power_limit_kw": 20, "grid_tariff_rp_per_kwh": 1600, "grid_emission_factor_kg_per_kwh": 0.68},
            {"timestamp": "2026-03-15T05:30:00+00:00", "pv_forecast_kw": 4, "wt_forecast_kw": 1, "battery_soc": 0.6, "battery_power_limit_kw": 20, "grid_tariff_rp_per_kwh": 1600, "grid_emission_factor_kg_per_kwh": 0.68},
            {"timestamp": "2026-03-15T05:45:00+00:00", "pv_forecast_kw": 5, "wt_forecast_kw": 1, "battery_soc": 0.6, "battery_power_limit_kw": 20, "grid_tariff_rp_per_kwh": 1600, "grid_emission_factor_kg_per_kwh": 0.68},
        ],
    }
    return {"zone_id": "office_a", "scenario": "optimized", "payload": payload}


def _samples() -> dict[str, dict[str, Any]]:
    default_settings = get_precooling_config_service().get_default().model_dump(mode="json")
    return {
        "POST /api/precooling/simulate": _precooling_simulate_payload(),
        "POST /api/precooling/apply": {"zone_id": "office_a", "user": "doctor", "note": "contract doctor"},
        "POST /api/precooling/settings": {"settings": default_settings},
        "POST /api/precooling/settings/validate": {"settings": default_settings},
    }


def _call(client: TestClient, method: str, path: str, endpoint_key: str) -> tuple[int, Any]:
    method = method.upper().strip()
    if method == "GET":
        url = path
        if endpoint_key == "GET /api/precooling/status":
            url = f"{path}?zone_id=office_a"
        if endpoint_key == "GET /api/precooling/status_v2":
            url = f"{path}?zone_id=office_a"
        if endpoint_key == "GET /api/precooling/schedule":
            url = f"{path}?zone_id=office_a"
        if endpoint_key == "GET /api/precooling/scenarios":
            url = f"{path}?zone_id=office_a"
        if endpoint_key == "GET /api/precooling/kpi":
            url = f"{path}?zone_id=office_a"
        if endpoint_key == "GET /api/precooling/alerts":
            url = f"{path}?zone_id=office_a"
        if endpoint_key == "GET /api/energy-data":
            url = f"{path}?stream_id=default&limit=12"
        r = client.get(url)
        return r.status_code, r.json()
    if method == "POST":
        payload = _samples().get(endpoint_key, {})
        r = client.post(path, json=payload)
        out: Any
        try:
            out = r.json()
        except Exception:
            out = r.text
        return r.status_code, out
    r = client.request(method, path)
    try:
        return r.status_code, r.json()
    except Exception:
        return r.status_code, r.text


def _verify_runtime_contract(actual: Any, expected_meta: dict[str, Any]) -> tuple[bool, list[str]]:
    if not isinstance(actual, dict):
        return False, ["response_not_object"]
    errs: list[str] = []
    for k in ["contract_manifest_id", "contract_manifest_version"]:
        if not actual.get(k):
            errs.append(f"missing:{k}")
    exp_id = expected_meta.get("contract_manifest_id") or expected_meta.get("manifest_id")
    exp_ver = expected_meta.get("contract_manifest_version") or expected_meta.get("manifest_version")
    exp_hash = expected_meta.get("contract_manifest_hash")
    if exp_id and actual.get("contract_manifest_id") != exp_id:
        errs.append("contract_manifest_id_mismatch")
    if exp_ver and actual.get("contract_manifest_version") != exp_ver:
        errs.append("contract_manifest_version_mismatch")
    if exp_hash and actual.get("contract_manifest_hash") != exp_hash:
        errs.append("contract_manifest_hash_mismatch")
    return len(errs) == 0, errs


def run(endpoint_key: str | None = None) -> dict[str, Any]:
    app = create_app()
    client = TestClient(app)

    idx = client.get("/api/contracts/index")
    if idx.status_code != 200:
        return {"ok": False, "error": f"contracts_index_http_{idx.status_code}"}
    index = idx.json()
    endpoint_map = index.get("endpoint_map") if isinstance(index, dict) else None
    if not isinstance(endpoint_map, dict):
        return {"ok": False, "error": "contracts_index_missing_endpoint_map"}

    targets = [endpoint_key] if endpoint_key else list(endpoint_map.keys())
    results: list[CheckResult] = []

    for ek in targets:
        if ek not in endpoint_map:
            results.append(CheckResult(ek, False, {"step": "registry_index", "error": "endpoint_not_in_registry_index"}))
            continue
        meta = endpoint_map.get(ek) if isinstance(endpoint_map.get(ek), dict) else {}
        method, path = ek.split(" ", 1)
        detail: dict[str, Any] = {"endpoint_key": ek, "method": method, "path": path}

        mid = meta.get("manifest_id") or meta.get("contract_manifest_id")
        if not mid:
            results.append(CheckResult(ek, False, {"step": "registry_index", "error": "missing_manifest_id"}))
            continue
        detail["manifest_id"] = mid

        m = client.get(f"/api/contracts/{mid}")
        detail["manifest_http_status"] = m.status_code
        if m.status_code != 200:
            results.append(CheckResult(ek, False, {**detail, "step": "manifest", "error": "manifest_not_found"}))
            continue

        status_code, actual = _call(client, method, path, ek)
        detail["route_http_status"] = status_code
        if status_code != 200:
            results.append(CheckResult(ek, False, {**detail, "step": "route", "error": f"http_{status_code}"}))
            continue

        ok_meta, meta_errs = _verify_runtime_contract(actual, meta)
        detail["runtime_contract_ok"] = ok_meta
        detail["runtime_contract_errors"] = meta_errs
        results.append(CheckResult(ek, ok_meta, detail))

    ok = all(r.ok for r in results)
    return {
        "ok": ok,
        "checked": len(results),
        "failed": [r.details for r in results if not r.ok],
        "passed": [r.endpoint_key for r in results if r.ok],
    }


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--endpoint-key", default="", help="e.g. 'POST /api/precooling/settings'")
    args = ap.parse_args(argv[1:])
    ek = str(args.endpoint_key or "").strip() or None
    out = run(endpoint_key=ek)
    print(json.dumps(out, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
