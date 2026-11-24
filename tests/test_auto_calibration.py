"""Kalibrasi otomatis model dua simpul (Kontrol Adaptif)."""
import numpy as np
import pandas as pd
import pytest

from control.auto_calibration import PARAM_NAMES, calibrate, prepare_window, simulate

TRUE = {"thermal_tau_h": 2.4, "mass_capacity_kwh_per_k": 20.8, "mass_r_out_k_per_kw": 5.24, "air_gain_fraction": 0.49}
BUILDING = dict(window_area_m2=3.08, window_azimuth_deg=270, people_count=10, equipment_w_m2=15.0,
                floor_area_m2=100.8, shgc=0.8, **TRUE)


def _weather(start="2026-10-01", days=30):
    idx = pd.date_range(start, periods=days * 24, freq="h")
    h = idx.hour.to_numpy()
    return pd.DataFrame({"outdoor_temp_c": 27 + 4 * np.sin((h - 9) / 24 * 2 * np.pi),
                         "ghi_w_m2": np.clip(800 * np.sin((h - 6) / 12 * np.pi), 0, None)}, index=idx)


def _synthetic_room(weather, params, noise=0.03, seed=0):
    idx = pd.date_range(weather.index[0], weather.index[-1], freq="15min")
    blank = pd.Series(27.5, index=idx)
    d, ac, gains = prepare_window(blank, weather, idx[-1] + pd.Timedelta("15min"), 999, BUILDING)
    t = simulate([params[k] for k in PARAM_NAMES], d["ti"].to_numpy(), d["to"].to_numpy(), gains, ac)
    t = t + np.random.default_rng(seed).normal(0, noise, len(t))
    return pd.Series(t, index=d.index)


def test_recovers_true_params_from_wrong_start():
    w = _weather()
    room = _synthetic_room(w, TRUE)
    wrong = dict(BUILDING, thermal_tau_h=1.0, mass_capacity_kwh_per_k=8.0, mass_r_out_k_per_kw=2.0, air_gain_fraction=0.8)
    p, errs = dict(wrong), []
    for day in pd.date_range("2026-10-15", "2026-10-29", freq="D"):   # kalibrasi harian berulang
        r = calibrate(room, w, day, p)
        p.update(r.params_new)
        errs.append(r.rmse_new_k if r.accepted else r.rmse_old_k)
    assert errs[-1] < 0.5 * errs[0]
    assert p["thermal_tau_h"] == pytest.approx(2.4, rel=0.25)


def test_change_per_calibration_is_limited():
    w = _weather()
    room = _synthetic_room(w, TRUE)
    r = calibrate(room, w, "2026-10-25", dict(BUILDING, thermal_tau_h=1.0))
    assert r.params_new["thermal_tau_h"] <= 1.2 + 1e-6


def test_keeps_old_params_when_not_better():
    w = _weather()
    room = _synthetic_room(w, TRUE)
    r = calibrate(room, w, "2026-10-25", dict(BUILDING))
    assert r.params_new == r.params_old or r.rmse_new_k < r.rmse_old_k


def test_rejects_when_too_little_data():
    w = _weather()
    room = _synthetic_room(w, TRUE)
    r = calibrate(room, w, "2026-10-03", dict(BUILDING))
    assert not r.accepted and "data kurang" in r.reason and r.params_new == r.params_old


def test_uses_only_data_before_until():
    w = _weather()
    room = _synthetic_room(w, TRUE)
    room.loc["2026-10-25":] = 99.0          # data "masa depan" rusak tidak boleh memengaruhi
    r = calibrate(room, w, "2026-10-25", dict(BUILDING, thermal_tau_h=1.0))
    assert r.accepted and r.rmse_new_k < r.rmse_old_k and np.isfinite(r.rmse_new_k)
