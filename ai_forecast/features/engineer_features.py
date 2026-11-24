"""
ai_forecast/features/engineer_features.py
=========================================
Item 2.6 tracker: "Implementasi script feature engineering (reusable)".

Satu fungsi, engineer_features(df, task, variable), mengubah seri jam-an mentah menjadi
fitur siap-latih PERSIS sesuai skema 2.4/2.5 (forecast_schema.FEATURES). Fungsi ini dipakai
ULANG oleh kelima model supaya semua model diuji dengan fitur identik.

Masukan `df`:
    - index DatetimeIndex jam-an (naive WIB). Jam yang hilang boleh tidak ada; fungsi
      akan me-reindex menjadi kontinu (jam hilang -> NaN), jadi lag selalu = jam, bukan baris.
    - kolom target variabel: 'outdoor_temp_c' (temp) atau 'load_kw' (load)
    - untuk variable='temp': kolom cuaca mentah NASA (RH2M, T2MDEW, ALLSKY_SFC_SW_DWN,
      CLRSKY_SFC_SW_DWN, WS10M, PS, PRECTOTCORR) -> keluaran load_temp_series_nasa()
    - opsional 'tipe_hari' (data NASA). Kalau tidak ada, libur diambil dari `holiday_dates`.

Keluaran: DataFrame index sama (kontinu), kolom = feature_columns(task, variable) dengan
urutan tetap. Kolom target TIDAK ikut (target dibuat di 2.7 build_forecast_targets).

Anti-leakage: setiap fitur di baris t0 hanya memakai data jam <= t0 (shift/rolling ke
belakang), kecuali kalender yang memang sudah diketahui (next_day_*, hours_to_occupancy).
Tidak ada statistik yang dihitung dari seluruh dataframe (beda dgn load_uncertainty /
agregat hari kalender di precooling/scripts/train_precooling_ai.py yang bocor).

Nilai hilang (FEATURE_NAN_POLICY): fitur dibiarkan NaN. XGBoost/LightGBM bisa langsung
memakainya. Untuk MLP/LSTM/Prophet panggil fit_imputer(train) lalu apply_imputer(), yang
belajar HANYA dari fold train (dipanggil setelah split_data di 2.8).
"""

from __future__ import annotations

from typing import Iterable

import numpy as np
import pandas as pd

from ai_forecast.features.forecast_schema import (
    FREQ,
    OCCUPANCY_HOUR,
    TARGETS,
    FeatureSpec,
    Task,
    Variable,
    feature_columns,
    feature_specs,
)

RAINY_MONTHS = (10, 11, 12, 1, 2, 3)  # sama dgn kolom 'musim' di S_2006_2024.csv

def _rolling_min_periods(window: int) -> int:
    # Butuh minimal separuh jendela berisi data asli. Kalau min_periods = window penuh,
    # semua roll24 beban jadi NaN karena jam 04-05 lt2 tidak pernah terukur.
    return max(1, window // 2)


from ai_forecast.features.calendar_id import friday_no_wfo  # noqa: E402

def _holiday_dates(df: pd.DataFrame, holiday_dates: Iterable | None) -> set:
    dates: set = set()
    if "tipe_hari" in df.columns:
        hol = df.index[df["tipe_hari"].astype(str).str.lower().eq("holiday")]
        dates |= set(pd.DatetimeIndex(hol).normalize())
    if holiday_dates is not None:
        dates |= set(pd.DatetimeIndex(pd.to_datetime(list(holiday_dates))).normalize())
    return dates


def _calendar(idx: pd.DatetimeIndex, holidays: set) -> pd.DataFrame:
    day = idx.normalize()
    next_day = day + pd.Timedelta(days=1)
    hol = pd.Index(day).isin(list(holidays)) if holidays else np.zeros(len(idx), bool)
    hol_next = pd.Index(next_day).isin(list(holidays)) if holidays else np.zeros(len(idx), bool)
    dow, ndow = idx.dayofweek, next_day.dayofweek
    doy = idx.dayofyear
    return pd.DataFrame({
        "hour_sin": np.sin(2 * np.pi * idx.hour / 24),
        "hour_cos": np.cos(2 * np.pi * idx.hour / 24),
        "dow_sin": np.sin(2 * np.pi * dow / 7),
        "dow_cos": np.cos(2 * np.pi * dow / 7),
        "doy_sin": np.sin(2 * np.pi * doy / 365.25),
        "doy_cos": np.cos(2 * np.pi * doy / 365.25),
        "is_holiday": hol.astype(int),
        "is_workday": ((dow < 5) & ~hol & ~np.asarray(friday_no_wfo(day))).astype(int),
        "is_rainy_season": idx.month.isin(RAINY_MONTHS).astype(int),
        "hours_to_occupancy": ((OCCUPANCY_HOUR - idx.hour) % 24).astype(int),
        "next_day_is_holiday": hol_next.astype(int),
        "next_day_is_workday": ((ndow < 5) & ~hol_next & ~np.asarray(friday_no_wfo(next_day))).astype(int),
    }, index=idx)


def _compute(spec: FeatureSpec, y: pd.Series, df: pd.DataFrame, cal: pd.DataFrame) -> pd.Series:
    col = TARGETS[spec.variables[0]].column if spec.variables else None
    n = spec.name
    if spec.group == "calendar":
        return cal[n]
    if spec.group == "lag":
        k = int(n.rsplit("_lag", 1)[1])
        return y.shift(k)
    if spec.group == "trend":
        k = int(n.rsplit("_delta", 1)[1])
        return y - y.shift(k)
    if spec.group == "rolling":
        base, rest = n.rsplit("_roll", 1)
        w, stat = rest.split("_", 1)
        w = int(w)
        src = y if base == col else df[spec.source_column]
        return getattr(src.rolling(w, min_periods=_rolling_min_periods(w)), stat)()
    if spec.group == "weather_obs":
        if n.endswith("_roll3_mean"):
            src = df[spec.source_column]
            return src.rolling(3, min_periods=_rolling_min_periods(3)).mean()
        return df[spec.source_column].astype(float)
    if spec.group == "data_quality":
        if n == "load_kw_missing_24h":
            return y.isna().astype(int).rolling(24, min_periods=1).sum()
    raise NotImplementedError(f"fitur {n!r} (group {spec.group}) belum diimplementasi")


def engineer_features(
    df: pd.DataFrame,
    task: Task,
    variable: Variable,
    holiday_dates: Iterable | None = None,
) -> pd.DataFrame:
    """Bangun fitur sesuai skema untuk (task, variable). Lihat docstring modul."""
    if not isinstance(df.index, pd.DatetimeIndex):
        raise TypeError("df harus ber-index DatetimeIndex jam-an")
    target_col = TARGETS[variable].column
    if target_col not in df.columns:
        raise KeyError(f"kolom target {target_col!r} tidak ada di df")
    specs = feature_specs(task, variable)
    need = {s.source_column for s in specs if s.group == "weather_obs"}
    missing = sorted(c for c in need if c not in df.columns)
    if missing:
        raise KeyError(f"kolom cuaca mentah tidak ada: {missing}")
    if df.index.has_duplicates:
        raise ValueError("index timestamp duplikat")

    df = df.sort_index()
    full_idx = pd.date_range(df.index.min().floor("h"), df.index.max().floor("h"), freq=FREQ, name=df.index.name)
    holidays = _holiday_dates(df, holiday_dates)
    df = df.reindex(full_idx)
    if "tipe_hari" in df.columns:
        df["tipe_hari"] = df["tipe_hari"].ffill()
    y = df[target_col].astype(float)
    cal = _calendar(full_idx, holidays)

    out = pd.DataFrame({s.name: _compute(s, y, df, cal) for s in specs}, index=full_idx)
    out = out[feature_columns(task, variable)]
    return out.astype(float)


# ---------------------------------------------------------------------------
# Imputasi untuk model yang tidak menerima NaN (MLP, LSTM, Prophet)
# ---------------------------------------------------------------------------
def fit_imputer(train_features: pd.DataFrame) -> dict:
    """Pelajari nilai pengganti HANYA dari fold train: median per (jam-dalam-hari) per
    kolom, dengan median global kolom sebagai cadangan."""
    hours = train_features.index.hour
    by_hour = train_features.groupby(hours).median()
    return {"by_hour": by_hour, "global": train_features.median()}


def apply_imputer(features: pd.DataFrame, imputer: dict) -> pd.DataFrame:
    by_hour = imputer["by_hour"].reindex(features.index.hour)
    by_hour.index = features.index
    out = features.fillna(by_hour[features.columns])
    out = out.fillna(imputer["global"])
    return out.fillna(0.0)
