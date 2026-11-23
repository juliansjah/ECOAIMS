"""
ECOAIMS — Demand Energy Forecasting
scripts/utils/feature_builder.py — Leakage-Safe Feature Engineering

Membangun feature matrix dari demand_canonical_clean.csv.
Semua transformasi statistik (scaler, rolling stats) hanya di-fit pada train split.

Fitur yang dihasilkan:
  - Lag temporal : 1h, 2h, 3h, 6h, 12h, 24h, 48h, 168h
  - Rolling stats : mean & std pada window 3h, 24h, 168h
  - Cyclic encoding : hour_sin/cos, dow_sin/cos, month_sin/cos
  - Kalender       : is_weekend, is_friday, is_holiday, is_ramadan_proxy
  - Musim          : one-hot encoding
  - Interaksi fisik: suhu_jam langsung (sudah ada di data)

Prinsip: TIDAK ada future-looking feature. Semua rolling/lag menggunakan
         .shift(1) minimum sehingga nilai t tidak bocor ke prediksi t.

Version: 1.0.0
Tahap: 7B
"""

import numpy as np
import pandas as pd
from pathlib import Path
from sklearn.preprocessing import StandardScaler
import joblib
import sys

SCRIPT_DIR  = Path(__file__).resolve().parent
DEMAND_DIR  = SCRIPT_DIR.parent.parent
sys.path.insert(0, str(DEMAND_DIR))

from config import (
    CANONICAL_TIMESTAMP_COL, TARGET_COL,
    LAG_WINDOWS_HOURS, ROLLING_WINDOWS_HOURS,
    MODELS_DIR, RANDOM_SEED,
)


# ---------------------------------------------------------------------------
# Cyclic encoding
# ---------------------------------------------------------------------------

def _cyclic(series: pd.Series, period: float):
    sin = np.sin(2 * np.pi * series / period)
    cos = np.cos(2 * np.pi * series / period)
    return sin, cos


# ---------------------------------------------------------------------------
# Core feature builder
# ---------------------------------------------------------------------------

def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Tambahkan semua fitur ke DataFrame.
    Input df harus memiliki kolom: timestamp, kWh_per_jam, suhu_jam,
    fraksi_beban_normalisasi, tipe_hari, musim.

    PENTING: Jalankan ini SEBELUM split, tapi fit scaler HANYA pada train.
    Rolling/lag menggunakan shift(1) minimum → tidak ada future leakage.
    """
    df = df.copy().sort_values(CANONICAL_TIMESTAMP_COL).reset_index(drop=True)
    ts = pd.to_datetime(df[CANONICAL_TIMESTAMP_COL])

    # ------------------------------------------------------------------
    # 1. Temporal cyclic features
    # ------------------------------------------------------------------
    df["hour_sin"], df["hour_cos"] = _cyclic(ts.dt.hour, 24)
    df["dow_sin"],  df["dow_cos"]  = _cyclic(ts.dt.dayofweek, 7)
    df["month_sin"], df["month_cos"] = _cyclic(ts.dt.month, 12)
    df["week_sin"], df["week_cos"]  = _cyclic(ts.dt.isocalendar().week.astype(float), 52)

    # ------------------------------------------------------------------
    # 2. Calendar / operational features
    # ------------------------------------------------------------------
    df["hour_of_day"]   = ts.dt.hour
    df["day_of_week"]   = ts.dt.dayofweek      # 0=Mon … 6=Sun
    df["month"]         = ts.dt.month
    df["year"]          = ts.dt.year
    df["is_weekend"]    = (ts.dt.dayofweek >= 5).astype(int)
    df["is_friday"]     = (ts.dt.dayofweek == 4).astype(int)
    df["is_holiday"]    = (df["tipe_hari"] == "holiday").astype(int)
    # Ramadan proxy: bulan 3–4 (rata-rata bergeser, pendekatan sederhana)
    df["is_ramadan_proxy"] = ts.dt.month.isin([3, 4]).astype(int)

    # ------------------------------------------------------------------
    # 3. Season one-hot
    # ------------------------------------------------------------------
    df["is_kemarau"] = (df["musim"] == "kemarau").astype(int)
    # "is_hujan" = 1 - is_kemarau (binary, tidak perlu dua kolom)

    # ------------------------------------------------------------------
    # 4. Lag features (target: kWh_per_jam)
    # ------------------------------------------------------------------
    for lag in LAG_WINDOWS_HOURS:
        df[f"kwh_lag_{lag}h"] = df[TARGET_COL].shift(lag)

    # Lag suhu (inersia termal)
    for lag in [1, 3, 6, 24]:
        df[f"suhu_lag_{lag}h"] = df["suhu_jam"].shift(lag)

    # ------------------------------------------------------------------
    # 5. Rolling statistics (min_periods agar tidak semua NaN di awal)
    # ------------------------------------------------------------------
    kwh = df[TARGET_COL]
    for window in ROLLING_WINDOWS_HOURS:
        # shift(1) agar rolling tidak include nilai t sendiri → leakage-free
        rolled = kwh.shift(1).rolling(window=window, min_periods=max(1, window // 2))
        df[f"kwh_roll_mean_{window}h"] = rolled.mean()
        df[f"kwh_roll_std_{window}h"]  = rolled.std()

    # Rolling suhu
    for window in [3, 24]:
        rolled_suhu = df["suhu_jam"].shift(1).rolling(window=window, min_periods=1)
        df[f"suhu_roll_mean_{window}h"] = rolled_suhu.mean()

    # ------------------------------------------------------------------
    # 6. Physical interaction features
    # ------------------------------------------------------------------
    # delta_T: suhu saat ini vs lag 24h (thermal load proxy)
    df["delta_T_24h"] = df["suhu_jam"] - df["suhu_jam"].shift(24)
    # Beban spesifik (normalisasi sudah ada di data)
    df["load_x_temp"] = df["fraksi_beban_normalisasi"] * df["suhu_jam"]

    return df


# ---------------------------------------------------------------------------
# Drop NaN rows (dari lag/rolling) & return feature list
# ---------------------------------------------------------------------------

def get_feature_columns(df: pd.DataFrame) -> list[str]:
    """Return daftar semua kolom fitur (excludes target, timestamp, raw kategorical)."""
    exclude = {
        CANONICAL_TIMESTAMP_COL, TARGET_COL,
        "YEAR", "MO", "DY", "HR",
        "tipe_hari", "musim",          # sudah di-encode
    }
    return [c for c in df.columns if c not in exclude]


# ---------------------------------------------------------------------------
# Scaler: fit hanya pada train
# ---------------------------------------------------------------------------

def fit_scaler(X_train: np.ndarray, scaler_path: Path) -> StandardScaler:
    """Fit StandardScaler pada train set dan simpan ke disk."""
    scaler = StandardScaler()
    scaler.fit(X_train)
    scaler_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(scaler, scaler_path)
    return scaler


def load_scaler(scaler_path: Path) -> StandardScaler:
    """Load scaler yang sudah di-fit dari disk."""
    if not scaler_path.exists():
        raise FileNotFoundError(
            f"Scaler tidak ditemukan: {scaler_path}\n"
            "Pastikan train split sudah dijalankan terlebih dahulu."
        )
    return joblib.load(scaler_path)


# ---------------------------------------------------------------------------
# Convenience: prepare X, y arrays dari DataFrame split
# ---------------------------------------------------------------------------

def prepare_Xy(
    df: pd.DataFrame,
    feature_cols: list[str],
    target_col: str = TARGET_COL,
    dropna: bool = True,
) -> tuple[pd.DataFrame, pd.Series]:
    """
    Return (X, y) DataFrame/Series dari df dengan kolom fitur yang diberikan.
    dropna=True: hapus baris yang mengandung NaN (dari lag/rolling di awal series).
    """
    df_clean = df.dropna(subset=feature_cols + [target_col]) if dropna else df
    X = df_clean[feature_cols]
    y = df_clean[target_col]
    return X, y
