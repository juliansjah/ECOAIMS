"""Uji gangguan (tracker 3.9): cuaca ekstrem, beban panas besar, logger mati/macet/ngaco.

Syarat lolos: setpoint selalu dalam batas keras 18-28 °C, tidak ada crash, dan langkah dengan
data ruang bermasalah TIDAK menghasilkan rekomendasi (tercatat alasannya).
"""
import math

import numpy as np
import pandas as pd
import pytest

from precooling.contracts import BuildingParams, PrecoolingEngineInput
from precooling.constraints import check_schedule_constraints
from precooling.simulator import simulate_setpoint_schedule
from shadow import l0_dataset as l0
from tests.test_precooling_engine import _payload

KRKE = dict(window_area_m2=3.08, window_azimuth_deg=270, people_count=10, equipment_w_m2=25.0,
            floor_area_m2=100.8, shgc=0.8)


def _extreme(temp_c, ghi, building=None):
    p = _payload()
    for w in p["weather"]:
        w["outdoor_temp_c"] = temp_c
        w["ghi_w_m2"] = ghi
        w["outdoor_rh_pct"] = 90
    p["optimizer_backend"] = "mpc"
    p["mpc_horizon_steps"] = 3
    m = PrecoolingEngineInput.model_validate(p)
    if building:
        m = m.model_copy(update={"building": BuildingParams(**building)})
    return m


@pytest.mark.parametrize("temp_c,ghi", [(38.0, 1000.0), (40.0, 1100.0), (15.0, 0.0)])
def test_extreme_weather_keeps_hard_limits(temp_c, ghi):
    from precooling.service import run_precooling_engine

    m = _extreme(temp_c, ghi)
    r = run_precooling_engine(m.model_dump(mode="json"))
    sched = [s.temp_setpoint_c for s in r.schedule.temperature_schedule]
    assert sched and all(18.0 <= t <= 28.0 for t in sched)
    # jadwal yang sama dijalankan dengan beban panas KRKE yang berat: daya tetap <= kapasitas/COP
    mk = _extreme(temp_c, ghi, KRKE)
    n = len(mk.weather)
    sp = (sched + [sched[-1]] * n)[:n]
    elec = simulate_setpoint_schedule(mk, sp, [55.0] * n).series["hvac_electrical_kw"]
    assert all(math.isfinite(x) for x in elec)
    assert check_schedule_constraints(mk, sp, [55.0] * n, elec).hvac_capacity == "pass"


def test_heat_wave_needs_more_cooling_than_normal_day():
    sp = [24.0] * 4
    rh = [55.0] * 4
    e_hot = sum(simulate_setpoint_schedule(_extreme(38.0, 1000.0, KRKE), sp, rh).series["hvac_electrical_kw"])
    e_norm = sum(simulate_setpoint_schedule(_extreme(30.0, 400.0, KRKE), sp, rh).series["hvac_electrical_kw"])
    assert e_hot > e_norm


# --- data ruang bermasalah -----------------------------------------------------------------
def _obs(times, temp, rh=None):
    rh = rh if rh is not None else [55.0 + 0.1 * (i % 3) for i in range(len(times))]
    return pd.DataFrame({"temp_c": temp, "rh_pct": rh, "co2_ppm": 800.0}, index=pd.DatetimeIndex(times))


def _ok_rec(t0, obs):
    return {"setpoint_rekomendasi": 25.0, "prediksi_energi_kwh": 1.0, "prediksi_suhu_ruang_c": 26.0}


def test_logger_dead_gives_no_recommendation():
    t = pd.date_range("2026-11-02 05:00", "2026-11-02 08:00", freq="10min")
    obs = _obs(t, [27.0 + 0.1 * (i % 2) for i in range(len(t))])
    ds = l0.build_l0_dataset(pd.to_datetime(["2026-11-02 08:30", "2026-11-02 12:00"]), obs, _ok_rec)
    assert ds["setpoint_rekomendasi"].notna().tolist() == [True, False]
    assert "logger diduga mati" in ds["catatan"].iloc[1]


def test_stuck_sensor_gives_no_recommendation():
    t = pd.date_range("2026-11-02 05:00", "2026-11-02 09:00", freq="10min")
    obs = _obs(t, [26.3] * len(t), [52.0] * len(t))
    ds = l0.build_l0_dataset(pd.to_datetime(["2026-11-02 09:00"]), obs, _ok_rec)
    assert ds["setpoint_rekomendasi"].isna().all() and "macet" in ds["catatan"].iloc[0]


@pytest.mark.parametrize("temp,rh", [(85.0, 50.0), (2.0, 50.0), (26.0, 120.0), (np.nan, 50.0)])
def test_implausible_reading_gives_no_recommendation(temp, rh):
    t = pd.date_range("2026-11-02 07:00", "2026-11-02 08:00", freq="10min")
    temps = [26.0 + 0.1 * (i % 2) for i in range(len(t))]
    rhs = [55.0] * len(t)
    temps[-1], rhs[-1] = temp, rh
    ds = l0.build_l0_dataset(pd.to_datetime(["2026-11-02 08:00"]), _obs(t, temps, rhs), _ok_rec)
    assert ds["setpoint_rekomendasi"].isna().all() and "tidak masuk akal" in ds["catatan"].iloc[0]


def test_engine_crash_on_one_step_does_not_stop_run():
    t = pd.date_range("2026-11-02 05:00", "2026-11-02 10:00", freq="10min")
    obs = _obs(t, [26.0 + 0.1 * (i % 2) for i in range(len(t))])
    calls = []

    def flaky(t0, o):
        calls.append(t0)
        if len(calls) == 2:
            raise RuntimeError("solver gagal")
        return _ok_rec(t0, o)

    ds = l0.build_l0_dataset(pd.date_range("2026-11-02 07:00", periods=3, freq="1h"), obs, flaky)
    assert ds["setpoint_rekomendasi"].notna().tolist() == [True, False, True]
    assert "engine gagal" in ds["catatan"].iloc[1]


def test_nonfinite_engine_setpoint_is_rejected():
    t = pd.date_range("2026-11-02 06:00", "2026-11-02 08:00", freq="10min")
    obs = _obs(t, [26.0 + 0.1 * (i % 2) for i in range(len(t))])
    ds = l0.build_l0_dataset(pd.to_datetime(["2026-11-02 08:00"]), obs,
                             lambda t0, o: {"setpoint_rekomendasi": float("nan")})
    assert ds["setpoint_rekomendasi"].isna().all() and "tidak valid" in ds["catatan"].iloc[0]
