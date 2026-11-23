from __future__ import annotations

import re
from typing import Any, Literal

from fastapi import APIRouter, Query, Request
from datetime import datetime, timedelta, timezone
from pydantic import BaseModel, Field
from fastapi.responses import JSONResponse

from api.rate_limit import limiter
from precooling.contracts import ObjectiveWeights, PrecoolingEngineInput, ScenarioType
from precooling.settings_api import router as settings_router
from precooling.service import get_precooling_service
from utils.contract_meta import CONTRACT_HASH, CONTRACT_VERSION


router = APIRouter(prefix="/api/precooling", tags=["precooling"])
router.include_router(settings_router)

def _attach_contract(payload: dict[str, Any], manifest_id: str) -> dict[str, Any]:
    out = dict(payload or {})
    out["contract_manifest_id"] = str(manifest_id)
    out["contract_manifest_version"] = CONTRACT_VERSION
    out["contract_manifest_hash"] = CONTRACT_HASH
    return out


_RE_ZONE_ID = re.compile(r"^floor(?P<floor>[1-3])_(?P<zone>[abc])$", flags=re.IGNORECASE)


def _normalize_zone_id(zone_id: Any) -> str:
    raw = str(zone_id or "").strip()
    value = raw.lower()
    m = _RE_ZONE_ID.match(value)
    if not m:
        raise ValueError("invalid_zone_id")
    floor = m.group("floor")
    zone = m.group("zone").lower()
    return f"floor{floor}_{zone}"


def _zone_id_400(zone_id: Any) -> JSONResponse:
    raw = str(zone_id or "").strip()
    return JSONResponse(
        status_code=400,
        content=_attach_contract(
            {
                "status": "error",
                "error_code": "invalid_zone_id",
                "message": "zone_id must match floor{1|2|3}_{a|b|c}",
                "zone_id": raw,
                "expected": "floor{1|2|3}_{a|b|c}",
            },
            "precooling_error_contract",
        ),
    )


class PrecoolingSimulateRequest(BaseModel):
    zone_id: str = Field(default="floor1_a")
    scenario: ScenarioType = Field(default="optimized")
    objective_weights: ObjectiveWeights | None = None
    manual_overrides: dict[str, Any] | None = None
    payload: dict[str, Any] = Field(default_factory=dict)


class PrecoolingApplyRequest(BaseModel):
    zone_id: str = Field(default="floor1_a")
    user: str = Field(default="system")
    note: str = Field(default="")


class PrecoolingForceFallbackRequest(BaseModel):
    zone_id: str = Field(default="floor1_a")
    active: bool = Field(default=True)
    user: str = Field(default="system")
    note: str = Field(default="")


class PrecoolingSelectorPreviewRequest(BaseModel):
    zone_id: str = Field(default="floor1_a")
    payload: dict[str, Any] = Field(default_factory=dict)
    return_candidates: bool = False


@router.get("/status")
def precooling_status(zone_id: str = Query(default="floor1_a")):
    try:
        zid = _normalize_zone_id(zone_id)
    except ValueError:
        return _zone_id_400(zone_id)
    svc = get_precooling_service()
    result = _attach_contract(svc.get_status(zone_id=zid), "precooling_status_contract")
    result["ok"] = "true"
    return result


@router.get("/status_v2")
def precooling_status_v2(zone_id: str = Query(default="floor1_a")):
    try:
        zid = _normalize_zone_id(zone_id)
    except ValueError:
        return _zone_id_400(zone_id)
    svc = get_precooling_service()
    result = _attach_contract(svc.get_status_v2(zone_id=zid), "precooling_status_v2_contract")
    result["ok"] = "true"
    return result


@router.get("/zones")
def precooling_zones():
    svc = get_precooling_service()
    return _attach_contract(svc.get_zones(), "precooling_zones_contract")


@router.get("/schedule")
def precooling_schedule(zone_id: str = Query(default="floor1_a")):
    try:
        zid = _normalize_zone_id(zone_id)
    except ValueError:
        return _zone_id_400(zone_id)
    svc = get_precooling_service()
    result = _attach_contract(svc.get_schedule(zone_id=zid), "precooling_schedule_contract")
    result["ok"] = "true"
    return result


def _fallback_simulate_payload(*, zone_id: str, warnings: list[str]) -> dict[str, Any]:
    return {
        "status": "fallback",
        "zone_id": zone_id,
        "schedule": {
            "start_time": None,
            "end_time": None,
            "duration_min": 0,
            "temperature_schedule": [],
            "rh_schedule": [],
            "energy_source_support": {},
        },
        "comparison": {},
        "kpi": {
            "energy_saving_kwh": 0.0,
            "peak_reduction_kw": 0.0,
            "cost_saving_rp": 0.0,
            "co2_reduction_kg": 0.0,
            "comfort_compliance_pct": 0.0,
            "latent_load_kwh": 0.0,
            "shr_avg": 0.75,
            "exergy_efficiency": 0.6,
            "ipei": 0.5,
        },
        "explainability": {
            "reason": [],
            "confidence_score": 0.0,
            "fallback_used": True,
            "warnings": warnings,
        },
        "constraint_check": {
            "temperature": "pass",
            "humidity": "pass",
            "hvac_capacity": "pass",
            "battery_soc": "pass",
            "notes": warnings,
        },
        "alerts": [],
        "audit_trail": [],
    }


def _ensure_minimum_payload(payload_dict: dict[str, Any]) -> dict[str, Any]:
    zone_id = str(payload_dict.get("zone_id") or "office_a")
    scenario = str(payload_dict.get("scenario") or "optimized")
    ts0 = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    weather = payload_dict.get("weather")
    indoor = payload_dict.get("indoor")
    energy = payload_dict.get("energy")

    if not weather:
        payload_dict["weather"] = [
            {"timestamp": (ts0 + timedelta(hours=0)).isoformat(), "outdoor_temp_c": 30, "outdoor_rh_pct": 75, "ghi_w_m2": 0, "wind_speed_m_s": 2},
            {"timestamp": (ts0 + timedelta(hours=1)).isoformat(), "outdoor_temp_c": 31, "outdoor_rh_pct": 78, "ghi_w_m2": 80, "wind_speed_m_s": 2},
            {"timestamp": (ts0 + timedelta(hours=2)).isoformat(), "outdoor_temp_c": 32, "outdoor_rh_pct": 80, "ghi_w_m2": 160, "wind_speed_m_s": 2},
            {"timestamp": (ts0 + timedelta(hours=3)).isoformat(), "outdoor_temp_c": 33, "outdoor_rh_pct": 82, "ghi_w_m2": 240, "wind_speed_m_s": 2},
        ]
    if not indoor:
        payload_dict["indoor"] = [{"timestamp": ts0.isoformat(), "zone_temp_c": 26, "zone_rh_pct": 60, "co2_ppm": 600}]
    if not energy:
        payload_dict["energy"] = [
            {"timestamp": (ts0 + timedelta(hours=0)).isoformat(), "pv_forecast_kw": 2, "wt_forecast_kw": 1, "battery_soc": 0.6, "battery_power_limit_kw": 20, "grid_tariff_rp_per_kwh": 1600, "grid_emission_factor_kg_per_kwh": 0.68},
            {"timestamp": (ts0 + timedelta(hours=1)).isoformat(), "pv_forecast_kw": 3, "wt_forecast_kw": 1, "battery_soc": 0.6, "battery_power_limit_kw": 20, "grid_tariff_rp_per_kwh": 1600, "grid_emission_factor_kg_per_kwh": 0.68},
            {"timestamp": (ts0 + timedelta(hours=2)).isoformat(), "pv_forecast_kw": 4, "wt_forecast_kw": 1, "battery_soc": 0.6, "battery_power_limit_kw": 20, "grid_tariff_rp_per_kwh": 1600, "grid_emission_factor_kg_per_kwh": 0.68},
            {"timestamp": (ts0 + timedelta(hours=3)).isoformat(), "pv_forecast_kw": 5, "wt_forecast_kw": 1, "battery_soc": 0.6, "battery_power_limit_kw": 20, "grid_tariff_rp_per_kwh": 1600, "grid_emission_factor_kg_per_kwh": 0.68},
        ]

    payload_dict["zone_id"] = zone_id
    payload_dict["scenario"] = scenario
    return payload_dict


@router.post("/simulate")
@limiter.limit("20/minute")
def precooling_simulate(req: PrecoolingSimulateRequest, request: Request):
    try:
        zid = _normalize_zone_id(req.zone_id)
    except ValueError:
        return _zone_id_400(req.zone_id)
    svc = get_precooling_service()

    payload_dict = dict(req.payload or {})
    payload_dict["zone_id"] = zid
    payload_dict["scenario"] = req.scenario
    if req.objective_weights is not None:
        payload_dict["weights"] = req.objective_weights.model_dump()
    if req.manual_overrides:
        payload_dict.update(req.manual_overrides)

    payload_dict = _ensure_minimum_payload(payload_dict)

    try:
        payload = PrecoolingEngineInput.model_validate(payload_dict)
    except Exception as e:
        return _attach_contract(
            _fallback_simulate_payload(zone_id=zid, warnings=[f"invalid payload: {e}"]),
            "precooling_simulate_contract",
        )

    try:
        result = svc.run(payload)
        return _attach_contract(result.model_dump(), "precooling_simulate_contract")
    except Exception as e:
        return _attach_contract(
            _fallback_simulate_payload(zone_id=zid, warnings=[f"engine error: {e}"]),
            "precooling_simulate_contract",
        )

@router.post("/selector/preview")
@limiter.limit("30/minute")
def precooling_selector_preview(req: PrecoolingSelectorPreviewRequest, request: Request):
    try:
        zid = _normalize_zone_id(req.zone_id)
    except ValueError:
        return _zone_id_400(req.zone_id)
    svc = get_precooling_service()

    payload_dict = dict(req.payload or {})
    payload_dict["zone_id"] = zid
    payload_dict = _ensure_minimum_payload(payload_dict)

    try:
        payload = PrecoolingEngineInput.model_validate(payload_dict)
    except Exception as e:
        return _attach_contract(
            {"ok": False, "zone_id": zid, "reason": "invalid_payload", "error": str(e)},
            "precooling_selector_preview_contract",
        )

    try:
        out = svc.selector_preview(payload, return_candidates=bool(req.return_candidates))
        return _attach_contract(out, "precooling_selector_preview_contract")
    except Exception as e:
        return _attach_contract(
            {"ok": False, "zone_id": zid, "reason": "preview_failed", "error": str(e)},
            "precooling_selector_preview_contract",
        )


@router.get("/scenarios")
def precooling_scenarios(zone_id: str = Query(default="floor1_a")):
    try:
        zid = _normalize_zone_id(zone_id)
    except ValueError:
        return _zone_id_400(zone_id)
    svc = get_precooling_service()
    result = _attach_contract(svc.get_scenarios(zone_id=zid), "precooling_scenarios_contract")
    result["ok"] = "true"
    return result


@router.get("/kpi")
def precooling_kpi(zone_id: str = Query(default="floor1_a")):
    try:
        zid = _normalize_zone_id(zone_id)
    except ValueError:
        return _zone_id_400(zone_id)
    svc = get_precooling_service()
    result = _attach_contract(svc.get_kpi(zone_id=zid), "precooling_kpi_contract")
    result["ok"] = "true"
    return result


@router.get("/alerts")
def precooling_alerts(zone_id: str = Query(default="floor1_a")):
    try:
        zid = _normalize_zone_id(zone_id)
    except ValueError:
        return _zone_id_400(zone_id)
    svc = get_precooling_service()
    result = _attach_contract(svc.get_alerts(zone_id=zid), "precooling_alerts_contract")
    result["ok"] = "true"
    return result


@router.get("/audit")
def precooling_audit(limit: int = Query(default=200, ge=1, le=2000)):
    svc = get_precooling_service()
    result = _attach_contract(svc.get_audit(limit=limit), "precooling_audit_contract")
    result["ok"] = "true"
    return result


@router.post("/apply")
@limiter.limit("30/minute")
def precooling_apply(req: PrecoolingApplyRequest, request: Request):
    try:
        zid = _normalize_zone_id(req.zone_id)
    except ValueError:
        return _zone_id_400(req.zone_id)
    svc = get_precooling_service()
    return _attach_contract(svc.apply(zone_id=zid, user=req.user, note=req.note), "precooling_apply_contract")


@router.post("/force_fallback")
@limiter.limit("30/minute")
def precooling_force_fallback(req: PrecoolingForceFallbackRequest, request: Request):
    try:
        zid = _normalize_zone_id(req.zone_id)
    except ValueError:
        return _zone_id_400(req.zone_id)
    svc = get_precooling_service()
    return _attach_contract(
        svc.force_fallback(zone_id=zid, active=req.active, user=req.user, note=req.note),
        "precooling_force_fallback_contract",
    )