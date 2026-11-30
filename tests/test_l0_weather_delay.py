"""Jeda ketersediaan cuaca: dengan weather_delay_h = 1, cuaca jam t0 belum boleh dipakai di t0."""
from types import SimpleNamespace

import numpy as np
import pandas as pd

from shadow import l0_dataset as l0


class _Svc:
    def __init__(self):
        self.payloads = []

    def run(self, payload):
        self.payloads.append(payload)
        n = len(payload.weather)
        opt = SimpleNamespace(series={"hvac_electrical_kw": [1.0] * n, "zone_temp_c": [26.0] * n})
        sched = SimpleNamespace(temperature_schedule=[SimpleNamespace(temp_setpoint_c=26.0)])
        return SimpleNamespace(comparison={"optimized": opt}, schedule=sched, status="optimized")


def _weather():
    idx = pd.date_range("2026-11-01", "2026-11-12 23:00", freq="1h")
    return pd.DataFrame({"outdoor_temp_c": 27 + 3 * np.sin(np.arange(len(idx)) * 2 * np.pi / 24),
                         "outdoor_rh_pct": 75.0}, index=idx)


def _obs(t0):
    return pd.DataFrame({"temp_c": [26.0], "rh_pct": [60.0], "co2_ppm": [500.0]}, index=[t0 - pd.Timedelta(minutes=1)])


def _temps(weather, t0, delay, forecaster=None):
    svc = _Svc()
    l0.make_mpc_recommender(weather, service=svc, temp_forecaster=forecaster, weather_delay_h=delay)(t0, _obs(t0))
    return [w.outdoor_temp_c for w in svc.payloads[0].weather]


def test_jeda_1_jam_tidak_memakai_cuaca_jam_t0():
    t0 = pd.Timestamp("2026-11-10 08:00")
    w1 = _weather()
    w2 = w1.copy()
    w2.loc[w2.index >= t0 - pd.Timedelta(minutes=30), "outdoor_temp_c"] += 9.0   # jam t0 dan sesudahnya diubah
    assert _temps(w1, t0, 1.0) == _temps(w2, t0, 1.0)


def test_peramal_dipanggil_dengan_batas_data():
    t0 = pd.Timestamp("2026-11-10 08:00")
    seen = []

    def fc(t, steps):
        seen.append(pd.Timestamp(t))
        return pd.Series(25.0, index=pd.DatetimeIndex(steps))

    temps = _temps(_weather(), t0, 1.0, fc)
    assert seen == [t0 - pd.Timedelta(hours=1)]
    assert all(v == 25.0 for v in temps)                    # jam t0 tidak diisi nilai terukur jam t0
