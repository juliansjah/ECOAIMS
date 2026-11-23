"""
Loader CSV untuk Forecasting Supply (PV & WT)
===============================================

Modul ini menyediakan fungsi untuk:
   1. load_supply_weather_csv()    — baca S_2006_2024.csv, normalisasi kolom, bentuk canonical hourly
   2. to_daily_weather()           — agregasi harian dari data canonical
   3. validate_daily_weather()     — validasi dan report data harian

Keputusan desain:
   - Loader mandiri (tidak reuse DataIngestor dari ingestion/loader.py).
     Alasan: menghindari coupling dengan pipeline demand existing, menjaga isolasi
     modul supply_forecasting tetap aman tanpa risiko merusak behavior lama.
   - Timestamp dibentuk langsung dari kolom YEAR/MO/DY/HR via pd.to_datetime().
   - Semua output canonical menggunakan nama kolom bahasa Inggris (ghi, temperature, dll).

SATUAN GHI (PENTING — BACA SEBELUM MENGGUNAKAN DATA HARIAN)
--------------------------------------------------------------
Kolom ``ghi`` pada canonical output adalah **W/m²** (hourly average irradiance),
sesuai standar NASA POWER ALLSKY_SFC_SW_DWN.

Agregasi ``ghi_daily = sum(ghi)`` menghasilkan **Wh/m²/hari** (total energi surya
per meter persegi per hari), BUKAN kWh/m²/hari.

Hubungan:
    ghi_daily (Wh/m²/hari) = ghi_daily_kWh_m2 (kWh/m²/hari) × 1000

Contoh:
    GHI rata-rata 500 W/m² selama 10 jam → ghi_daily = 5000 Wh/m²/hari
    → setara dengan 5.0 kWh/m²/hari

Rumus PV physical estimate **WAJIB** menggunakan ``ghi_daily_kWh_m2``
(= ghi_daily / 1000.0), bukan ``ghi_daily`` langsung.

Kolom output:
    - ``ghi_daily``          = Wh/m²/hari  (dari sum GHI hourly, dipertahankan untuk kompatibilitas)
    - ``ghi_daily_Wh_m2``    = alias untuk ghi_daily (Wh/m²/hari)
    - ``ghi_daily_kWh_m2``   = ghi_daily / 1000.0 (kWh/m²/hari, untuk rumus PV)

TIMESTAMP
---------
Data NASA POWER dalam UTC. Timestamp saat ini bersifat **naive** (tidak di-localize).
Jika sistem nantinya menggunakan waktu lokal Indonesia (WIB/UTC+7),
konversi timezone perlu dipertimbangkan sebelum training final.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pandas as pd

from supply_forecasting.config import SupplyConfig, DEFAULT_CONFIG

logger = logging.getLogger(__name__)

# -- Kolom canonical yang dijamin ada di output --------------------------
CANONICAL_COLS = [
    "timestamp",
    "source",
    "station_id",
    "ghi",
    "temperature",
    "humidity",
    "wind_speed",
]

DAILY_COLS = [
    "date",
    "ghi_daily",
    "ghi_mean",
    "ghi_max",
    "temperature_mean",
    "temperature_max",
    "temperature_min",
    "humidity_mean",
    "wind_speed_mean",
    "wind_speed_max",
    "wind_speed_min",
]


# ========================================================================
# 1. Loader utama
# ========================================================================
def load_supply_weather_csv(
    path: str | Path | None = None,
    config: SupplyConfig | None = None,
) -> pd.DataFrame:
    """Baca file CSV sumber daya cuaca historis dan kembalikan canonical hourly.

    Parameters
    ----------
    path : str | Path, optional
        Path ke file CSV. Default dari ``config.data_path``.
    config : SupplyConfig, optional
        Objek konfigurasi. Default ``DEFAULT_CONFIG``.

    Returns
    -------
    pd.DataFrame
        DataFrame canonical dengan kolom:
        ``timestamp``, ``source``, ``station_id``,
        ``ghi``, ``temperature``, ``humidity``, ``wind_speed``.

    Raises
    ------
    FileNotFoundError
        Jika file CSV tidak ditemukan.
    ValueError
        Jika kolom wajib tidak ada di CSV.
    """
    cfg = config or DEFAULT_CONFIG
    csv_path = Path(path or cfg.data_path)

    if not csv_path.exists():
        raise FileNotFoundError(f"Supply CSV tidak ditemukan: {csv_path.resolve()}")

    # -- 1. Baca CSV ------------------------------------------------------
    raw = pd.read_csv(csv_path)
    logger.info("Loaded %d rows from %s", len(raw), csv_path)

    # -- 2. Validasi kolom wajib ------------------------------------------
    required_cols = [
        cfg.year_col,
        cfg.month_col,
        cfg.day_col,
        cfg.ghi_col,
        cfg.temp_col,
        cfg.humidity_col,
        cfg.wind_col,
    ]
    missing = [c for c in required_cols if c not in raw.columns]
    if missing:
        raise ValueError(f"Kolom wajib tidak ditemukan di CSV: {missing}")

    # -- 3. Bentuk timestamp ---------------------------------------------
    #    HR bersifat opsional -- jika ada, gunakan 0..23; jika tidak, default 0.
    has_hour = cfg.hour_col in raw.columns
    ts_df = raw[[cfg.year_col, cfg.month_col, cfg.day_col]].copy()
    ts_df.columns = ["year", "month", "day"]
    if has_hour:
        ts_df["hour"] = raw[cfg.hour_col].astype(int).clip(0, 23)
    else:
        ts_df["hour"] = 0
        logger.info("Kolom jam (%s) tidak ditemukan -- default jam=0", cfg.hour_col)

    timestamp = pd.to_datetime(ts_df, errors="coerce")
    # Data NASA POWER dalam UTC -- biarkan naive (tidak di-localize)
    # untuk kompatibilitas maksimal.

    # -- 4. Rename kolom cuaca ke canonical -------------------------------
    df = pd.DataFrame({"timestamp": timestamp})
    df["source"] = "CSV"
    df["station_id"] = "HISTORICAL_CSV"

    col_map = {
        cfg.ghi_col: "ghi",
        cfg.temp_col: "temperature",
        cfg.humidity_col: "humidity",
        cfg.wind_col: "wind_speed",
    }
    for src_col, dst_col in col_map.items():
        df[dst_col] = pd.to_numeric(raw[src_col], errors="coerce")

    # -- 5. Drop baris invalid --------------------------------------------
    before = len(df)
    df = df.dropna(subset=["timestamp"]).reset_index(drop=True)
    after_ts = len(df)
    if before != after_ts:
        logger.warning("Dropped %d rows with invalid timestamp", before - after_ts)

    # Drop baris di mana SEMUA kolom cuaca utama NaN
    weather_cols = ["ghi", "temperature", "humidity", "wind_speed"]
    df = df.dropna(subset=weather_cols, how="all").reset_index(drop=True)
    after_all = len(df)
    if after_all != after_ts:
        logger.info(
            "Dropped %d rows where all weather cols were NaN",
            after_ts - after_all,
        )

    logger.info(
        "Canonical output: %d rows, timestamp range [%s -- %s]",
        len(df),
        df["timestamp"].min(),
        df["timestamp"].max(),
    )
    return df


# ========================================================================
# 2. Agregasi harian
# ========================================================================
def to_daily_weather(df: pd.DataFrame) -> pd.DataFrame:
    """Agregasi data canonical hourly ke level harian.

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame canonical (output ``load_supply_weather_csv``).
        Wajib memiliki kolom ``timestamp`` dan minimal satu kolom cuaca.

    Returns
    -------
    pd.DataFrame
        DataFrame harian dengan kolom sesuai ``DAILY_COLS``.
        Dijamin unik per ``date`` dan terurut ascending.
    """
    if df.empty:
        return pd.DataFrame(columns=DAILY_COLS)

    daily = df.copy()
    daily["date"] = daily["timestamp"].dt.date
    daily["date"] = pd.to_datetime(daily["date"])

    agg = (
        daily.groupby("date", as_index=False)
        .agg(
            ghi_daily=("ghi", "sum"),
            ghi_mean=("ghi", "mean"),
            ghi_max=("ghi", "max"),
            temperature_mean=("temperature", "mean"),
            temperature_max=("temperature", "max"),
            temperature_min=("temperature", "min"),
            humidity_mean=("humidity", "mean"),
            wind_speed_mean=("wind_speed", "mean"),
            wind_speed_max=("wind_speed", "max"),
            wind_speed_min=("wind_speed", "min"),
        )
    )

    # ── Tambah kolom GHI eksplisit untuk klarifikasi satuan ──────────────
    #   ghi_daily         = Wh/m²/hari   (dari sum GHI hourly)
    #   ghi_daily_Wh_m2   = alias eksplisit (sama dengan ghi_daily)
    #   ghi_daily_kWh_m2  = konversi ke kWh/m²/hari (÷ 1000)
    agg["ghi_daily_Wh_m2"] = agg["ghi_daily"].values
    agg["ghi_daily_kWh_m2"] = agg["ghi_daily"] / 1000.0

    # Urutkan dan reset index
    agg = agg.sort_values("date").reset_index(drop=True)

    # Jamin tidak ada duplikasi date
    if agg["date"].duplicated().any():
        logger.warning("Duplicate dates detected -- removing duplicates")
        agg = agg.drop_duplicates(subset=["date"]).reset_index(drop=True)

    logger.info(
        "Daily aggregation: %d days, range [%s -- %s]",
        len(agg),
        agg["date"].min().date(),
        agg["date"].max().date(),
    )
    return agg


# ========================================================================
# 3. Validasi data harian
# ========================================================================
def validate_daily_weather(df: pd.DataFrame) -> dict[str, Any]:
    """Validasi dan buat report sederhana untuk DataFrame harian.

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame harian (output ``to_daily_weather``).

    Returns
    -------
    dict
        Report dengan keys:
        - ``rows`` -- jumlah baris
        - ``start_date`` -- string tanggal pertama (YYYY-MM-DD)
        - ``end_date`` -- string tanggal terakhir (YYYY-MM-DD)
        - ``missing_values`` -- dict {kolom: jumlah NaN}
        - ``duplicate_dates`` -- jumlah tanggal duplikat
    """
    if df.empty:
        return {
            "rows": 0,
            "start_date": None,
            "end_date": None,
            "missing_values": {},
            "duplicate_dates": 0,
        }

    missing = {col: int(df[col].isna().sum()) for col in df.columns if col != "date"}
    missing = {k: v for k, v in missing.items() if v > 0}

    report = {
        "rows": len(df),
        "start_date": str(df["date"].min().date()),
        "end_date": str(df["date"].max().date()),
        "missing_values": missing,
        "duplicate_dates": int(df["date"].duplicated().sum()),
    }

    logger.info("Daily weather validation: %s", report)
    return report