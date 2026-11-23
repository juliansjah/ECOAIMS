from __future__ import annotations

import json
import os
import time
from typing import Any
from uuid import uuid4

import requests

from utils.config import get_env

_FE_SESSION_ID: str = os.getenv("ECOAIMS_FE_SESSION_ID", "").strip() or uuid4().hex
_FE_BOOT_TS: int = int(os.getenv("ECOAIMS_FE_BOOT_TS", "") or 0) or int(time.time())


def _trace_headers() -> dict[str, str]:
    build = str(os.getenv("ECOAIMS_FE_BUILD_ID", "").strip() or f"dash-{_FE_BOOT_TS}")
    headers: dict[str, str] = {
        "X-ECOAIMS-FE-BUILD": build,
        "X-ECOAIMS-FE-SESSION": _FE_SESSION_ID,
    }
    v = os.getenv("ECOAIMS_FE_VERSION")
    if isinstance(v, str) and v.strip():
        headers["X-ECOAIMS-FE-VERSION"] = v.strip()
    return headers


def get_base_url() -> str:
    return get_env("ECOAIMS_API_BASE_URL", get_env("PRECOOLING_API_BASE_URL", "http://127.0.0.1:8008")).rstrip("/")


def _request_json(method: str, path: str, params: dict[str, Any] | None = None, payload: dict[str, Any] | None = None, timeout: float = 6.0) -> dict[str, Any]:
    url = f"{get_base_url()}{path}"
    try:
        resp = requests.request(method=method, url=url, params=params, json=payload, timeout=timeout, headers=_trace_headers())
        if resp.status_code >= 400:
            return {"ok": False, "status_code": resp.status_code, "error": resp.text}
        try:
            return {"ok": True, "data": resp.json()}
        except Exception:
            return {"ok": True, "data": json.loads(resp.text)}
    except Exception as e:
        return {"ok": False, "status_code": None, "error": str(e)}


def get_status(zone_id: str) -> dict[str, Any]:
    return _request_json("GET", "/api/precooling/status", params={"zone_id": zone_id})


def get_schedule(zone_id: str) -> dict[str, Any]:
    return _request_json("GET", "/api/precooling/schedule", params={"zone_id": zone_id})


def get_kpi(zone_id: str) -> dict[str, Any]:
    return _request_json("GET", "/api/precooling/kpi", params={"zone_id": zone_id})


def get_alerts(zone_id: str) -> dict[str, Any]:
    return _request_json("GET", "/api/precooling/alerts", params={"zone_id": zone_id})


def get_audit(limit: int = 200) -> dict[str, Any]:
    return _request_json("GET", "/api/precooling/audit", params={"limit": int(limit)})


def get_scenarios(zone_id: str) -> dict[str, Any]:
    return _request_json("GET", "/api/precooling/scenarios", params={"zone_id": zone_id})


def post_simulate(zone_id: str, scenario: str, payload: dict[str, Any], objective_weights: dict[str, Any] | None = None, manual_overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {"zone_id": zone_id, "scenario": scenario, "payload": payload}
    if objective_weights is not None:
        body["objective_weights"] = objective_weights
    if manual_overrides is not None:
        body["manual_overrides"] = manual_overrides
    return _request_json("POST", "/api/precooling/simulate", payload=body, timeout=30.0)


def post_apply(zone_id: str, user: str = "dash", note: str = "") -> dict[str, Any]:
    return _request_json("POST", "/api/precooling/apply", payload={"zone_id": zone_id, "user": user, "note": note})


def post_force_fallback(zone_id: str, active: bool, user: str = "dash", note: str = "") -> dict[str, Any]:
    resp = _request_json("POST", "/api/precooling/force_fallback", payload={"zone_id": zone_id, "active": bool(active), "user": user, "note": note})
    if not resp.get("ok") and resp.get("status_code") == 404:
        return _request_json("POST", "/api/precooling/apply", payload={"zone_id": zone_id, "user": user, "note": f"{note} (compat_apply_when_force_fallback_404)"})
    return resp


def get_settings(zone_id: str | None = None) -> dict[str, Any]:
    params: dict[str, Any] | None = None
    if zone_id:
        params = {"zone_id": zone_id}
    return _request_json("GET", "/api/precooling/settings", params=params)


def get_settings_default(zone_id: str | None = None) -> dict[str, Any]:
    params: dict[str, Any] | None = None
    if zone_id:
        params = {"zone_id": zone_id}
    return _request_json("GET", "/api/precooling/settings/default", params=params)


def post_settings_save(settings: dict[str, Any], zone_id: str | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {"settings": settings}
    if zone_id:
        payload["zone_id"] = zone_id
    return _request_json("POST", "/api/precooling/settings", payload=payload, timeout=15.0)


def post_settings_validate(settings: dict[str, Any] | None = None, zone_id: str | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {"settings": settings}
    if zone_id:
        payload["zone_id"] = zone_id
    return _request_json("POST", "/api/precooling/settings/validate", payload=payload, timeout=15.0)


def post_settings_reset(zone_id: str | None = None) -> dict[str, Any]:
    params: dict[str, Any] | None = None
    if zone_id:
        params = {"zone_id": zone_id}
    return _request_json("POST", "/api/precooling/settings/reset", params=params, timeout=15.0)


def post_settings_apply(zone_id: str | None = None) -> dict[str, Any]:
    params: dict[str, Any] | None = None
    if zone_id:
        params = {"zone_id": zone_id}
    return _request_json("POST", "/api/precooling/settings/apply", params=params, timeout=15.0)
