"""
Langkah 2C: XGBoost Regression untuk Forecasting Supply (PV & WT)
====================================================================

Pipeline training XGBoost untuk dua target:
    1. pv_target_kWh_day
    2. wt_target_kWh_day

Target saat ini: physical_estimate (bukan actual production).

Arsitektur:
    - Regressor: xgboost.XGBRegressor
    - Satu model XGBoost per target (PV dan WT independen)
    - Tidak menggunakan StandardScaler (tree-based, tidak sensitif skala)

Parameter XGBoost:
    - objective="reg:squarederror"
    - n_estimators=300
    - max_depth=4
    - learning_rate=0.05
    - subsample=0.8
    - colsample_bytree=0.8
    - min_child_weight=5
    - reg_alpha=0.1
    - reg_lambda=2.0
    - random_state=42
    - n_jobs=2
    - tree_method="hist"
    - eval_metric="rmse"
    - verbosity=0

Output artifact:
    - models/pv/xgboost.joblib
    - models/wt/xgboost.joblib
    - xgboost_metrics.json
    - xgboost_test_predictions.csv
    - xgboost_feature_importance_pv.csv
    - xgboost_feature_importance_wt.csv

Penggunaan:
    python -m supply_forecasting.train_xgboost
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
from supply_forecasting.metrics import regression_metrics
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
PV_MODEL_DIR = ARTIFACT_DIR / "model_artifacts" / "pv"
WT_MODEL_DIR = ARTIFACT_DIR / "model_artifacts" / "wt"
METRICS_FILE = ARTIFACT_DIR / "xgboost_metrics.json"
PREDICTIONS_FILE = ARTIFACT_DIR / "xgboost_test_predictions.csv"
FEATURE_IMPORTANCE_PV_FILE = ARTIFACT_DIR / "xgboost_feature_importance_pv.csv"
FEATURE_IMPORTANCE_WT_FILE = ARTIFACT_DIR / "xgboost_feature_importance_wt.csv"

# ── Parameter XGBoost ────────────────────────────────────────────────
XGB_PARAMS: dict[str, Any] = {
    "objective": "reg:squarederror",
    "n_estimators": 300,
    "max_depth": 4,
    "learning_rate": 0.05,
    "subsample": 0.8,
    "colsample_bytree": 0.8,
    "min_child_weight": 5,
    "reg_alpha": 0.1,
    "reg_lambda": 2.0,
    "random_state": 42,
    "n_jobs": 2,
    "tree_method": "hist",
    "eval_metric": "rmse",
    "verbosity": 0,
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
# Helper: print metrics table
# ══════════════════════════════════════════════════════════════════════
def _print_metrics_table(
    metrics: dict[str, float],
    label: str,
    target_name: str,
) -> None:
    """Cetak metrik dalam format tabel ringkas."""
    print(f"  ┌─ {label} ── {target_name} ─────────────────────────────┐")
    print(f"  │ {'MAE':<16s} {metrics.get('mae', float('nan')):>12.4f} {'kWh/day':<10s} │")
    print(f"  │ {'RMSE':<16s} {metrics.get('rmse', float('nan')):>12.4f} {'kWh/day':<10s} │")
    print(f"  │ {'nRMSE':<16s} {metrics.get('nrmse', float('nan')):>12.4f} {'(ratio)':<10s} │")
    mape_val = metrics.get('mape_safe', float('nan'))
    print(f"  │ {'MAPE':<16s} {mape_val:>12.4f} {'%':<10s} │")
    smape_val = metrics.get('smape', float('nan'))
    print(f"  │ {'sMAPE':<16s} {smape_val:>12.4f} {'%':<10s} │")
    print(f"  │ {'R²':<16s} {metrics.get('r2', float('nan')):>12.4f} {'':<10s} │")
    print(f"  │ {'Bias':<16s} {metrics.get('bias', float('nan')):>12.4f} {'kWh/day':<10s} │")
    print(f"  └{'─' * 44}┘")


# ══════════════════════════════════════════════════════════════════════
# Step 1: Load and prepare data
# ══════════════════════════════════════════════════════════════════════
def step_load_data() -> tuple[
    pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, str
]:
    """Load canonical dataset, add targets, split, return splits + target_source."""
    _print_separator("STEP 1 — LOAD & PREPARE DATA")

    df, report = load_canonical_supply_dataset(DEFAULT_CONFIG)
    if not report["valid"]:
        logger.error("Dataset tidak valid — hentikan pipeline.")
        sys.exit(1)

    print(f"  Dataset loaded: {len(df)} rows, "
          f"{report['start_date']} — {report['end_date']}")

    df = add_temporary_targets(df)
    target_source = str(df["target_source"].iloc[0])
    print(f"  target_source: {target_source}")
    print(f"  pv_target mean: {df['pv_target_kWh_day'].mean():.2f} kWh/day")
    print(f"  wt_target mean: {df['wt_target_kWh_day'].mean():.2f} kWh/day")

    train_df, val_df, test_df, meta = split_train_validation_test(df)

    print(f"  Train      : {meta['train_rows']:>6} rows   "
          f"{meta['train_start']} — {meta['train_end']}")
    print(f"  Validation : {meta['val_rows']:>6} rows   "
          f"{meta['val_start']} — {meta['val_end']}")
    print(f"  Test       : {meta['test_rows']:>6} rows   "
          f"{meta['test_start']} — {meta['test_end']}")

    return train_df, val_df, test_df, df, target_source


# ══════════════════════════════════════════════════════════════════════
# Step 2: Validate feature columns (no leakage)
# ══════════════════════════════════════════════════════════════════════
def step_validate_features(
    train_df: pd.DataFrame,
    target_source: str,
) -> tuple[list[str], list[str]]:
    """Generate dan validasi feature columns untuk PV dan WT."""
    _print_separator("STEP 2 — FEATURE VALIDATION & LEAKAGE GUARD")

    pv_feature_cols = get_pv_feature_columns(train_df, target_source)
    wt_feature_cols = get_wt_feature_columns(train_df, target_source)

    pv_forbidden = _build_leakage_forbidden_cols("pv", target_source)
    wt_forbidden = _build_leakage_forbidden_cols("wt", target_source)

    validate_no_leakage(pv_feature_cols, pv_forbidden, "pv_model")
    validate_no_leakage(wt_feature_cols, wt_forbidden, "wt_model")

    print(f"  PV features: {len(pv_feature_cols)} columns  ✅ Leakage guard")
    print(f"  WT features: {len(wt_feature_cols)} columns  ✅ Leakage guard")

    return pv_feature_cols, wt_feature_cols


# ══════════════════════════════════════════════════════════════════════
# Step 3: Train XGBoost models
# ══════════════════════════════════════════════════════════════════════
def step_train_xgboost(
    train_df: pd.DataFrame,
    pv_feature_cols: list[str],
    wt_feature_cols: list[str],
) -> tuple[Any, Any]:
    """Train XGBRegressor untuk PV dan WT pada train split."""
    _print_separator("STEP 3 — TRAIN XGBOOST REGRESSION")

    # ── Import XGBoost di sini agar error impor terdeteksi lebih awal ──
    try:
        from xgboost import XGBRegressor
    except ImportError as exc:
        logger.error("XGBoost tidak tersedia: %s", exc)
        print("  ❌ XGBoost tidak terinstall. Jalankan: pip install xgboost")
        sys.exit(1)

    # ── PV ──────────────────────────────────────────────────────────
    print("  Training PV model...")
    X_train_pv = train_df[pv_feature_cols].values
    y_train_pv = train_df["pv_target_kWh_day"].values

    pv_xgb = XGBRegressor(**XGB_PARAMS)
    pv_xgb.fit(X_train_pv, y_train_pv)
    print(f"  ✅ PV XGBoost trained — n_estimators={XGB_PARAMS['n_estimators']}, "
          f"max_depth={XGB_PARAMS['max_depth']}, "
          f"learning_rate={XGB_PARAMS['learning_rate']}")

    # ── WT ──────────────────────────────────────────────────────────
    print("  Training WT model...")
    X_train_wt = train_df[wt_feature_cols].values
    y_train_wt = train_df["wt_target_kWh_day"].values

    wt_xgb = XGBRegressor(**XGB_PARAMS)
    wt_xgb.fit(X_train_wt, y_train_wt)
    print(f"  ✅ WT XGBoost trained — n_estimators={XGB_PARAMS['n_estimators']}, "
          f"max_depth={XGB_PARAMS['max_depth']}, "
          f"learning_rate={XGB_PARAMS['learning_rate']}")

    return pv_xgb, wt_xgb


# ══════════════════════════════════════════════════════════════════════
# Step 4: Evaluate on validation and test
# ══════════════════════════════════════════════════════════════════════
def step_evaluate(
    pv_xgb: Any,
    wt_xgb: Any,
    pv_feature_cols: list[str],
    wt_feature_cols: list[str],
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    test_df: pd.DataFrame,
) -> tuple[dict[str, Any], pd.DataFrame]:
    """Evaluasi model pada validation dan test split.

    Returns
    -------
    tuple[dict, pd.DataFrame]
        - metrics_dict: semua metrik untuk PV dan WT di val dan test
        - test_pred_df: DataFrame prediksi test lengkap
    """
    _print_separator("STEP 4 — EVALUATION")

    # ── Prepare feature matrices ────────────────────────────────────
    X_val_pv = val_df[pv_feature_cols].values
    X_val_wt = val_df[wt_feature_cols].values
    X_test_pv = test_df[pv_feature_cols].values
    X_test_wt = test_df[wt_feature_cols].values

    y_val_pv = val_df["pv_target_kWh_day"].values
    y_val_wt = val_df["wt_target_kWh_day"].values
    y_test_pv = test_df["pv_target_kWh_day"].values
    y_test_wt = test_df["wt_target_kWh_day"].values

    # ── Predict with clip (no negative predictions) ─────────────────
    val_pred_pv = np.clip(pv_xgb.predict(X_val_pv), a_min=0.0, a_max=None)
    val_pred_wt = np.clip(wt_xgb.predict(X_val_wt), a_min=0.0, a_max=None)
    test_pred_pv = np.clip(pv_xgb.predict(X_test_pv), a_min=0.0, a_max=None)
    test_pred_wt = np.clip(wt_xgb.predict(X_test_wt), a_min=0.0, a_max=None)

    # ── Metrics ─────────────────────────────────────────────────────
    metrics_val_pv = regression_metrics(y_val_pv, val_pred_pv, prefix="pv_val_")
    metrics_val_wt = regression_metrics(y_val_wt, val_pred_wt, prefix="wt_val_")
    metrics_test_pv = regression_metrics(y_test_pv, test_pred_pv, prefix="pv_test_")
    metrics_test_wt = regression_metrics(y_test_wt, test_pred_wt, prefix="wt_test_")

    # ── Print ───────────────────────────────────────────────────────
    _print_metrics_table(
        {k.replace("pv_val_", ""): v for k, v in metrics_val_pv.items()},
        "VALIDATION",
        "PV",
    )
    _print_metrics_table(
        {k.replace("wt_val_", ""): v for k, v in metrics_val_wt.items()},
        "VALIDATION",
        "WT",
    )
    _print_metrics_table(
        {k.replace("pv_test_", ""): v for k, v in metrics_test_pv.items()},
        "TEST",
        "PV",
    )
    _print_metrics_table(
        {k.replace("wt_test_", ""): v for k, v in metrics_test_wt.items()},
        "TEST",
        "WT",
    )

    # ── Build combined metrics dict ─────────────────────────────────
    metrics_dict: dict[str, Any] = {
        "model": "XGBRegressor",
        "xgboost_params": XGB_PARAMS,
        "target_source": "physical_estimate",
        "pv_feature_count": len(pv_feature_cols),
        "wt_feature_count": len(wt_feature_cols),
        "train_rows": len(train_df),
        "validation_rows": len(val_df),
        "test_rows": len(test_df),
        "note": "Current targets are physical estimates, not actual PV/WT production.",
    }
    metrics_dict.update(metrics_val_pv)
    metrics_dict.update(metrics_val_wt)
    metrics_dict.update(metrics_test_pv)
    metrics_dict.update(metrics_test_wt)

    # ── Build test prediction DataFrame ─────────────────────────────
    test_pred_df = test_df[["date"]].copy()
    test_pred_df["pv_actual_or_target"] = y_test_pv
    test_pred_df["pv_xgb_pred"] = test_pred_pv
    test_pred_df["wt_actual_or_target"] = y_test_wt
    test_pred_df["wt_xgb_pred"] = test_pred_wt
    test_pred_df["total_target_kWh_day"] = test_df["total_target_kWh_day"].values
    test_pred_df["total_xgb_pred"] = test_pred_pv + test_pred_wt

    return metrics_dict, test_pred_df


# ══════════════════════════════════════════════════════════════════════
# Step 5: Save artifacts (models, metrics, predictions, feature importance)
# ══════════════════════════════════════════════════════════════════════
def step_save_artifacts(
    pv_xgb: Any,
    wt_xgb: Any,
    pv_feature_cols: list[str],
    wt_feature_cols: list[str],
    metrics_dict: dict[str, Any],
    test_pred_df: pd.DataFrame,
) -> None:
    """Simpan semua artifact ke disk, termasuk feature importance CSV."""
    _print_separator("STEP 5 — SAVE ARTIFACTS")

    # ── Buat direktori ──────────────────────────────────────────────
    PV_MODEL_DIR.mkdir(parents=True, exist_ok=True)
    WT_MODEL_DIR.mkdir(parents=True, exist_ok=True)

    # ── Model ───────────────────────────────────────────────────────
    try:
        import joblib

        pv_path = PV_MODEL_DIR / "xgboost.joblib"
        wt_path = WT_MODEL_DIR / "xgboost.joblib"

        joblib.dump(pv_xgb, pv_path)
        logger.info("✅ PV model saved: %s", pv_path)
        print(f"  ✅ PV model saved  : {pv_path}")

        joblib.dump(wt_xgb, wt_path)
        logger.info("✅ WT model saved: %s", wt_path)
        print(f"  ✅ WT model saved  : {wt_path}")

    except ImportError:
        logger.error("joblib tidak tersedia — tidak dapat menyimpan model.")
        print("  ❌ joblib tidak tersedia — model tidak disimpan.")
        print("     Install: pip install joblib")
        sys.exit(1)

    # ── Feature Importance — PV ─────────────────────────────────────
    try:
        importances_pv = pv_xgb.feature_importances_
        fi_pv_df = pd.DataFrame({
            "feature": pv_feature_cols,
            "importance": importances_pv,
            "importance_type": "default",
        }).sort_values("importance", ascending=False)
        fi_pv_df.to_csv(FEATURE_IMPORTANCE_PV_FILE, index=False)
        logger.info("✅ PV feature importance saved: %s", FEATURE_IMPORTANCE_PV_FILE)
        print(f"  ✅ PV feature importance : {FEATURE_IMPORTANCE_PV_FILE}")
        # Print top 5
        print(f"     Top 5 PV features:")
        for i, row in fi_pv_df.head(5).iterrows():
            print(f"       {i+1}. {row['feature']:<30s} {row['importance']:.4f}")
    except OSError as exc:
        logger.error("Gagal menulis PV feature importance: %s", exc)
        print(f"  ❌ Gagal menulis PV feature importance: {exc}")

    # ── Feature Importance — WT ─────────────────────────────────────
    try:
        importances_wt = wt_xgb.feature_importances_
        fi_wt_df = pd.DataFrame({
            "feature": wt_feature_cols,
            "importance": importances_wt,
            "importance_type": "default",
        }).sort_values("importance", ascending=False)
        fi_wt_df.to_csv(FEATURE_IMPORTANCE_WT_FILE, index=False)
        logger.info("✅ WT feature importance saved: %s", FEATURE_IMPORTANCE_WT_FILE)
        print(f"  ✅ WT feature importance : {FEATURE_IMPORTANCE_WT_FILE}")
        # Print top 5
        print(f"     Top 5 WT features:")
        for i, row in fi_wt_df.head(5).iterrows():
            print(f"       {i+1}. {row['feature']:<30s} {row['importance']:.4f}")
    except OSError as exc:
        logger.error("Gagal menulis WT feature importance: %s", exc)
        print(f"  ❌ Gagal menulis WT feature importance: {exc}")

    # ── Metrics JSON ────────────────────────────────────────────────
    try:
        with open(METRICS_FILE, "w", encoding="utf-8") as f:
            json.dump(metrics_dict, f, indent=2, ensure_ascii=False)
        logger.info("✅ Metrics saved: %s", METRICS_FILE)
        print(f"  ✅ Metrics saved   : {METRICS_FILE}")
    except OSError as exc:
        logger.error("Gagal menulis metrics: %s", exc)
        print(f"  ❌ Gagal menulis metrics: {exc}")

    # ── Test predictions CSV ────────────────────────────────────────
    try:
        test_pred_df.to_csv(PREDICTIONS_FILE, index=False)
        logger.info("✅ Test predictions saved: %s", PREDICTIONS_FILE)
        print(f"  ✅ Predictions saved: {PREDICTIONS_FILE}")
    except OSError as exc:
        logger.error("Gagal menulis predictions: %s", exc)
        print(f"  ❌ Gagal menulis predictions: {exc}")


# ══════════════════════════════════════════════════════════════════════
# Main pipeline
# ══════════════════════════════════════════════════════════════════════
def main() -> None:
    """Pipeline utama Langkah 2C: XGBoost Regression."""
    _setup_logging()

    print()
    print("╔" + "═" * 60 + "╗")
    print("║  LANGKAH 2C: XGBOOST REGRESSION (PV & WT)                ║")
    print("╚" + "═" * 60 + "╝")

    # ── Step 1 ──────────────────────────────────────────────────────
    train_df, val_df, test_df, full_df, target_source = step_load_data()

    # ── Step 2 ──────────────────────────────────────────────────────
    pv_feature_cols, wt_feature_cols = step_validate_features(
        train_df, target_source,
    )

    # ── Step 3 ──────────────────────────────────────────────────────
    pv_xgb, wt_xgb = step_train_xgboost(
        train_df, pv_feature_cols, wt_feature_cols,
    )

    # ── Step 4 ──────────────────────────────────────────────────────
    metrics_dict, test_pred_df = step_evaluate(
        pv_xgb, wt_xgb,
        pv_feature_cols, wt_feature_cols,
        train_df, val_df, test_df,
    )

    # ── Step 5 ──────────────────────────────────────────────────────
    step_save_artifacts(
        pv_xgb, wt_xgb,
        pv_feature_cols, wt_feature_cols,
        metrics_dict, test_pred_df,
    )

    # ── Final report ────────────────────────────────────────────────
    _print_separator("LAPORAN AKHIR LANGKAH 2C")

    print(f"  Model               : XGBRegressor")
    print(f"  XGBoost params      : {XGB_PARAMS}")
    print(f"  Target source       : {target_source}")
    print(f"  Train rows          : {len(train_df)}")
    print(f"  Validation rows     : {len(val_df)}")
    print(f"  Test rows           : {len(test_df)}")
    print(f"  PV features         : {len(pv_feature_cols)}")
    print(f"  WT features         : {len(wt_feature_cols)}")
    print()

    # Validation metrics
    print("  ┌─ VALIDATION METRICS ───────────────────────────────────┐")
    print(f"  │ {'Metric':<16s} {'PV':>14s} {'WT':>14s} │")
    print(f"  │ {'─' * 16} {'─' * 14} {'─' * 14} │")
    for met in ["mae", "rmse", "nrmse", "mape_safe", "smape", "r2", "bias"]:
        pv_key = f"pv_val_{met}"
        wt_key = f"wt_val_{met}"
        pv_val = metrics_dict.get(pv_key, float("nan"))
        wt_val = metrics_dict.get(wt_key, float("nan"))
        print(f"  │ {met:<16s} {pv_val:>14.4f} {wt_val:>14.4f} │")
    print(f"  └{'─' * 48}┘")
    print()

    # Test metrics
    print("  ┌─ TEST METRICS ─────────────────────────────────────────┐")
    print(f"  │ {'Metric':<16s} {'PV':>14s} {'WT':>14s} │")
    print(f"  │ {'─' * 16} {'─' * 14} {'─' * 14} │")
    for met in ["mae", "rmse", "nrmse", "mape_safe", "smape", "r2", "bias"]:
        pv_key = f"pv_test_{met}"
        wt_key = f"wt_test_{met}"
        pv_val = metrics_dict.get(pv_key, float("nan"))
        wt_val = metrics_dict.get(wt_key, float("nan"))
        print(f"  │ {met:<16s} {pv_val:>14.4f} {wt_val:>14.4f} │")
    print(f"  └{'─' * 48}┘")
    print()

    print(f"  Artifact location:")
    print(f"    PV model                 : {PV_MODEL_DIR / 'xgboost.joblib'}")
    print(f"    WT model                 : {WT_MODEL_DIR / 'xgboost.joblib'}")
    print(f"    Metrics JSON             : {METRICS_FILE}")
    print(f"    Predictions              : {PREDICTIONS_FILE}")
    print(f"    PV feature importance    : {FEATURE_IMPORTANCE_PV_FILE}")
    print(f"    WT feature importance    : {FEATURE_IMPORTANCE_WT_FILE}")
    print()
    print("  ── Catatan ──")
    print(f"  target_source = {target_source}")
    print("  Current targets are physical estimates, not actual PV/WT production.")
    print("  XGBoost berfungsi sebagai model lanjutan setelah Random Forest.")
    print()


if __name__ == "__main__":
    main()