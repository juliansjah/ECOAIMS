"""
Langkah 2A-3: Feature Columns, Leakage Guard, dan Manifest
===========================================================

Script ini menjalankan validasi feature columns untuk model PV dan WT,
memastikan tidak ada data leakage, dan menyimpan manifest training data.

Penggunaan::

    python -m supply_forecasting.run_training_data_check

Output:
    - Cetak laporan fitur, leakage guard, dan ringkasan ke terminal.
    - Simpan artifact: supply_forecasting/artifacts/training_data_manifest.json
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

from supply_forecasting.config import DEFAULT_CONFIG
from supply_forecasting.training_data import (
    add_temporary_targets,
    build_training_manifest,
    get_pv_feature_columns,
    get_wt_feature_columns,
    load_canonical_supply_dataset,
    split_train_validation_test,
    validate_no_leakage,
)

logger = logging.getLogger(__name__)

# ── Lokasi artifact output ────────────────────────────────────────────
ARTIFACT_DIR = DEFAULT_CONFIG.output_path
MANIFEST_FILE = ARTIFACT_DIR / "training_data_manifest.json"


def _setup_logging() -> None:
    """Konfigurasi logging untuk CLI."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def _print_separator(title: str = "") -> None:
    """Cetak separator dengan judul opsional."""
    width = 60
    print()
    print("=" * width)
    if title:
        mid = (width - len(title) - 2) // 2
        print(" " * mid + f" {title} " + " " * (width - mid - len(title) - 2))
        print("=" * width)


def _preview_features(
    feature_cols: list[str],
    model_name: str,
    max_preview: int = 10,
) -> None:
    """Cetak preview daftar fitur."""
    print(f"  Total fitur {model_name}: {len(feature_cols)}")
    if feature_cols:
        print(f"  Preview ({min(max_preview, len(feature_cols))} pertama):")
        for i, col in enumerate(feature_cols[:max_preview], 1):
            print(f"    {i:>3}. {col}")
        if len(feature_cols) > max_preview:
            print(f"    ... dan {len(feature_cols) - max_preview} fitur lainnya")


def _print_forbidden_columns(
    forbidden: set[str],
    model_name: str,
) -> None:
    """Cetak daftar kolom terlarang (leakage source)."""
    print(f"  Kolom terlarang (leakage source) untuk {model_name}:")
    for col in sorted(forbidden):
        print(f"    ❌ {col}")


def main() -> None:
    """Pipeline utama Langkah 2A-3."""
    _setup_logging()
    print()
    print("╔" + "═" * 58 + "╗")
    print("║   LANGKAH 2A-3: FEATURE COLUMNS, LEAKAGE GUARD, MANIFEST   ║")
    print("╚" + "═" * 58 + "╝")

    # ── Step 1: Load canonical dataset ──────────────────────────────
    _print_separator("STEP 1 — LOAD DATASET")
    try:
        df, report = load_canonical_supply_dataset(DEFAULT_CONFIG)
    except Exception as exc:
        logger.error("❌ Gagal load dataset: %s", exc)
        sys.exit(1)

    if not report["valid"]:
        logger.error("❌ Dataset tidak valid — hentikan pipeline.")
        for err in report.get("errors", []):
            logger.error("   - %s", err)
        sys.exit(1)

    print(f"  ✅ Dataset loaded: {len(df)} rows, "
          f"{report['start_date']} — {report['end_date']}")

    # ── Step 2: Add temporary targets ──────────────────────────────
    _print_separator("STEP 2 — TEMPORARY TARGETS")
    df = add_temporary_targets(df)
    target_source = str(df["target_source"].iloc[0])
    print(f"  target_source: {target_source}")
    print(f"  pv_target mean: {df['pv_target_kWh_day'].mean():.2f} kWh/day")
    print(f"  wt_target mean: {df['wt_target_kWh_day'].mean():.2f} kWh/day")

    # ── Step 3: Split kronologis ──────────────────────────────────
    _print_separator("STEP 3 — SPLIT KRONOLOGIS")
    try:
        train_df, val_df, test_df, meta = split_train_validation_test(df)
    except ValueError as exc:
        logger.error("❌ Split gagal: %s", exc)
        sys.exit(1)

    print(f"  Train      : {meta['train_rows']:>6} rows   "
          f"{meta['train_start']} — {meta['train_end']}")
    print(f"  Validation : {meta['val_rows']:>6} rows   "
          f"{meta['val_start']} — {meta['val_end']}")
    print(f"  Test       : {meta['test_rows']:>6} rows   "
          f"{meta['test_start']} — {meta['test_end']}")
    print(f"  Total      : {meta['total_rows']:>6} rows")
    print(f"  Overlap    : {'✅ Tidak ada' if not meta['overlap'] else '❌ ADA!'}")
    print(f"  Gaps       : {meta['gaps']} hari")

    # ── Step 4: Generate feature columns PV ────────────────────────
    _print_separator("STEP 4 — FEATURE COLUMNS PV")

    pv_feature_cols = get_pv_feature_columns(train_df, target_source)
    _preview_features(pv_feature_cols, "PV", max_preview=10)

    # ── Step 5: Generate feature columns WT ────────────────────────
    _print_separator("STEP 5 — FEATURE COLUMNS WT")

    wt_feature_cols = get_wt_feature_columns(train_df, target_source)
    _preview_features(wt_feature_cols, "WT", max_preview=10)

    # ── Step 6: Leakage Guard ─────────────────────────────────────
    _print_separator("STEP 6 — LEAKAGE GUARD")

    # PV forbidden columns
    from supply_forecasting.training_data import _build_leakage_forbidden_cols
    pv_forbidden = _build_leakage_forbidden_cols("pv", target_source)
    _print_forbidden_columns(pv_forbidden, "PV")

    leakage_pv_ok = validate_no_leakage(
        pv_feature_cols, pv_forbidden, "pv_model",
    )

    print()

    # WT forbidden columns
    wt_forbidden = _build_leakage_forbidden_cols("wt", target_source)
    _print_forbidden_columns(wt_forbidden, "WT")

    leakage_wt_ok = validate_no_leakage(
        wt_feature_cols, wt_forbidden, "wt_model",
    )

    print()
    print(f"  Leakage Check — PV: {'✅ Lolos' if leakage_pv_ok else '❌ Gagal'}")
    print(f"  Leakage Check — WT: {'✅ Lolos' if leakage_wt_ok else '❌ Gagal'}")

    # ── Step 7: Build & save manifest ───────────────────────────────
    _print_separator("STEP 7 — BUILD & SAVE MANIFEST")

    manifest = build_training_manifest(
        target_source=target_source,
        train_df=train_df,
        val_df=val_df,
        test_df=test_df,
        pv_feature_cols=pv_feature_cols,
        wt_feature_cols=wt_feature_cols,
        pv_excluded=pv_forbidden,
        wt_excluded=wt_forbidden,
        leakage_pv_ok=leakage_pv_ok,
        leakage_wt_ok=leakage_wt_ok,
    )

    # Simpan manifest ke file JSON
    try:
        ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
        with open(MANIFEST_FILE, "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2, ensure_ascii=False)
        print(f"  ✅ Manifest saved: {MANIFEST_FILE}")
    except OSError as exc:
        logger.error("❌ Gagal menulis manifest ke %s: %s", MANIFEST_FILE, exc)
        sys.exit(1)

    # ── Final report ─────────────────────────────────────────────────
    _print_separator("LAPORAN AKHIR LANGKAH 2A-3")

    print()
    print(f"  target_source       : {target_source}")
    print(f"  Train rows          : {meta['train_rows']}")
    print(f"  Validation rows     : {meta['val_rows']}")
    print(f"  Test rows           : {meta['test_rows']}")
    print(f"  PV feature count    : {len(pv_feature_cols)}")
    print(f"  WT feature count    : {len(wt_feature_cols)}")
    print(f"  Leakage guard (PV)  : {'✅ Lolos' if leakage_pv_ok else '❌ Gagal'}")
    print(f"  Leakage guard (WT)  : {'✅ Lolos' if leakage_wt_ok else '❌ Gagal'}")
    print(f"  Manifest location   : {MANIFEST_FILE}")
    print()
    print(f"  ✅ Langkah 2A-3 SELESAI. Siap lanjut ke Langkah 2B "
          f"(baseline Ridge & Random Forest).")


if __name__ == "__main__":
    main()