"""
Feature Engineering untuk Forecasting Supply (PV & WT)
=======================================================

Modul ini menyediakan fungsi untuk membangun fitur dasar bagi model
forecasting supply dari data cuaca harian dan physical estimate.

Fitur terbagi dalam tiga kelompok:
  1. Calendar features (siklus tahunan dan bulanan via encoding sinusoidal)
  2. Weather rolling features (moving average histori cuaca)
  3. Derived physical features (wind speed hub height cubed)

PENCEGAHAN DATA LEAKAGE
-----------------------
  - Tidak menggunakan lag target aktual
  - Tidak menggunakan future information
  - Rolling window hanya menggunakan data histori (sebelum tanggal target)
  - Semua fitur dihitung kronologis berdasarkan kolom ``date``
  - Tidak menggunakan kolom dari loader/physics yang mengandung informasi
    agregat masa depan
"""

from __future__ import annotations

import logging
from typing import Any

import numpy as np
import pandas as pd

from supply_forecasting.config import SupplyConfig, DEFAULT_CONFIG

logger = logging.getLogger(__name__)

# ── Daftar rolling windows (hari) ───────────────────────────────────────
ROLLING_WINDOWS = [3, 7, 30]

# ── Kolom cuaca yang akan di-rolling ────────────────────────────────────
WEATHER_ROLL_COLS = [
    "ghi_daily",
    "wind_speed_mean",
    "temperature_mean",
    "humidity_mean",
    "pv_physical_kWh_day",
    "wt_physical_kWh_day",
]


# ═══════════════════════════════════════════════════════════════════════
# 1. Calendar features (sinusoidal encoding)
# ═══════════════════════════════════════════════════════════════════════
def add_calendar_features(df: pd.DataFrame) -> pd.DataFrame:
    """Tambahkan fitur kalender sinusoidal dari kolom ``date``.

    Parameters
    ----------
    df : pd.DataFrame
        Data harian. Wajib memiliki kolom ``date`` (datetime).

    Returns
    -------
    pd.DataFrame
        Salinan ``df`` dengan kolom tambahan:
        - ``day_of_year`` (1–366)
        - ``month`` (1–12)
        - ``day_of_year_sin``, ``day_of_year_cos`` (sinusoidal year cycle)
        - ``month_sin``, ``month_cos`` (sinusoidal month cycle)

    Notes
    -----
    Encoding sinusoidal memungkinkan model memahami siklus musiman tanpa
    memberikan diskontinuitas pada batas tahun/bulan (misal Dec → Jan).
    """
    if df.empty:
        logger.warning("Empty DataFrame passed to add_calendar_features")
        return df.copy()

    if "date" not in df.columns:
        raise ValueError("Kolom 'date' tidak ditemukan — tidak bisa menambah calendar features")

    result = df.copy()

    # Pastikan date adalah datetime
    dt = pd.to_datetime(result["date"], errors="coerce")
    if dt.isna().all():
        raise ValueError("Semua nilai 'date' tidak valid")

    day_of_year = dt.dt.dayofyear.astype(int)  # 1–366
    month = dt.dt.month.astype(int)  # 1–12

    result["day_of_year"] = day_of_year
    result["month"] = month

    # Day-of-year: period = 366 (tahun kabisat)
    result["day_of_year_sin"] = np.sin(2 * np.pi * day_of_year / 366.0)
    result["day_of_year_cos"] = np.cos(2 * np.pi * day_of_year / 366.0)

    # Month: period = 12
    result["month_sin"] = np.sin(2 * np.pi * month / 12.0)
    result["month_cos"] = np.cos(2 * np.pi * month / 12.0)

    logger.info(
        "Calendar features added: day_of_year, month, sin/cos encoding"
    )
    return result


# ═══════════════════════════════════════════════════════════════════════
# 2. Weather rolling features (moving average)
# ═══════════════════════════════════════════════════════════════════════
def add_weather_rolling_features(
    df: pd.DataFrame, windows: list[int] | None = None
) -> pd.DataFrame:
    """Tambahkan fitur rolling average untuk kolom cuaca dan physical estimate.

    Rolling dihitung secara kronologis berdasarkan kolom ``date``.
    Baris pertama dalam window akan menggunakan min_periods=1 sehingga
    tetap menghasilkan nilai (walaupun kurang akurat).

    Parameters
    ----------
    df : pd.DataFrame
        Data harian. Wajib memiliki kolom ``date`` dan minimal satu kolom
        dari ``WEATHER_ROLL_COLS``.
    windows : list[int], optional
        Daftar window size dalam hari. Default ``[3, 7, 30]``.

    Returns
    -------
    pd.DataFrame
        Salinan ``df`` dengan kolom tambahan:
        ``{col}_rolling_{w}d`` untuk setiap (col, window).

    Notes
    -----
    Rolling window bersifat **lookback-only** (center=False) sehingga
    tidak mengandung informasi masa depan (no data leakage).
    """
    if df.empty:
        logger.warning("Empty DataFrame passed to add_weather_rolling_features")
        return df.copy()

    _windows = windows or ROLLING_WINDOWS
    result = df.copy()

    # Urutkan berdasarkan date — kritis untuk rolling yang benar
    if "date" in result.columns:
        result = result.sort_values("date").reset_index(drop=True)
    else:
        logger.warning("Kolom 'date' tidak ditemukan — rolling mungkin tidak kronologis")

    # Identifikasi kolom mana dari WEATHER_ROLL_COLS yang tersedia
    available = [c for c in WEATHER_ROLL_COLS if c in result.columns]
    missing = [c for c in WEATHER_ROLL_COLS if c not in result.columns]
    if missing:
        logger.info("Kolom rolling tidak tersedia (akan dilewati): %s", missing)

    if not available:
        logger.warning(
            "Tidak ada kolom cuaca yang tersedia untuk rolling features: %s",
            WEATHER_ROLL_COLS,
        )
        return result

    for col in available:
        for w in _windows:
            col_name = f"{col}_rolling_{w}d"
            result[col_name] = (
                result[col]
                .rolling(window=w, min_periods=1, center=False)
                .mean()
            )

    logger.info(
        "Weather rolling features added: %d cols × %d windows = %d features",
        len(available),
        len(_windows),
        len(available) * len(_windows),
    )
    return result


# ═══════════════════════════════════════════════════════════════════════
# 3. Derived physical features
# ═══════════════════════════════════════════════════════════════════════
def add_wind_cubed_feature(
    df: pd.DataFrame, config: SupplyConfig | None = None
) -> pd.DataFrame:
    """Tambahkan fitur ``wind_speed_hub_mean_cubed``.

    Kolom ``wind_speed_hub_mean`` dihitung dari ``wind_speed_mean``
    jika belum tersedia di DataFrame, menggunakan koreksi wind shear
    dari ``physics.wind_speed_to_hub_height``.

    Parameters
    ----------
    df : pd.DataFrame
        Data harian. Wajib memiliki kolom ``wind_speed_mean``.
    config : SupplyConfig, optional
        Parameter wind shear (hub_height, ref_height, alpha).

    Returns
    -------
    pd.DataFrame
        Salinan ``df`` dengan kolom tambahan ``wind_speed_hub_mean_cubed``.

    Notes
    -----
    v_hub³ diperlukan karena daya angin teoritis proporsional terhadap
    v³ (Betz limit). Fitur ini memberikan sinyal non-linear langsung
    kepada model sehingga model tidak perlu mempelajari hubungan kubik
    dari data linear.
    """
    if df.empty:
        logger.warning("Empty DataFrame passed to add_wind_cubed_feature")
        return df.copy()

    result = df.copy()
    cfg = config or DEFAULT_CONFIG

    # Coba import wind_speed_to_hub_height dari physics
    # (lazy import untuk menghindari circular dependency)
    try:
        from supply_forecasting.physics import wind_speed_to_hub_height
    except ImportError as exc:
        raise ImportError(
            "Gagal import wind_speed_to_hub_height dari physics.py. "
            "Pastikan supply_forecasting/physics.py ada dan dapat diimpor."
        ) from exc

    # Gunakan wind_speed_hub_mean jika sudah ada, atau hitung dari wind_speed_mean
    if "wind_speed_hub_mean" in result.columns:
        v_hub = pd.to_numeric(result["wind_speed_hub_mean"], errors="coerce").fillna(0.0)
    elif "wind_speed_mean" in result.columns:
        ws = pd.to_numeric(result["wind_speed_mean"], errors="coerce").fillna(0.0)
        v_hub = wind_speed_to_hub_height(ws.to_numpy(), cfg)
        logger.info("wind_speed_hub_mean dihitung dari wind_speed_mean (tidak tersedia di input)")
    else:
        logger.warning(
            "Kolom 'wind_speed_mean' dan 'wind_speed_hub_mean' tidak tersedia — "
            "wind_speed_hub_mean_cubed diisi 0.0"
        )
        result["wind_speed_hub_mean_cubed"] = 0.0
        return result

    result["wind_speed_hub_mean_cubed"] = v_hub ** 3

    logger.info("Wind cubed feature added: wind_speed_hub_mean_cubed")
    return result


# ═══════════════════════════════════════════════════════════════════════
# 4. Build feature table (pipeline utama)
# ═══════════════════════════════════════════════════════════════════════
def build_feature_table(
    df: pd.DataFrame,
    config: SupplyConfig | None = None,
    rolling_windows: list[int] | None = None,
) -> pd.DataFrame:
    """Pipeline feature engineering lengkap untuk Forecasting Supply.

    Memanggil semua fungsi feature engineering secara berurutan:
        1. add_calendar_features
        2. add_weather_rolling_features
        3. add_wind_cubed_feature

    Parameters
    ----------
    df : pd.DataFrame
        Data harian dengan kolom dari loader + physics.
    config : SupplyConfig, optional
        Konfigurasi supply.
    rolling_windows : list[int], optional
        Window size untuk rolling features.

    Returns
    -------
    pd.DataFrame
        DataFrame dengan semua fitur tambahan, terurut berdasarkan ``date``.
    """
    if df.empty:
        logger.warning("Empty DataFrame passed to build_feature_table")
        return df.copy()

    cfg = config or DEFAULT_CONFIG
    result = df.copy()

    logger.info("Building feature table: %d rows, %d cols", len(result), len(result.columns))

    # 1. Calendar
    result = add_calendar_features(result)

    # 2. Rolling
    result = add_weather_rolling_features(result, windows=rolling_windows)

    # 3. Wind cubed
    result = add_wind_cubed_feature(result, cfg)

    # Urutkan final berdasarkan date
    if "date" in result.columns:
        result = result.sort_values("date").reset_index(drop=True)

    logger.info(
        "Feature table built: %d rows, %d cols",
        len(result),
        len(result.columns),
    )
    return result


# ═══════════════════════════════════════════════════════════════════════
# 5. Get feature columns
# ═══════════════════════════════════════════════════════════════════════
def get_feature_columns(df: pd.DataFrame) -> list[str]:
    """Ambil daftar kolom numerik yang aman digunakan sebagai fitur model.

    Rules:
      - Hanya kolom numerik (int / float)
      - Tidak termasuk ``date``, ``source``, ``station_id``, atau kolom non-numerik lain
      - Tidak termasuk kolom yang namanya mengandung kata ``target`` atau ``actual``
        (sebagai proteksi jika suatu saat ditambahkan)
      - Tidak termasuk ``timestamp`` (kolom datetime)

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame yang sudah melalui ``build_feature_table``.

    Returns
    -------
    list[str]
        Daftar nama kolom fitur yang siap digunakan untuk training/prediksi.
    """
    exclude_keywords = [
        "date",
        "timestamp",
        "source",
        "station_id",
        "target",
        "actual",
    ]

    feature_cols: list[str] = []
    for col in df.columns:
        # Skip kolom non-numerik
        if not np.issubdtype(df[col].dtype, np.number):
            continue

        # Skip berdasarkan keyword
        col_lower = col.lower()
        if any(kw in col_lower for kw in exclude_keywords):
            continue

        feature_cols.append(col)

    logger.info("Feature columns extracted: %d columns", len(feature_cols))
    return feature_cols