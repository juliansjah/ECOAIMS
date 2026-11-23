"""
Preprocessing Script untuk Forecasting Supply (PV & WT)
========================================================

Pipeline end-to-end:
  1. Load S_2006_2024.csv  →  canonical hourly
  2. Agregasi harian        →  daily weather
  3. Validasi data harian
  4. Physical estimate PV   →  pv_physical_kWh_day
  5. Physical estimate WT   →  wt_physical_kWh_day
  6. Total physical supply  →  total_physical_supply_kWh_day
  7. Feature engineering    →  calendar, rolling, wind_cubed
  8. Validasi final
  9. Simpan artifact CSV + manifest JSON

Penggunaan:
    python -m supply_forecasting.run_preprocessing

Artifact output (di supply_forecasting/artifacts/):
    - canonical_supply_daily.csv
    - canonical_supply_daily.parquet (jika pyarrow tersedia)
    - supply_data_manifest.json
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from supply_forecasting.config import DEFAULT_CONFIG, SupplyConfig
from supply_forecasting.loader import load_supply_weather_csv, to_daily_weather
from supply_forecasting.physics import (
    add_pv_physical_estimate,
    add_total_physical_supply,
    add_wt_physical_estimate,
)
from supply_forecasting.features import build_feature_table

logger = logging.getLogger("supply_forecasting.run_preprocessing")

# ── Logging konfigurasi ────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)


# ═══════════════════════════════════════════════════════════════════════
# 1. Validasi final — constrain pada output canonical
# ═══════════════════════════════════════════════════════════════════════
def validate_final_output(df: pd.DataFrame) -> list[str]:
    """Validasi constraint akhir pada DataFrame canonical.

    Returns
    -------
    list[str]
        Daftar pesan error (kosong jika semua valid).
    """
    errors: list[str] = []

    # Cek kolom wajib
    required_physical = [
        "pv_physical_kWh_day",
        "wt_physical_kWh_day",
        "total_physical_supply_kWh_day",
    ]
    for col in required_physical:
        if col not in df.columns:
            errors.append(f"Kolom wajib '{col}' tidak ditemukan di output")

    if not errors:
        # 2. Tidak boleh negatif
        for col in required_physical:
            neg = (df[col] < 0).sum()
            if neg > 0:
                errors.append(f"{col}: {neg} baris bernilai negatif")

        # 3. total = pv + wt (toleransi floating-point 1e-6)
        diff = (
            df["pv_physical_kWh_day"].fillna(0.0)
            + df["wt_physical_kWh_day"].fillna(0.0)
            - df["total_physical_supply_kWh_day"]
        ).abs()
        mis_match = (diff > 1e-6).sum()
        if mis_match > 0:
            errors.append(
                f"total_physical_supply_kWh_day ≠ pv + wt untuk {mis_match} baris"
            )

    # 4. Tidak boleh ada tanggal duplikat
    if "date" in df.columns:
        dup = df["date"].duplicated().sum()
        if dup > 0:
            errors.append(f"Ditemukan {dup} tanggal duplikat")

    # 5. Date harus urut naik secara kronologis
    if "date" in df.columns and len(df) > 1:
        if not df["date"].is_monotonic_increasing:
            errors.append("date tidak urut ascending secara kronologis")

    return errors


# ═══════════════════════════════════════════════════════════════════════
# 2. Bangun manifest JSON
# ═══════════════════════════════════════════════════════════════════════
def build_manifest(
    raw_rows: int,
    daily_rows: int,
    start_date: str,
    end_date: str,
    missing_values: dict[str, int],
    duplicate_dates: int,
    final_df: pd.DataFrame,
    validation_errors: list[str],
    config: SupplyConfig,
) -> dict[str, Any]:
    """Bangun dict manifest untuk disimpan sebagai JSON."""
    # ── Helper untuk ekstrak statistik ─────────────────────────────────
    def _stats(col: str) -> dict[str, float | None]:
        if col not in final_df.columns:
            return {"min": None, "max": None, "mean": None}
        return {
            "min": float(final_df[col].min()),
            "max": float(final_df[col].max()),
            "mean": float(final_df[col].mean()),
        }

    return {
        "pipeline": "supply_forecasting.run_preprocessing",
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "config": {
            "data_path": config.data_path,
            "output_dir": config.output_dir,
            "pv_capacity_kwp": config.pv_capacity_kwp,
            "performance_ratio": config.performance_ratio,
            "inverter_efficiency": config.inverter_efficiency,
            "loss_factor": config.loss_factor,
            "wt_capacity_kw": config.wt_capacity_kw,
            "hub_height_m": config.hub_height_m,
            "alpha": config.alpha,
            "cut_in_speed": config.cut_in_speed,
            "rated_speed": config.rated_speed,
            "cut_out_speed": config.cut_out_speed,
        },
        "validation": {
            "raw_rows": raw_rows,
            "daily_rows": daily_rows,
            "start_date": start_date,
            "end_date": end_date,
            "missing_values": missing_values,
            "duplicate_dates": duplicate_dates,
            "errors": validation_errors,
            "passed": len(validation_errors) == 0,
        },
        "physical_estimate_note": (
            "pv_physical_kWh_day dan wt_physical_kWh_day adalah PHYSICAL ESTIMATE, "
            "BUKAN actual production. Nilai ini dihitung dari data cuaca historis "
            "(GHI, wind speed) dan parameter fisik sistem (kapasitas PV/WT, efisiensi "
            "inverter, wind shear, dll). Tidak memperhitungkan downtime, maintenance, "
            "partial shading, degradation, atau curtaiLMENT."
        ),
        "ghi_assumption": {
            "ghi_daily_unit": "Wh/m²/hari",
            "ghi_daily_kWh_m2_unit": "kWh/m²/hari",
            "note": (
                "ghi_daily = sum(GHI hourly W/m²) → Wh/m²/hari. "
                "ghi_daily_kWh_m2 = ghi_daily / 1000.0 → kWh/m²/hari. "
                "Rumus PV menggunakan ghi_daily_kWh_m2."
            ),
        },
        "ghi_daily": _stats("ghi_daily"),
        "ghi_daily_kWh_m2": _stats("ghi_daily_kWh_m2"),
        "pv_physical": _stats("pv_physical_kWh_day"),
        "wt_physical": _stats("wt_physical_kWh_day"),
        "total_physical": _stats("total_physical_supply_kWh_day"),
        "pv_formula_note": (
            "pv_physical_kWh_day = ghi_daily_kWh_m2 × pv_capacity_kwp "
            "× performance_ratio × inverter_efficiency × loss_factor. "
            "Koreksi Langkah 1H: ghi_daily dibagi 1000 (Wh/m² → kWh/m²)."
        ),
        "output_columns": list(final_df.columns),
    }


# ═══════════════════════════════════════════════════════════════════════
# 3. Main pipeline
# ═══════════════════════════════════════════════════════════════════════
def run_pipeline(config: SupplyConfig | None = None) -> dict[str, Any]:
    """Jalankan preprocessing pipeline end-to-end.

    Parameters
    ----------
    config : SupplyConfig, optional
        Konfigurasi. Default ``DEFAULT_CONFIG``.

    Returns
    -------
    dict
        Ringkasan hasil pipeline.
    """
    cfg = config or DEFAULT_CONFIG
    output_dir = cfg.output_path
    output_dir.mkdir(parents=True, exist_ok=True)

    result: dict[str, Any] = {
        "status": "unknown",
        "raw_rows": 0,
        "daily_rows": 0,
        "start_date": None,
        "end_date": None,
        "missing_values": {},
        "duplicate_dates": 0,
        "validation_errors": [],
        "artifacts": [],
    }

    logger.info("=" * 60)
    logger.info("SUPPLY FORECASTING — PREPROCESSING PIPELINE")
    logger.info("=" * 60)

    # ── Step 1: Load CSV ──────────────────────────────────────────────
    logger.info("[1/8] Loading CSV: %s", cfg.data_path)
    try:
        hourly = load_supply_weather_csv(path=cfg.data_path, config=cfg)
    except FileNotFoundError as exc:
        logger.error("❌ FILE TIDAK DITEMUKAN: %s", exc)
        result["status"] = "failed"
        result["error"] = str(exc)
        return result
    except ValueError as exc:
        logger.error("❌ VALIDASI CSV GAGAL: %s", exc)
        result["status"] = "failed"
        result["error"] = str(exc)
        return result

    raw_rows = len(hourly)
    result["raw_rows"] = raw_rows
    logger.info("   → Loaded %d hourly rows", raw_rows)

    # ── Step 2: Agregasi harian ──────────────────────────────────────
    logger.info("[2/8] Aggregating to daily data")
    daily = to_daily_weather(hourly)
    daily_rows = len(daily)
    result["daily_rows"] = daily_rows
    logger.info("   → %d daily rows", daily_rows)

    if daily.empty:
        logger.error("❌ Data harian kosong setelah agregasi — hentikan pipeline")
        result["status"] = "failed"
        result["error"] = "Empty daily DataFrame after aggregation"
        return result

    # ── Step 3: Validasi data harian ─────────────────────────────────
    logger.info("[3/8] Validating daily data")
    from supply_forecasting.loader import validate_daily_weather
    daily_report = validate_daily_weather(daily)
    result["start_date"] = daily_report["start_date"]
    result["end_date"] = daily_report["end_date"]
    result["missing_values"] = daily_report["missing_values"]
    result["duplicate_dates"] = daily_report["duplicate_dates"]
    logger.info("   → Range: [%s — %s]", daily_report["start_date"], daily_report["end_date"])
    if daily_report["missing_values"]:
        logger.warning("   → Missing values: %s", daily_report["missing_values"])

    # ── Step 4: Physical estimate PV ─────────────────────────────────
    logger.info("[4/8] Adding PV physical estimate")
    daily = add_pv_physical_estimate(daily, cfg)
    logger.info(
        "   → pv_physical_kWh_day: min=%.2f, max=%.2f, mean=%.2f",
        daily["pv_physical_kWh_day"].min(),
        daily["pv_physical_kWh_day"].max(),
        daily["pv_physical_kWh_day"].mean(),
    )

    # ── Step 5: Physical estimate WT ─────────────────────────────────
    logger.info("[5/8] Adding WT physical estimate")
    daily = add_wt_physical_estimate(daily, cfg)
    logger.info(
        "   → wt_physical_kWh_day: min=%.2f, max=%.2f, mean=%.2f",
        daily["wt_physical_kWh_day"].min(),
        daily["wt_physical_kWh_day"].max(),
        daily["wt_physical_kWh_day"].mean(),
    )

    # ── Step 6: Total physical supply ─────────────────────────────────
    logger.info("[6/8] Adding total physical supply")
    daily = add_total_physical_supply(daily)
    logger.info(
        "   → total_physical_supply_kWh_day: min=%.2f, max=%.2f, mean=%.2f",
        daily["total_physical_supply_kWh_day"].min(),
        daily["total_physical_supply_kWh_day"].max(),
        daily["total_physical_supply_kWh_day"].mean(),
    )

    # ── Step 7: Feature engineering ──────────────────────────────────
    logger.info("[7/8] Adding feature engineering")
    final = build_feature_table(daily, cfg)
    n_features = len(final.columns)
    logger.info("   → Feature table: %d rows, %d columns", len(final), n_features)

    # ── Step 8: Validasi final & simpan artifact ────────────────────
    logger.info("[8/8] Final validation and saving artifacts")

    # Validasi final
    validation_errors = validate_final_output(final)
    result["validation_errors"] = validation_errors
    if validation_errors:
        logger.error("❌ VALIDASI FINAL GAGAL:")
        for err in validation_errors:
            logger.error("   - %s", err)
        result["status"] = "failed"
    else:
        logger.info("   ✅ Semua validasi lulus")
        result["status"] = "success"

    # Simpan CSV
    csv_path = output_dir / "canonical_supply_daily.csv"
    final.to_csv(csv_path, index=False)
    result["artifacts"].append(str(csv_path))
    logger.info("   → CSV saved: %s", csv_path)

    # Simpan Parquet (jika pyarrow tersedia)
    try:
        parquet_path = output_dir / "canonical_supply_daily.parquet"
        final.to_parquet(parquet_path, index=False)
        result["artifacts"].append(str(parquet_path))
        logger.info("   → Parquet saved: %s", parquet_path)
    except Exception:
        logger.info("   → Parquet not saved (pyarrow may not be available)")

    # Simpan manifest JSON
    manifest = build_manifest(
        raw_rows=raw_rows,
        daily_rows=daily_rows,
        start_date=result["start_date"],
        end_date=result["end_date"],
        missing_values=result["missing_values"],
        duplicate_dates=result["duplicate_dates"],
        final_df=final,
        validation_errors=validation_errors,
        config=cfg,
    )
    manifest_path = output_dir / "supply_data_manifest.json"
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2, default=str)
    result["artifacts"].append(str(manifest_path))
    logger.info("   → Manifest saved: %s", manifest_path)

    logger.info("=" * 60)
    logger.info("✅ PIPELINE SELESAI — status: %s", result["status"])
    logger.info("=" * 60)

    return result


# ═══════════════════════════════════════════════════════════════════════
# 4. Entry point
# ═══════════════════════════════════════════════════════════════════════
def main() -> None:
    """CLI entry point untuk ``python -m supply_forecasting.run_preprocessing``."""
    logger.info("Starting supply forecasting preprocessing...")

    # Cek keberadaan file CSV dengan error message jelas
    cfg = DEFAULT_CONFIG
    data_path = Path(cfg.data_path)
    if not data_path.exists():
        logger.error(
            "❌ FILE DATA TIDAK DITEMUKAN: %s\n"
            "   Pastikan file %s berada di direktori:\n"
            "   %s\n"
            "   atau atur SupplyConfig.data_path ke path yang benar.",
            data_path.resolve(),
            cfg.data_path,
            Path.cwd(),
        )
        sys.exit(1)
    if not data_path.is_file():
        logger.error(
            "❌ PATH BUKAN FILE: %s\n"
            "   %s bukan file yang valid.",
            data_path.resolve(),
            data_path.resolve(),
        )
        sys.exit(1)

    result = run_pipeline(cfg)

    # Print ringkasan ke stdout
    print()
    print("=" * 60)
    print("  SUPPLY FORECASTING — PREPROCESSING SUMMARY")
    print("=" * 60)
    print(f"  Status:          {result['status']}")
    print(f"  Raw rows:        {result['raw_rows']}")
    print(f"  Daily rows:      {result['daily_rows']}")
    print(f"  Date range:      {result['start_date']} — {result['end_date']}")
    if result["missing_values"]:
        print(f"  Missing values:  {result['missing_values']}")
    else:
        print(f"  Missing values:  (none)")
    print(f"  Duplicate dates: {result['duplicate_dates']}")
    if result.get("validation_errors"):
        print(f"  Errors:          {len(result['validation_errors'])}")
        for err in result["validation_errors"]:
            print(f"    - {err}")
    else:
        print(f"  Validation:      ✅ PASSED")
    print(f"  Artifacts:")
    for a in result["artifacts"]:
        print(f"    - {a}")
    print("=" * 60)

    if result["status"] != "success":
        sys.exit(1)


if __name__ == "__main__":
    main()