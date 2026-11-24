"""Neraca panas tiga sumber (tracker 3.11)."""
from datetime import datetime

import pytest

from precooling.contracts import BuildingParams, PrecoolingEngineInput, WeatherPoint
from precooling.heat_gains import vertical_irradiance_w_m2, zone_heat_gains_kw
from precooling.service import run_precooling_engine
from precooling.simulator import step_heat_gains_kw
from tests.test_precooling_engine import _payload

KRKE = dict(window_area_m2=3.08, window_azimuth_deg=270, people_count=10, equipment_w_m2=15.0,
            floor_area_m2=100.8, shgc=0.8)


def test_defaults_give_zero_extra_gain():
    p = PrecoolingEngineInput.model_validate(_payload())
    assert all(g == 0.0 for g in step_heat_gains_kw(p))


def test_west_window_gets_sun_in_afternoon_not_morning():
    am = vertical_irradiance_w_m2(600, datetime(2026, 11, 3, 9, 0), 270)
    pm = vertical_irradiance_w_m2(600, datetime(2026, 11, 3, 15, 0), 270)
    night = vertical_irradiance_w_m2(0, datetime(2026, 11, 3, 22, 0), 270)
    assert pm > 2 * am and night == 0.0
    assert 0 < pm < 1100


def test_three_sources_sum_and_magnitude():
    b = BuildingParams(**KRKE)
    w = WeatherPoint(timestamp=datetime(2026, 11, 3, 15), outdoor_temp_c=32, outdoor_rh_pct=60, ghi_w_m2=500)
    g = zone_heat_gains_kw(b, w, None, working=True)
    assert g["people_kw"] == pytest.approx(0.75)
    assert g["equipment_kw"] == pytest.approx(1.512)
    assert 0.2 < g["solar_kw"] < 2.0
    assert g["total_kw"] == pytest.approx(g["solar_kw"] + g["people_kw"] + g["equipment_kw"])
    off = zone_heat_gains_kw(b, w.model_copy(update={"ghi_w_m2": 0}), None, working=False)
    assert off["people_kw"] == 0 and off["equipment_kw"] == pytest.approx(1.512 * 0.2)


def test_measured_occupancy_overrides_design_count():
    b = BuildingParams(**KRKE)
    w = WeatherPoint(timestamp=datetime(2026, 11, 3, 10), outdoor_temp_c=30, outdoor_rh_pct=60, ghi_w_m2=0)
    assert zone_heat_gains_kw(b, w, 4, True)["people_kw"] == pytest.approx(0.3)
    assert zone_heat_gains_kw(BuildingParams(), w, 4, True)["people_kw"] == 0.0   # belum diaktifkan


def test_simulator_warmer_room_and_more_cooling_with_gains():
    """Simulator langsung (tanpa lapisan konfigurasi, yang menimpa building dari setelan zona)."""
    from precooling.simulator import simulate_setpoint_schedule

    base = PrecoolingEngineInput.model_validate(_payload())
    krke = base.model_copy(update={"building": BuildingParams(**KRKE)})
    sp = [26.0] * len(base.weather)
    rh = [55.0] * len(base.weather)
    s0 = simulate_setpoint_schedule(base, sp, rh).series
    s1 = simulate_setpoint_schedule(krke, sp, rh).series
    assert sum(s1["hvac_electrical_kw"]) > sum(s0["hvac_electrical_kw"])
