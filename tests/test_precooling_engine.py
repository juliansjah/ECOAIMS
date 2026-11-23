import pytest

from precooling.service import run_precooling_engine


def _payload():
    return {
        "zone_id": "office_a",
        "scenario": "optimized",
        "weather": [
            {"timestamp": "2026-03-15T05:00:00+00:00", "outdoor_temp_c": 30, "outdoor_rh_pct": 75, "ghi_w_m2": 0, "wind_speed_m_s": 2},
            {"timestamp": "2026-03-15T05:15:00+00:00", "outdoor_temp_c": 31, "outdoor_rh_pct": 78, "ghi_w_m2": 50, "wind_speed_m_s": 2},
            {"timestamp": "2026-03-15T05:30:00+00:00", "outdoor_temp_c": 32, "outdoor_rh_pct": 80, "ghi_w_m2": 120, "wind_speed_m_s": 2},
            {"timestamp": "2026-03-15T05:45:00+00:00", "outdoor_temp_c": 33, "outdoor_rh_pct": 82, "ghi_w_m2": 200, "wind_speed_m_s": 2},
        ],
        "indoor": [
            {"timestamp": "2026-03-15T05:00:00+00:00", "zone_temp_c": 26, "zone_rh_pct": 60, "co2_ppm": 600},
        ],
        "energy": [
            {"timestamp": "2026-03-15T05:00:00+00:00", "pv_forecast_kw": 2, "wt_forecast_kw": 1, "battery_soc": 0.6, "battery_power_limit_kw": 20, "grid_tariff_rp_per_kwh": 1600, "grid_emission_factor_kg_per_kwh": 0.68},
            {"timestamp": "2026-03-15T05:15:00+00:00", "pv_forecast_kw": 3, "wt_forecast_kw": 1, "battery_soc": 0.6, "battery_power_limit_kw": 20, "grid_tariff_rp_per_kwh": 1600, "grid_emission_factor_kg_per_kwh": 0.68},
            {"timestamp": "2026-03-15T05:30:00+00:00", "pv_forecast_kw": 4, "wt_forecast_kw": 1, "battery_soc": 0.6, "battery_power_limit_kw": 20, "grid_tariff_rp_per_kwh": 1600, "grid_emission_factor_kg_per_kwh": 0.68},
            {"timestamp": "2026-03-15T05:45:00+00:00", "pv_forecast_kw": 5, "wt_forecast_kw": 1, "battery_soc": 0.6, "battery_power_limit_kw": 20, "grid_tariff_rp_per_kwh": 1600, "grid_emission_factor_kg_per_kwh": 0.68},
        ],
    }


def test_run_precooling_engine_returns_structure():
    result = run_precooling_engine(_payload())
    assert result.zone_id == "office_a"
    assert result.status in {"optimized", "fallback", "rule_based", "baseline"}
    assert "baseline" in result.comparison
    assert "rule_based" in result.comparison
    assert "optimized" in result.comparison
    assert result.schedule is not None


def test_run_precooling_engine_milp_backend():
    p = _payload()
    p["optimizer_backend"] = "milp"
    result = run_precooling_engine(p)
    assert result.zone_id == "office_a"
    assert result.status in {"optimized", "fallback", "rule_based", "baseline"}


def test_run_precooling_engine_mpc_backend():
    p = _payload()
    p["optimizer_backend"] = "mpc"
    p["mpc_horizon_steps"] = 3
    result = run_precooling_engine(p)
    assert result.zone_id == "office_a"
    assert result.status in {"optimized", "fallback", "rule_based", "baseline"}


def test_run_precooling_engine_cem_backend():
    p = _payload()
    start = "2026-03-15T04:00:00+00:00"
    p["weather"] = []
    p["energy"] = []
    for i in range(13):
        ts = f"2026-03-15T{4 + (i // 4):02d}:{(i % 4) * 15:02d}:00+00:00"
        p["weather"].append({"timestamp": ts, "outdoor_temp_c": 29 + 0.2 * i, "outdoor_rh_pct": 70 + 0.5 * i, "ghi_w_m2": 50 * i, "wind_speed_m_s": 2})
        p["energy"].append({"timestamp": ts, "pv_forecast_kw": 1 + 0.2 * i, "wt_forecast_kw": 1, "battery_soc": 0.6, "battery_power_limit_kw": 20, "grid_tariff_rp_per_kwh": 1600, "grid_emission_factor_kg_per_kwh": 0.68})
    p["optimizer_backend"] = "cem"
    p["cem_iterations"] = 3
    p["cem_population"] = 25
    p["cem_elite_frac"] = 0.25
    result = run_precooling_engine(p)
    assert result.zone_id == "office_a"
    assert result.status in {"optimized", "fallback", "rule_based", "baseline"}


def test_run_precooling_engine_ga_backend():
    p = _payload()
    p["weather"] = []
    p["energy"] = []
    for i in range(13):
        ts = f"2026-03-15T{4 + (i // 4):02d}:{(i % 4) * 15:02d}:00+00:00"
        p["weather"].append({"timestamp": ts, "outdoor_temp_c": 29 + 0.2 * i, "outdoor_rh_pct": 70 + 0.5 * i, "ghi_w_m2": 50 * i, "wind_speed_m_s": 2})
        p["energy"].append({"timestamp": ts, "pv_forecast_kw": 1 + 0.2 * i, "wt_forecast_kw": 1, "battery_soc": 0.6, "battery_power_limit_kw": 20, "grid_tariff_rp_per_kwh": 1600, "grid_emission_factor_kg_per_kwh": 0.68})
    p["optimizer_backend"] = "ga"
    p["ga_generations"] = 5
    p["ga_population"] = 24
    p["ga_elite_count"] = 4
    p["ga_mutation_rate"] = 0.2
    p["ga_crossover_rate"] = 0.9
    p["ga_tournament_k"] = 3
    p["ga_blocks"] = 4
    p["ga_block_steps"] = 2
    p["ga_ramp"] = True
    p["ga_knots_per_block"] = 3
    p["ga_knot_placement"] = "front_loaded"
    p["ga_knot_mid_pos"] = 0.2
    result = run_precooling_engine(p)
    assert result.zone_id == "office_a"
    assert result.status in {"optimized", "fallback", "rule_based", "baseline"}


def test_run_precooling_engine_ga_backend_adaptive_knot_placement():
    p = _payload()
    p["weather"] = []
    p["energy"] = []
    for i in range(13):
        ts = f"2026-03-15T{4 + (i // 4):02d}:{(i % 4) * 15:02d}:00+00:00"
        p["weather"].append({"timestamp": ts, "outdoor_temp_c": 34 + 0.2 * i, "outdoor_rh_pct": 82 + 0.5 * i, "ghi_w_m2": 50 * i, "wind_speed_m_s": 2})
        p["energy"].append({"timestamp": ts, "pv_forecast_kw": 1 + 0.2 * i, "wt_forecast_kw": 1, "battery_soc": 0.6, "battery_power_limit_kw": 20, "grid_tariff_rp_per_kwh": 1600, "grid_emission_factor_kg_per_kwh": 0.68})
    p["optimizer_backend"] = "ga"
    p["ga_generations"] = 4
    p["ga_population"] = 18
    p["ga_blocks"] = 4
    p["ga_block_steps"] = 2
    p["ga_ramp"] = True
    p["ga_knots_per_block"] = 3
    result = run_precooling_engine(p)
    assert result.zone_id == "office_a"
    assert result.status in {"optimized", "fallback", "rule_based", "baseline"}
    assert any(isinstance(x, dict) and x.get("status") == "ga_knot_placement" for x in (result.audit_trail or []))

def test_precooling_kpi_fields_present():
    result = run_precooling_engine(_payload())
    assert result.kpi is not None
    assert result.kpi.comfort_compliance_pct >= 0
