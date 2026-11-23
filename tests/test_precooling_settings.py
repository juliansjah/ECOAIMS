from __future__ import annotations

from precooling.candidate_generator import generate_candidates
from precooling.config_service import get_precooling_config_service
from precooling.contracts import PrecoolingEngineInput
from precooling.fallback import default_rule_based_candidate
from precooling.service import run_precooling_engine


def _payload(start: str = "2026-03-15T05:00:00+00:00"):
    return {
        "zone_id": "office_a",
        "scenario": "optimized",
        "weather": [
            {"timestamp": start, "outdoor_temp_c": 30, "outdoor_rh_pct": 75, "ghi_w_m2": 0, "wind_speed_m_s": 2},
            {"timestamp": "2026-03-15T06:00:00+00:00", "outdoor_temp_c": 31, "outdoor_rh_pct": 78, "ghi_w_m2": 50, "wind_speed_m_s": 2},
            {"timestamp": "2026-03-15T07:00:00+00:00", "outdoor_temp_c": 32, "outdoor_rh_pct": 80, "ghi_w_m2": 120, "wind_speed_m_s": 2},
            {"timestamp": "2026-03-15T08:00:00+00:00", "outdoor_temp_c": 33, "outdoor_rh_pct": 82, "ghi_w_m2": 200, "wind_speed_m_s": 2},
        ],
        "indoor": [{"timestamp": start, "zone_temp_c": 26, "zone_rh_pct": 60, "co2_ppm": 600}],
        "energy": [
            {"timestamp": start, "pv_forecast_kw": 2, "wt_forecast_kw": 1, "battery_soc": 0.6, "battery_power_limit_kw": 20, "grid_tariff_rp_per_kwh": 1600, "grid_emission_factor_kg_per_kwh": 0.68},
            {"timestamp": "2026-03-15T06:00:00+00:00", "pv_forecast_kw": 3, "wt_forecast_kw": 1, "battery_soc": 0.6, "battery_power_limit_kw": 20, "grid_tariff_rp_per_kwh": 1600, "grid_emission_factor_kg_per_kwh": 0.68},
            {"timestamp": "2026-03-15T07:00:00+00:00", "pv_forecast_kw": 4, "wt_forecast_kw": 1, "battery_soc": 0.6, "battery_power_limit_kw": 20, "grid_tariff_rp_per_kwh": 1600, "grid_emission_factor_kg_per_kwh": 0.68},
            {"timestamp": "2026-03-15T08:00:00+00:00", "pv_forecast_kw": 5, "wt_forecast_kw": 1, "battery_soc": 0.6, "battery_power_limit_kw": 20, "grid_tariff_rp_per_kwh": 1600, "grid_emission_factor_kg_per_kwh": 0.68},
        ],
    }


def test_settings_affect_rule_based_fallback_and_candidate_window():
    svc = get_precooling_config_service()
    saved0 = svc.get_saved().model_copy(deep=True)
    active0 = svc.get_active().model_copy(deep=True)
    try:
        modified = saved0.model_copy(deep=True)
        modified.time_window.earliest_allowed_start_time = "06:00"
        modified.time_window.latest_allowed_start_time = "08:00"
        modified.fallback.fallback_start_time = "07:30"
        modified.fallback.fallback_temperature_c = 23.0
        modified.fallback.fallback_rh_pct = 58.0
        ok, errs = svc.save(modified)
        assert ok and not errs
        svc.apply()

        p = _payload()
        payload = run_precooling_engine(p)
        assert payload.zone_id == "office_a"

        rb = default_rule_based_candidate(payload.comparison["baseline"].timestamps[0])
        assert rb.temp_setpoint_c == 23.0
        assert rb.rh_setpoint_pct == 58.0
        assert rb.start_time is not None
        assert rb.start_time.hour == 7 and rb.start_time.minute == 30
        engine_input = PrecoolingEngineInput.model_validate(_payload())
        engine_input = svc.apply_to_payload(engine_input)
        candidates = generate_candidates(engine_input)
        opt = [c for c in candidates if c.scenario == "optimized" and c.start_time is not None]
        assert opt
        assert min(c.start_time for c in opt if c.start_time is not None).hour >= 6
        assert max(c.start_time for c in opt if c.start_time is not None).hour <= 8
    finally:
        svc.save(saved0)
        svc._active = active0  # type: ignore
        svc._store.save_active(active0)  # type: ignore


def test_exergy_disable_propagates_to_kpi():
    svc = get_precooling_config_service()
    saved0 = svc.get_saved().model_copy(deep=True)
    active0 = svc.get_active().model_copy(deep=True)
    try:
        modified = saved0.model_copy(deep=True)
        modified.advanced.enable_exergy_model = False
        ok, errs = svc.save(modified)
        assert ok and not errs
        svc.apply()
        result = run_precooling_engine(_payload())
        assert result.kpi.exergy_efficiency == 0.0
    finally:
        svc.save(saved0)
        svc._active = active0  # type: ignore
        svc._store.save_active(active0)  # type: ignore
