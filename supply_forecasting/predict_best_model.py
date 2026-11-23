"""
predict_best_model.py — Inference menggunakan Best Model dari Leaderboard
=========================================================================

Pipeline inference ringan untuk menghasilkan prediksi supply harian (PV & WT)
menggunakan model terbaik yang dipilih oleh compare_models.py.

Pipeline:
    1. Membaca supply_forecasting/artifacts/best_model_config.json
    2. Memuat canonical dataset dan menambahkan temporary targets
    3. Memuat feature columns dengan leakage guard
    4. Memuat model terbaik dari model_artifacts
    5. Melakukan prediksi pada periode test (2022–2024)
    6. Menyimpan hasil ke best_model_test_predictions.csv
    7. Menampilkan ringkasan

Penggunaan (smoke test):
    python -m supply_forecasting.predict_best_model

Output:
    supply_forecasting/artifacts/best_model_test_predictions.csv
        - date
        - pv_supply_kWh_day
        - wt_supply_kWh_day
        - total_supply_kWh_day
        - pv_model
        - wt_model
        - target_source

Catatan:
    - Tidak menjalankan training — hanya inference.
    - Target saat ini masih physical_estimate, bukan actual production.
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from supply_forecasting.config import DEFAULT_CONFIG
from supply_forecasting.training_data import (
    _build_leakage_forbidden_cols,
    add_temporary_targets,
    get_pv_feature_columns,
    get_wt_feature_columns,
    load_canonical_supply_dataset,
    split_train_validation_test,
    validate_no_leakage,
)

logger = logging.getLogger(__name__)

# ── Path artifact ─────────────────────────────────────────────────────
ARTIFACT_DIR = DEFAULT_CONFIG.output_path
BEST_CONFIG_PATH = ARTIFACT_DIR / "best_model_config.json"
PREDICTIONS_PATH = ARTIFACT_DIR / "best_model_test_predictions.csv"
PV_MODEL_DIR = ARTIFACT_DIR / "model_artifacts" / "pv"
WT_MODEL_DIR = ARTIFACT_DIR / "model_artifacts" / "wt"

# ── Mapping nama model → nama file joblib ────────────────────────────
MODEL_FILE_MAP: dict[str, str] = {
    "Ridge": "ridge.joblib",
    "RandomForestRegressor": "random_forest.joblib",
    "XGBRegressor": "xgboost.joblib",
}


# ══════════════════════════════════════════════════════════════════════
# Helper: setup logging
# ══════════════════════════════════════════════════════════════════════
def _setup_logging() -> None:
    """Konfigurasi logging standar."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


# ══════════════════════════════════════════════════════════════════════
# Helper: print section separator
# ══════════════════════════════════════════════════════════════════════
def _print_separator(title: str = "") -> None:
    """Cetak separator dengan judul opsional."""
    width = 64
    print()
    print("=" * width)
    if title:
        mid = (width - len(title) - 2) // 2
        print(" " * mid + f" {title} " + " " * (width - mid - len(title) - 2))
        print("=" * width)


# ══════════════════════════════════════════════════════════════════════
# Step 1: Load best model config
# ══════════════════════════════════════════════════════════════════════
def step_load_best_config() -> dict[str, Any]:
    """Baca best_model_config.json.

    Returns
    -------
    dict[str, Any]
        Konfigurasi berisi best_pv_model, best_wt_model, target_source, dll.

    Raises
    ------
    FileNotFoundError
        Jika best_model_config.json tidak ditemukan.
    """
    _print_separator("STEP 1 — LOAD BEST MODEL CONFIG")

    if not BEST_CONFIG_PATH.is_file():
        msg = (
            f"best_model_config.json tidak ditemukan di {BEST_CONFIG_PATH}.\n"
            f"  Jalankan 'python -m supply_forecasting.compare_models' "
            f"terlebih dahulu."
        )
        logger.error(msg)
        raise FileNotFoundError(msg)

    with open(BEST_CONFIG_PATH, encoding="utf-8") as f:
        config: dict[str, Any] = json.load(f)

    print(f"  best_pv_model    : {config['best_pv_model']}")
    print(f"  best_wt_model    : {config['best_wt_model']}")
    print(f"  target_source    : {config['target_source']}")
    print(f"  selection_metric : {config['selection_metric']}")
    print(f"  best_pv_test_rmse: {config.get('best_pv_test_rmse', 'N/A')}")
    print(f"  best_wt_test_rmse: {config.get('best_wt_test_rmse', 'N/A')}")

    return config


# ══════════════════════════════════════════════════════════════════════
# Step 2: Load and prepare data
# ══════════════════════════════════════════════════════════════════════
def step_load_data() -> tuple[
    pd.DataFrame, pd.DataFrame, str
]:
    """Load canonical dataset, add targets, split, return test + target_source.

    Returns
    -------
    tuple[pd.DataFrame, pd.DataFrame, str]
        - test_df : DataFrame periode test (2022–2024)
        - full_df : DataFrame lengkap (untuk referensi feature columns)
        - target_source : sumber target
    """
    _print_separator("STEP 2 — LOAD & PREPARE DATA")

    df, report = load_canonical_supply_dataset(DEFAULT_CONFIG)
    if not report["valid"]:
        logger.error("Dataset tidak valid — hentikan pipeline.")
        sys.exit(1)

    print(f"  Dataset loaded: {len(df)} rows, "
          f"{report['start_date']} — {report['end_date']}")

    df = add_temporary_targets(df)
    target_source = str(df["target_source"].iloc[0])
    print(f"  target_source: {target_source}")

    _, _, test_df, meta = split_train_validation_test(df)

    print(f"  Train      : {meta['train_rows']:>6} rows   "
          f"{meta['train_start']} — {meta['train_end']}")
    print(f"  Validation : {meta['val_rows']:>6} rows   "
          f"{meta['val_start']} — {meta['val_end']}")
    print(f"  Test       : {meta['test_rows']:>6} rows   "
          f"{meta['test_start']} — {meta['test_end']}")

    return test_df, df, target_source


# ══════════════════════════════════════════════════════════════════════
# Step 3: Validate feature columns with leakage guard
# ══════════════════════════════════════════════════════════════════════
def step_validate_features(
    full_df: pd.DataFrame,
    target_source: str,
) -> tuple[list[str], list[str]]:
    """Generate dan validasi feature columns untuk PV dan WT.

    Parameters
    ----------
    full_df : pd.DataFrame
        DataFrame canonical lengkap (dengan targets).
    target_source : str
        Sumber target (mis. "physical_estimate").

    Returns
    -------
    tuple[list[str], list[str]]
        - pv_feature_cols : fitur aman untuk model PV
        - wt_feature_cols : fitur aman untuk model WT
    """
    _print_separator("STEP 3 — FEATURE VALIDATION & LEAKAGE GUARD")

    pv_feature_cols = get_pv_feature_columns(full_df, target_source)
    wt_feature_cols = get_wt_feature_columns(full_df, target_source)

    pv_forbidden = _build_leakage_forbidden_cols("pv", target_source)
    wt_forbidden = _build_leakage_forbidden_cols("wt", target_source)

    validate_no_leakage(pv_feature_cols, pv_forbidden, "pv_model")
    validate_no_leakage(wt_feature_cols, wt_forbidden, "wt_model")

    print(f"  PV features: {len(pv_feature_cols)} columns  ✅ Leakage guard")
    print(f"  WT features: {len(wt_feature_cols)} columns  ✅ Leakage guard")

    return pv_feature_cols, wt_feature_cols


# ══════════════════════════════════════════════════════════════════════
# Step 4: Load best models
# ══════════════════════════════════════════════════════════════════════
def step_load_models(
    best_pv_model: str,
    best_wt_model: str,
) -> tuple[Any, Any]:
    """Load model terbaik PV dan WT dari disk.

    Parameters
    ----------
    best_pv_model : str
        Nama model PV terbaik (mis. "Ridge").
    best_wt_model : str
        Nama model WT terbaik (mis. "XGBRegressor").

    Returns
    -------
    tuple[Any, Any]
        - pv_pipeline : model PV terbaik (sklearn Pipeline atau estimator)
        - wt_pipeline : model WT terbaik

    Raises
    ------
    FileNotFoundError
        Jika file model tidak ditemukan.
    """
    _print_separator("STEP 4 — LOAD BEST MODELS")

    # ── Cari nama file joblib ────────────────────────────────────────
    pv_filename = MODEL_FILE_MAP.get(best_pv_model)
    wt_filename = MODEL_FILE_MAP.get(best_wt_model)

    if pv_filename is None:
        raise ValueError(
            f"Nama model PV '{best_pv_model}' tidak dikenal. "
            f"Mapping tersedia: {list(MODEL_FILE_MAP.keys())}"
        )
    if wt_filename is None:
        raise ValueError(
            f"Nama model WT '{best_wt_model}' tidak dikenal. "
            f"Mapping tersedia: {list(MODEL_FILE_MAP.keys())}"
        )

    pv_path = PV_MODEL_DIR / pv_filename
    wt_path = WT_MODEL_DIR / wt_filename

    # ── Cek eksistensi ───────────────────────────────────────────────
    if not pv_path.is_file():
        raise FileNotFoundError(
            f"Model PV tidak ditemukan: {pv_path}\n"
            f"  Jalankan training untuk {best_pv_model} terlebih dahulu."
        )
    if not wt_path.is_file():
        raise FileNotFoundError(
            f"Model WT tidak ditemukan: {wt_path}\n"
            f"  Jalankan training untuk {best_wt_model} terlebih dahulu."
        )

    # ── Muat model ───────────────────────────────────────────────────
    import joblib

    pv_pipeline = joblib.load(pv_path)
    wt_pipeline = joblib.load(wt_path)

    print(f"  ✅ PV model loaded: {pv_path}")
    print(f"  ✅ WT model loaded: {wt_path}")

    return pv_pipeline, wt_pipeline


# ══════════════════════════════════════════════════════════════════════
# Step 5: Generate predictions on test set
# ══════════════════════════════════════════════════════════════════════
def step_predict(
    pv_pipeline: Any,
    wt_pipeline: Any,
    pv_feature_cols: list[str],
    wt_feature_cols: list[str],
    test_df: pd.DataFrame,
    best_pv_model: str,
    best_wt_model: str,
    target_source: str,
) -> pd.DataFrame:
    """Generate prediksi pada test set.

    Parameters
    ----------
    pv_pipeline : Any
        Model PV terbaik (sklearn Pipeline atau estimator).
    wt_pipeline : Any
        Model WT terbaik.
    pv_feature_cols : list[str]
        Fitur untuk model PV.
    wt_feature_cols : list[str]
        Fitur untuk model WT.
    test_df : pd.DataFrame
        Data test (2022–2024).
    best_pv_model : str
        Nama model PV untuk metadata.
    best_wt_model : str
        Nama model WT untuk metadata.
    target_source : str
        Sumber target untuk metadata.

    Returns
    -------
    pd.DataFrame
        DataFrame hasil prediksi dengan kolom:
        - date
        - pv_supply_kWh_day
        - wt_supply_kWh_day
        - total_supply_kWh_day
        - pv_model
        - wt_model
        - target_source
    """
    _print_separator("STEP 5 — GENERATE PREDICTIONS")

    # ── Siapkan matriks fitur ────────────────────────────────────────
    X_test_pv = test_df[pv_feature_cols].values
    X_test_wt = test_df[wt_feature_cols].values

    # ── Prediksi dengan clip (tidak ada prediksi negatif) ────────────
    pred_pv = np.clip(pv_pipeline.predict(X_test_pv), a_min=0.0, a_max=None)
    pred_wt = np.clip(wt_pipeline.predict(X_test_wt), a_min=0.0, a_max=None)

    # ── Bangun DataFrame hasil ───────────────────────────────────────
    result_df = pd.DataFrame({
        "date": test_df["date"].values,
        "pv_supply_kWh_day": pred_pv,
        "wt_supply_kWh_day": pred_wt,
        "total_supply_kWh_day": pred_pv + pred_wt,
        "pv_model": best_pv_model,
        "wt_model": best_wt_model,
        "target_source": target_source,
    })

    # Format date ke string YYYY-MM-DD
    result_df["date"] = pd.to_datetime(result_df["date"]).dt.strftime("%Y-%m-%d")

    print(f"  Predicted PV : {len(result_df)} rows, "
          f"mean={pred_pv.mean():.4f} kWh/day")
    print(f"  Predicted WT : {len(result_df)} rows, "
          f"mean={pred_wt.mean():.4f} kWh/day")
    print(f"  Total supply : mean={result_df['total_supply_kWh_day'].mean():.4f} kWh/day")

    return result_df


# ══════════════════════════════════════════════════════════════════════
# Step 6: Save predictions
# ══════════════════════════════════════════════════════════════════════
def step_save_predictions(result_df: pd.DataFrame) -> None:
    """Simpan hasil prediksi ke CSV.

    Parameters
    ----------
    result_df : pd.DataFrame
        DataFrame hasil prediksi dari step_predict().
    """
    _print_separator("STEP 6 — SAVE PREDICTIONS")

    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)

    try:
        result_df.to_csv(PREDICTIONS_PATH, index=False)
        logger.info("✅ Predictions saved: %s", PREDICTIONS_PATH)
        print(f"  ✅ Predictions saved: {PREDICTIONS_PATH}")
    except OSError as exc:
        logger.error("Gagal menulis predictions: %s", exc)
        print(f"  ❌ Gagal menulis predictions: {exc}")
        sys.exit(1)


# ══════════════════════════════════════════════════════════════════════
# Main pipeline
# ══════════════════════════════════════════════════════════════════════
def main() -> None:
    """Pipeline utama inference menggunakan best model."""
    _setup_logging()

    print()
    print("╔" + "═" * 60 + "╗")
    print("║   PREDICT BEST MODEL — INFERENCE LAYER (PV & WT)         ║")
    print("╚" + "═" * 60 + "╝")
    print()

    # ── Step 1: Load best model config ───────────────────────────────
    config = step_load_best_config()
    best_pv_model = config["best_pv_model"]
    best_wt_model = config["best_wt_model"]
    target_source = config.get("target_source", "physical_estimate")

    # ── Step 2: Load data ────────────────────────────────────────────
    test_df, full_df, target_source = step_load_data()

    # ── Step 3: Validate features with leakage guard ─────────────────
    pv_feature_cols, wt_feature_cols = step_validate_features(
        full_df,
        target_source,
    )

    # ── Step 4: Load best models ─────────────────────────────────────
    pv_pipeline, wt_pipeline = step_load_models(
        best_pv_model, best_wt_model,
    )

    # ── Step 5: Generate predictions ─────────────────────────────────
    result_df = step_predict(
        pv_pipeline, wt_pipeline,
        pv_feature_cols, wt_feature_cols,
        test_df,
        best_pv_model, best_wt_model,
        target_source,
    )

    # ── Step 6: Save predictions ─────────────────────────────────────
    step_save_predictions(result_df)

    # ── Final report ─────────────────────────────────────────────────
    _print_separator("RINGKASAN INFERENCE")

    print(f"  Best PV model    : {best_pv_model}")
    print(f"  Best WT model    : {best_wt_model}")
    print(f"  Target source    : {target_source}")
    print()
    print(f"  Jumlah baris     : {len(result_df)}")
    print(f"  Rentang tanggal  : {result_df['date'].iloc[0]} — "
          f"{result_df['date'].iloc[-1]}")
    print()
    print(f"  Rata-rata PV     : {result_df['pv_supply_kWh_day'].mean():.4f} kWh/day")
    print(f"  Rata-rata WT     : {result_df['wt_supply_kWh_day'].mean():.4f} kWh/day")
    print(f"  Rata-rata Total  : {result_df['total_supply_kWh_day'].mean():.4f} kWh/day")
    print()
    print(f"  Output file      : {PREDICTIONS_PATH}")
    print()
    print("  ── Catatan ──")
    print(f"  target_source = {target_source}")
    print("  Current targets are physical estimates, not actual PV/WT production.")
    print("  DLinear implementation postponed until actual production data")
    print("  becomes available (target_source → 'actual').")
    print()
    print("  ✅ INFERENCE SELESAI. Output siap digunakan oleh endpoint backend.")


if __name__ == "__main__":
    main()