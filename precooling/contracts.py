from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


ScenarioType = Literal["baseline", "rule_based", "optimized"]
OptimizerBackend = Literal["grid", "milp", "random", "mpc", "cem", "ga"]
SelectorBackend = Literal["grid", "milp", "bandit"]


class WeatherPoint(BaseModel):
    timestamp: datetime
    outdoor_temp_c: float = Field(..., ge=-40, le=60)
    outdoor_rh_pct: float = Field(..., ge=0, le=100)
    ghi_w_m2: float | None = Field(default=None, ge=0)
    wind_speed_m_s: float | None = Field(default=None, ge=0)


class IndoorPoint(BaseModel):
    timestamp: datetime
    zone_temp_c: float = Field(..., ge=0, le=60)
    zone_rh_pct: float = Field(..., ge=0, le=100)
    co2_ppm: float | None = Field(default=None, ge=0)
    supply_air_temp_c: float | None = None
    return_air_temp_c: float | None = None


class OccupancyPoint(BaseModel):
    timestamp: datetime
    occupancy_level: float = Field(default=0, ge=0)
    working_hour: bool = False
    holiday_flag: bool = False


class EnergyContextPoint(BaseModel):
    timestamp: datetime
    pv_forecast_kw: float = Field(default=0, ge=0)
    wt_forecast_kw: float = Field(default=0, ge=0)
    battery_soc: float = Field(default=0.5, ge=0, le=1)
    battery_power_limit_kw: float = Field(default=50, ge=0)
    grid_tariff_rp_per_kwh: float = Field(default=1600, ge=0)
    grid_emission_factor_kg_per_kwh: float = Field(default=0.68, ge=0)


class BuildingParams(BaseModel):
    floor_area_m2: float = Field(default=100.0, gt=0)
    volume_m3: float = Field(default=300.0, gt=0)
    u_value_wall_w_m2k: float = Field(default=1.5, gt=0)
    u_value_roof_w_m2k: float = Field(default=1.0, gt=0)
    shgc: float = Field(default=0.5, ge=0, le=1)
    ach: float = Field(default=0.5, ge=0)
    thermal_mass_class: Literal["light", "medium", "heavy"] = Field(default="medium")
    internal_gain_w: float = Field(default=800.0, ge=0)
    # Neraca panas tiga sumber (tracker 3.11). Default 0 = perilaku lama.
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


class HVACParams(BaseModel):
    cooling_capacity_kw: float = Field(default=30.0, gt=0)
    cop: float = Field(default=3.2, gt=0)
    temp_setpoint_min_c: float = Field(default=18.0)
    temp_setpoint_max_c: float = Field(default=28.0)
    rh_min_pct: float = Field(default=40.0, ge=0, le=100)
    rh_max_pct: float = Field(default=65.0, ge=0, le=100)
    min_runtime_min: int = Field(default=30, ge=0)
    # Batas laju perubahan setpoint (pembimbing 24 Nov 2026: 1,0-1,5 °C/jam, cegah thermal shock).
    max_setpoint_rate_c_per_h: float | None = Field(default=1.5, gt=0)


class ObjectiveWeights(BaseModel):
    cost: float = Field(default=1.0, ge=0)
    co2: float = Field(default=1.0, ge=0)
    peak: float = Field(default=1.0, ge=0)
    comfort: float = Field(default=2.0, ge=0)
    battery_health: float = Field(default=0.5, ge=0)
    exergy: float = Field(default=0.5, ge=0)


class PrecoolingCandidate(BaseModel):
    scenario: ScenarioType
    start_time: datetime | None = None
    duration_min: int = 0
    temp_setpoint_c: float | None = None
    rh_setpoint_pct: float | None = None


class SetpointPoint(BaseModel):
    timestamp: datetime
    temp_setpoint_c: float
    rh_setpoint_pct: float


class PrecoolingSchedule(BaseModel):
    start_time: datetime | None = None
    end_time: datetime | None = None
    duration_min: int = 0
    temperature_schedule: list[SetpointPoint] = Field(default_factory=list)
    rh_schedule: list[SetpointPoint] = Field(default_factory=list)
    energy_source_support: dict[str, Any] = Field(default_factory=dict)


class ConstraintCheck(BaseModel):
    temperature: Literal["pass", "fail"] = "pass"
    humidity: Literal["pass", "fail"] = "pass"
    hvac_capacity: Literal["pass", "fail"] = "pass"
    battery_soc: Literal["pass", "fail"] = "pass"
    notes: list[str] = Field(default_factory=list)


class Explainability(BaseModel):
    reason: list[str] = Field(default_factory=list)
    confidence_score: float = Field(default=0.5, ge=0, le=1)
    fallback_used: bool = False
    warnings: list[str] = Field(default_factory=list)


class PrecoolingKPI(BaseModel):
    energy_saving_kwh: float = 0.0
    peak_reduction_kw: float = 0.0
    cost_saving_rp: float = 0.0
    co2_reduction_kg: float = 0.0
    comfort_compliance_pct: float = 100.0
    latent_load_kwh: float = 0.0
    shr_avg: float = 0.75
    exergy_efficiency: float = 0.6
    ipei: float = 0.5


class ScenarioResult(BaseModel):
    schedule: PrecoolingSchedule
    kpi: PrecoolingKPI
    series: dict[str, list[float]] = Field(default_factory=dict)
    timestamps: list[datetime] = Field(default_factory=list)


class PrecoolingResult(BaseModel):
    status: Literal["baseline", "rule_based", "optimized", "fallback"] = "optimized"
    zone_id: str = "default"
    schedule: PrecoolingSchedule
    comparison: dict[str, ScenarioResult] = Field(default_factory=dict)
    kpi: PrecoolingKPI
    explainability: Explainability
    constraint_check: ConstraintCheck
    alerts: list[dict[str, Any]] = Field(default_factory=list)
    audit_trail: list[dict[str, Any]] = Field(default_factory=list)


class ForecastPoint(BaseModel):
    """Satu jam ramalan AI (item 3.2). Field kosong = tidak diramal (bukan nol)."""

    timestamp: datetime
    outdoor_temp_c: float | None = Field(default=None, ge=-40, le=60)
    outdoor_rh_pct: float | None = Field(default=None, ge=0, le=100)  # belum ada modelnya (3.16 ditunda)
    load_kw: float | None = Field(default=None, ge=0)  # beban total lt2, di-clip >= 0 kW sebelum masuk


class AIForecastContext(BaseModel):
    """Blok ramalan AI terpisah dari weather[] (keputusan pembimbing D1/D2, 19 Okt 2026).

    Ramalan TIDAK menggantikan data cuaca terukur. Titik weather[] dengan timestamp <= issue_time
    selalu dipakai apa adanya; hanya jam SESUDAH issue_time yang boleh memakai ramalan untuk
    perencanaan (lihat precooling/forecast_context.py). load_kw belum dipakai optimizer: sah untuk
    perencanaan pasokan (3.18), TIDAK sah sebagai pendekatan panas internal (3.13).
    """

    issue_time: datetime
    source: str = "ai_forecast"
    models: dict[str, str] = Field(default_factory=dict)  # mis. {"temp": "model5_mlp", "load": "model4_prophet"}
    task: Literal["nowcast", "dayahead"] = "dayahead"
    points: list[ForecastPoint] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class PrecoolingEngineInput(BaseModel):
    stream_id: str = Field(default="default")
    zone_id: str = Field(default="office_a")
    scenario: ScenarioType = Field(default="optimized")
    optimizer_backend: OptimizerBackend = Field(default="grid")
    optimizer_seed: int = Field(default=7, ge=0)
    selector_enabled: bool = False
    selector_backend: SelectorBackend = Field(default="grid")
    selector_epsilon: float = Field(default=0.12, ge=0.0, le=1.0)
    selector_min_candidates: int = Field(default=3, ge=1, le=5000)
    selector_random_seed: int = Field(default=7, ge=0)
    mpc_horizon_steps: int = Field(default=8, ge=1, le=96)
    mpc_warm_start: bool = Field(default=True)
    cem_iterations: int = Field(default=6, ge=1, le=50)
    cem_population: int = Field(default=40, ge=5, le=500)
    cem_elite_frac: float = Field(default=0.2, gt=0.0, lt=1.0)
    cem_smoothing: float = Field(default=0.6, gt=0.0, le=1.0)
    ga_generations: int = Field(default=12, ge=1, le=200)
    ga_population: int = Field(default=50, ge=4, le=1000)
    ga_elite_count: int = Field(default=5, ge=0, le=200)
    ga_mutation_rate: float = Field(default=0.15, ge=0.0, le=1.0)
    ga_crossover_rate: float = Field(default=0.8, ge=0.0, le=1.0)
    ga_tournament_k: int = Field(default=3, ge=2, le=20)
    ga_blocks: int = Field(default=6, ge=1, le=48)
    ga_block_steps: int = Field(default=4, ge=1, le=96)
    ga_change_penalty: float = Field(default=0.03, ge=0.0, le=1.0)
    ga_ramp: bool = Field(default=True)
    ga_ramp_slope_penalty: float = Field(default=0.01, ge=0.0, le=1.0)
    ga_knots_per_block: int = Field(default=3, ge=2, le=3)
    ga_knot_placement: Literal["uniform", "front_loaded", "back_loaded"] = Field(default="uniform")
    ga_knot_mid_pos: float = Field(default=0.25, gt=0.0, lt=0.5)
    weather: list[WeatherPoint]
    indoor: list[IndoorPoint]
    occupancy: list[OccupancyPoint] = Field(default_factory=list)
    energy: list[EnergyContextPoint] = Field(default_factory=list)
    building: BuildingParams = Field(default_factory=BuildingParams)
    hvac: HVACParams = Field(default_factory=HVACParams)
    weights: ObjectiveWeights = Field(default_factory=ObjectiveWeights)
    comfort_temp_min_c: float = Field(default=23.0)
    comfort_temp_max_c: float = Field(default=26.0)
    comfort_rh_min_pct: float = Field(default=40.0)
    comfort_rh_max_pct: float = Field(default=60.0)
    battery_soc_min: float = Field(default=0.15, ge=0, le=1)
    battery_soc_max: float = Field(default=0.85, ge=0, le=1)
    ai_forecast: AIForecastContext | None = None
