"""
Prediksi kondisi ruang 1 jam ke depan pada kondisi nyata: suhu, kelembapan (RH), dan CO2.

Engine precooling memprediksi suhu dan RH ruang BILA setpoint rekomendasi dijalankan. Karena operator (OB)
memakai setting lain, angka itu tidak bisa dipakai mengukur akurasi. Modul ini memberi prediksi kedua:
kondisi ruang yang diperkirakan terjadi satu jam lagi dengan kebiasaan operasi yang sebenarnya.
Engine tidak punya model CO2 ruang, sehingga CO2 hanya punya prediksi kondisi nyata.

Model: regresi Ridge untuk perubahan 1 jam (x(t+1) - x(t)) dari
  - nilai terakhir <= t dan perubahannya selama 1 jam terakhir (logger),
  - cuaca luar terukur pada t - jeda (NASA per jam = rata-rata jam itu, jeda bawaan 1 jam):
    suhu luar untuk suhu, suhu dan RH luar untuk RH, tanpa cuaca untuk CO2,
  - jam dalam sehari untuk hari AC (Senin-Kamis) dan hari tanpa AC (Jumat, akhir pekan, libur);
    pola ini menangkap kebiasaan OB menyalakan AC dan jam kedatangan penghuni.
Anti-bocor: prediksi untuk hari D hanya dilatih dari pasangan yang targetnya (t+1) sebelum pukul 00.00 hari D,
dan fitur pada t0 hanya memakai logger <= t0 serta cuaca <= t0 - jeda.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

AC_WEEKDAYS = (0, 1, 2, 3)          # Senin-Kamis; Jumat AC KRKE tidak dinyalakan (formulir OB)
CO2_LIMIT_PPM = 1000.0              # batas CO2 ruang kerja yang umum dipakai; di atasnya disarankan ventilasi
RH_BAND_PCT = (40.0, 60.0)


def _asof(s: pd.Series, ts: pd.DatetimeIndex) -> pd.Series:
    s = s[~s.index.duplicated(keep="last")].sort_index()
    return s.reindex(s.index.union(ts)).ffill().reindex(ts)


class RoomForecaster:
    """Peramal 1 jam untuk satu besaran ruang (kolom logger)."""

    def __init__(self, series: pd.Series, exog: dict | None = None, weather_delay_h: float = 1.0,
                 holidays=(), alpha: float = 1.0, max_age_h: float = 1.0, min_train: int = 72,
                 clip: tuple[float, float] = (-np.inf, np.inf), name: str = "Ridge 1 jam (kondisi nyata)"):
        s = series.dropna().sort_index()
        self.series = s[~s.index.duplicated(keep="last")]
        self.exog = {k: v.dropna().sort_index() for k, v in (exog or {}).items()}
        self.delay = pd.Timedelta(hours=weather_delay_h)
        self.holidays = {pd.Timestamp(h).date() for h in holidays}
        self.alpha, self.max_age, self.min_train = alpha, pd.Timedelta(hours=max_age_h), min_train
        self.clip, self.name = clip, name
        self._models: dict = {}

    # ---------------------------------------------------------------- fitur
    def _value_at(self, s: pd.Series, ts: pd.DatetimeIndex) -> pd.Series:
        v = _asof(s, ts)
        last = _asof(pd.Series(s.index, index=s.index), ts)
        v[(ts - pd.DatetimeIndex(last)) > self.max_age] = np.nan
        return v

    def _features(self, ts: pd.DatetimeIndex, series: pd.Series, exog: dict) -> pd.DataFrame:
        v0 = self._value_at(series, ts)
        vp = self._value_at(series, ts - pd.Timedelta(hours=1))
        X = pd.DataFrame(index=ts)
        X["v0"] = v0.to_numpy()
        X["dv"] = v0.to_numpy() - vp.to_numpy()
        for k, s in exog.items():
            X[k] = _asof(s, ts - self.delay).to_numpy()
        ac = np.array([(t.dayofweek in AC_WEEKDAYS) and (t.date() not in self.holidays) for t in ts])
        hr = ts.hour
        for h in range(24):
            X[f"h{h:02d}_ac"] = ((hr == h) & ac).astype(float)
            X[f"h{h:02d}_off"] = ((hr == h) & ~ac).astype(float)
        return X

    def _cut(self, until_series: pd.Timestamp, until_exog: pd.Timestamp, inclusive: bool):
        s = self.series[self.series.index <= until_series] if inclusive else self.series[self.series.index < until_series]
        ex = {k: v[v.index <= until_exog] for k, v in self.exog.items()}
        return s, ex

    def _fit_for_day(self, day: pd.Timestamp):
        day = pd.Timestamp(day).normalize()
        if day in self._models:
            return self._models[day]
        from sklearn.linear_model import Ridge

        series, exog = self._cut(day, day - self.delay, inclusive=False)
        model = None
        if len(series):
            ts = pd.date_range(series.index.min().ceil("h"), day - pd.Timedelta(hours=1), freq="1h")
            X = self._features(ts, series, exog)
            nxt = self._value_at(series, ts + pd.Timedelta(hours=1))
            X["y"] = nxt.to_numpy() - X["v0"].to_numpy()
            X = X.dropna()
            if len(X) >= self.min_train:
                cols = [c for c in X.columns if c != "y"]
                model = (Ridge(alpha=self.alpha).fit(X[cols], X["y"]), cols)
        self._models[day] = model
        return model

    # ---------------------------------------------------------------- prediksi
    def predict(self, t0) -> float:
        """Nilai terprediksi pada t0 + 1 jam, hanya dari data <= t0 (cuaca <= t0 - jeda)."""
        t0 = pd.Timestamp(t0)
        m = self._fit_for_day(t0)
        if m is None:
            return float("nan")
        model, cols = m
        series, exog = self._cut(t0, t0 - self.delay, inclusive=True)
        X = self._features(pd.DatetimeIndex([t0]), series, exog)
        base = ["v0", "dv", *self.exog]
        if X[base].isna().any(axis=None):
            return float("nan")
        return float(np.clip(X["v0"].iloc[0] + model.predict(X[cols])[0], *self.clip))

    def add_to(self, ds: pd.DataFrame, col: str = "prediksi_suhu_c", digits: int = 2) -> pd.DataFrame:
        ds = ds.copy()
        ds[col] = [round(self.predict(t), digits) if pd.notna(t) else np.nan for t in pd.to_datetime(ds["t"])]
        return ds


def RoomTempForecaster(indoor_temp: pd.Series, outdoor_temp: pd.Series, weather_delay_h: float = 1.0,
                       holidays=(), **kw) -> RoomForecaster:
    """Suhu ruang (°C) 1 jam lagi; fitur cuaca = suhu luar."""
    return RoomForecaster(indoor_temp, {"out_t": outdoor_temp}, weather_delay_h, holidays,
                          clip=(10.0, 45.0), name="Ridge suhu ruang 1 jam (kondisi nyata)", **kw)


def RoomRHForecaster(indoor_rh: pd.Series, outdoor_temp: pd.Series, outdoor_rh: pd.Series,
                     weather_delay_h: float = 1.0, holidays=(), **kw) -> RoomForecaster:
    """RH ruang (%) 1 jam lagi; fitur cuaca = suhu dan RH luar."""
    return RoomForecaster(indoor_rh, {"out_t": outdoor_temp, "out_rh": outdoor_rh}, weather_delay_h, holidays,
                          clip=(0.0, 100.0), name="Ridge RH ruang 1 jam (kondisi nyata)", **kw)


def RoomCO2Forecaster(indoor_co2: pd.Series, weather_delay_h: float = 1.0, holidays=(), **kw) -> RoomForecaster:
    """CO2 ruang (ppm) 1 jam lagi; tanpa fitur cuaca (CO2 ditentukan penghuni dan ventilasi)."""
    return RoomForecaster(indoor_co2, {}, weather_delay_h, holidays, clip=(300.0, 10000.0),
                          name="Ridge CO2 ruang 1 jam (kondisi nyata)", **kw)


def ventilation_advice(t, co2_pred_ppm, limit: float = CO2_LIMIT_PPM) -> str:
    """Saran ventilasi bila CO2 1 jam lagi diprediksi melewati batas."""
    if co2_pred_ppm is None or not np.isfinite(co2_pred_ppm) or co2_pred_ppm <= limit:
        return ""
    jam = (pd.Timestamp(t) + pd.Timedelta(hours=1)).strftime("%H.%M")
    return f"ventilasi: CO2 diprediksi {co2_pred_ppm:.0f} ppm pukul {jam} (> {limit:.0f} ppm)"
