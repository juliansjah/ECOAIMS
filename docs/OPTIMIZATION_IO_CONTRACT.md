# Optimization I/O Contract — ECOAIMS

Date: 2026-05-31

Purpose
- Define minimal, stable I/O contract between the Optimization layer and upstream forecasts, BMS, Precooling, and downstream dispatch systems.

---

## 1. Input (Optimization minimal input schema)

### 1.1 Common fields
- `request_id: str` — UUID for tracing
- `timestamp_utc: str` — ISO timestamp of request
- `planning_horizon_hours: int` — forecast window (typically 24–48 hours)

### 1.2 Energy forecasts (summarized from Supply & Demand modules)
- `supply_forecast_summary`: {
    - `pv_forecast_kw: list[float]` — PV power per hour (length = planning_horizon)
    - `wt_forecast_kw: list[float]` — WT power per hour
    - `re_confidence: float` — [0..1] confidence in forecast
  }
- `demand_forecast_summary`: {
    - `hvac_demand_kw: list[float]` — HVAC thermal load forecast per hour
    - `other_demand_kw: list[float]` — non-HVAC load (lighting, plug loads, etc.)
    - `total_demand_kw: list[float]` — sum of above
    - `demand_confidence: float`
  }

### 1.3 BMS / battery state
- `battery_state`: {
    - `soc_pct: float` — state of charge [0..100]
    - `power_limit_charge_kw: float` — max charge power available
    - `power_limit_discharge_kw: float` — max discharge power available
    - `available_capacity_kwh: float` — usable capacity from current SOC to max
    - `soc_min_safe: float` — lower bound to preserve battery health
    - `soc_max_safe: float` — upper bound
  }

### 1.4 Precooling AI advisory (from Precooling AI module)
- `precooling_advisory`: {
    - `start_precooling_at_utc: str` — recommended start time
    - `stop_precooling_at_utc: str` — recommended stop time
    - `recommended_precooling_target_c: float` — target temp (Opsi C dynamic)
    - `comfort_readiness_score: float` — [0..1] confidence in comfort prep
    - `expected_RE_utilization_gain_kw: float` — extra RE usage if precooling accepted
    - `expected_cost_reduction_rp: float` — cost savings estimate
    - `confidence: float` — [0..1] model confidence
  } OR null if not available

### 1.5 Building / occupancy state
- `building_state`: {
    - `current_indoor_temp_c: float` — measured zone temperature
    - `current_indoor_rh_pct: float` — measured humidity
    - `current_indoor_co2_ppm: float | null` — measured CO₂
  }
- `occupancy_schedule`: {
    - `next_occupancy_start_utc: str` — when next occupant arrives
    - `next_occupancy_end_utc: str` — when they leave
    - `occupancy_type: str` — e.g., 'office', 'lecture', 'retail'
  }

### 1.6 Comfort & health policy (from config or user settings)
- `comfort_policy`: {
    - `comfort_min_c: float` — e.g., 22°C
    - `comfort_max_c: float` — e.g., 26°C
    - `humidity_min_pct: float` — e.g., 30%
    - `humidity_max_pct: float` — e.g., 65%
    - `co2_max_ppm: float | null` — e.g., 800 ppm (if monitored)
  }

### 1.7 Optional metadata
- `energy_tariff_rp_per_kwh: list[float]` — hourly tariff if available
- `grid_emission_factor_kg_per_kwh: float` — carbon intensity (for reporting)
- `weather_outdoor_temp_c: list[float]` — outdoor forecast per hour
- `weather_outdoor_rh_pct: list[float]` — outdoor humidity forecast

---

## 2. Output (Optimization minimal output schema)

### 2.1 Top-level
- `request_id: str` — echo input
- `model_version: str`
- `timestamp_utc: str` — response timestamp
- `planning_horizon_hours: int` — matches input

### 2.2 Primary recommendation
- `recommended_energy_plan`: {
    - `hvac_setpoint_c: list[float]` — setpoint per hour (length = planning_horizon)
    - `hvac_power_target_kw: list[float]` — target power per hour (advisory)
    - `battery_discharge_recommendation_kw: list[float]` — per hour (positive = discharge)
    - `battery_charge_recommendation_kw: list[float]` — per hour (positive = charge)
  }

### 2.3 Precooling recommendation
- `precooling_recommendation`: {
    - `accept_precooling_advisory: bool` — recommended to follow Precooling AI advice?
    - `precooling_modified_start_utc: str | null` — override time if needed
    - `precooling_modified_stop_utc: str | null` — override time if needed
    - `precooling_reason: str` — brief explanation
  }

### 2.4 Expected outcomes
- `expected_RE_utilization_kwh: float` — total RE kWh consumed in plan
- `expected_grid_import_kwh: float` — total grid import kWh
- `expected_battery_discharge_kwh: float` — total discharge
- `expected_battery_soc_end: float` — final SOC at end of horizon
- `expected_cost_rp: float` — total energy cost estimate
- `expected_co2_kg: float` — carbon footprint estimate (if grid intensity provided)

### 2.5 Risk scores
- `comfort_risk_score: float` — [0..1], likelihood of comfort violation (0 = safe, 1 = risk)
- `health_risk_score: float` — [0..1], likelihood of humidity/IAQ violation
- `battery_risk_score: float` — [0..1], aggressiveness of battery use (stress indicator)
- `forecast_risk_score: float` — [0..1], sensitivity to forecast errors

### 2.6 Explainability & fallback
- `decision_explanation`: {
    - `primary_objective: str` — main driver (e.g., "maximize RE + comfort")
    - `key_constraints_active: list[str]` — which hard constraints are binding
    - `trade_off_summary: str` — brief summary of trade-offs
    - `key_assumptions: list[str]` — critical forecast assumptions
  }
- `fallback_needed: bool` — if true, plan may not be feasible
- `fallback_reason: str | null` — if fallback_needed, why?

### 2.7 Confidence & recommendation strength
- `recommendation_confidence: float` — [0..1], overall confidence in output
- `recommendation_strength: str` — "strong" | "moderate" | "weak" (for UI guidance)

---

## 3. Contract Notes

- All timestamps must be ISO-8601 UTC.
- All durations and power in SI units: kW, kWh, °C, %.
- Array fields (lists) must have consistent length = planning_horizon_hours.
- This contract is **advisory** — downstream systems (Precooling engine, BMS) retain override authority.
- Optimization output should be validated by human before promotion to schedule.

