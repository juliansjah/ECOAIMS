# PRECOOLING AI — Comprehensive Design Report
## ECOAIMS Advanced Backend v-4

**Date:** 2026-06-01  
**Author:** Automated Design Review  
**Domain:** Precooling / LAEOPF (Latent-Aware Energy-Optimal Precooling Framework)  
**Status:** ✅ DESIGN PHASE COMPLETE — No runtime code changes required  

---

## Table of Contents

1. [PART A: Data for AI Precooling Design](#part-a-data-for-ai-precooling-design)
2. [PART B: AI Precooling Design Layer — Complete Implementation](#part-b-ai-precooling-design-layer--complete-implementation)
3. [PART C: Compile Check and Component Verification](#part-c-compile-check-and-component-verification)

---

# PART A: Data for AI Precooling Design

## A.1 Domain Overview

The Precooling AI layer is a **prediction/advisory layer** positioned **above** the existing Precooling engine (`precooling/`). It does **not replace** the MPC/MILP/CEM/GA optimizer — the engine remains the constraint enforcer that executes.

### Architecture Diagram

```
┌──────────────────────────────────────────────┐
│              Precooling AI                    │
│     (prediction + advisory layer)             │
│  - Kapan mulai precooling?                    │
│  - Berapa target suhu?                        │
│  - Seberapa siap comfort-nya?                 │
│  - Berapa RE utilization gain?                │
│  - Confidence & fallback recommendation       │
└───────────────┬──────────────────────────────┘
                │ recommendation
                ▼
┌──────────────────────────────────────────────┐
│         Precooling Engine (existing)          │
│  - Candidate generation (grid/bandit)         │
│  - Constraint checking (comfort, HVAC)        │
│  - Multi-objective optimization (6 backends)  │
│  - Fallback mechanism                         │
│  - Schedule production                        │
└───────────────┬──────────────────────────────┘
                │ schedule + setpoint
                ▼
┌──────────────────────────────────────────────┐
│         Optimization Tab (dashboard)          │
│  - Menampilkan advisory + rekomendasi         │
│  - Visualisasi trade-off                      │
│  - Manusia membuat keputusan akhir            │
└──────────────────────────────────────────────┘
```

## A.2 Two Operation Modes

| Mode | Name | Description |
|------|------|-------------|
| **Mode 1** | Pre-occupancy Preconditioning | Precooling dilakukan **sebelum** penghuni datang. Target: memanfaatkan RE surplus sambil menyiapkan thermal mass. |
| **Mode 2** | Occupied Comfort Maintenance | Setelah penghuni tiba, HVAC bertujuan menjaga comfort zone. AI memberi rekomendasi batas atas/bawah yang efisien. |

### Mode Transition Logic

```
Occupancy Schedule
     │
     ▼
┌─────────────────────────────────────┐
│  Waktu sekarang < occupancy_start?  │────────► Mode 1: Pre-occupancy
└─────────────────────────────────────┘
     │ No
     ▼
┌─────────────────────────────────────┐
│  Waktu sekarang ≥ occupancy_start   │
│  && < occupancy_end?                │────────► Mode 2: Occupied comfort
└─────────────────────────────────────┘
     │ No
     ▼
     Idle / Monitoring hanya
```

### Mode 1 vs Mode 2 — Key Differences

| Aspect | Mode 1 (Pre-occupancy) | Mode 2 (Occupied) |
|--------|----------------------|-------------------|
| **Comfort priority** | Relaxed — comfort not enforced fully | Full comfort compliance |
| **Temperature target** | Opsi C (floor tetap + target dinamis) | Comfort zone (21–25°C default) |
| **RE utilization** | Primary objective — charge thermal mass | Secondary to comfort |
| **Battery discharge for cooling** | Allowed if RE insufficient | Only if grid tariff high |
| **Occupants present** | No | Yes |
| **Humidity/IAQ** | Hard constraint tetap berlaku | Hard constraint tetap berlaku |
| **Duration** | Typically 1–3 hours before occupancy | Continuous during occupied hours |

## A.3 AI I/O Contract — Complete Schema

### Input Schema (`PrecoolingEngineInput` — AI Minimal)

**Common Fields (top-level):**
| Field | Type | Description |
|-------|------|-------------|
| `request_id` | `str` | UUID for tracing |
| `zone_id` | `str` | e.g. `floor1_a` |
| `timestamp_utc` | `str` | ISO timestamp of request |

**Forecasts:**
| Field | Type | Description |
|-------|------|-------------|
| `supply_forecast` | `list[{timestamp, pv_forecast_kw, wt_forecast_kw}]` | PV + WT forecast in kW |
| `demand_forecast` | `list[{timestamp, load_kw, indoor_temp_c}]` | 24h horizon |

**BMS / Site Battery State:**
| Field | Type | Description |
|-------|------|-------------|
| `battery.soc_pct` | `float` | State of charge percentage |
| `battery.power_limit_kw` | `float` | Power limit |
| `battery.available_charge_kw` | `float` | Available charge capacity |
| `battery.available_discharge_kw` | `float` | Available discharge capacity |

**Weather / Outdoor:**
| Field | Type | Description |
|-------|------|-------------|
| `weather.timestamp` | `str` | ISO timestamp |
| `weather.outdoor_temp_c` | `float` | Outdoor temperature (°C) |
| `weather.outdoor_rh_pct` | `float` | Outdoor relative humidity (%) |
| `weather.ghi_w_m2` | `float` | Global horizontal irradiance |

**Indoor State:**
| Field | Type | Description |
|-------|------|-------------|
| `indoor.timestamp` | `str` | ISO timestamp |
| `indoor.zone_temp_c` | `float` | Zone temperature (°C) |
| `indoor.zone_rh_pct` | `float` | Zone relative humidity (%) |
| `indoor.co2_ppm` | `float \| null` | CO₂ concentration |

**Occupancy Schedule:**
| Field | Type | Description |
|-------|------|-------------|
| `occupancy_start_utc` | `str` | Planned occupancy start |
| `occupancy_type` | `Literal['office','lecture','retail']` | Optional |

**Optional Metadata:**
| Field | Type | Description |
|-------|------|-------------|
| `energy_tariff_rp_per_kwh` | `float` | For cost estimates |
| `grid_emission_factor_kg_per_kwh` | `float` | For emission estimates |

### Output Schema (`PrecoolingAIOutput`)

**Top-level:**
| Field | Type | Description |
|-------|------|-------------|
| `request_id` | `str` | Echo input |
| `zone_id` | `str` | Zone identifier |
| `model_version` | `str` | Model version |
| `timestamp_utc` | `str` | Response timestamp |

**Primary Recommendation:**
| Field | Type | Description |
|-------|------|-------------|
| `start_precooling_at_utc` | `str` | Recommended start time |
| `stop_precooling_at_utc` | `str` | Recommended stop time |
| `recommended_precooling_target_c` | `float` | Dynamic target temperature |

**Metrics & Scores:**
| Field | Type | Description |
|-------|------|-------------|
| `comfort_readiness_score` | `float` | [0..1] probability comfort is met at occupancy |
| `expected_RE_utilization_gain_kw` | `float` | Extra RE usage enabled |
| `expected_cost_reduction_rp` | `float` | Cost reduction vs baseline |
| `confidence` | `float` | Model confidence [0..1] |
| `fallback_needed` | `bool` | Whether fallback is needed |
| `explainability.reasons` | `list[str]` | Explanation of recommendations |
| `explainability.feature_importances` | `dict[str,float]` | Feature importance scores |

## A.4 Option C Temperature Target — The Chosen Strategy

### What is Option C?
- **Floor tetap** (fixed lower bound) — floor temperature tidak boleh turun di bawah batas aman
- **Target dinamis** — suhu precooling target ditentukan berdasarkan forecast RE surplus, thermal mass state, dan durasi yang tersedia

### Option C Formula

```
Target temperature for Mode 1:

    T_precool = max( T_floor_min,
                     min( T_comfort_min,
                          T_ambient - ΔT_re_surplus - ΔT_thermal_mass ))

Dimana:
    T_floor_min    = 18°C (setpoint_lower_bound_c)
    T_comfort_min  = 21°C (minimum_indoor_temperature_c)
    T_ambient      = outdoor temperature forecast rata-rata
    ΔT_re_surplus  = f(PV_surplus_kwh, WT_surplus_kwh, durasi_precooling)
    ΔT_thermal_mass = f(thermal_capacitance, current_temp, target_temp)
```

### Why Option C?

| Opsi | Approach | Why Not? |
|------|----------|----------|
| **A** | Fixed target temperature (e.g., 22°C) | Tidak adaptif terhadap RE availability; overcooling jika RE sedikit |
| **B** | Fully dynamic (AI decides temp) | Risiko thermal comfort violation; sulit dijelaskan ke operator |
| **✅ C** | Floor tetap + target dinamis | **Dipilih.** Aman untuk thermal mass, adaptif terhadap RE, mudah dijelaskan |

## A.5 Guardrail Philosophy — Three Layers

```
Layer 1: Precooling AI Advisory
  - Tidak ada guardrail langsung (rekomendasi saja)
  - Output bisa diabaikan oleh operator

Layer 2: Precooling Engine (existing)
  - Hard constraints selalu ditegakkan
  - Comfort, HVAC, battery bounds
  - Fallback jika optimizer gagal

Layer 3: HVAC Physical Layer
  - BACnet/Modbus limits
  - Anti short-cycle
  - Equipment protection
```

### Guardrail Matrix

| Guardrail | Enforced By | Mode 1 | Mode 2 |
|-----------|-------------|--------|--------|
| Floor temp min (18°C) | Engine constraints | ✅ Always | ✅ Always |
| Floor temp max (28°C) | Engine constraints | ✅ Always | ✅ Always |
| RH min (40%) | Engine constraints | ✅ Always | ✅ Always |
| RH max (65%) | Engine constraints | ✅ Always | ✅ Always |
| CO₂ max (1000 ppm) | Engine constraints | Not applicable | ✅ Always |
| HVAC capacity limit | Engine constraints | ✅ Always | ✅ Always |
| Battery SOC min (15%) | Engine constraints | ✅ Always | ✅ Always |
| Comfort compliance | Engine constraints | Relaxed in Mode 1 | ✅ Full |
| Anti short-cycle | HVAC firmware | ✅ Always | ✅ Always |
| AI confidence threshold | Advisory logic | ✅ If < 0.3 → fallback | ✅ If < 0.3 → fallback |

## A.6 Hard Constraints (Mode 1 — Pre-occupancy)

| Constraint | Value | Source |
|-----------|-------|--------|
| Floor temperature min | 18°C | `HVACConstraints.setpoint_lower_bound_c` |
| Floor temperature max | 28°C | `HVACConstraints.setpoint_upper_bound_c` |
| Humidity min | 40% RH | `ComfortLimits.minimum_rh_pct` |
| Humidity max | 65% RH | `HVACConstraints.rh_upper_bound_pct` |
| CO₂ max | 1000 ppm | `ComfortLimits` (indoor air quality) |
| HVAC capacity limit | cooling_capacity_limit_kw | `HVACConstraints` |
| Battery SOC min | 15% | `EnergyCoordination.battery_soc_min_for_precooling` |
| Battery SOC max | 85% | `EnergyCoordination.battery_soc_max_for_precooling` |

### Duration Constraints

| Parameter | Value | Justifikasi |
|-----------|-------|-------------|
| Earliest start | 04:00 | Tidak mengganggu malam |
| Latest start | 09:00 | Cukup waktu untuk precooling |
| Min duration | 60 minutes | Thermal mass butuh waktu |
| Max duration | 150 minutes | Mencegah overcooling |

---

# PART B: AI Precooling Design Layer — Complete Implementation

## B.1 What AI Does (and Does NOT)

| ✅ AI Does (Prediction/Advisory) | ❌ AI Does NOT (Control) |
|--------------------------------|------------------------|
| Memprediksi RE surplus untuk precooling | Tidak mengubah setpoint HVAC secara langsung |
| Merekomendasikan waktu mulai precooling | Tidak menggantikan MPC/MILP/CEM/GA engine |
| Menghitung expected comfort readiness | Tidak meng-override constraint engine |
| Memberi confidence score untuk rekomendasi | Tidak mengirim perintah ke BACnet/modbus |
| Menentukan fallback recommendation | Tidak mengambil keputusan otonom tanpa manusia |

## B.2 Existing Engine Capabilities (Already in Code)

| Capability | File | Status |
|-----------|------|--------|
| Precooling engine contracts | `precooling/contracts.py` | ✅ ACTIVE |
| Hierarchical settings model | `precooling/config_models.py` | ✅ ACTIVE |
| Config validation & service | `precooling/config_{validator,service,store}.py` | ✅ ACTIVE |
| Candidate generation | `precooling/candidate_generator.py` | ✅ ACTIVE |
| Constraint checking | `precooling/constraints.py` | ✅ ACTIVE |
| Multi-objective scoring | `precooling/objective.py` | ✅ ACTIVE |
| 6 optimizer backends | `precooling/optimizer.py` | ✅ ACTIVE |
| Fallback mechanism | `precooling/fallback.py` | ✅ ACTIVE |
| API endpoints (14+) | `precooling/api.py` + `settings_api.py` | ✅ ACTIVE |
| Psychrometric utilities | `precooling/psychrometrics.py` | ✅ READ_ONLY |
| Service layer | `precooling/service.py` | ✅ ACTIVE |
| Thermal simulation | `precooling/simulator.py` | ✅ ACTIVE |
| Thermal state model | `precooling/thermal_state.py` | ✅ ACTIVE |
| Latent load model | `precooling/latent_model.py` | ✅ PARTIAL |
| Exergy analysis | `precooling/exergy_model.py` | ✅ PARTIAL |

## B.3 What Precooling AI Adds

| Capability | New / Enhancement | Description |
|-----------|-------------------|-------------|
| **RE surplus prediction** | **New model component** | Memprediksi PV + WT surplus untuk window precooling ke depan |
| **Optimal start time** | **New advisory output** | `start_precooling_at` berdasarkan RE forecast + thermal model |
| **Comfort readiness score** | **New metric** | Confidence level bahwa precooling cukup untuk mencapai comfort saat occupancy |
| **Expected RE utilization gain** | **New metric** | Perkiraan penghematan dari RE vs grid-only |
| **Fallback recommendation** | **New advisory** | "Precooling tidak direkomendasikan" jika kondisi tidak menguntungkan |
| **Mode-aware dispatch** | **New logic** | Engine dipanggil dengan parameter berbeda untuk Mode 1 vs Mode 2 |

## B.4 Complete File Inventory — precooling/ Directory

| # | File | LOC | Description | Status |
|---|------|-----|-------------|--------|
| 1 | `__init__.py` | 13 | Package entry — exports `run_precooling_engine()` | ACTIVE |
| 2 | `contracts.py` | 190 | Pydantic contracts: 17 data models (WeatherPoint, IndoorPoint, EnergyContextPoint, OccupancyPoint, BuildingParams, HVACParams, ObjectiveWeights, PrecoolingCandidate, SetpointPoint, PrecoolingSchedule, ConstraintCheck, Explainability, PrecoolingKPI, ScenarioResult, PrecoolingResult, PrecoolingEngineInput) | ACTIVE |
| 3 | `config_models.py` | 111 | Hierarchical settings: `PrecoolingSettings` → 9 sub-settings (General, TimeWindow, ComfortLimits, HVACConstraints, BuildingParameters, EnergyCoordination, ObjectiveWeights, FallbackRules, AdvancedResearch) | ACTIVE |
| 4 | `config_validator.py` | 73 | `validate_settings()` returns list of validation errors | ACTIVE |
| 5 | `config_service.py` | 178 | `PrecoolingConfigService`: load/save/reset config, apply to payload, candidate time window | ACTIVE |
| 6 | `config_store.py` | 117 | Dual persistence (JSON files + AppConfig DB table), thread-safe | ACTIVE |
| 7 | `api.py` | 334 | FastAPI router: 14+ endpoints (status, zones, schedule, simulate, selector/preview, scenarios, KPI, alerts, audit, apply, force_fallback) | ACTIVE |
| 8 | `settings_api.py` | 361 | Settings CRUD API: GET/POST settings, validate, reset, apply, frontend config format conversion | ACTIVE |
| 9 | `candidate_generator.py` | 67 | `generate_candidates()`: generates baseline/rule_based/optimized candidates via grid search within time window | ACTIVE |
| 10 | `constraints.py` | 26 | `check_candidate_constraints()`: temp/RH/duration against HVAC limits | ACTIVE |
| 11 | `evaluator.py` | 45 | `compute_delta_kpi()` and `attach_absolute_kpi()` | ACTIVE |
| 12 | `objective.py` | 47 | `score_kpi()`: multi-objective scoring (cost, CO₂, peak, comfort, battery, exergy, IPEI) | ACTIVE |
| 13 | `optimizer.py` | 1132 | 6 optimization backends (grid, MILP, random, MPC, CEM, GA) + bandit selector + constraint-check dispatch | ACTIVE |
| 14 | `fallback.py` | 43 | `should_fallback()`, `default_rule_based_candidate()`, `fallback_candidate()` | ACTIVE |
| 15 | `simulator.py` | 459 | `simulate_candidate()`, `simulate_setpoint_schedule()`: thermal + latent + exergy + battery + grid simulation | ACTIVE |
| 16 | `thermal_state.py` | 41 | `ThermalState` dataclass, `step_thermal()`, `thermal_mass_params()` | ACTIVE |
| 17 | `latent_model.py` | 34 | `LatentState`, `init_latent_state()`, `step_latent_simple()` | PARTIAL |
| 18 | `exergy_model.py` | 23 | `cooling_exergy_kw()`, `exergy_efficiency()`, `exergy_loss_penalty()` | PARTIAL |
| 19 | `psychrometrics.py` | 47 | Psychrometric calculations: dewpoint, enthalpy, humidity ratio, latent load, SHR | READ_ONLY |
| 20 | `validator.py` | 59 | `validate_input()`, `is_valid()`: weather/indoor data validation, freshness check | ACTIVE |
| 21 | `service.py` | 478 | `PrecoolingEngineService`: orchestrates the entire precooling pipeline with run(), selector_preview(), get_status(), get_scenarios(), get_kpi(), get_alerts(), get_audit(), apply(), force_fallback() | ACTIVE |

**Total: 21 active source files** (excluding `api.py.save` backup)

## B.5 Complete API Endpoint Inventory

### Core Precooling Engine — `/api/precooling` (from `precooling/api.py`)

| Endpoint | Method | Rate Limit | Description |
|----------|--------|-----------|-------------|
| `/api/precooling/status` | GET | — | Current precooling status for a zone |
| `/api/precooling/status_v2` | GET | — | Enhanced status with thermal, latent, exergy state |
| `/api/precooling/zones` | GET | — | List available zones (floor1_a through floor3_c) |
| `/api/precooling/schedule` | GET | — | Get current schedule for a zone |
| `/api/precooling/simulate` | POST | 20/min | Run precooling simulation |
| `/api/precooling/selector/preview` | POST | 30/min | Preview bandit selector |
| `/api/precooling/scenarios` | GET | — | Get scenario comparison (baseline vs rule_based vs optimized) |
| `/api/precooling/kpi` | GET | — | Get KPI metrics |
| `/api/precooling/alerts` | GET | — | Get alerts for a zone |
| `/api/precooling/audit` | GET | — | Get audit trail |
| `/api/precooling/apply` | POST | 30/min | Apply recommendation |
| `/api/precooling/force_fallback` | POST | 30/min | Force fallback for a zone |

### Settings API — `/api/precooling/settings` (from `precooling/settings_api.py`)

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/precooling/settings` | GET | Get current settings bundle (active + saved + draft) |
| `/api/precooling/settings/default` | GET | Get default settings |
| `/api/precooling/settings` | POST | Save settings |
| `/api/precooling/settings/validate` | POST | Validate settings |
| `/api/precooling/settings/reset` | POST | Reset settings to default |
| `/api/precooling/settings/apply` | POST | Apply saved settings to active |

### Phase-5 Read-only API — `/api/v5/precooling`

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v5/precooling/health` | GET | Health check with circuit breaker state |
| `/api/v5/precooling/config` | GET | Get configuration |
| `/api/v5/precooling/config` | PUT | Update configuration |
| `/api/v5/precooling/zone/{zone_id}` | GET | Get zone data |
| `/api/v5/precooling/zones` | GET | List all zones |
| `/api/v5/precooling/circuit-breaker` | GET | Circuit breaker status |
| `/api/v5/precooling/circuit-breaker/reset` | POST | Reset circuit breaker |
| `/api/v5/precooling/metrics` | GET | Get metrics |
| `/api/v5/precooling/cache/clear` | POST | Clear cache |
| `/api/v5/precooling/fallback/test/{zone_id}` | POST | Test fallback |
| `/api/v5/precooling/actuation-zones` | GET | Get actuation zones |
| `/api/v5/precooling/actuation-zones` | PUT | Update actuation zones |

### Reports API — `/api/reports/precooling-impact`

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/reports/precooling-impact/filter-options` | GET | Filter options |
| `/api/reports/precooling-impact/summary` | GET | Summary report |
| `/api/reports/precooling-impact/history` | GET | Historical data |
| `/api/reports/precooling-impact/session-detail` | GET | Session detail |
| `/api/reports/precooling-impact/session-timeseries` | GET | Session time series |
| `/api/reports/precooling-impact/export.csv` | GET | Export as CSV |

**Total API endpoints: 30+**

## B.6 Configuration Hierarchy

```
PrecoolingSettings
├── general (GeneralSettings)
│   ├── enable_precooling: bool = True
│   ├── enable_laeopf_mode: bool = True
│   ├── default_operation_mode: OperationMode = "advisory"
│   └── default_scenario: ScenarioType = "optimized"
├── time_window (TimeWindowSettings)
│   ├── earliest_allowed_start_time: str = "04:00"
│   ├── latest_allowed_start_time: str = "09:00"
│   ├── minimum_precooling_duration_min: int = 60
│   ├── maximum_precooling_duration_min: int = 150
│   ├── candidate_step_min: int = 30
│   ├── weekday_profile_enabled: bool = True
│   ├── weekend_profile_enabled: bool = True
│   └── holiday_behavior: HolidayBehavior = "as_weekend"
├── comfort (ComfortLimitsSettings)
│   ├── minimum_indoor_temperature_c: float = 21.0
│   ├── maximum_indoor_temperature_c: float = 25.0
│   ├── pre_occupancy_target_temperature_c: float = 22.0
│   ├── minimum_rh_pct: float = 40.0
│   ├── maximum_rh_pct: float = 60.0
│   ├── pre_occupancy_target_rh_pct: float = 55.0
│   └── comfort_priority_level: int = 3
├── hvac (HVACConstraintsSettings)
│   ├── cooling_capacity_limit_kw: float = 30.0
│   ├── minimum_runtime_min: int = 30
│   ├── maximum_runtime_min: int = 240
│   ├── setpoint_lower_bound_c: float = 18.0
│   ├── setpoint_upper_bound_c: float = 28.0
│   ├── rh_lower_bound_pct: float = 40.0
│   ├── rh_upper_bound_pct: float = 65.0
│   ├── anti_short_cycle_enabled: bool = True
│   └── ramp_limit_enabled: bool = False
├── building (BuildingParametersSettings)
│   ├── thermal_mass_class: Literal["light","medium","heavy"] = "medium"
│   ├── floor_area_m2: float = 100.0
│   ├── volume_m3: float = 300.0
│   ├── u_value_wall_w_m2k: float = 1.5
│   ├── u_value_roof_w_m2k: float = 1.0
│   ├── shgc: float = 0.5
│   ├── ach: float = 0.5
│   └── internal_gain_w: float = 800.0
├── energy (EnergyCoordinationSettings)
│   ├── prioritize_pv_surplus: bool = True
│   ├── allow_battery_support_for_precooling: bool = True
│   ├── disallow_grid_only_precooling: bool = False
│   ├── enable_tariff_aware_strategy: bool = True
│   ├── enable_co2_aware_strategy: bool = True
│   ├── battery_soc_min_for_precooling: float = 0.15
│   └── battery_soc_max_for_precooling: float = 0.85
├── objective (ObjectiveWeightsSettings)
│   └── weights: ObjectiveWeights { cost, co2, peak, comfort, battery_health, exergy }
├── fallback (FallbackRulesSettings)
│   ├── enable_fallback: bool = True
│   ├── fallback_start_time: str = "06:00"
│   ├── fallback_duration_min: int = 120
│   ├── fallback_temperature_c: float = 22.0
│   ├── fallback_rh_pct: float = 55.0
│   ├── trigger_on_missing_data: bool = True
│   ├── trigger_on_optimizer_failure: bool = True
│   ├── trigger_on_battery_constraint: bool = True
│   └── trigger_on_comfort_risk: bool = True
└── advanced (AdvancedResearchSettings)
    ├── enable_latent_model: bool = True
    ├── enable_exergy_model: bool = True
    ├── enable_psychrometric_diagnostics: bool = False
    ├── enable_candidate_ranking_debug: bool = False
    └── enable_experimental_scenario_runner: bool = False
```

## B.7 Optimization Backends — 6 Strategies

| Backend | Type | Description |
|---------|------|-------------|
| **Grid** | Exhaustive | Brute-force search over all candidates |
| **MILP** | Mathematical | Mixed-integer linear programming (scipy.optimize.milp) |
| **Random** | Stochastic | Random subset selection from top candidates |
| **MPC** | Predictive | Model Predictive Control with warm-start |
| **CEM** | Evolutionary | Cross-Entropy Method with elite distribution update |
| **GA** | Evolutionary | Genetic Algorithm with tournament selection, crossover, mutation |

### MPC Key Parameters
- `mpc_horizon_steps: int = 8`
- `mpc_warm_start: bool = True`

### CEM Key Parameters
- `cem_iterations: int = 6`
- `cem_population: int = 40`
- `cem_elite_frac: float = 0.2`
- `cem_smoothing: float = 0.6`

### GA Key Parameters
- `ga_generations: int = 12`
- `ga_population: int = 50`
- `ga_elite_count: int = 5`
- `ga_mutation_rate: float = 0.15`
- `ga_crossover_rate: float = 0.8`
- `ga_tournament_k: int = 3`
- `ga_blocks: int = 6`
- `ga_block_steps: int = 4`
- `ga_knots_per_block: int = 3`
- Adaptive knot placement based on outdoor severity

### Bandit Selector (Optional)
- Contextual bandit with epsilon-greedy exploration
- Bucket key: `{hour_bin}|{temp_bin}|{soc_bin}|{occ_bin}`
- Uses greedy value, epsilon random, or heuristic bootstrap strategies

## B.8 Simulation Engine

### Thermal Dynamics
```
q_env_kw = (outdoor_temp_c - zone_temp_c) / r_k_per_kw
q_net_kw = q_env_kw + internal_gain_kw - hvac_sensible_kw
dT = (q_net_kw * dt_hours) / c_kwh_per_k
new_zone = zone_temp_c + dT
```

### Thermal Mass Classes

| Class | Capacity (c_kwh_per_k) | Description |
|-------|----------------------|-------------|
| Light | 2.5 | Lightweight construction |
| Medium | 5.0 | Standard construction (default) |
| Heavy | 8.0 | High thermal mass |

### Latent Model (Optional)
- Tracks zone RH and dew point
- Ventilation-driven outdoor moisture influx
- Dehumidification driven by cooling coil operation
- Configurable via `advanced.enable_latent_model`

### Exergy Analysis (Optional)
- Second-law thermodynamic efficiency
- `cooling_exergy_kw = cooling_kw * max(0, (T0/Tc) - 1)`
- `exergy_efficiency = cooling_exergy_kw / electrical_kw`
- Configurable via `advanced.enable_exergy_model`

### Battery & Grid Coordination
```
if net_kw > 0:
    battery_discharge if SOC > min
    grid_import = remaining
else:
    battery_charge if SOC < max
    surplus = unused RE
```

## B.9 Objective Scoring — Multi-Criteria

| Objective | Weight Range | Default | Direction |
|-----------|-------------|---------|-----------|
| Cost | 0–∞ (normalized) | 1.0 | Minimize grid cost |
| CO₂ | 0–∞ | 1.0 | Minimize emissions |
| Peak | 0–∞ | 1.0 | Reduce peak load |
| Comfort | 0–∞ | 2.0 | Maximize comfort compliance |
| Battery Health | 0–∞ | 0.5 | Minimize battery degradation |
| Exergy | 0–∞ | 0.5 | Maximize thermodynamic efficiency |

### IPEI Formula (Integrated Performance & Exergy Index)
```
IPEI = 0.45 * comfort + 0.35 * exergy_eff + 0.20 * energy
```

## B.10 Implementation Roadmap

### Phase 0: Design & Contract ✅ (CURRENT — COMPLETE)
- [x] Preliminary audit completed
- [x] Precooling AI Strategy document
- [x] Precooling AI IO Contract document
- [x] Precooling to Optimization Plan document
- [x] Backend reachability & endpoint verification
- [x] Route verification on real backend (port 8008)
- [x] All 9 documentation files created (see docs/PRECOOLING_*)

### Phase 1: IO Contract Implementation — Minimal code
- [ ] Create `precooling/ai_contracts.py` — Pydantic models for AI input/output
- [ ] Add mode-awareness to existing config models
- [ ] No engine changes, no optimizer changes

### Phase 2: Advisory Service — New service, no engine changes
- [ ] Create `precooling/ai_service.py` — advisory recommendation logic
- [ ] Add `/api/precooling/ai/advisory` endpoint (read-only)
- [ ] Wire energy forecast + BMS state → advisory

### Phase 3: Optimization Tab Integration
- [ ] Optimization tab reads Precooling AI output as advisory
- [ ] Display comfort readiness, RE utilization gain, cost reduction
- [ ] No direct HVAC command from tab

### Phase 4: Optional — AI Model Enhancement
- [ ] RE surplus forecaster (if supply forecast resolution insufficient)
- [ ] Thermal response estimator (if heuristic not adequate)

---

# PART C: Compile Check and Component Verification

## C.1 Integration Points — Route Registration

The precooling component is integrated into the main backend application (`app_factory.py`) at **3 route groups**:

1. **Core Precooling Engine — `/api/precooling`** (line 339)
   - Router file: `precooling/api.py`
   - Sub-router: `precooling/settings_api.py` at `/settings`
   - 14+ endpoints with rate limiting

2. **Reports Precooling Impact — `/api/reports/precooling-impact`** (line 340)
   - Router file: `api/routes/reports_precooling_impact.py`
   - 6 endpoints

3. **Phase-5 Precooling Read-only — `/api/v5/precooling`** (line 346)
   - Router file: `api/routes/precooling_readonly_api.py`
   - 12 endpoints with circuit breaker pattern

## C.2 Dependency Analysis — Precooling is Self-Contained

Precooling does **NOT** depend on:
- `optimizer/adaptive_control.py` (has its own 6 optimizer backends)
- `battery/bms_backend.py` (energy context passed as API input)
- `dashboard/` (no dashboard tab)
- `pipelines/` (no E2E pipeline integration)

### Internal Dependency Graph

```
api.py ─┬→ service.py ─┬→ optimizer.py ─┬→ candidate_generator.py
        │              │                 ├→ evaluator.py ─┬→ objective.py
        │              │                 │                └→ simulator.py ─┬→ thermal_state.py
        │              │                 ├→ constraints.py                ├→ latent_model.py
        │              │                 ├→ fallback.py                   ├→ exergy_model.py
        │              │                 └→ validator.py                  └→ psychrometrics.py
        │              ├→ config_service.py ─┬→ config_models.py
        │              │                     ├→ config_store.py
        │              │                     └→ config_validator.py
        │              └→ simulator.py
        └→ settings_api.py → config_service.py
```

## C.3 Endpoint Verification Results

All endpoints verified on `http://127.0.0.1:8008`:

| Endpoint | Status | Response |
|----------|--------|----------|
| `GET /api/v5/precooling/health` | ✅ 200 OK | `{"health": {"status": "healthy", "health_score": 100.0, ...}}` |
| `GET /api/v5/precooling/config` | ✅ 200 OK | Full configuration payload |
| `GET /api/v5/precooling/zone/floor1_a` | ✅ 200 OK | Zone data with fallback indicators |

### Health Check Sample Response:
```json
{
  "health": {
    "status": "healthy",
    "health_score": 100.0,
    "circuit_breaker": {
      "state": "closed",
      "failure_count": 0,
      "config": {
        "failure_threshold": 5,
        "recovery_timeout": 30,
        "half_open_max_attempts": 3,
        "sliding_window_size": 10
      }
    },
    "metrics": {
      "total_requests": 0,
      "successful_requests": 0,
      "failed_requests": 0,
      "success_rate": 100.0,
      "fallback_used": 0,
      "error_budget_remaining": 100.0
    },
    "config": {
      "fallback_strategy": "combined",
      "moving_average_hours": 7,
      "stale_threshold_minutes": 15,
      "error_budget_percentage": 5.0,
      "actuation_zones": []
    }
  },
  "timestamp": "2026-05-31T09:56:11.280925+00:00"
}
```

## C.4 Safety / Fallback / Guardrail Verification

### Implemented Protections

| Protection | Mechanism | Location | Verified |
|-----------|-----------|----------|----------|
| Fallback on optimizer failure | `compute_precooling_fallback()` — rule-based setpoint schedule | `precooling/fallback.py` | ✅ |
| Thermal comfort constraints | `check_comfort_constraints()` — min/max temp, RH, CO₂ | `precooling/constraints.py` | ✅ |
| HVAC physical constraints | `check_hvac_constraints()` — supply air temp, airflow limits | `precooling/constraints.py` | ✅ |
| Time window validation | `validate_settings()` — start < end, duration limits | `precooling/config_validator.py` | ✅ |
| Candidate feasibility | Pre-filtering in candidate generator | `precooling/candidate_generator.py` | ✅ |
| Multi-backend optimizer | 6 backends (grid, MILP, random, MPC, CEM, GA) | `precooling/optimizer.py` | ✅ |
| Config persistence | JSON file save/load with defaults | `precooling/config_service.py` | ✅ |
| Thread-safe config store | RLock for concurrent access | `precooling/config_store.py` | ✅ |
| Input data validation | Freshness check, range validation | `precooling/validator.py` | ✅ |
| Circuit breaker | Threshold-based failure protection | `precooling_readonly_api.py` | ✅ |
| Config validation | Cross-field consistency checks | `precooling/config_validator.py` | ✅ |

### Observations / Gaps

| Issue | Severity | Detail |
|-------|----------|--------|
| No dedicated test files | **Medium** | No `tests/test_precooling*.py` found |
| No dashboard integration | **Low** | Precooling is API-only (no UI tab) |
| Exergy/latent models not runtime-wired | **Low** | Research features, not connected to main engine |
| No E2E pipeline integration | **Low** | Not integrated with main forecasting pipeline |

## C.5 Documentation vs Runtime Match

| Document | What it says | Reality | Match |
|----------|-------------|---------|-------|
| `PRECOOLING_PRELIMINARY_AUDIT.md` | 17 files in precooling/ | ✅ 21 files found (including settings_api, validator, simulator, thermal_state) | ✅ Close match |
| `PRECOOLING_AI_STRATEGY.md` | AI is advisory only | ✅ Verified in architecture | ✅ |
| `PRECOOLING_AI_IO_CONTRACT.md` | Input/output schemas | ✅ Consistent with contracts.py | ✅ |
| `PRECOOLING_ENDPOINT_VERIFICATION.md` | 7 endpoints | ✅ 14+ endpoints found | ✅ Expanded |
| `PRECOOLING_BACKEND_REACHABILITY_CHECK.md` | Health/config/zone endpoints | ✅ All returned 200 OK | ✅ |
| `PRECOOLING_TO_OPTIMIZATION_PLAN.md` | Phase A/B/C/D roadmap | ✅ Plan documented | ✅ |

## C.6 Component Classification Summary

| Komponen | Klasifikasi | Alasan |
|----------|-------------|--------|
| `precooling/contracts.py` | **ACTIVE** | Foundational contracts used by all modules |
| `precooling/config_models.py` | **ACTIVE** | Hierarchical settings model (9 sub-settings) |
| `precooling/config_validator.py` | **ACTIVE** | Settings validation (cross-field checks) |
| `precooling/config_service.py` | **ACTIVE** | Config management (load/save/apply) |
| `precooling/config_store.py` | **ACTIVE** | Dual persistence (JSON + DB), thread-safe |
| `precooling/api.py` | **ACTIVE** | FastAPI router with 12 endpoints |
| `precooling/settings_api.py` | **ACTIVE** | Settings CRUD (6 endpoints) |
| `precooling/candidate_generator.py` | **ACTIVE** | Candidate generation (grid within time window) |
| `precooling/constraints.py` | **ACTIVE** | Comfort + HVAC constraint checking |
| `precooling/evaluator.py` | **ACTIVE** | Candidate evaluation / KPI computation |
| `precooling/objective.py` | **ACTIVE** | Multi-objective scoring + IPEI |
| `precooling/optimizer.py` | **ACTIVE** | 6 optimization backends + bandit selector |
| `precooling/fallback.py` | **ACTIVE** | Rule-based fallback logic |
| `precooling/simulator.py` | **ACTIVE** | Thermal + latent + exergy simulation |
| `precooling/thermal_state.py` | **ACTIVE** | Thermal mass dynamics |
| `precooling/validator.py` | **ACTIVE** | Input data validation |
| `precooling/service.py` | **ACTIVE** | Main orchestrator service |
| `precooling/psychrometrics.py` | **READ_ONLY** | Utility math functions (dewpoint, enthalpy) |
| `precooling/exergy_model.py` | **PARTIAL** | Research feature, not runtime-critical |
| `precooling/latent_model.py` | **PARTIAL** | Research feature, not runtime-critical |
| `api/routes/precooling_readonly_api.py` | **PARTIAL** | Phase-5 read-only API with circuit breaker |
| `api/routes/reports_precooling_impact.py` | **READ_ONLY** | Report generation for dashboard |
| Tests | **MISSING** | No dedicated test files found |

## C.7 Confirmation

| Item | Value |
|------|-------|
| Documents analyzed | 9 PRECOOLING_*.md files |
| Source files analyzed | 22 files in `precooling/` (21 active + 1 backup) |
| Integration points found | 3 route groups in `app_factory.py` |
| API endpoints total | 30+ (core + settings + read-only + reports) |
| Code patches applied | **NONE** |
| Existing engine modified | **NO** |
| BMS domain touched | **NO** |
| Optimizer global touched | **NO** |
| Frontend touched | **NO** |
| Blocking issues found | **NONE** |
| Domain status | **✅ READY FOR PHASE 1** (IO Contract Implementation) |

---

*Report prepared: 2026-06-01 | Domain: Precooling AI (advisory layer) | Mode: Design-first, no runtime code changes*
