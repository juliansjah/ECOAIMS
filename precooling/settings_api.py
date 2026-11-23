from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from precooling.config_models import PrecoolingSettings
from precooling.config_service import get_precooling_config_service
from utils.contract_meta import CONTRACT_HASH, CONTRACT_VERSION


router = APIRouter(prefix="/settings", tags=["precooling-settings"])


def _attach_contract(payload: dict[str, Any], manifest_id: str) -> dict[str, Any]:
    out = dict(payload or {})
    out["contract_manifest_id"] = str(manifest_id)
    out["contract_manifest_version"] = CONTRACT_VERSION
    out["contract_manifest_hash"] = CONTRACT_HASH
    return out


class SettingsSaveRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")
    zone_id: str | None = None
    settings: PrecoolingSettings | None = None
    config: dict[str, Any] | None = None

    def model_post_init(self, __context: Any) -> None:
        if self.config is None:
            raw = getattr(self, "__pydantic_extra__", None)
            if isinstance(raw, dict) and isinstance(raw.get("config"), dict):
                self.config = raw.get("config")


class SettingsValidateRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")
    zone_id: str | None = None
    settings: PrecoolingSettings | None = None
    config: dict[str, Any] | None = None

    def model_post_init(self, __context: Any) -> None:
        if self.config is None:
            raw = getattr(self, "__pydantic_extra__", None)
            if isinstance(raw, dict) and isinstance(raw.get("config"), dict):
                self.config = raw.get("config")


def _priority_value(v: Any) -> int:
    if isinstance(v, (int, float)):
        return int(max(1, min(5, int(v))))
    if isinstance(v, str):
        key = v.strip().lower()
        mapping = {"low": 2, "medium": 3, "high": 4}
        if key in mapping:
            return mapping[key]
    return 3


def _holiday_behavior(v: Any) -> str:
    if isinstance(v, str):
        key = v.strip().lower()
        if key in {"as_weekend", "disable", "enable"}:
            return key
        if key == "weekend":
            return "as_weekend"
        if key == "disabled":
            return "disable"
    return "as_weekend"


def _frontend_cfg_from_settings(s: PrecoolingSettings) -> dict[str, Any]:
    cfg = s.model_dump(mode="json")
    return {
        "general": {
            "enable_precooling": bool(cfg.get("general", {}).get("enable_precooling", True)),
            "enable_laeopf_mode": bool(cfg.get("general", {}).get("enable_laeopf_mode", True)),
            "default_operation_mode": cfg.get("general", {}).get("default_operation_mode", "advisory"),
            "default_scenario_type": cfg.get("general", {}).get("default_scenario", "optimized"),
        },
        "time_window": {
            "earliest_start_time": cfg.get("time_window", {}).get("earliest_allowed_start_time", "04:00"),
            "latest_start_time": cfg.get("time_window", {}).get("latest_allowed_start_time", "09:00"),
            "min_duration_min": cfg.get("time_window", {}).get("minimum_precooling_duration_min", 60),
            "max_duration_min": cfg.get("time_window", {}).get("maximum_precooling_duration_min", 150),
            "weekday_profile_enabled": bool(cfg.get("time_window", {}).get("weekday_profile_enabled", True)),
            "weekend_profile_enabled": bool(cfg.get("time_window", {}).get("weekend_profile_enabled", True)),
            "holiday_behavior": cfg.get("time_window", {}).get("holiday_behavior", "as_weekend"),
        },
        "comfort_limits": {
            # bawaan Permenkes 48/2016 (23-26 °C), lihat config_models.ComfortLimitsSettings
            "min_indoor_temp_c": cfg.get("comfort", {}).get("minimum_indoor_temperature_c", 23.0),
            "max_indoor_temp_c": cfg.get("comfort", {}).get("maximum_indoor_temperature_c", 26.0),
            "pre_occupancy_target_temp_c": cfg.get("comfort", {}).get("pre_occupancy_target_temperature_c", 23.0),
            "min_rh_pct": cfg.get("comfort", {}).get("minimum_rh_pct", 40.0),
            "max_rh_pct": cfg.get("comfort", {}).get("maximum_rh_pct", 60.0),
            "pre_occupancy_target_rh_pct": cfg.get("comfort", {}).get("pre_occupancy_target_rh_pct", 55.0),
            "comfort_priority_level": cfg.get("comfort", {}).get("comfort_priority_level", 3),
        },
        "hvac_constraints": {
            "cooling_capacity_limit_kw": cfg.get("hvac", {}).get("cooling_capacity_limit_kw", 30.0),
            "minimum_runtime_min": cfg.get("hvac", {}).get("minimum_runtime_min", 30),
            "maximum_runtime_min": cfg.get("hvac", {}).get("maximum_runtime_min", 240),
            "setpoint_lower_bound_c": cfg.get("hvac", {}).get("setpoint_lower_bound_c", 18.0),
            "setpoint_upper_bound_c": cfg.get("hvac", {}).get("setpoint_upper_bound_c", 28.0),
            "rh_lower_bound_pct": cfg.get("hvac", {}).get("rh_lower_bound_pct", 40.0),
            "rh_upper_bound_pct": cfg.get("hvac", {}).get("rh_upper_bound_pct", 65.0),
            "anti_short_cycle_enabled": bool(cfg.get("hvac", {}).get("anti_short_cycle_enabled", True)),
            "ramp_limit_enabled": bool(cfg.get("hvac", {}).get("ramp_limit_enabled", False)),
        },
        "building_parameters": {
            "thermal_mass_class": cfg.get("building", {}).get("thermal_mass_class", "medium"),
            "floor_area_m2": cfg.get("building", {}).get("floor_area_m2", 100.0),
            "volume_m3": cfg.get("building", {}).get("volume_m3", 300.0),
            "u_value_wall": cfg.get("building", {}).get("u_value_wall_w_m2k", 1.5),
            "u_value_roof": cfg.get("building", {}).get("u_value_roof_w_m2k", 1.0),
            "shgc": cfg.get("building", {}).get("shgc", 0.5),
            "ach_infiltration_rate": cfg.get("building", {}).get("ach", 0.5),
            "internal_gain_estimate_w_m2": float(cfg.get("building", {}).get("internal_gain_w", 800.0)) / max(1.0, float(cfg.get("building", {}).get("floor_area_m2", 100.0))),
        },
        "energy_coordination": {
            "prioritize_pv_surplus": bool(cfg.get("energy", {}).get("prioritize_pv_surplus", True)),
            "allow_battery_support": bool(cfg.get("energy", {}).get("allow_battery_support_for_precooling", True)),
            "disallow_grid_only": bool(cfg.get("energy", {}).get("disallow_grid_only_precooling", False)),
            "enable_tariff_aware_strategy": bool(cfg.get("energy", {}).get("enable_tariff_aware_strategy", True)),
            "enable_co2_aware_strategy": bool(cfg.get("energy", {}).get("enable_co2_aware_strategy", True)),
            "battery_soc_min": cfg.get("energy", {}).get("battery_soc_min_for_precooling", 0.15),
            "battery_soc_max": cfg.get("energy", {}).get("battery_soc_max_for_precooling", 0.85),
        },
        "objective_weights": {
            "weight_cost": cfg.get("objective", {}).get("weights", {}).get("cost", 0.35),
            "weight_co2": cfg.get("objective", {}).get("weights", {}).get("co2", 0.25),
            "weight_peak_reduction": cfg.get("objective", {}).get("weights", {}).get("peak", 0.2),
            "weight_comfort": cfg.get("objective", {}).get("weights", {}).get("comfort", 0.15),
            "weight_battery_health": cfg.get("objective", {}).get("weights", {}).get("battery_health", 0.15),
        },
        "fallback_rules": {
            "enable_fallback": bool(cfg.get("fallback", {}).get("enable_fallback", True)),
            "fallback_start_time": cfg.get("fallback", {}).get("fallback_start_time", "06:00"),
            "fallback_duration_min": cfg.get("fallback", {}).get("fallback_duration_min", 120),
            "fallback_temperature_c": cfg.get("fallback", {}).get("fallback_temperature_c", 22.0),
            "fallback_rh_pct": cfg.get("fallback", {}).get("fallback_rh_pct", 55.0),
            "trigger_on_missing_data": bool(cfg.get("fallback", {}).get("trigger_on_missing_data", True)),
            "trigger_on_optimizer_failure": bool(cfg.get("fallback", {}).get("trigger_on_optimizer_failure", True)),
            "trigger_on_battery_constraint": bool(cfg.get("fallback", {}).get("trigger_on_battery_constraint", True)),
            "trigger_on_comfort_risk": bool(cfg.get("fallback", {}).get("trigger_on_comfort_risk", True)),
        },
        "advanced": {
            "enable_latent_model": bool(cfg.get("advanced", {}).get("enable_latent_model", True)),
            "enable_exergy_model": bool(cfg.get("advanced", {}).get("enable_exergy_model", True)),
            "enable_psychrometric_diagnostics": bool(cfg.get("advanced", {}).get("enable_psychrometric_diagnostics", False)),
            "enable_candidate_ranking_debug": bool(cfg.get("advanced", {}).get("enable_candidate_ranking_debug", False)),
            "enable_experimental_scenario_runner": bool(cfg.get("advanced", {}).get("enable_experimental_scenario_runner", False)),
        },
    }


def _settings_from_frontend_cfg(cfg: dict[str, Any], base: PrecoolingSettings) -> PrecoolingSettings:
    general = cfg.get("general") if isinstance(cfg.get("general"), dict) else {}
    tw = cfg.get("time_window") if isinstance(cfg.get("time_window"), dict) else {}
    comfort = cfg.get("comfort_limits") if isinstance(cfg.get("comfort_limits"), dict) else {}
    hvac = cfg.get("hvac_constraints") if isinstance(cfg.get("hvac_constraints"), dict) else {}
    building = cfg.get("building_parameters") if isinstance(cfg.get("building_parameters"), dict) else {}
    energy = cfg.get("energy_coordination") if isinstance(cfg.get("energy_coordination"), dict) else {}
    w = cfg.get("objective_weights") if isinstance(cfg.get("objective_weights"), dict) else {}
    fb = cfg.get("fallback_rules") if isinstance(cfg.get("fallback_rules"), dict) else {}
    adv = cfg.get("advanced") if isinstance(cfg.get("advanced"), dict) else {}

    floor_area = float(building.get("floor_area_m2")) if building.get("floor_area_m2") is not None else float(base.building.floor_area_m2)
    internal_gain_w_m2 = building.get("internal_gain_estimate_w_m2")
    try:
        internal_gain_w = float(internal_gain_w_m2) * floor_area if internal_gain_w_m2 is not None else float(base.building.internal_gain_w)
    except Exception:
        internal_gain_w = float(base.building.internal_gain_w)

    patch = {
        "general": {
            "enable_precooling": bool(general.get("enable_precooling", base.general.enable_precooling)),
            "enable_laeopf_mode": bool(general.get("enable_laeopf_mode", base.general.enable_laeopf_mode)),
            "default_operation_mode": general.get("default_operation_mode", base.general.default_operation_mode),
            "default_scenario": general.get("default_scenario_type", base.general.default_scenario),
        },
        "time_window": {
            "earliest_allowed_start_time": tw.get("earliest_start_time", base.time_window.earliest_allowed_start_time),
            "latest_allowed_start_time": tw.get("latest_start_time", base.time_window.latest_allowed_start_time),
            "minimum_precooling_duration_min": int(tw.get("min_duration_min", base.time_window.minimum_precooling_duration_min)),
            "maximum_precooling_duration_min": int(tw.get("max_duration_min", base.time_window.maximum_precooling_duration_min)),
            "weekday_profile_enabled": bool(tw.get("weekday_profile_enabled", base.time_window.weekday_profile_enabled)),
            "weekend_profile_enabled": bool(tw.get("weekend_profile_enabled", base.time_window.weekend_profile_enabled)),
            "holiday_behavior": _holiday_behavior(tw.get("holiday_behavior", base.time_window.holiday_behavior)),
        },
        "comfort": {
            "minimum_indoor_temperature_c": float(comfort.get("min_indoor_temp_c", base.comfort.minimum_indoor_temperature_c)),
            "maximum_indoor_temperature_c": float(comfort.get("max_indoor_temp_c", base.comfort.maximum_indoor_temperature_c)),
            "pre_occupancy_target_temperature_c": float(comfort.get("pre_occupancy_target_temp_c", base.comfort.pre_occupancy_target_temperature_c)),
            "minimum_rh_pct": float(comfort.get("min_rh_pct", base.comfort.minimum_rh_pct)),
            "maximum_rh_pct": float(comfort.get("max_rh_pct", base.comfort.maximum_rh_pct)),
            "pre_occupancy_target_rh_pct": float(comfort.get("pre_occupancy_target_rh_pct", base.comfort.pre_occupancy_target_rh_pct)),
            "comfort_priority_level": _priority_value(comfort.get("comfort_priority_level", base.comfort.comfort_priority_level)),
        },
        "hvac": {
            "cooling_capacity_limit_kw": float(hvac.get("cooling_capacity_limit_kw", base.hvac.cooling_capacity_limit_kw)),
            "minimum_runtime_min": int(hvac.get("minimum_runtime_min", base.hvac.minimum_runtime_min)),
            "maximum_runtime_min": int(hvac.get("maximum_runtime_min", base.hvac.maximum_runtime_min)),
            "setpoint_lower_bound_c": float(hvac.get("setpoint_lower_bound_c", base.hvac.setpoint_lower_bound_c)),
            "setpoint_upper_bound_c": float(hvac.get("setpoint_upper_bound_c", base.hvac.setpoint_upper_bound_c)),
            "rh_lower_bound_pct": float(hvac.get("rh_lower_bound_pct", base.hvac.rh_lower_bound_pct)),
            "rh_upper_bound_pct": float(hvac.get("rh_upper_bound_pct", base.hvac.rh_upper_bound_pct)),
            "anti_short_cycle_enabled": bool(hvac.get("anti_short_cycle_enabled", base.hvac.anti_short_cycle_enabled)),
            "ramp_limit_enabled": bool(hvac.get("ramp_limit_enabled", base.hvac.ramp_limit_enabled)),
        },
        "building": {
            "thermal_mass_class": building.get("thermal_mass_class", base.building.thermal_mass_class),
            "floor_area_m2": float(floor_area),
            "volume_m3": float(building.get("volume_m3", base.building.volume_m3)),
            "u_value_wall_w_m2k": float(building.get("u_value_wall", base.building.u_value_wall_w_m2k)),
            "u_value_roof_w_m2k": float(building.get("u_value_roof", base.building.u_value_roof_w_m2k)),
            "shgc": float(building.get("shgc", base.building.shgc)),
            "ach": float(building.get("ach_infiltration_rate", base.building.ach)),
            "internal_gain_w": float(internal_gain_w),
        },
        "energy": {
            "prioritize_pv_surplus": bool(energy.get("prioritize_pv_surplus", base.energy.prioritize_pv_surplus)),
            "allow_battery_support_for_precooling": bool(energy.get("allow_battery_support", base.energy.allow_battery_support_for_precooling)),
            "disallow_grid_only_precooling": bool(energy.get("disallow_grid_only", base.energy.disallow_grid_only_precooling)),
            "enable_tariff_aware_strategy": bool(energy.get("enable_tariff_aware_strategy", base.energy.enable_tariff_aware_strategy)),
            "enable_co2_aware_strategy": bool(energy.get("enable_co2_aware_strategy", base.energy.enable_co2_aware_strategy)),
            "battery_soc_min_for_precooling": float(energy.get("battery_soc_min", base.energy.battery_soc_min_for_precooling)),
            "battery_soc_max_for_precooling": float(energy.get("battery_soc_max", base.energy.battery_soc_max_for_precooling)),
        },
        "objective": {
            "weights": {
                "cost": float(w.get("weight_cost", base.objective.weights.cost)),
                "co2": float(w.get("weight_co2", base.objective.weights.co2)),
                "peak": float(w.get("weight_peak_reduction", base.objective.weights.peak)),
                "comfort": float(w.get("weight_comfort", base.objective.weights.comfort)),
                "battery_health": float(w.get("weight_battery_health", base.objective.weights.battery_health)),
                "exergy": float(base.objective.weights.exergy),
            }
        },
        "fallback": {
            "enable_fallback": bool(fb.get("enable_fallback", base.fallback.enable_fallback)),
            "fallback_start_time": fb.get("fallback_start_time", base.fallback.fallback_start_time),
            "fallback_duration_min": int(fb.get("fallback_duration_min", base.fallback.fallback_duration_min)),
            "fallback_temperature_c": float(fb.get("fallback_temperature_c", base.fallback.fallback_temperature_c)),
            "fallback_rh_pct": float(fb.get("fallback_rh_pct", base.fallback.fallback_rh_pct)),
            "trigger_on_missing_data": bool(fb.get("trigger_on_missing_data", base.fallback.trigger_on_missing_data)),
            "trigger_on_optimizer_failure": bool(fb.get("trigger_on_optimizer_failure", base.fallback.trigger_on_optimizer_failure)),
            "trigger_on_battery_constraint": bool(fb.get("trigger_on_battery_constraint", base.fallback.trigger_on_battery_constraint)),
            "trigger_on_comfort_risk": bool(fb.get("trigger_on_comfort_risk", base.fallback.trigger_on_comfort_risk)),
        },
        "advanced": {
            "enable_latent_model": bool(adv.get("enable_latent_model", base.advanced.enable_latent_model)),
            "enable_exergy_model": bool(adv.get("enable_exergy_model", base.advanced.enable_exergy_model)),
            "enable_psychrometric_diagnostics": bool(adv.get("enable_psychrometric_diagnostics", base.advanced.enable_psychrometric_diagnostics)),
            "enable_candidate_ranking_debug": bool(adv.get("enable_candidate_ranking_debug", base.advanced.enable_candidate_ranking_debug)),
            "enable_experimental_scenario_runner": bool(adv.get("enable_experimental_scenario_runner", base.advanced.enable_experimental_scenario_runner)),
        },
    }
    merged = base.model_dump(mode="python")

    def _merge(dst: dict[str, Any], src: dict[str, Any]) -> None:
        for k, v in src.items():
            if isinstance(v, dict) and isinstance(dst.get(k), dict):
                _merge(dst[k], v)
            else:
                dst[k] = v

    _merge(merged, patch)
    return PrecoolingSettings.model_validate(merged)


def _bundle(svc, zone_id: str | None = None) -> dict[str, Any]:
    active = svc.get_active(zone_id)
    saved = svc.get_saved(zone_id)
    dirty = active.model_dump() != saved.model_dump()
    active_cfg = _frontend_cfg_from_settings(active)
    saved_cfg = _frontend_cfg_from_settings(saved)
    applied_at = active.updated_at.isoformat() if active.updated_at else "-"
    updated_at = saved.updated_at.isoformat() if saved.updated_at else "-"
    return {
        "zone_id": zone_id,
        "active": active_cfg,
        "saved": saved_cfg,
        "draft": saved_cfg,
        "dirty": bool(dirty),
        "applied_at": applied_at,
        "updated_at": updated_at,
    }


@router.get("")
def get_settings(zone_id: str | None = Query(default=None)) -> dict[str, Any]:
    svc = get_precooling_config_service()
    return _attach_contract(
        _bundle(svc, zone_id),
        "precooling_settings_get_contract",
    )


@router.get("/default")
def get_default_settings(zone_id: str | None = Query(default=None)) -> dict[str, Any]:
    svc = get_precooling_config_service()
    defaults = svc.get_default()
    return _attach_contract({"zone_id": zone_id, "default": _frontend_cfg_from_settings(defaults)}, "precooling_settings_default_contract")


@router.post("")
def save_settings(req: SettingsSaveRequest) -> dict[str, Any]:
    svc = get_precooling_config_service()
    zone_id = req.zone_id
    base = svc.get_saved(zone_id)
    incoming = req.settings
    if incoming is None and isinstance(req.config, dict):
        incoming = _settings_from_frontend_cfg(req.config, base)
    if incoming is None:
        raise HTTPException(status_code=400, detail={"errors": ["missing_settings_payload"]})
    ok, errors = svc.save(incoming, zone_id=zone_id)
    if not ok:
        raise HTTPException(status_code=400, detail={"errors": errors})
    return _attach_contract(
        {"status": "success", "zone_id": zone_id, "saved": _frontend_cfg_from_settings(svc.get_saved(zone_id)), "bundle": _bundle(svc, zone_id), "warnings": []},
        "precooling_settings_save_contract",
    )


@router.post("/validate")
def validate_settings(req: SettingsValidateRequest) -> dict[str, Any]:
    svc = get_precooling_config_service()
    zone_id = req.zone_id
    target = req.settings
    if target is None and isinstance(req.config, dict):
        target = _settings_from_frontend_cfg(req.config, svc.get_saved(zone_id))
    ok, errors = svc.validate(target, zone_id=zone_id)
    return _attach_contract({"zone_id": zone_id, "valid": bool(ok), "ok": bool(ok), "errors": errors, "warnings": []}, "precooling_settings_validate_contract")


@router.post("/reset")
def reset_settings(zone_id: str | None = Query(default=None)) -> dict[str, Any]:
    svc = get_precooling_config_service()
    saved = svc.reset_saved_to_default(zone_id=zone_id)
    return _attach_contract(
        {"status": "success", "zone_id": zone_id, "saved": _frontend_cfg_from_settings(saved), "bundle": _bundle(svc, zone_id), "warnings": []},
        "precooling_settings_reset_contract",
    )


@router.post("/apply")
def apply_settings(zone_id: str | None = Query(default=None)) -> dict[str, Any]:
    svc = get_precooling_config_service()
    ok, errors = svc.validate(zone_id=zone_id)
    if not ok:
        return _attach_contract(
            {"status": "error", "zone_id": zone_id, "ok": "false", "errors": errors, "bundle": _bundle(svc, zone_id)},
            "precooling_settings_apply_contract",
        )
    active = svc.apply(zone_id=zone_id)
    return _attach_contract(
        {"status": "success", "zone_id": zone_id, "ok": "true", "errors": [], "active": _frontend_cfg_from_settings(active), "bundle": _bundle(svc, zone_id)},
        "precooling_settings_apply_contract",
    )
