from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from precooling.contracts import ObjectiveWeights, ScenarioType


OperationMode = Literal["monitoring", "advisory", "auto", "fallback"]
HolidayBehavior = Literal["as_weekend", "disable", "enable"]


class GeneralSettings(BaseModel):
    enable_precooling: bool = True
    enable_laeopf_mode: bool = True
    default_operation_mode: OperationMode = "advisory"
    default_scenario: ScenarioType = "optimized"


class TimeWindowSettings(BaseModel):
    earliest_allowed_start_time: str = Field(default="04:00")
    latest_allowed_start_time: str = Field(default="09:00")
    minimum_precooling_duration_min: int = Field(default=60, ge=1)
    maximum_precooling_duration_min: int = Field(default=150, ge=1)
    candidate_step_min: int = Field(default=30, ge=5)
    weekday_profile_enabled: bool = True
    weekend_profile_enabled: bool = True
    holiday_behavior: HolidayBehavior = "as_weekend"


class ComfortLimitsSettings(BaseModel):
    # Permenkes RI 48/2016 Tabel 6 (suhu bola kering 23-26 °C, RH 40-60 %), jam operasional
    # 07.30-16.00; keputusan pembimbing D3-D5 (19-22 Okt 2026). Menggantikan bawaan lama 21-25 °C.
    # Konfigurasi yang SUDAH tersimpan (file/DB) tidak berubah otomatis.
    minimum_indoor_temperature_c: float = 23.0
    maximum_indoor_temperature_c: float = 26.0
    pre_occupancy_target_temperature_c: float = 23.0
    minimum_rh_pct: float = 40.0
    maximum_rh_pct: float = 60.0
    pre_occupancy_target_rh_pct: float = 55.0
    comfort_priority_level: int = Field(default=3, ge=1, le=5)


class HVACConstraintsSettings(BaseModel):
    cooling_capacity_limit_kw: float = Field(default=30.0, gt=0)
    minimum_runtime_min: int = Field(default=30, ge=0)
    maximum_runtime_min: int = Field(default=240, ge=0)
    setpoint_lower_bound_c: float = 18.0
    setpoint_upper_bound_c: float = 28.0
    rh_lower_bound_pct: float = 40.0
    rh_upper_bound_pct: float = 65.0
    anti_short_cycle_enabled: bool = True
    ramp_limit_enabled: bool = False
    max_setpoint_rate_c_per_h: float = Field(default=1.5, gt=0)


class BuildingParametersSettings(BaseModel):
    thermal_mass_class: Literal["light", "medium", "heavy"] = "medium"
    floor_area_m2: float = Field(default=100.0, gt=0)
    volume_m3: float = Field(default=300.0, gt=0)
    u_value_wall_w_m2k: float = Field(default=1.5, gt=0)
    u_value_roof_w_m2k: float = Field(default=1.0, gt=0)
    shgc: float = Field(default=0.5, ge=0, le=1)
    ach: float = Field(default=0.5, ge=0)
    internal_gain_w: float = Field(default=800.0, ge=0)
    window_area_m2: float = Field(default=0.0, ge=0)
    window_azimuth_deg: float = Field(default=270.0, ge=0, le=360)
    window_shading_factor: float = Field(default=1.0, ge=0, le=1)
    people_count: float = Field(default=0.0, ge=0)
    sensible_w_per_person: float = Field(default=75.0, ge=0)
    equipment_w_m2: float = Field(default=0.0, ge=0)
    equipment_offhours_fraction: float = Field(default=0.2, ge=0, le=1)
    # Model RH lama dikalibrasi (3.20). None = perilaku lama.
    ac_rh_equilibrium_pct: float | None = Field(default=None, ge=0, le=100)
    ac_dehum_strength: float = Field(default=1.0, ge=0, le=1)
    # Parameter termal empiris dari logger (tracker 3.40). None = kelas massa termal.
    thermal_tau_h: float | None = Field(default=None, gt=0, le=48)
    thermal_r_k_per_kw: float | None = Field(default=None, gt=0, le=50)
    # Model dua simpul (3.45). Aktif bila mass_capacity_kwh_per_k diisi.
    mass_capacity_kwh_per_k: float | None = Field(default=None, gt=0, le=1000)
    mass_r_out_k_per_kw: float = Field(default=5.0, gt=0, le=100)
    air_gain_fraction: float = Field(default=0.5, ge=0, le=1)


class EnergyCoordinationSettings(BaseModel):
    prioritize_pv_surplus: bool = True
    allow_battery_support_for_precooling: bool = True
    disallow_grid_only_precooling: bool = False
    enable_tariff_aware_strategy: bool = True
    enable_co2_aware_strategy: bool = True
    battery_soc_min_for_precooling: float = Field(default=0.15, ge=0, le=1)
    battery_soc_max_for_precooling: float = Field(default=0.85, ge=0, le=1)


class ObjectiveWeightsSettings(BaseModel):
    weights: ObjectiveWeights = Field(default_factory=ObjectiveWeights)


class FallbackRulesSettings(BaseModel):
    enable_fallback: bool = True
    fallback_start_time: str = Field(default="06:00")
    fallback_duration_min: int = Field(default=120, ge=1)
    fallback_temperature_c: float = 22.0
    fallback_rh_pct: float = 55.0
    trigger_on_missing_data: bool = True
    trigger_on_optimizer_failure: bool = True
    trigger_on_battery_constraint: bool = True
    trigger_on_comfort_risk: bool = True


class AdvancedResearchSettings(BaseModel):
    enable_latent_model: bool = True
    enable_exergy_model: bool = True
    enable_psychrometric_diagnostics: bool = False
    enable_candidate_ranking_debug: bool = False
    enable_experimental_scenario_runner: bool = False


class PrecoolingSettings(BaseModel):
    version: int = 1
    updated_at: datetime | None = None
    general: GeneralSettings = Field(default_factory=GeneralSettings)
    time_window: TimeWindowSettings = Field(default_factory=TimeWindowSettings)
    comfort: ComfortLimitsSettings = Field(default_factory=ComfortLimitsSettings)
    hvac: HVACConstraintsSettings = Field(default_factory=HVACConstraintsSettings)
    building: BuildingParametersSettings = Field(default_factory=BuildingParametersSettings)
    energy: EnergyCoordinationSettings = Field(default_factory=EnergyCoordinationSettings)
    objective: ObjectiveWeightsSettings = Field(default_factory=ObjectiveWeightsSettings)
    fallback: FallbackRulesSettings = Field(default_factory=FallbackRulesSettings)
    advanced: AdvancedResearchSettings = Field(default_factory=AdvancedResearchSettings)
