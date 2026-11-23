"""
ai_forecast/features/targets.py
===============================
Item 2.7 tracker: "Siapkan target ground-truth forecast (reusable)".

build_forecast_targets(df, task, variable) menggantikan generate_labels() (should_precool /
target_setpoint_c) untuk lapisan AI. Target = nilai AKTUAL variabel di jam t0+1 .. t0+H
(H = 6 untuk nowcast, 24 untuk dayahead), dengan nama kolom dari skema
(y_outdoor_temp_c_h01, ..., y_load_kw_h24).

generate_labels() lama TIDAK dibuang; ia pindah peran ke sisi MPC/optimizer
(lihat perbaikan leakage di item 2.7A, precooling/scripts/train_precooling_ai.py).

Kebijakan NaN (TARGET_NAN_POLICY = "mask_per_horizon"): target yang jamnya tidak terukur
tetap NaN dan TIDAK diimputasi. Saat training/evaluasi, baris dibuang per horizon dengan
horizon_mask() -- bukan seluruh t0 hanya karena satu horizon kosong.
"""

from __future__ import annotations

import pandas as pd

from ai_forecast.features.engineer_features import engineer_features
from ai_forecast.features.forecast_schema import (
    FREQ,
    HORIZONS,
    TARGETS,
    Task,
    Variable,
    target_col,
    target_columns,
)


def _continuous(df: pd.DataFrame) -> pd.DataFrame:
    if not isinstance(df.index, pd.DatetimeIndex):
        raise TypeError("df harus ber-index DatetimeIndex jam-an")
    if df.index.has_duplicates:
        raise ValueError("index timestamp duplikat")
    df = df.sort_index()
    idx = pd.date_range(df.index.min().floor("h"), df.index.max().floor("h"), freq=FREQ, name=df.index.name)
    return df.reindex(idx)


def build_forecast_targets(df: pd.DataFrame, task: Task, variable: Variable) -> pd.DataFrame:
    """Kolom target y_<var>_hHH = nilai aktual di t0+h (h dari skema), index jam-an kontinu.

    Shift dilakukan di index jam-an kontinu, jadi h selalu berarti h JAM, walau ada jam
    yang hilang dari file. Jam di ujung data yang tidak punya masa depan -> NaN.
    """
    col = TARGETS[variable].column
    if col not in df.columns:
        raise KeyError(f"kolom {col!r} tidak ada di df")
    y = _continuous(df)[col].astype(float)
    out = pd.DataFrame({target_col(variable, h): y.shift(-h) for h in HORIZONS[task]}, index=y.index)
    return out[target_columns(task, variable)]


def build_dataset(df: pd.DataFrame, task: Task, variable: Variable, holiday_dates=None) -> pd.DataFrame:
    """Gabungan fitur (2.6) + target (2.7) dalam satu DataFrame, index t0 jam-an kontinu.
    Kolom fitur = feature_columns(task, variable); kolom target = target_columns(task, variable).
    Baris yang SEMUA targetnya NaN (mis. ujung data) dibuang; sisanya dibiarkan untuk masking."""
    X = engineer_features(df, task, variable, holiday_dates=holiday_dates)
    Y = build_forecast_targets(df, task, variable)
    data = X.join(Y, how="inner")
    return data[Y.notna().any(axis=1).reindex(data.index, fill_value=False)]


def horizon_mask(data: pd.DataFrame, variable: Variable, h: int) -> pd.Series:
    """True untuk baris yang target horizon h-nya terukur (dipakai saat train/eval per horizon)."""
    return data[target_col(variable, h)].notna()


def target_summary(Y: pd.DataFrame) -> pd.DataFrame:
    """Jumlah & persen target valid per kolom (untuk laporan)."""
    n = Y.notna().sum()
    return pd.DataFrame({"n_valid": n, "pct_valid": (n / len(Y) * 100).round(1)})
