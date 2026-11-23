# Precooling AI I/O Contract — ECOAIMS

Date: 2026-05-31

Purpose
- Define minimal, stable I/O contract between the Precooling AI advisory layer and the existing `precooling` engine and `optimization` components.

1. Input (AI minimal input schema)

Common fields (top-level)
- `request_id: str` — UUID for tracing
- `zone_id: str` — e.g. `floor1_a`
- `timestamp_utc: str` — ISO timestamp of request

Forecasts
- `supply_forecast: list[ { timestamp: str, pv_forecast_kw: float, wt_forecast_kw: float } ]`
- `demand_forecast: list[ { timestamp: str, load_kw: float, indoor_temp_c: float } ]` — short horizon (e.g., 24h)

BMS / Site battery state
- `battery`: { `soc_pct`: float, `power_limit_kw`: float, `available_charge_kw`: float, `available_discharge_kw`: float }

Weather / Outdoor
- `weather`: { `timestamp`: str, `outdoor_temp_c`: float, `outdoor_rh_pct`: float, `ghi_w_m2`: float }

Indoor state
- `indoor`: { `timestamp`: str, `zone_temp_c`: float, `zone_rh_pct`: float, `co2_ppm`: float | null }

Occupancy schedule
- `occupancy_start_utc: str` — planned occupancy start
- `occupancy_type: Literal['office','lecture','retail',...]` (optional)

Optional metadata
- `energy_tariff_rp_per_kwh: float` (for cost estimates)
- `grid_emission_factor_kg_per_kwh: float`

2. Output (AI minimal output schema)

Top-level
- `request_id: str` — echo input
- `zone_id: str`
- `model_version: str`
- `timestamp_utc: str` — response timestamp

Primary recommendation
- `start_precooling_at_utc: str`
- `stop_precooling_at_utc: str`
- `recommended_precooling_target_c: float` — target temp to aim for (the dynamic target in Opsi C)

Metrics & scores
- `comfort_readiness_score: float` — [0..1], probability that target comfort is met at occupancy_start
- `expected_RE_utilization_gain_kw`: float — estimated extra RE usage enabled by this strategy
- `expected_cost_reduction_rp`: float — estimated cost reduction vs baseline
- `confidence: float` — model confidence [0..1]
- `fallback_needed: bool`
- `explainability`: { `reasons`: list[str], `feature_importances`: dict[str,float] }

3. Contract notes
- All timestamps must be ISO-8601 UTC.
- Units must be explicit (kW, C, %, rp/kWh).
- This contract is advisory — the `precooling` engine / optimizer must validate and enforce hard constraints before applying any HVAC command.


