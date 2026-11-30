"""Prediksi suhu ruang 1 jam pada kondisi nyata (shadow/room_forecast.py)."""
import numpy as np
import pandas as pd

from shadow.room_forecast import RoomTempForecaster


def _data(days=21, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2026-11-02", periods=days * 24 * 6, freq="10min")
    h = idx.hour + idx.minute / 60
    ac = (idx.dayofweek < 4) & (h >= 6) & (h < 16.5)
    temp = np.where(ac, 26.0, 27.7) + rng.normal(0, 0.05, len(idx))
    indoor = pd.Series(temp, index=idx).rolling(6, min_periods=1).mean()    # perubahan bertahap
    hrs = pd.date_range(idx[0].floor("h"), idx[-1].ceil("h"), freq="1h")
    out = pd.Series(27 + 3 * np.sin((hrs.hour - 6) / 24 * 2 * np.pi), index=hrs)
    return indoor, out


def test_lebih_baik_dari_persistensi_pada_pola_ac():
    indoor, out = _data()
    f = RoomTempForecaster(indoor, out)
    pred, pers, real = [], [], []
    for t in pd.date_range("2026-11-17 04:00", "2026-11-19 15:00", freq="1h"):
        if t.hour < 4 or t.hour > 15:
            continue
        y = indoor[:t + pd.Timedelta(hours=1)].iloc[-1]
        pred.append(f.predict(t)); pers.append(indoor[:t].iloc[-1]); real.append(y)
    pred, pers, real = map(np.array, (pred, pers, real))
    assert np.nanmean(np.abs(pred - real)) < np.mean(np.abs(pers - real))


def test_tidak_memakai_data_sesudah_t0():
    indoor, out = _data()
    t0 = pd.Timestamp("2026-11-18 06:00")
    a = RoomTempForecaster(indoor, out).predict(t0)
    i2, o2 = indoor.copy(), out.copy()
    i2[i2.index > t0] += 9.0
    o2[o2.index > t0 - pd.Timedelta(hours=1)] += 9.0
    b = RoomTempForecaster(i2, o2).predict(t0)
    assert np.isfinite(a) and a == b


def test_nan_bila_data_latih_kurang():
    indoor, out = _data(days=2)
    assert np.isnan(RoomTempForecaster(indoor, out).predict(pd.Timestamp("2026-11-03 08:00")))


def test_add_to_menambah_kolom():
    indoor, out = _data()
    ds = pd.DataFrame({"t": pd.date_range("2026-11-18 04:00", periods=3, freq="1h")})
    got = RoomTempForecaster(indoor, out).add_to(ds)
    assert "prediksi_suhu_c" in got and got["prediksi_suhu_c"].notna().all()


# ---------------------------------------------------------------- RH dan CO2
from shadow.room_forecast import (CO2_LIMIT_PPM, RoomCO2Forecaster, RoomRHForecaster,  # noqa: E402
                                  ventilation_advice)


def _co2(days=21, seed=1):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2026-11-02", periods=days * 24 * 6, freq="10min")
    h = idx.hour + idx.minute / 60
    occ = (idx.dayofweek < 5) & (h >= 8) & (h < 16)
    co2 = pd.Series(np.where(occ, 1100.0, 600.0) + rng.normal(0, 10, len(idx)), index=idx).rolling(9, min_periods=1).mean()
    rh = pd.Series(np.where(occ, 52.0, 65.0) + rng.normal(0, 0.5, len(idx)), index=idx).rolling(6, min_periods=1).mean()
    return co2, rh


def test_co2_dan_rh_tidak_memakai_masa_depan():
    co2, rh = _co2()
    _, out = _data()
    t0 = pd.Timestamp("2026-11-18 07:00")
    a = RoomCO2Forecaster(co2).predict(t0), RoomRHForecaster(rh, out, out).predict(t0)
    c2, r2, o2 = co2.copy(), rh.copy(), out.copy()
    c2[c2.index > t0] += 500
    r2[r2.index > t0] += 20
    o2[o2.index > t0 - pd.Timedelta(hours=1)] += 9
    b = RoomCO2Forecaster(c2).predict(t0), RoomRHForecaster(r2, o2, o2).predict(t0)
    assert all(np.isfinite(a)) and a == b


def test_co2_menangkap_kenaikan_pagi_lebih_baik_dari_persistensi():
    co2, _ = _co2()
    f = RoomCO2Forecaster(co2)
    pe, pp = [], []
    for t in pd.date_range("2026-11-17 06:00", "2026-11-19 15:00", freq="1h"):
        if 6 <= t.hour <= 15:
            y = co2[:t + pd.Timedelta(hours=1)].iloc[-1]
            pe.append(abs(f.predict(t) - y)); pp.append(abs(co2[:t].iloc[-1] - y))
    assert np.nanmean(pe) < np.mean(pp)


def test_rh_dijepit_0_100():
    _, rh = _co2()
    _, out = _data()
    v = RoomRHForecaster(rh, out, out).predict(pd.Timestamp("2026-11-18 09:00"))
    assert 0.0 <= v <= 100.0


def test_saran_ventilasi():
    assert ventilation_advice("2026-11-18 09:00", CO2_LIMIT_PPM + 50).startswith("ventilasi: CO2 diprediksi 1050 ppm pukul 10.00")
    assert ventilation_advice("2026-11-18 09:00", 900) == ""
    assert ventilation_advice("2026-11-18 09:00", float("nan")) == ""
