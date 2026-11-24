from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from precooling.config_models import PrecoolingSettings
from precooling.config_store import PrecoolingConfigStore
from precooling.config_validator import validate_settings
from precooling.contracts import BuildingParams, HVACParams, ObjectiveWeights, PrecoolingEngineInput


def default_settings() -> PrecoolingSettings:
    return PrecoolingSettings(version=1, updated_at=datetime.now(timezone.utc))


def _as_time_parts(value: str) -> tuple[int, int] | None:
    try:
        s = str(value).strip()
        if len(s) != 5 or s[2] != ":":
            return None
        hh = int(s[:2])
        mm = int(s[3:])
        if 0 <= hh <= 23 and 0 <= mm <= 59:
            return hh, mm
        return None
    except Exception:
        return None


class PrecoolingConfigService:
    def __init__(self, store: PrecoolingConfigStore | None = None) -> None:
        self._store = store or PrecoolingConfigStore()
        self._saved_by_zone: dict[str, PrecoolingSettings] = {}
        self._active_by_zone: dict[str, PrecoolingSettings] = {}

        saved = self._store.load_saved()
        active = self._store.load_active()
        if saved is None:
            saved = default_settings()
            self._store.save_saved(saved)
        if active is None:
            active = saved
            self._store.save_active(active)
        self._saved_by_zone[""] = saved
        self._active_by_zone[""] = active

    def _zone_key(self, zone_id: str | None) -> str:
        z = str(zone_id or "").strip()
        if not z:
            return ""
        return z

    def get_saved(self, zone_id: str | None = None) -> PrecoolingSettings:
        key = self._zone_key(zone_id)
        cached = self._saved_by_zone.get(key)
        if cached is not None:
            return cached
        loaded = self._store.load_saved(zone_id=key)
        if loaded is None:
            return self._saved_by_zone[""]
        self._saved_by_zone[key] = loaded
        return loaded

    def get_active(self, zone_id: str | None = None) -> PrecoolingSettings:
        key = self._zone_key(zone_id)
        cached = self._active_by_zone.get(key)
        if cached is not None:
            return cached
        loaded = self._store.load_active(zone_id=key)
        if loaded is None:
            return self._active_by_zone.get("") or self.get_saved("")
        self._active_by_zone[key] = loaded
        return loaded

    def get_default(self) -> PrecoolingSettings:
        return default_settings()

    def save(self, settings: PrecoolingSettings, zone_id: str | None = None) -> tuple[bool, list[str]]:
        errs = validate_settings(settings)
        if errs:
            return False, errs
        settings.updated_at = datetime.now(timezone.utc)
        key = self._zone_key(zone_id)
        self._saved_by_zone[key] = settings
        self._store.save_saved(settings, zone_id=key or None)
        return True, []

    def apply(self, zone_id: str | None = None) -> PrecoolingSettings:
        key = self._zone_key(zone_id)
        saved = self.get_saved(key)
        self._active_by_zone[key] = saved
        self._store.save_active(saved, zone_id=key or None)
        return saved

    def reset_saved_to_default(self, zone_id: str | None = None) -> PrecoolingSettings:
        defaults = default_settings()
        key = self._zone_key(zone_id)
        self._saved_by_zone[key] = defaults
        self._store.save_saved(defaults, zone_id=key or None)
        return defaults

    def validate(self, settings: PrecoolingSettings | None = None, zone_id: str | None = None) -> tuple[bool, list[str]]:
        target = settings or self.get_saved(zone_id)
        errs = validate_settings(target)
        return (len(errs) == 0), errs

    def apply_to_payload(self, payload: PrecoolingEngineInput) -> PrecoolingEngineInput:
        cfg = self.get_active(getattr(payload, "zone_id", None))
        if not cfg.general.enable_precooling:
            return payload

        hvac = HVACParams(
            cooling_capacity_kw=float(cfg.hvac.cooling_capacity_limit_kw),
            cop=float(payload.hvac.cop),
            temp_setpoint_min_c=float(cfg.hvac.setpoint_lower_bound_c),
            temp_setpoint_max_c=float(cfg.hvac.setpoint_upper_bound_c),
            rh_min_pct=float(cfg.hvac.rh_lower_bound_pct),
            rh_max_pct=float(cfg.hvac.rh_upper_bound_pct),
            min_runtime_min=int(cfg.hvac.minimum_runtime_min),
            max_setpoint_rate_c_per_h=float(cfg.hvac.max_setpoint_rate_c_per_h),
        )

        building = BuildingParams(
            floor_area_m2=float(cfg.building.floor_area_m2),
            volume_m3=float(cfg.building.volume_m3),
            u_value_wall_w_m2k=float(cfg.building.u_value_wall_w_m2k),
            u_value_roof_w_m2k=float(cfg.building.u_value_roof_w_m2k),
            shgc=float(cfg.building.shgc),
            ach=float(cfg.building.ach),
            thermal_mass_class=str(cfg.building.thermal_mass_class),
            internal_gain_w=float(cfg.building.internal_gain_w),
            window_area_m2=float(cfg.building.window_area_m2),
            window_azimuth_deg=float(cfg.building.window_azimuth_deg),
            window_shading_factor=float(cfg.building.window_shading_factor),
            people_count=float(cfg.building.people_count),
            sensible_w_per_person=float(cfg.building.sensible_w_per_person),
            equipment_w_m2=float(cfg.building.equipment_w_m2),
            equipment_offhours_fraction=float(cfg.building.equipment_offhours_fraction),
            ac_rh_equilibrium_pct=cfg.building.ac_rh_equilibrium_pct,
            ac_dehum_strength=float(cfg.building.ac_dehum_strength),
            thermal_tau_h=cfg.building.thermal_tau_h,
            thermal_r_k_per_kw=cfg.building.thermal_r_k_per_kw,
            mass_capacity_kwh_per_k=cfg.building.mass_capacity_kwh_per_k,
            mass_r_out_k_per_kw=float(cfg.building.mass_r_out_k_per_kw),
            air_gain_fraction=float(cfg.building.air_gain_fraction),
        )

        default_weights = ObjectiveWeights()
        if payload.weights.model_dump() == default_weights.model_dump():
            weights = ObjectiveWeights.model_validate(cfg.objective.weights.model_dump())
        else:
            weights = payload.weights

        return payload.model_copy(
            update={
                "scenario": payload.scenario or cfg.general.default_scenario,
                "hvac": hvac,
                "building": building,
                "weights": weights,
                "comfort_temp_min_c": float(cfg.comfort.minimum_indoor_temperature_c),
                "comfort_temp_max_c": float(cfg.comfort.maximum_indoor_temperature_c),
                "comfort_rh_min_pct": float(cfg.comfort.minimum_rh_pct),
                "comfort_rh_max_pct": float(cfg.comfort.maximum_rh_pct),
                "battery_soc_min": float(cfg.energy.battery_soc_min_for_precooling),
                "battery_soc_max": float(cfg.energy.battery_soc_max_for_precooling),
            }
        )

    def candidate_time_window(self, horizon_start: datetime, zone_id: str | None = None) -> tuple[datetime, datetime] | None:
        cfg = self.get_active(zone_id)
        s1 = _as_time_parts(cfg.time_window.earliest_allowed_start_time)
        s2 = _as_time_parts(cfg.time_window.latest_allowed_start_time)
        if s1 is None or s2 is None:
            return None
        earliest = horizon_start.replace(hour=s1[0], minute=s1[1], second=0, microsecond=0)
        latest = horizon_start.replace(hour=s2[0], minute=s2[1], second=0, microsecond=0)
        return earliest, latest

    def rule_based_candidate_params(self, zone_id: str | None = None) -> dict[str, Any]:
        cfg = self.get_active(zone_id)
        return {
            "start_time": cfg.fallback.fallback_start_time if cfg.fallback.enable_fallback else "06:00",
            "duration_min": int(cfg.fallback.fallback_duration_min),
            "temp_setpoint_c": float(cfg.fallback.fallback_temperature_c),
            "rh_setpoint_pct": float(cfg.fallback.fallback_rh_pct),
        }


_CONFIG_SERVICE = PrecoolingConfigService()


def get_precooling_config_service() -> PrecoolingConfigService:
    return _CONFIG_SERVICE
