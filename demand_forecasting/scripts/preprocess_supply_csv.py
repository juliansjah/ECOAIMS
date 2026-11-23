#!/usr/bin/env python3
"""
Preprocess CSV historis cuaca/supply (S_2006_2024.csv) menjadi canonical daily supply dataset.

Alur:
  1. Baca CSV dengan kolom yang diharapkan.
  2. Normalisasi nama kolom cuaca → canonical.
  3. Tangani missing value (-999) sebagai NaN.
  4. Agregasi harian (rata-rata, max, min, sum GHI).
  5. Hitung physical estimate PV & WT via supply_estimator.
  6. Tentukan day_status, valid_records, expected_records, coverage_ratio.
  7. Simpan canonical CSV dan manifest JSON.

Usage:
    python -m scripts.preprocess_supply_csv
    python -m scripts.preprocess_supply_csv --input S_2006_2024.csv --output-dir artifacts/supply
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

# Proyek root (back one level dari scripts/)
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))

from supply_estimator.config import SupplyPhysicalConfig
from supply_estimator.estimator import estimate_pv_daily, estimate_wt_daily

# Mapping kolom input → canonical
COLUMN_MAP = {
    "ALLSKY_SFC_SW_DWN": "ghi",
    "T2M": "temperature",
    "RH2M": "humidity",
    "WS10M": "wind_speed",
}

# Kolom tanggal
DATE_COLS = ["YEAR", "MO", "DY", "HR"]

# Kolom output harian yang diinginkan
DAILY_OUTPUT_COLUMNS = [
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
    "pv_physical_kWh_day",
    "wt_physical_kWh_day",
    "total_physical_supply_kWh_day",
    "day_status",
    "valid_records",
    "expected_records",
    "coverage_ratio",
]


def _parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Preprocess supply/weather CSV menjadi canonical daily dataset."
    )
    parser.add_argument(
        "--input",
        default="S_2006_2024.csv",
        help="Path ke CSV input (default: S_2006_2024.csv)",
    )
    parser.add_argument(
        "--output-dir",
        default="artifacts/supply",
        help="Direktori output untuk canonical CSV dan manifest (default: artifacts/supply)",
    )
    parser.add_argument(
        "--ghi-unit",
        default="kWh/m2",
        choices=["kWh/m2", "Wh/m2", "MJ/m2"],
        help="Satuan GHI pada input (default: kWh/m2). "
        "ALLSKY_SFC_SW_DWN dari NASA POWER umumnya kW·hr/m²/day jika rata-rata harian, "
        "atau kW·hr/m² untuk interval jam jika data per jam. "
        "Asumsi default: kWh/m² per jam (energi per jam).",
    )
    return parser.parse_args(argv)


def _build_date_column(df: pd.DataFrame) -> pd.Series:
    """Gabung YEAR/MO/DY/HR jadi datetime."""
    return pd.to_datetime(
        df["YEAR"].astype(str)
        + "-"
        + df["MO"].astype(str).str.zfill(2)
        + "-"
        + df["DY"].astype(str).str.zfill(2)
        + " "
        + df["HR"].astype(str).str.zfill(2)
        + ":00:00"
    )


def _read_and_normalize(input_path: str) -> pd.DataFrame:
    """Baca CSV dan normalisasi kolom cuaca."""
    if not os.path.isfile(input_path):
        raise FileNotFoundError(f"File tidak ditemukan: {input_path}")

    df = pd.read_csv(input_path)

    # Validasi kolom penting
    required = list(COLUMN_MAP.keys()) + DATE_COLS
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(
            f"Kolom berikut tidak ditemukan di CSV: {missing}. "
            f"Kolom yang tersedia: {list(df.columns)}"
        )

    # Konversi -999 dan -999.0 ke NaN (nilai missing NASA POWER)
    for col in COLUMN_MAP:
        df[col] = df[col].replace(-999.0, np.nan).replace(-999, np.nan)

    # Rename kolom cuaca
    df = df.rename(columns=COLUMN_MAP)

    # Buat datetime
    df["datetime"] = _build_date_column(df)
    df["date"] = df["datetime"].dt.date

    return df


def _normalize_ghi(df: pd.DataFrame, ghi_unit: str) -> pd.DataFrame:
    """Normalisasi GHI ke kWh/m² untuk kompatibilitas dengan supply_estimator.

    supply_estimator.estimate_pv_daily menerima ghi_daily_kWh_m2 dalam kWh/m².
    Data per jam dari NASA POWER: ALLSKY_SFC_SW_DWN adalah kW·hr/m² per jam.
    Jika diagregasi harian (sum), hasilnya kWh/m²/hari.
    """
    if ghi_unit == "Wh/m2":
        # Wh/m² → kWh/m²
        df["ghi"] = df["ghi"] / 1000.0
    elif ghi_unit == "MJ/m2":
        # MJ/m² → kWh/m² (1 kWh = 3.6 MJ)
        df["ghi"] = df["ghi"] / 3.6
    # kWh/m²: tidak perlu konversi
    return df


def _aggregate_daily(df: pd.DataFrame) -> pd.DataFrame:
    """Agregasi data per jam ke harian."""
    daily = df.groupby("date").agg(
        ghi_daily=("ghi", "sum"),
        ghi_mean=("ghi", "mean"),
        ghi_max=("ghi", "max"),
        temperature_mean=("temperature", "mean"),
        temperature_max=("temperature", "max"),
        temperature_min=("temperature", "min"),
        humidity_mean=("humidity", "mean"),
        wind_speed_mean=("wind_speed", "mean"),
        wind_speed_max=("wind_speed", "max"),
        valid_records=("ghi", "count"),
    ).reset_index()

    # expected_records = 24 (data per jam), atau bisa disesuaikan
    daily["expected_records"] = 24

    # coverage_ratio
    daily["coverage_ratio"] = (
        daily["valid_records"] / daily["expected_records"]
    ).clip(upper=1.0)

    # day_status
    conditions = [
        daily["coverage_ratio"] >= 0.75,
        daily["coverage_ratio"] >= 0.25,
    ]
    choices = ["complete_day", "partial_day"]
    daily["day_status"] = np.select(conditions, choices, default="no_data")

    return daily


def _compute_physical_estimates(daily: pd.DataFrame, config: SupplyPhysicalConfig) -> pd.DataFrame:
    """Hitung PV dan WT physical estimate untuk setiap hari."""
    pv_kwh = []
    wt_kwh = []

    for _, row in daily.iterrows():
        ghi = row["ghi_daily"] if row["ghi_daily"] > 0 else 0.0
        ws = row["wind_speed_mean"] if not pd.isna(row["wind_speed_mean"]) else 0.0

        try:
            pv = estimate_pv_daily(ghi, config)
        except (ValueError, Exception):
            pv = 0.0
        try:
            wt = estimate_wt_daily(ws, config)
        except (ValueError, Exception):
            wt = 0.0

        pv_kwh.append(pv)
        wt_kwh.append(wt)

    daily["pv_physical_kWh_day"] = pv_kwh
    daily["wt_physical_kWh_day"] = wt_kwh
    daily["total_physical_supply_kWh_day"] = [
        p + w for p, w in zip(pv_kwh, wt_kwh)
    ]

    return daily


def _build_manifest(
    input_path: str,
    df_hourly: pd.DataFrame,
    df_daily: pd.DataFrame,
    exec_time_s: float,
    ghi_unit: str,
    config: SupplyPhysicalConfig,
) -> dict:
    """Buat manifest JSON preprocessing."""
    missing_cols = {k: int(df_hourly[k].isna().sum()) for k in COLUMN_MAP.values()}

    # Duplikasi timestamp
    dup_count = int(df_hourly.duplicated(subset=["datetime"]).sum())

    return {
        "preprocessing_pipeline": "supply_csv_to_canonical_daily",
        "pipeline_version": "1.0",
        "input_path": os.path.abspath(input_path),
        "input_rows": len(df_hourly),
        "output_days": len(df_daily),
        "date_start": str(df_daily["date"].min()),
        "date_end": str(df_daily["date"].max()),
        "missing_values_per_column": missing_cols,
        "total_missing_values": int(sum(missing_cols.values())),
        "duplicate_timestamps": dup_count,
        "columns_used": list(COLUMN_MAP.keys()),
        "canonical_columns": list(COLUMN_MAP.values()),
        "ghi_unit_input": ghi_unit,
        "ghi_unit_note": (
            "ALLSKY_SFC_SW_DWN dari NASA POWER per jam adalah kW·hr/m²."
            " Nilai dianggap kWh/m² per jam. Total harian = kWh/m²/hari."
            " GHI 0 pada malam hari adalah normal."
        ),
        "pv_params": {
            "capacity_kwp": config.pv.capacity_kwp,
            "performance_ratio": config.pv.performance_ratio,
            "inverter_efficiency": config.pv.inverter_efficiency,
            "loss_factor": config.pv.loss_factor,
        },
        "wt_params": {
            "capacity_kw": config.wt.capacity_kw,
            "hub_height_m": config.wt.hub_height_m,
            "wind_reference_height_m": config.wt.wind_reference_height_m,
            "alpha": config.wt.alpha,
            "cut_in_speed": config.wt.cut_in_speed,
            "rated_speed": config.wt.rated_speed,
            "cut_out_speed": config.wt.cut_out_speed,
        },
        "day_status_thresholds": {
            "complete_day": "coverage_ratio >= 0.75",
            "partial_day": "0.25 <= coverage_ratio < 0.75",
            "no_data": "coverage_ratio < 0.25",
        },
        "execution_time_seconds": round(exec_time_s, 4),
        "execution_timestamp": datetime.now().isoformat(),
    }


def run_pipeline(
    input_path: str,
    output_dir: str = "artifacts/supply",
    ghi_unit: str = "kWh/m2",
) -> dict:
    """Jalankan pipeline preprocessing dari awal sampai akhir.

    Returns:
        dict dengan path output dan manifest.
    """
    t0 = time.time()
    config = SupplyPhysicalConfig()

    # 1. Baca & normalisasi
    df = _read_and_normalize(input_path)
    df = _normalize_ghi(df, ghi_unit)

    # 2. Simpan hourly stats sebelum agregasi
    df_hourly = df.copy()

    # 3. Agregasi harian
    daily = _aggregate_daily(df)

    # 4. Physical estimates
    daily = _compute_physical_estimates(daily, config)

    # 5. Urutkan berdasarkan date
    daily = daily.sort_values("date").reset_index(drop=True)

    # 6. Pilih & urutkan kolom output
    daily = daily[DAILY_OUTPUT_COLUMNS]

    # 7. Simpan output
    os.makedirs(output_dir, exist_ok=True)
    csv_path = os.path.join(output_dir, "canonical_supply_daily.csv")
    daily.to_csv(csv_path, index=False)

    # 8. Manifest
    exec_time_s = time.time() - t0
    manifest = _build_manifest(
        input_path, df_hourly, daily, exec_time_s, ghi_unit, config
    )
    manifest_path = os.path.join(output_dir, "supply_data_manifest.json")
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2)

    print(f"[OK] Canonical daily CSV:  {csv_path}")
    print(f"[OK] Manifest JSON:        {manifest_path}")
    print(f"[OK] Daily rows:           {len(daily)}")
    print(f"[OK] Execution time:       {exec_time_s:.2f}s")

    return {
        "csv_path": csv_path,
        "manifest_path": manifest_path,
        "daily_rows": len(daily),
        "manifest": manifest,
    }


def main(argv=None) -> None:
    args = _parse_args(argv)
    try:
        run_pipeline(
            input_path=args.input,
            output_dir=args.output_dir,
            ghi_unit=args.ghi_unit,
        )
    except FileNotFoundError as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        sys.exit(1)
    except ValueError as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()