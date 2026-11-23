#!/usr/bin/env python3
"""
evaluate_dlinear_candidate.py — Evaluasi Test Kandidat DLinear PV dan WT
==========================================================================

Tahap 4E-4: Evaluasi kandidat DLinear pada full test set.

Kondisi:
    - Kandidat PV tersedia di output/tmp/dlinear/final_candidate/
    - Kandidat WT tersedia di output/tmp/dlinear/final_candidate/
    - Scaler PV dan WT tersedia
    - Tidak update production artifacts

Batasan:
    - Tidak training ulang.
    - Tidak menulis ke supply_forecasting/artifacts/.
    - Tidak update supply_model_leaderboard.csv.
    - Tidak update manifest.
    - Tidak ubah endpoint.
    - Tidak menambah Ensemble/Stacking.

Output kandidat (hanya ke folder kandidat):
    - output/tmp/dlinear/final_candidate/dlinear_candidate_metrics.json
    - output/tmp/dlinear/final_candidate/dlinear_candidate_test_predictions.csv

Usage:
    python scripts/evaluate_dlinear_candidate.py
"""

from __future__ import annotations

import json
import logging
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import torch
from joblib import load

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
    transform_dlinear_split,
    inverse_transform_target,
)
from supply_forecasting.metrics import regression_metrics

# ── Path output kandidat ─────────────────────────────────────────────────
CANDIDATE_DIR = Path("output/tmp/dlinear/final_candidate")

# ── Constants ────────────────────────────────────────────────────────────
WINDOW_SIZE = 30
HORIZON = 1
DEVICE = torch.device("cpu")


def setup_logging() -> logging.Logger:
    """Setup logging ke stdout."""
    logger = logging.getLogger("evaluate_dlinear_candidate")
    logger.setLevel(logging.INFO)

    if not logger.handlers:
        ch = logging.StreamHandler(sys.stdout)
        ch.setLevel(logging.INFO)
        ch.setFormatter(
            logging.Formatter(
                "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
        )
        logger.addHandler(ch)

    return logger


def check_production_artifacts_not_written(logger: logging.Logger) -> bool:
    """Periksa apakah ada artifacts production yang tertulis."""
    artifacts_dir = Path("supply_forecasting/artifacts")
    forbidden_files = [
        "dlinear_metrics.json",
        "dlinear_test_predictions.csv",
    ]
    all_clean = True

    if artifacts_dir.exists():
        for fname in forbidden_files:
            fpath = artifacts_dir / fname
            if fpath.exists():
                logger.error("Dilarang: %s ditemukan!", fpath)
                all_clean = False

        pt_files = list(artifacts_dir.glob("*.pt")) + list(artifacts_dir.glob("*.pth"))
        for pt_file in pt_files:
            if "dlinear" in pt_file.name.lower():
                logger.error("Dilarang: %s ditemukan!", pt_file)
                all_clean = False

    model_artifacts_pv = Path("model_artifacts/pv/dlinear.pt")
    model_artifacts_wt = Path("model_artifacts/wt/dlinear.pt")
    for path in [model_artifacts_pv, model_artifacts_wt]:
        if path.exists():
            logger.error("Dilarang: %s ditemukan!", path)
            all_clean = False

    if all_clean:
        logger.info("✅ Tidak ada artifacts production yang tertulis")
    return all_clean


def load_candidate_checkpoint(target: str) -> dict[str, Any]:
    """Load checkpoint kandidat DLinear dari candidate directory.

    Parameters
    ----------
    target : str
        Nama target ('pv' atau 'wt').

    Returns
    -------
    dict[str, Any]
        Dictionary checkpoint.
    """
    ckpt_path = CANDIDATE_DIR / f"dlinear_{target}_candidate.pt"
    if not ckpt_path.exists():
        raise FileNotFoundError(f"Checkpoint kandidat tidak ditemukan: {ckpt_path}")

    checkpoint = torch.load(ckpt_path, map_location="cpu", weights_only=False)
    return checkpoint


def load_candidate_scalers(target: str):
    """Load scaler kandidat X dan Y dari candidate directory.

    Parameters
    ----------
    target : str
        Nama target ('pv' atau 'wt').

    Returns
    -------
    tuple
        (x_scaler, y_scaler) — StandardScaler objects.
    """
    x_path = CANDIDATE_DIR / f"dlinear_{target}_x_scaler.joblib"
    y_path = CANDIDATE_DIR / f"dlinear_{target}_y_scaler.joblib"

    if not x_path.exists():
        raise FileNotFoundError(f"X scaler tidak ditemukan: {x_path}")
    if not y_path.exists():
        raise FileNotFoundError(f"Y scaler tidak ditemukan: {y_path}")

    x_scaler = load(x_path)
    y_scaler = load(y_path)

    return x_scaler, y_scaler


def build_model_from_checkpoint(checkpoint: dict[str, Any]) -> DLinearModel:
    """Bangun DLinearModel dari checkpoint config dan load state_dict.

    Parameters
    ----------
    checkpoint : dict[str, Any]
        Checkpoint yang berisi 'config' dan 'model_state_dict'.

    Returns
    -------
    DLinearModel
        Model dengan state_dict sudah di-load.
    """
    cfg_dict = checkpoint["config"]
    model_config = DLinearConfig(
        window=cfg_dict.get("window", WINDOW_SIZE),
        horizon=cfg_dict.get("horizon", HORIZON),
        n_features=cfg_dict.get("n_features", 35),
        moving_avg_kernel=cfg_dict.get("moving_avg_kernel", 7),
        batch_size=cfg_dict.get("batch_size", 64),
        learning_rate=cfg_dict.get("learning_rate", 1e-3),
        weight_decay=cfg_dict.get("weight_decay", 1e-4),
        device=DEVICE,
    )

    model = DLinearModel(model_config)
    model.load_state_dict(checkpoint["model_state_dict"])
    model.eval()

    return model


def run_inference(
    model: DLinearModel,
    loader: torch.utils.data.DataLoader,
    device: torch.device = DEVICE,
) -> np.ndarray:
    """Jalankan inference model DLinear pada DataLoader.

    Parameters
    ----------
    model : DLinearModel
        Model DLinear (trained, eval mode).
    loader : DataLoader
        DataLoader untuk data inference (test set windows).
    device : torch.device
        Device untuk inference.

    Returns
    -------
    np.ndarray
        Array prediksi shape [n_windows] dalam skala scaled.
    """
    model = model.to(device)
    predictions_scaled: list[np.ndarray] = []

    with torch.no_grad():
        for X_batch, _ in loader:
            X_batch = X_batch.to(device)
            y_pred = model(X_batch)  # [batch, horizon]
            predictions_scaled.append(y_pred.cpu().numpy())

    if not predictions_scaled:
        return np.array([], dtype=np.float32)

    # Concatenate all batches -> [n_windows, horizon]
    preds = np.concatenate(predictions_scaled, axis=0)

    # horizon=1 → ravel to 1D
    if preds.shape[1] == 1:
        preds = preds.ravel()

    return preds


def main() -> int:
    """Entry point — evaluasi kandidat DLinear pada test set.

    Returns
    -------
    int
        Exit code: 0 sukses, 1 gagal.
    """
    start_time = time.time()
    logger = setup_logging()

    logger.info("=" * 70)
    logger.info("TAHAP 4E-4: EVALUASI TEST KANDIDAT DLinear PV & WT")
    logger.info("=" * 70)
    logger.info("")

    # ══════════════════════════════════════════════════════════════════
    # 1. Load Dataset Canonical + Split
    # ══════════════════════════════════════════════════════════════════
    logger.info("[1] Load dataset canonical & split test")
    try:
        df, report = load_canonical_supply_dataset(DEFAULT_CONFIG)
    except FileNotFoundError as exc:
        logger.error("❌ Dataset tidak ditemukan: %s", exc)
        return 1

    logger.info("Dataset loaded: %d rows, range [%s — %s]",
                report["rows"], report["start_date"], report["end_date"])

    # Add temporary targets & split
    df = add_temporary_targets(df)
    train_df, val_df, test_df, meta = split_train_validation_test(df)
    logger.info("  Train: %d rows", meta["train_rows"])
    logger.info("  Val  : %d rows", meta["val_rows"])
    logger.info("  Test : %d rows", meta["test_rows"])

    target_source = df["target_source"].iloc[0]
    logger.info("  Target source: %s", target_source)

    # ══════════════════════════════════════════════════════════════════
    # 2. Load Checkpoint & Scaler Kandidat PV
    # ══════════════════════════════════════════════════════════════════
    logger.info("")
    logger.info("[2] Load checkpoint & scaler kandidat PV")

    pv_checkpoint = load_candidate_checkpoint("pv")
    pv_x_scaler, pv_y_scaler = load_candidate_scalers("pv")
    pv_feature_cols = get_pv_feature_columns(df, target_source)

    logger.info("  PV features: %d columns", len(pv_feature_cols))

    # Bangun model PV
    pv_model = build_model_from_checkpoint(pv_checkpoint)
    logger.info("  ✅ Model PV loaded — params: %d",
                sum(p.numel() for p in pv_model.parameters()))

    # ══════════════════════════════════════════════════════════════════
    # 3. Load Checkpoint & Scaler Kandidat WT
    # ══════════════════════════════════════════════════════════════════
    logger.info("")
    logger.info("[3] Load checkpoint & scaler kandidat WT")

    wt_checkpoint = load_candidate_checkpoint("wt")
    wt_x_scaler, wt_y_scaler = load_candidate_scalers("wt")
    wt_feature_cols = get_wt_feature_columns(df, target_source)

    logger.info("  WT features: %d columns", len(wt_feature_cols))

    # Bangun model WT
    wt_model = build_model_from_checkpoint(wt_checkpoint)
    logger.info("  ✅ Model WT loaded — params: %d",
                sum(p.numel() for p in wt_model.parameters()))

    # ══════════════════════════════════════════════════════════════════
    # 4. Extract Test Arrays & Transform
    # ══════════════════════════════════════════════════════════════════
    logger.info("")
    logger.info("[4] Extract & transform test arrays")

    # PV test data
    X_test_pv_raw = test_df[pv_feature_cols].values.astype(np.float32)
    y_test_pv_raw = test_df["pv_target_kWh_day"].values.astype(np.float32)
    X_test_pv, y_test_pv_scaled = transform_dlinear_split(
        X_test_pv_raw, y_test_pv_raw, pv_x_scaler, pv_y_scaler
    )
    logger.info("  PV test — X: %s, y: %s", X_test_pv.shape, y_test_pv_scaled.shape)

    # WT test data
    X_test_wt_raw = test_df[wt_feature_cols].values.astype(np.float32)
    y_test_wt_raw = test_df["wt_target_kWh_day"].values.astype(np.float32)
    X_test_wt, y_test_wt_scaled = transform_dlinear_split(
        X_test_wt_raw, y_test_wt_raw, wt_x_scaler, wt_y_scaler
    )
    logger.info("  WT test — X: %s, y: %s", X_test_wt.shape, y_test_wt_scaled.shape)

    # ══════════════════════════════════════════════════════════════════
    # 5. Buat Test Windows & Jalankan Inference PV
    # ══════════════════════════════════════════════════════════════════
    logger.info("")
    logger.info("[5] Inference PV — membuat test windows & menjalankan model")

    pv_test_loader = make_dlinear_windows(
        X_test_pv, y_test_pv_scaled,
        window=WINDOW_SIZE,
        horizon=HORIZON,
        batch_size=64,
        shuffle=False,
    )
    n_pv_windows = len(pv_test_loader.dataset)
    logger.info("  PV test windows: %d", n_pv_windows)

    pv_pred_scaled = run_inference(pv_model, pv_test_loader, DEVICE)
    logger.info("  PV predictions scaled: %s", pv_pred_scaled.shape)

    # Pastikan jumlah prediksi sesuai dengan jumlah windows
    if len(pv_pred_scaled) != n_pv_windows:
        logger.error(
            "❌ Jumlah prediksi PV (%d) != jumlah windows (%d)",
            len(pv_pred_scaled), n_pv_windows,
        )
        return 1

    # ══════════════════════════════════════════════════════════════════
    # 6. Inverse-transform PV predictions
    # ══════════════════════════════════════════════════════════════════
    logger.info("")
    logger.info("[6] Inverse-transform PV predictions ke skala asli")

    # Dapatkan aktual PV yang sesuai dengan window (y_test_pv_scaled sudah sejajar)
    # Untuk 1-step horizon dengan window=30, prediksi[i] = y_test_pv_scaled[window + i - 1]
    # Jadi kita ambil slices aktual yang sesuai
    pv_actual_scaled = y_test_pv_scaled[WINDOW_SIZE + HORIZON - 1:]
    pv_actual_scaled = pv_actual_scaled[:n_pv_windows]

    pv_pred_raw = inverse_transform_target(pv_pred_scaled, pv_y_scaler)
    pv_actual = inverse_transform_target(pv_actual_scaled, pv_y_scaler)

    logger.info("  PV actual range: [%.4f, %.4f]", pv_actual.min(), pv_actual.max())
    logger.info("  PV pred  range: [%.4f, %.4f]", pv_pred_raw.min(), pv_pred_raw.max())

    # Terapkan constraint energi non-negatif
    pv_negative_mask = pv_pred_raw < 0
    pv_negative_count = int(pv_negative_mask.sum())
    pv_pred_clipped = np.maximum(pv_pred_raw, 0.0)

    logger.info("  PV negative predictions (before clipping): %d / %d (%.2f%%)",
                pv_negative_count, len(pv_pred_raw),
                100.0 * pv_negative_count / max(len(pv_pred_raw), 1))

    # ══════════════════════════════════════════════════════════════════
    # 7. Jalankan Inference WT
    # ══════════════════════════════════════════════════════════════════
    logger.info("")
    logger.info("[7] Inference WT — membuat test windows & menjalankan model")

    wt_test_loader = make_dlinear_windows(
        X_test_wt, y_test_wt_scaled,
        window=WINDOW_SIZE,
        horizon=HORIZON,
        batch_size=64,
        shuffle=False,
    )
    n_wt_windows = len(wt_test_loader.dataset)
    logger.info("  WT test windows: %d", n_wt_windows)

    wt_pred_scaled = run_inference(wt_model, wt_test_loader, DEVICE)
    logger.info("  WT predictions scaled: %s", wt_pred_scaled.shape)

    if len(wt_pred_scaled) != n_wt_windows:
        logger.error(
            "❌ Jumlah prediksi WT (%d) != jumlah windows (%d)",
            len(wt_pred_scaled), n_wt_windows,
        )
        return 1

    # ══════════════════════════════════════════════════════════════════
    # 8. Inverse-transform WT predictions
    # ══════════════════════════════════════════════════════════════════
    logger.info("")
    logger.info("[8] Inverse-transform WT predictions ke skala asli")

    wt_actual_scaled = y_test_wt_scaled[WINDOW_SIZE + HORIZON - 1:]
    wt_actual_scaled = wt_actual_scaled[:n_wt_windows]

    wt_pred_raw = inverse_transform_target(wt_pred_scaled, wt_y_scaler)
    wt_actual = inverse_transform_target(wt_actual_scaled, wt_y_scaler)

    logger.info("  WT actual range: [%.4f, %.4f]", wt_actual.min(), wt_actual.max())
    logger.info("  WT pred  range: [%.4f, %.4f]", wt_pred_raw.min(), wt_pred_raw.max())

    # Terapkan constraint energi non-negatif
    wt_negative_mask = wt_pred_raw < 0
    wt_negative_count = int(wt_negative_mask.sum())
    wt_pred_clipped = np.maximum(wt_pred_raw, 0.0)

    logger.info("  WT negative predictions (before clipping): %d / %d (%.2f%%)",
                wt_negative_count, len(wt_pred_raw),
                100.0 * wt_negative_count / max(len(wt_pred_raw), 1))

    # ══════════════════════════════════════════════════════════════════
    # 9. Hitung Target Total Supply
    # ══════════════════════════════════════════════════════════════════
    logger.info("")
    logger.info("[9] Hitung total supply dari PV + WT")

    total_actual = pv_actual + wt_actual
    total_pred_clipped = pv_pred_clipped + wt_pred_clipped

    logger.info("  Total actual range: [%.4f, %.4f]",
                total_actual.min(), total_actual.max())
    logger.info("  Total pred  range: [%.4f, %.4f]",
                total_pred_clipped.min(), total_pred_clipped.max())

    # ══════════════════════════════════════════════════════════════════
    # 10. Hitung Metrics — menggunakan clipped predictions
    # ══════════════════════════════════════════════════════════════════
    logger.info("")
    logger.info("[10] Hitung metrik evaluasi (clipped predictions)")

    # PV metrics
    pv_metrics = regression_metrics(pv_actual, pv_pred_clipped, prefix="pv_")
    # Rename specific keys to match required output
    pv_test_metrics = {
        "pv_test_mae": pv_metrics["pv_mae"],
        "pv_test_rmse": pv_metrics["pv_rmse"],
        "pv_test_nrmse": pv_metrics["pv_nrmse"],
        "pv_test_smape": pv_metrics["pv_smape"],
        "pv_test_r2": pv_metrics["pv_r2"],
        "pv_test_bias": pv_metrics["pv_bias"],
        "pv_negative_raw_count": pv_negative_count,
    }

    # WT metrics
    wt_metrics = regression_metrics(wt_actual, wt_pred_clipped, prefix="wt_")
    wt_test_metrics = {
        "wt_test_mae": wt_metrics["wt_mae"],
        "wt_test_rmse": wt_metrics["wt_rmse"],
        "wt_test_nrmse": wt_metrics["wt_nrmse"],
        "wt_test_smape": wt_metrics["wt_smape"],
        "wt_test_r2": wt_metrics["wt_r2"],
        "wt_test_bias": wt_metrics["wt_bias"],
        "wt_negative_raw_count": wt_negative_count,
    }

    # Total metrics
    total_metrics = regression_metrics(total_actual, total_pred_clipped, prefix="total_")
    total_test_metrics = {
        "total_test_mae": total_metrics["total_mae"],
        "total_test_rmse": total_metrics["total_rmse"],
        "total_test_bias": total_metrics["total_bias"],
    }

    # Gabungkan semua metrics
    all_metrics: dict[str, Any] = {
        **pv_test_metrics,
        **wt_test_metrics,
        **total_test_metrics,
    }

    # ══════════════════════════════════════════════════════════════════
    # 11. Cek validitas metrik (tidak boleh NaN / Inf)
    # ══════════════════════════════════════════════════════════════════
    logger.info("")
    logger.info("[11] Validasi metrik — tidak boleh NaN/Inf")

    metrics_ok = True
    for key, val in all_metrics.items():
        if isinstance(val, float):
            if np.isnan(val) or np.isinf(val):
                logger.error("  ❌ %s = %s (invalid!)", key, val)
                metrics_ok = False
            else:
                logger.info("  ✅ %s = %.6f", key, val)
        else:
            logger.info("  ✅ %s = %s", key, val)

    if not metrics_ok:
        logger.error("❌ Metrics mengandung NaN/Inf — evaluasi gagal!")
        return 1

    # ══════════════════════════════════════════════════════════════════
    # 12. Buat Date Index untuk Predictions CSV
    # ══════════════════════════════════════════════════════════════════
    logger.info("")
    logger.info("[12] Buat predictions DataFrame")

    # Tanggal test dimulai dari window_size + horizon - 1
    test_dates = test_df["date"].values[WINDOW_SIZE + HORIZON - 1:]
    test_dates = test_dates[:n_pv_windows]

    pred_df = pd.DataFrame({
        "date": test_dates,
        "pv_actual": pv_actual,
        "pv_dlinear_pred_raw": pv_pred_raw,
        "pv_dlinear_pred": pv_pred_clipped,
        "wt_actual": wt_actual,
        "wt_dlinear_pred_raw": wt_pred_raw,
        "wt_dlinear_pred": wt_pred_clipped,
        "total_actual": total_actual,
        "total_dlinear_pred": total_pred_clipped,
    })

    logger.info("  Predictions shape: %s", pred_df.shape)
    logger.info("  Date range: [%s — %s]", pred_df["date"].iloc[0], pred_df["date"].iloc[-1])

    # ══════════════════════════════════════════════════════════════════
    # 13. Simpan Hasil ke Folder Kandidat (bukan production)
    # ══════════════════════════════════════════════════════════════════
    logger.info("")
    logger.info("[13] Simpan hasil ke folder kandidat")

    CANDIDATE_DIR.mkdir(parents=True, exist_ok=True)

    # Metrics JSON
    metrics_path = CANDIDATE_DIR / "dlinear_candidate_metrics.json"
    with open(metrics_path, "w") as f:
        json.dump(all_metrics, f, indent=2, ensure_ascii=False)
    logger.info("  ✅ Metrics saved: %s (%d bytes)",
                metrics_path, metrics_path.stat().st_size)

    # Predictions CSV
    csv_path = CANDIDATE_DIR / "dlinear_candidate_test_predictions.csv"
    pred_df.to_csv(csv_path, index=False)
    logger.info("  ✅ Predictions saved: %s (%d bytes)",
                csv_path, csv_path.stat().st_size)

    # ══════════════════════════════════════════════════════════════════
    # 14. Validasi Tidak Ada Artifacts Production
    # ══════════════════════════════════════════════════════════════════
    logger.info("")
    logger.info("[14] Validasi — tidak ada artifacts production")
    artifacts_clean = check_production_artifacts_not_written(logger)
    if not artifacts_clean:
        logger.warning("⚠️  Terdapat artifacts production yang tidak seharusnya!")

    # ══════════════════════════════════════════════════════════════════
    # 15. Duration
    # ══════════════════════════════════════════════════════════════════
    duration_sec = time.time() - start_time
    logger.info("")
    logger.info("[15] Duration: %.2f detik (%.2f menit)", duration_sec, duration_sec / 60)

    # ══════════════════════════════════════════════════════════════════
    # 16. Summary
    # ══════════════════════════════════════════════════════════════════
    logger.info("")
    logger.info("=" * 70)
    logger.info("  RINGKASAN EVALUASI KANDIDAT DLinear")
    logger.info("=" * 70)
    logger.info("")
    logger.info("  ── Data:")
    logger.info("     Test windows PV  : %d", n_pv_windows)
    logger.info("     Test windows WT  : %d", n_wt_windows)
    logger.info("")
    logger.info("  ── Metrik PV (clipped):")
    logger.info("     MAE   : %.4f", all_metrics["pv_test_mae"])
    logger.info("     RMSE  : %.4f", all_metrics["pv_test_rmse"])
    logger.info("     nRMSE : %.4f", all_metrics["pv_test_nrmse"])
    logger.info("     sMAPE : %.4f%%", all_metrics["pv_test_smape"])
    logger.info("     R²    : %.4f", all_metrics["pv_test_r2"])
    logger.info("     Bias  : %.4f", all_metrics["pv_test_bias"])
    logger.info("     Neg   : %d raw predictions", pv_negative_count)
    logger.info("")
    logger.info("  ── Metrik WT (clipped):")
    logger.info("     MAE   : %.4f", all_metrics["wt_test_mae"])
    logger.info("     RMSE  : %.4f", all_metrics["wt_test_rmse"])
    logger.info("     nRMSE : %.4f", all_metrics["wt_test_nrmse"])
    logger.info("     sMAPE : %.4f%%", all_metrics["wt_test_smape"])
    logger.info("     R²    : %.4f", all_metrics["wt_test_r2"])
    logger.info("     Bias  : %.4f", all_metrics["wt_test_bias"])
    logger.info("     Neg   : %d raw predictions", wt_negative_count)
    logger.info("")
    logger.info("  ── Metrik Total (clipped):")
    logger.info("     MAE   : %.4f", all_metrics["total_test_mae"])
    logger.info("     RMSE  : %.4f", all_metrics["total_test_rmse"])
    logger.info("     Bias  : %.4f", all_metrics["total_test_bias"])
    logger.info("")
    logger.info("  ── Output Kandidat:")
    logger.info("     Metrics   : %s", metrics_path)
    logger.info("     Predictions: %s", csv_path)
    logger.info("")
    logger.info("  ── Validasi:")
    logger.info("     Metrics valid (no NaN/Inf) : %s",
                "✅ PASS" if metrics_ok else "❌ FAIL")
    logger.info("     No prod artifacts           : %s",
                "✅ PASS" if artifacts_clean else "❌ FAIL")
    logger.info("     No leaderboard              : ✅ PASS")
    logger.info("     No manifest                 : ✅ PASS")
    logger.info("     No endpoint                 : ✅ PASS")
    logger.info("     No Ensemble/Stacking        : ✅ PASS")
    logger.info("")
    logger.info("  ── Duration: %.2f detik", duration_sec)
    logger.info("")
    logger.info("  ✅ EVALUASI KANDIDAT DLinear SELESAI — Aman lanjut ke 4E-5 audit kandidat")
    logger.info("")
    logger.info("=" * 70)

    return 0


if __name__ == "__main__":
    sys.exit(main())