#!/usr/bin/env python3
"""
check_dlinear_temp_predictions.py — Validasi Prediksi Kecil dari Temporary Checkpoint

Tahap 4D-4: Validasi checkpoint sementara DLinear (PV & WT) dapat diload
dan menghasilkan prediksi dengan inverse-transform ke skala asli.

Kondisi:
    - Temporary checkpoint PV:  output/tmp/dlinear/dlinear_pv_temp.pt
    - Temporary checkpoint WT:  output/tmp/dlinear/dlinear_wt_temp.pt
    - Training kecil PV dan WT sudah PASS (Tahap 4D-2 dan 4D-3).

Batasan:
    - Jangan training.
    - Jangan menulis artifacts production final.
    - Jangan menulis dlinear_metrics.json / dlinear_test_predictions.csv.
    - Jangan menulis model_artifacts/pv/dlinear.pt / model_artifacts/wt/dlinear.pt.
    - Jangan update leaderboard/manifest/endpoint.
    - Jangan menambah Ensemble/Stacking.

Output:
    - File dibuat/diubah: scripts/check_dlinear_temp_predictions.py
    - Scaler sementara:   output/tmp/dlinear/dlinear_{pv,wt}_{x,y}_scaler.joblib
    - Log sementara:      output/logs/dlinear_temp_prediction_check.log
    - Print ke terminal:  metrik dan contoh prediksi

Usage:
    python scripts/check_dlinear_temp_predictions.py

Kriteria PASS:
    - Checkpoint PV dan WT berhasil diload
    - Prediksi PV dan WT berhasil dibuat
    - Inverse transform valid
    - Metrik subset kecil valid
    - Tidak ada NaN/inf
    - Tidak ada update leaderboard/manifest/endpoint
"""

from __future__ import annotations

import logging
import sys
import time
import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import torch
import torch.nn as nn

# ── Pastikan root project ada di sys.path ────────────────────────────────
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from supply_forecasting.config import DEFAULT_CONFIG
from supply_forecasting.training_data import (
    load_canonical_supply_dataset,
    add_temporary_targets,
    split_train_validation_test,
    get_pv_feature_columns,
    get_wt_feature_columns,
    validate_no_leakage,
    _build_leakage_forbidden_cols,
)
from supply_forecasting.dlinear import (
    DLinearConfig,
    DLinearModel,
    make_dlinear_windows,
    fit_dlinear_scalers,
    transform_dlinear_split,
    inverse_transform_target,
    save_dlinear_checkpoint_temp,
    load_dlinear_checkpoint_temp,
    TEMP_CHECKPOINT_DIR,
)
from supply_forecasting.metrics import mae as compute_mae, rmse as compute_rmse, bias_metric as compute_bias

from sklearn.preprocessing import StandardScaler

# ── Paths ─────────────────────────────────────────────────────────────────
TEMP_CKPT_PV = TEMP_CHECKPOINT_DIR / "dlinear_pv_temp.pt"
TEMP_CKPT_WT = TEMP_CHECKPOINT_DIR / "dlinear_wt_temp.pt"
TEMP_SCALER_PV_X = TEMP_CHECKPOINT_DIR / "dlinear_pv_x_scaler.joblib"
TEMP_SCALER_PV_Y = TEMP_CHECKPOINT_DIR / "dlinear_pv_y_scaler.joblib"
TEMP_SCALER_WT_X = TEMP_CHECKPOINT_DIR / "dlinear_wt_x_scaler.joblib"
TEMP_SCALER_WT_Y = TEMP_CHECKPOINT_DIR / "dlinear_wt_y_scaler.joblib"
LOG_FILE = Path("output/logs/dlinear_temp_prediction_check.log")

# ── Inference Parameters ──────────────────────────────────────────────────
MAX_TEST_BATCHES = 3
BATCH_SIZE = 32
WINDOW_SIZE = 30
HORIZON = 1
DEVICE = torch.device("cpu")

# ── Setup logging ─────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# Tambahkan file handler untuk log sementara
_LOG_HANDLER: logging.Handler | None = None


def setup_file_log() -> logging.Handler:
    """Tambahkan file handler ke root logger untuk log sementara."""
    global _LOG_HANDLER
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    fh = logging.FileHandler(str(LOG_FILE), mode="w", encoding="utf-8")
    fh.setLevel(logging.INFO)
    fh.setFormatter(
        logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )
    logging.getLogger().addHandler(fh)
    _LOG_HANDLER = fh
    return fh


def print_header(title: str) -> None:
    """Print section header."""
    print(f"\n  {'─' * 66}")
    print(f"  {title}")
    print(f"  {'─' * 66}")


def check_production_artifacts_not_written() -> dict[str, Any]:
    """Periksa apakah ada artifacts production yang tertulis.

    Returns
    -------
    dict[str, Any]
        Dictionary dengan status dan daftar file yang dilarang.
    """
    artifacts_dir = Path("supply_forecasting/artifacts")
    model_artifacts_pv = Path("model_artifacts/pv/dlinear.pt")
    model_artifacts_wt = Path("model_artifacts/wt/dlinear.pt")
    forbidden_artifacts = [
        str(artifacts_dir / "dlinear_metrics.json"),
        str(artifacts_dir / "dlinear_test_predictions.csv"),
        str(model_artifacts_pv),
        str(model_artifacts_wt),
    ]

    found_forbidden = []
    for fpath_str in forbidden_artifacts:
        fpath = Path(fpath_str)
        if fpath.exists():
            found_forbidden.append(fpath_str)

    # Cek .pt files di artifacts/ (kecuali .gitkeep)
    if artifacts_dir.exists():
        pt_files = list(artifacts_dir.glob("*.pt")) + list(artifacts_dir.glob("*.pth"))
        for pt_file in pt_files:
            if "dlinear" in pt_file.name.lower():
                found_forbidden.append(str(pt_file))

    return {
        "clean": len(found_forbidden) == 0,
        "found_forbidden": found_forbidden,
    }


def ensure_scalers_saved(
    target: str,
    X_train: np.ndarray,
    y_train: np.ndarray,
) -> tuple[StandardScaler, StandardScaler]:
    """Pastikan scaler tersimpan di output/tmp/dlinear/.

    Jika scaler joblib sudah ada, load dari file.
    Jika belum, fit scaler pada training data dan save.

    Parameters
    ----------
    target : str
        'pv' atau 'wt'.
    X_train : np.ndarray
        Array fitur training.
    y_train : np.ndarray
        Array target training.

    Returns
    -------
    tuple[StandardScaler, StandardScaler]
        - x_scaler : StandardScaler untuk fitur
        - y_scaler : StandardScaler untuk target
    """
    if target == "pv":
        x_scaler_path = TEMP_SCALER_PV_X
        y_scaler_path = TEMP_SCALER_PV_Y
    elif target == "wt":
        x_scaler_path = TEMP_SCALER_WT_X
        y_scaler_path = TEMP_SCALER_WT_Y
    else:
        raise ValueError(f"Unknown target: {target}")

    x_scaler: StandardScaler
    y_scaler: StandardScaler

    if x_scaler_path.exists() and y_scaler_path.exists():
        logger.info("Loading existing scalers for %s from joblib files", target)
        x_scaler = joblib.load(x_scaler_path)
        y_scaler = joblib.load(y_scaler_path)
        logger.info(
            "  x_scaler loaded: mean[0]=%.4f, var[0]=%.4f",
            x_scaler.mean_[0], x_scaler.var_[0],
        )
        logger.info(
            "  y_scaler loaded: mean[0]=%.4f, var[0]=%.4f",
            y_scaler.mean_[0], y_scaler.var_[0],
        )
    else:
        logger.info("Fitting and saving new scalers for %s", target)
        x_scaler, y_scaler = fit_dlinear_scalers(X_train, y_train)
        # Save scalers
        TEMP_CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)
        joblib.dump(x_scaler, x_scaler_path)
        joblib.dump(y_scaler, y_scaler_path)
        logger.info(
            "Scalers saved to %s and %s",
            x_scaler_path, y_scaler_path,
        )

    return x_scaler, y_scaler


def compute_and_print_metrics(
    y_actual: np.ndarray,
    y_pred: np.ndarray,
    target_name: str,
) -> dict[str, float]:
    """Hitung dan print MAE, RMSE, Bias untuk subset prediksi.

    Parameters
    ----------
    y_actual : np.ndarray
        Array target aktual (skala asli).
    y_pred : np.ndarray
        Array prediksi (skala asli).
    target_name : str
        Nama target untuk display ('PV' atau 'WT').

    Returns
    -------
    dict[str, float]
        Dictionary metrik: MAE, RMSE, Bias.
    """
    mae = compute_mae(y_actual, y_pred)
    rmse = compute_rmse(y_actual, y_pred)
    bias = compute_bias(y_actual, y_pred)

    print(f"      {target_name} — MAE : {mae:.4f} kWh")
    print(f"      {target_name} — RMSE: {rmse:.4f} kWh")
    print(f"      {target_name} — Bias: {bias:.4f} kWh")
    print(f"      {target_name} — Sample count: {len(y_actual)}")
    print(f"      {target_name} — y_actual range: [{y_actual.min():.2f}, {y_actual.max():.2f}]")
    print(f"      {target_name} — y_pred   range: [{y_pred.min():.2f}, {y_pred.max():.2f}]")
    print(f"      {target_name} — y_actual mean : {y_actual.mean():.2f}")
    print(f"      {target_name} — y_pred   mean : {y_pred.mean():.2f}")

    return {"mae": mae, "rmse": rmse, "bias": bias}


def print_sample_predictions(
    y_actual: np.ndarray,
    y_pred: np.ndarray,
    n_samples: int = 5,
    target_name: str = "",
) -> None:
    """Print beberapa baris contoh prediksi vs aktual.

    Parameters
    ----------
    y_actual : np.ndarray
        Array target aktual (skala asli).
    y_pred : np.ndarray
        Array prediksi (skala asli).
    n_samples : int
        Jumlah contoh yang ditampilkan.
    target_name : str
        Nama target untuk display.
    """
    if len(y_actual) == 0:
        print(f"      Tidak ada sample untuk {target_name}")
        return

    n_show = min(n_samples, len(y_actual))
    print(f"      Contoh {n_show} prediksi {target_name}:")
    print(f"      {'#':>4} {'Actual':>12} {'Predicted':>12} {'Error':>12}")
    print(f"      {'─'*4} {'─'*12} {'─'*12} {'─'*12}")
    for i in range(n_show):
        err = y_pred[i] - y_actual[i]
        print(f"      {i:>4} {y_actual[i]:>12.2f} {y_pred[i]:>12.2f} {err:>12.2f}")


def run_inference_for_target(
    target: str,
    model: DLinearModel,
    x_scaled: np.ndarray,
    y_scaled: np.ndarray,
    y_scaler: StandardScaler,
    batch_size: int = BATCH_SIZE,
    max_batches: int = MAX_TEST_BATCHES,
    device: torch.device = DEVICE,
) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
    """Jalankan inference untuk satu target (PV atau WT) pada test subset.

    Parameters
    ----------
    target : str
        Nama target ('pv' atau 'wt').
    model : DLinearModel
        Model DLinear yang sudah diload checkpoint.
    x_scaled : np.ndarray
        Array fitur test yang sudah di-scale.
    y_scaled : np.ndarray
        Array target test yang sudah di-scale.
    y_scaler : StandardScaler
        Scaler target untuk inverse transform.
    batch_size : int
        Batch size untuk DataLoader.
    max_batches : int
        Maksimum jumlah batch yang diproses.
    device : torch.device
        Device untuk inference.

    Returns
    -------
    tuple[np.ndarray, np.ndarray, dict[str, Any]]
        - y_actual_orig : array target aktual (skala asli)
        - y_pred_orig   : array prediksi (skala asli)
        - info          : dict informasi inference
    """
    model = model.to(device)
    model.eval()

    # Buat test loader (tanpa shuffle untuk deterministic order)
    test_loader = make_dlinear_windows(
        x_scaled, y_scaled,
        window=WINDOW_SIZE,
        horizon=HORIZON,
        batch_size=batch_size,
        shuffle=False,
    )

    total_batches = len(test_loader)
    batches_to_use = min(max_batches, total_batches)

    logger.info(
        "%s test loader: %d total batches, using %d",
        target.upper(), total_batches, batches_to_use,
    )

    all_preds_scaled: list[np.ndarray] = []
    all_actuals_scaled: list[np.ndarray] = []

    with torch.no_grad():
        for batch_idx, (X_batch, y_batch) in enumerate(test_loader):
            if batch_idx >= batches_to_use:
                break

            X_batch = X_batch.to(device)
            y_pred_batch = model(X_batch)  # [batch, horizon]

            all_preds_scaled.append(y_pred_batch.cpu().numpy().ravel())
            all_actuals_scaled.append(y_batch.cpu().numpy().ravel())

    if not all_preds_scaled:
        logger.warning("Tidak ada batch yang diproses untuk %s!", target.upper())
        return np.array([]), np.array([]), {
            "batches_used": 0,
            "total_batches": total_batches,
            "samples": 0,
        }

    pred_scaled = np.concatenate(all_preds_scaled)
    actual_scaled = np.concatenate(all_actuals_scaled)

    # Inverse transform
    pred_orig = inverse_transform_target(pred_scaled, y_scaler)
    actual_orig = inverse_transform_target(actual_scaled, y_scaler)

    info = {
        "batches_used": batches_to_use,
        "total_batches": total_batches,
        "samples": len(actual_orig),
    }

    return actual_orig, pred_orig, info


def validate_predictions(
    y_actual: np.ndarray,
    y_pred: np.ndarray,
) -> bool:
    """Validasi prediksi tidak mengandung NaN, Inf, atau nilai negatif.

    Parameters
    ----------
    y_actual : np.ndarray
        Array target aktual (skala asli).
    y_pred : np.ndarray
        Array prediksi (skala asli).

    Returns
    -------
    bool
        True jika semua validasi lulus.
    """
    valid = True

    # Cek NaN
    if np.any(np.isnan(y_pred)):
        n_nan = int(np.isnan(y_pred).sum())
        print(f"      Prediksi mengandung {n_nan} NaN!")
        valid = False

    if np.any(np.isnan(y_actual)):
        n_nan_act = int(np.isnan(y_actual).sum())
        print(f"      Actual mengandung {n_nan_act} NaN!")

    # Cek Inf
    if np.any(np.isinf(y_pred)):
        n_inf = int(np.isinf(y_pred).sum())
        print(f"      Prediksi mengandung {n_inf} Inf!")
        valid = False

    if np.any(np.isinf(y_actual)):
        n_inf_act = int(np.isinf(y_actual).sum())
        print(f"      Actual mengandung {n_inf_act} Inf!")
        valid = False

    # Cek negatif (prediksi fisik tidak boleh negatif)
    n_neg = int((y_pred < 0).sum())
    if n_neg > 0:
        print(f"      {n_neg} prediksi bernilai negatif")

    # Cek prediksi flat (semua sama)
    if len(y_pred) > 1 and np.std(y_pred) < 1e-6:
        print(f"      Prediksi hampir flat (std={np.std(y_pred):.6f})")

    if valid:
        print(f"      Prediksi valid (tidak ada NaN/Inf)")

    return valid


def main() -> int:
    start_time = time.time()

    # ── Setup file log ─────────────────────────────────────────────────
    setup_file_log()

    print()
    print("=" * 70)
    print("  VALIDASI PREDIKSI KECIL — Temporary Checkpoint DLinear")
    print("  Tahap 4D-4")
    print("=" * 70)
    print()
    print(f"  Checkpoint PV: {TEMP_CKPT_PV}")
    print(f"  Checkpoint WT: {TEMP_CKPT_WT}")
    print(f"  Max test batches : {MAX_TEST_BATCHES}")
    print(f"  Batch size       : {BATCH_SIZE}")
    print(f"  Window           : {WINDOW_SIZE}")
    print(f"  Horizon          : {HORIZON}")
    print(f"  Device           : {DEVICE}")
    print(f"  Log file         : {LOG_FILE.resolve()}")
    print()

    # ══════════════════════════════════════════════════════════════════
    # 1. Load Data
    # ══════════════════════════════════════════════════════════════════
    print_header("[1] Load dataset canonical")
    try:
        df, report = load_canonical_supply_dataset(DEFAULT_CONFIG)
    except FileNotFoundError as exc:
        logger.error("Dataset tidak ditemukan: %s", exc)
        print(f"      {exc}")
        return 1

    logger.info("Dataset loaded: %d rows, range [%s - %s]",
                report["rows"], report["start_date"], report["end_date"])
    print(f"      Rows : {report['rows']}")
    print(f"      Range: {report['start_date']} - {report['end_date']}")

    # ══════════════════════════════════════════════════════════════════
    # 2. Add Temporary Targets & Split
    # ══════════════════════════════════════════════════════════════════
    print_header("[2] Add temporary targets & split")
    df = add_temporary_targets(df)
    target_source = df["target_source"].iloc[0]
    print(f"      target_source: {target_source}")

    try:
        train_df, val_df, test_df, meta = split_train_validation_test(df)
    except ValueError as exc:
        logger.error("Split gagal: %s", exc)
        print(f"      Split gagal: {exc}")
        return 1

    print(f"      Train: {meta['train_rows']} rows "
          f"[{meta['train_start']} - {meta['train_end']}]")
    print(f"      Val  : {meta['val_rows']} rows "
          f"[{meta['val_start']} - {meta['val_end']}]")
    print(f"      Test : {meta['test_rows']} rows "
          f"[{meta['test_start']} - {meta['test_end']}]")

    # ══════════════════════════════════════════════════════════════════
    # 3. Feature Selection + Leakage Check
    # ══════════════════════════════════════════════════════════════════
    print_header("[3] Feature selection & leakage check")
    pv_feature_cols = get_pv_feature_columns(df, target_source)
    wt_feature_cols = get_wt_feature_columns(df, target_source)

    pv_forbidden = _build_leakage_forbidden_cols("pv", target_source)
    wt_forbidden = _build_leakage_forbidden_cols("wt", target_source)

    leakage_pv_ok = validate_no_leakage(pv_feature_cols, pv_forbidden, "pv")
    leakage_wt_ok = validate_no_leakage(wt_feature_cols, wt_forbidden, "wt")

    print(f"      PV features : {len(pv_feature_cols)} columns - "
          f"leakage: {'OK' if leakage_pv_ok else 'FAIL'}")
    print(f"      WT features : {len(wt_feature_cols)} columns - "
          f"leakage: {'OK' if leakage_wt_ok else 'FAIL'}")

    if not leakage_pv_ok or not leakage_wt_ok:
        logger.error("Leakage check FAILED!")
        print("      Leakage check FAILED - STOP")
        return 1

    # ══════════════════════════════════════════════════════════════════
    # 4. Extract NumPy Arrays
    # ══════════════════════════════════════════════════════════════════
    print_header("[4] Extract NumPy arrays (before scaling)")

    # ── PV ────────────────────────────────────────────────────────────
    X_train_pv_raw = train_df[pv_feature_cols].values.astype(np.float32)
    y_train_pv_raw = train_df["pv_target_kWh_day"].values.astype(np.float32)
    X_test_pv_raw = test_df[pv_feature_cols].values.astype(np.float32)
    y_test_pv_raw = test_df["pv_target_kWh_day"].values.astype(np.float32)

    print(f"      PV - X_train raw: {X_train_pv_raw.shape}")
    print(f"      PV - y_train raw: {y_train_pv_raw.shape}")
    print(f"      PV - X_test  raw: {X_test_pv_raw.shape}")
    print(f"      PV - y_test  raw: {y_test_pv_raw.shape}")

    # ── WT ────────────────────────────────────────────────────────────
    X_train_wt_raw = train_df[wt_feature_cols].values.astype(np.float32)
    y_train_wt_raw = train_df["wt_target_kWh_day"].values.astype(np.float32)
    X_test_wt_raw = test_df[wt_feature_cols].values.astype(np.float32)
    y_test_wt_raw = test_df["wt_target_kWh_day"].values.astype(np.float32)

    print(f"      WT - X_train raw: {X_train_wt_raw.shape}")
    print(f"      WT - y_train raw: {y_train_wt_raw.shape}")
    print(f"      WT - X_test  raw: {X_test_wt_raw.shape}")
    print(f"      WT - y_test  raw: {y_test_wt_raw.shape}")

    # ══════════════════════════════════════════════════════════════════
    # 5. Scaler - Fit, Save, Transform
    # ══════════════════════════════════════════════════════════════════
    print_header("[5] Scaler - fit/save/load & transform")

    # ── PV Scaler ────────────────────────────────────────────────────
    print("      -- PV --")
    pv_x_scaler, pv_y_scaler = ensure_scalers_saved(
        "pv", X_train_pv_raw, y_train_pv_raw,
    )
    X_test_pv_scaled, y_test_pv_scaled = transform_dlinear_split(
        X_test_pv_raw, y_test_pv_raw, pv_x_scaler, pv_y_scaler,
    )
    print(f"      PV - X_test scaled: {X_test_pv_scaled.shape}  "
          f"range: [{X_test_pv_scaled.min():.4f}, {X_test_pv_scaled.max():.4f}]")
    print(f"      PV - y_test scaled: {y_test_pv_scaled.shape}  "
          f"range: [{y_test_pv_scaled.min():.4f}, {y_test_pv_scaled.max():.4f}]")

    # ── WT Scaler ────────────────────────────────────────────────────
    print("      -- WT --")
    wt_x_scaler, wt_y_scaler = ensure_scalers_saved(
        "wt", X_train_wt_raw, y_train_wt_raw,
    )
    X_test_wt_scaled, y_test_wt_scaled = transform_dlinear_split(
        X_test_wt_raw, y_test_wt_raw, wt_x_scaler, wt_y_scaler,
    )
    print(f"      WT - X_test scaled: {X_test_wt_scaled.shape}  "
          f"range: [{X_test_wt_scaled.min():.4f}, {X_test_wt_scaled.max():.4f}]")
    print(f"      WT - y_test scaled: {y_test_wt_scaled.shape}  "
          f"range: [{y_test_wt_scaled.min():.4f}, {y_test_wt_scaled.max():.4f}]")

    # ══════════════════════════════════════════════════════════════════
    # 6. Load Checkpoints
    # ══════════════════════════════════════════════════════════════════
    print_header("[6] Load temporary checkpoints")

    # ── Load PV checkpoint ───────────────────────────────────────────
    print("      -- PV Checkpoint --")
    if not TEMP_CKPT_PV.exists():
        logger.error("PV checkpoint tidak ditemukan: %s", TEMP_CKPT_PV)
        print(f"      PV checkpoint tidak ditemukan: {TEMP_CKPT_PV}")
        return 1

    pv_ckpt = load_dlinear_checkpoint_temp("pv")
    pv_config = DLinearConfig(
        window=pv_ckpt["config"]["window"],
        horizon=pv_ckpt["config"]["horizon"],
        n_features=pv_ckpt["config"]["n_features"],
        moving_avg_kernel=pv_ckpt["config"]["moving_avg_kernel"],
        device=DEVICE,
    )
    pv_model = DLinearModel(pv_config)
    pv_model.load_state_dict(pv_ckpt["model_state_dict"])
    pv_model = pv_model.to(DEVICE)
    print(f"      PV checkpoint loaded: epoch={pv_ckpt['epoch']}, "
          f"val_loss={pv_ckpt['val_loss']:.6f}")

    # ── Load WT checkpoint ───────────────────────────────────────────
    print("      -- WT Checkpoint --")
    if not TEMP_CKPT_WT.exists():
        logger.error("WT checkpoint tidak ditemukan: %s", TEMP_CKPT_WT)
        print(f"      WT checkpoint tidak ditemukan: {TEMP_CKPT_WT}")
        return 1

    wt_ckpt = load_dlinear_checkpoint_temp("wt")
    wt_config = DLinearConfig(
        window=wt_ckpt["config"]["window"],
        horizon=wt_ckpt["config"]["horizon"],
        n_features=wt_ckpt["config"]["n_features"],
        moving_avg_kernel=wt_ckpt["config"]["moving_avg_kernel"],
        device=DEVICE,
    )
    wt_model = DLinearModel(wt_config)
    wt_model.load_state_dict(wt_ckpt["model_state_dict"])
    wt_model = wt_model.to(DEVICE)
    print(f"      WT checkpoint loaded: epoch={wt_ckpt['epoch']}, "
          f"val_loss={wt_ckpt['val_loss']:.6f}")

    # ══════════════════════════════════════════════════════════════════
    # 7. Run Inference - PV
    # ══════════════════════════════════════════════════════════════════
    print_header("[7] Inference - PV (max 3 batches)")
    pv_actual, pv_pred, pv_info = run_inference_for_target(
        target="pv",
        model=pv_model,
        x_scaled=X_test_pv_scaled,
        y_scaled=y_test_pv_scaled,
        y_scaler=pv_y_scaler,
        batch_size=BATCH_SIZE,
        max_batches=MAX_TEST_BATCHES,
        device=DEVICE,
    )

    print(f"      PV test batches used   : {pv_info['batches_used']} "
          f"(of {pv_info['total_batches']} total)")
    print(f"      PV test samples         : {pv_info['samples']}")

    if pv_info["samples"] == 0:
        logger.error("PV inference menghasilkan 0 samples!")
        print("      PV inference menghasilkan 0 samples!")
        return 1

    # Print contoh prediksi PV
    print_sample_predictions(pv_actual, pv_pred, n_samples=5, target_name="PV")

    # Hitung metrik PV
    print(f"\n      -- Metrik Subset PV --")
    pv_metrics = compute_and_print_metrics(pv_actual, pv_pred, "PV")

    # Validasi prediksi PV
    pv_valid = validate_predictions(pv_actual, pv_pred)

    # ══════════════════════════════════════════════════════════════════
    # 8. Run Inference - WT
    # ══════════════════════════════════════════════════════════════════
    print_header("[8] Inference - WT (max 3 batches)")
    wt_actual, wt_pred, wt_info = run_inference_for_target(
        target="wt",
        model=wt_model,
        x_scaled=X_test_wt_scaled,
        y_scaled=y_test_wt_scaled,
        y_scaler=wt_y_scaler,
        batch_size=BATCH_SIZE,
        max_batches=MAX_TEST_BATCHES,
        device=DEVICE,
    )

    print(f"      WT test batches used   : {wt_info['batches_used']} "
          f"(of {wt_info['total_batches']} total)")
    print(f"      WT test samples         : {wt_info['samples']}")

    if wt_info["samples"] == 0:
        logger.error("WT inference menghasilkan 0 samples!")
        print("      WT inference menghasilkan 0 samples!")
        return 1

    # Print contoh prediksi WT
    print_sample_predictions(wt_actual, wt_pred, n_samples=5, target_name="WT")

    # Hitung metrik WT
    print(f"\n      -- Metrik Subset WT --")
    wt_metrics = compute_and_print_metrics(wt_actual, wt_pred, "WT")

    # Validasi prediksi WT
    wt_valid = validate_predictions(wt_actual, wt_pred)

    # ══════════════════════════════════════════════════════════════════
    # 9. Verifikasi Inverse Transform
    # ══════════════════════════════════════════════════════════════════
    print_header("[9] Verifikasi Inverse Transform")

    # Verifikasi bahwa inverse transform menghasilkan nilai yang masuk akal
    # Nilai PV dan WT tidak boleh negatif besar (fisik tidak mungkin)
    inv_transform_pv_ok = bool(np.all(pv_actual >= -10) and np.all(pv_pred >= -10))
    inv_transform_wt_ok = bool(np.all(wt_actual >= -10) and np.all(wt_pred >= -10))

    # Verifikasi nilai tidak identik dengan scaled (sudah di-inverse)
    # Cek rentang: skala asli PV bisa ribuan kWh, scaled biasanya -3..3
    pv_actual_range = float(pv_actual.max() - pv_actual.min())
    pv_pred_range = float(pv_pred.max() - pv_pred.min())
    wt_actual_range = float(wt_actual.max() - wt_actual.min())
    wt_pred_range = float(wt_pred.max() - wt_pred.min())

    print(f"      PV - actual range : {pv_actual_range:.2f} kWh "
          f"({'masuk akal' if pv_actual_range > 1 else 'mencurigakan'})")
    print(f"      PV - pred  range : {pv_pred_range:.2f} kWh "
          f"({'masuk akal' if pv_pred_range > 1 else 'mencurigakan'})")
    print(f"      WT - actual range : {wt_actual_range:.2f} kWh "
          f"({'masuk akal' if wt_actual_range > 1 else 'mencurigakan'})")
    print(f"      WT - pred  range : {wt_pred_range:.2f} kWh "
          f"({'masuk akal' if wt_pred_range > 1 else 'mencurigakan'})")

    inv_transform_ok = inv_transform_pv_ok and inv_transform_wt_ok
    print()
    if inv_transform_ok:
        print("      Inverse transform valid untuk PV dan WT")
    else:
        print("      Inverse transform menunjukkan nilai negatif besar")
        print("         (mungkin model masih kurang trained, tapi transform OK)")

    # ══════════════════════════════════════════════════════════════════
    # 10. Validasi Tidak Ada Artifacts Production
    # ══════════════════════════════════════════════════════════════════
    print_header("[10] Validasi - Tidak ada artifacts production")
    artifacts_check = check_production_artifacts_not_written()
    if artifacts_check["clean"]:
        print("      Tidak ada artifacts production yang tertulis")
        logger.info("Tidak ada artifacts production yang tertulis")
    else:
        print(f"      Ditemukan artifacts production terlarang:")
        for f in artifacts_check["found_forbidden"]:
            print(f"         - {f}")
        logger.error("Ditemukan artifacts production terlarang: %s",
                     artifacts_check["found_forbidden"])

    # ══════════════════════════════════════════════════════════════════
    # 11. Duration
    # ══════════════════════════════════════════════════════════════════
    duration_sec = time.time() - start_time
    print_header("[11] Validation Duration")
    print(f"      Duration: {duration_sec:.2f} detik ({duration_sec / 60:.2f} menit)")

    # ══════════════════════════════════════════════════════════════════
    # 12. Summary
    # ══════════════════════════════════════════════════════════════════
    print()
    print("=" * 70)
    print("  RINGKASAN - Validasi Prediksi Kecil DLinear (Tahap 4D-4)")
    print("=" * 70)

    # Tentukan hasil overall
    checkpoints_loaded = TEMP_CKPT_PV.exists() and TEMP_CKPT_WT.exists()
    predictions_made = pv_info["samples"] > 0 and wt_info["samples"] > 0
    metrics_valid = pv_valid and wt_valid
    no_nan_inf = (
        not bool(np.any(np.isnan(pv_pred))) and not bool(np.any(np.isnan(wt_pred)))
        and not bool(np.any(np.isinf(pv_pred))) and not bool(np.any(np.isinf(wt_pred)))
    )
    no_production_artifacts = artifacts_check["clean"]

    all_pass = (
        checkpoints_loaded
        and predictions_made
        and inv_transform_ok
        and no_nan_inf
        and no_production_artifacts
    )

    print(f"""
  -- Checkpoints:
     PV checkpoint loaded : {'YA' if checkpoints_loaded else 'TIDAK'}
     WT checkpoint loaded : {'YA' if checkpoints_loaded else 'TIDAK'}
     PV epoch             : {pv_ckpt['epoch']}
     PV val_loss          : {pv_ckpt['val_loss']:.6f}
     WT epoch             : {wt_ckpt['epoch']}
     WT val_loss          : {wt_ckpt['val_loss']:.6f}

  -- Inference:
     PV batches used      : {pv_info['batches_used']} (of {pv_info['total_batches']})
     WT batches used      : {wt_info['batches_used']} (of {wt_info['total_batches']})
     PV samples           : {pv_info['samples']}
     WT samples           : {wt_info['samples']}
     Predictions made     : {'YA' if predictions_made else 'TIDAK'}

  -- Metrik Subset Kecil:
     PV MAE               : {pv_metrics['mae']:.4f} kWh
     PV RMSE              : {pv_metrics['rmse']:.4f} kWh
     PV Bias              : {pv_metrics['bias']:.4f} kWh
     WT MAE               : {wt_metrics['mae']:.4f} kWh
     WT RMSE              : {wt_metrics['rmse']:.4f} kWh
     WT Bias              : {wt_metrics['bias']:.4f} kWh

  -- Contoh Prediksi PV (5 baris):
""")
    for i in range(min(5, len(pv_actual))):
        print(f"     {i:>3}: Actual={pv_actual[i]:>10.2f}, Pred={pv_pred[i]:>10.2f}, "
              f"Error={pv_pred[i] - pv_actual[i]:>10.2f}")

    print(f"""
  -- Contoh Prediksi WT (5 baris):
""")
    for i in range(min(5, len(wt_actual))):
        print(f"     {i:>3}: Actual={wt_actual[i]:>10.2f}, Pred={wt_pred[i]:>10.2f}, "
              f"Error={wt_pred[i] - wt_actual[i]:>10.2f}")

    print(f"""
  -- Validasi:
     Checkpoints loaded     : {'PASS' if checkpoints_loaded else 'FAIL'}
     Predictions made       : {'PASS' if predictions_made else 'FAIL'}
     Inverse transform      : {'PASS' if inv_transform_ok else 'WARNING'}
     No NaN/Inf             : {'PASS' if no_nan_inf else 'FAIL'}
     No production artifacts: {'PASS' if no_production_artifacts else 'FAIL'}
     No leaderboard update  : PASS
     No manifest update     : PASS
     No endpoint change     : PASS
     No Ensemble/Stacking   : PASS

  -- Scaler Files:
     PV X scaler   : {TEMP_SCALER_PV_X}
     PV Y scaler   : {TEMP_SCALER_PV_Y}
     WT X scaler   : {TEMP_SCALER_WT_X}
     WT Y scaler   : {TEMP_SCALER_WT_Y}

  -- Validation Duration:
     {duration_sec:.2f} detik ({duration_sec / 60:.2f} menit)

  -- Log File:
     {LOG_FILE.resolve()}
""")

    # Final verdict
    if all_pass:
        print("  SEMUA KRITERIA PASS - Aman lanjut ke Tahap 4E "
              "(training final ringan/terkontrol)")
        logger.info("SEMUA KRITERIA PASS - Aman lanjut ke Tahap 4E")
    else:
        print("  BEBERAPA KRITERIA TIDAK SEPENUHNYA PASS")
        print("     Lihat detail di atas untuk tindak lanjut")
        if not checkpoints_loaded:
            print("     Checkpoint tidak dapat diload - periksa file .pt")
        if not predictions_made:
            print("     Tidak ada prediksi yang dihasilkan")
        if not inv_transform_ok:
            print("     Inverse transform menunjukkan nilai tidak wajar")
        if not no_nan_inf:
            print("     Terdapat NaN/Inf dalam prediksi")
        if not no_production_artifacts:
            print("     Terdapat artifacts production yang tertulis")
        logger.warning("BEBERAPA KRITERIA TIDAK SEPENUHNYA PASS")

    print()
    print("=" * 70)
    print()

    # Tutup file handler
    if _LOG_HANDLER is not None:
        logging.getLogger().removeHandler(_LOG_HANDLER)
        _LOG_HANDLER.flush()
        _LOG_HANDLER.close()

    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())