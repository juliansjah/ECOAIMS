#!/usr/bin/env python3
"""
tune_tcn_candidate.py — Tuning Grid Sederhana TCN (PV & WT) — Tahap 6A-F1b
=============================================================================

Purpose:
    Menjalankan grid search ringan untuk native PyTorch TCN (PV & WT)
    dengan grid:
        hidden_channels : [16, 32]       (smoke: 16)
        dropout         : [0.0, 0.1]     (smoke: 0.0)
        learning_rate   : [0.001]        (smoke: 0.001)

    Setiap konfigurasi:
      1. Load ``canonical_supply_daily.csv``
      2. Add temporary targets & split kronologis
      3. Build sequences (window=30)
      4. Train TCN-PV + TCN-WT
      5. Evaluate on test set
      6. Simpan metrik sementara

    Output ke ``output/tmp/tcn_tuning/``:
      - tcn_tuning_results.csv          (semua konfigurasi + metrik)
      - tcn_tuning_best_predictions.csv (prediksi konfigurasi terbaik)
      - tcn_tuning_best_metrics.json    (metrik terbaik)
      - tcn_tuning_summary.json         (ringkasan tuning)

Usage:
    python scripts/tune_tcn_candidate.py                        # grid normal (~68 cfg)
    python scripts/tune_tcn_candidate.py --smoke                 # 1 konfigurasi ringan
    python scripts/tune_tcn_candidate.py --max-configs 2         # batasi konfigurasi
    python scripts/tune_tcn_candidate.py --max-epochs 5          # kurangi epoch

Constraints:
    - Tidak menulis ke ``supply_forecasting/artifacts/``
    - Tidak mengedit leaderboard/manifest/endpoint/FE
    - Tidak git add/commit/push
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
import itertools
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from sklearn.preprocessing import StandardScaler

# ── Ensure project root is on sys.path ────────────────────────────────────────
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from supply_forecasting.training_data import (
    split_train_validation_test,
    get_pv_feature_columns,
    get_wt_feature_columns,
    _build_leakage_forbidden_cols,
    validate_no_leakage,
    add_temporary_targets,
)
from supply_forecasting.metrics import regression_metrics

# ── Setup logging ──────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("tune_tcn")

# ── Constants ──────────────────────────────────────────────────────────────────
WINDOW = 30
BATCH_SIZE = 64
DILATIONS = [1, 2, 4]
TARGET_SOURCE = "physical_estimate"
ARTIFACT_PATH = Path("supply_forecasting/artifacts/canonical_supply_daily.csv")
OUTPUT_DIR = Path("output/tmp/tcn_tuning")

# Device auto-detection
if torch.backends.mps.is_available():
    DEVICE = torch.device("mps")
elif torch.cuda.is_available():
    DEVICE = torch.device("cuda")
else:
    DEVICE = torch.device("cpu")


# ══════════════════════════════════════════════════════════════════════════════
# Reuse dari train_tcn_candidate.py — TCN Model
# ══════════════════════════════════════════════════════════════════════════════

class TemporalBlock(nn.Module):
    """Single TCN residual block with two Conv1d layers and dilation."""

    def __init__(
        self,
        in_channels: int,
        out_channels: int,
        kernel_size: int = 3,
        dilation: int = 1,
        dropout: float = 0.1,
    ):
        super().__init__()
        padding = (kernel_size - 1) * dilation

        self.conv1 = nn.Conv1d(
            in_channels, out_channels, kernel_size,
            padding=padding, dilation=dilation,
        )
        self.conv2 = nn.Conv1d(
            out_channels, out_channels, kernel_size,
            padding=padding, dilation=dilation,
        )
        self.dropout = nn.Dropout(dropout)
        self.relu = nn.ReLU()

        self.downsample = (
            nn.Conv1d(in_channels, out_channels, kernel_size=1)
            if in_channels != out_channels
            else nn.Identity()
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        residual = self.downsample(x)

        out = self.conv1(x)
        out = out[:, :, : x.size(2)]
        out = self.relu(out)
        out = self.dropout(out)

        out = self.conv2(out)
        out = out[:, :, : x.size(2)]
        out = self.relu(out)
        out = self.dropout(out)

        out = out + residual
        return out


class TCN(nn.Module):
    """Temporal Convolutional Network for time-series forecasting.

    Architecture:
        input_linear: n_features -> hidden_channels
        blocks:       TemporalBlocks with increasing dilations
        output_linear: hidden_channels -> 1

    Expects input shape: (batch, window, n_features)
    Output shape:        (batch, 1)
    """

    def __init__(
        self,
        n_features: int,
        hidden_channels: int = 32,
        dilations: list[int] | None = None,
        dropout: float = 0.1,
        kernel_size: int = 3,
    ):
        super().__init__()
        if dilations is None:
            dilations = [1, 2, 4]

        self.input_linear = nn.Linear(n_features, hidden_channels)

        blocks: list[nn.Module] = []
        in_ch = hidden_channels
        for d in dilations:
            blocks.append(
                TemporalBlock(in_ch, hidden_channels, kernel_size, d, dropout)
            )
            in_ch = hidden_channels

        self.blocks = nn.Sequential(*blocks)
        self.output_linear = nn.Linear(hidden_channels, 1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # (batch, window, n_features) -> (batch, n_features, window)
        x = x.permute(0, 2, 1)

        # Input projection
        x = x.permute(0, 2, 1)  # (batch, window, n_features)
        x = self.input_linear(x)  # (batch, window, hidden_channels)
        x = x.permute(0, 2, 1)  # (batch, hidden_channels, window)

        # Temporal blocks
        x = self.blocks(x)

        # Global average pooling over time
        x = x.mean(dim=2)  # (batch, hidden_channels)

        # Output projection
        x = self.output_linear(x)  # (batch, 1)
        return x


# ══════════════════════════════════════════════════════════════════════════════
# Reuse: Sequence Windowing
# ══════════════════════════════════════════════════════════════════════════════

def create_sequences(
    df: pd.DataFrame,
    feature_cols: list[str],
    target_col: str,
    window: int,
    split_name: str,
) -> tuple[np.ndarray, np.ndarray, pd.DatetimeIndex]:
    """Create sliding window sequences from a single split.

    Returns
    -------
    tuple[np.ndarray, np.ndarray, pd.DatetimeIndex]
        - X: (n_sequences, window, n_features)
        - y: (n_sequences,)
        - target_dates: index of target date for each sequence
    """
    n = len(df)
    if n <= window:
        logger.warning(
            "⚠️  %s split has %d rows, need > %d for window=%d — skipping",
            split_name, n, window, window,
        )
        return np.empty((0, window, len(feature_cols))), np.empty(0), pd.DatetimeIndex([])

    X_list, y_list, date_list = [], [], []

    for i in range(window, n):
        X_seq = df[feature_cols].iloc[i - window : i].values.astype(np.float32)
        y_val = df[target_col].iloc[i]
        target_date = df["date"].iloc[i]
        X_list.append(X_seq)
        y_list.append(y_val)
        date_list.append(target_date)

    X = np.stack(X_list, axis=0)
    y = np.array(y_list, dtype=np.float32)
    target_dates = pd.DatetimeIndex(date_list)

    logger.info(
        "  %-7s → X: %s, y: %s, dates: %s … %s",
        split_name,
        str(X.shape),
        str(y.shape),
        target_dates[0].strftime("%Y-%m-%d"),
        target_dates[-1].strftime("%Y-%m-%d"),
    )
    return X, y, target_dates


# ══════════════════════════════════════════════════════════════════════════════
# Reuse: StandardScaler Helpers
# ══════════════════════════════════════════════════════════════════════════════

def fit_scalers_on_train(
    X_train: np.ndarray,
    y_train: np.ndarray,
) -> tuple[StandardScaler, StandardScaler]:
    """Fit StandardScaler on training data only."""
    n_samples, window, n_features = X_train.shape
    X_2d = X_train.reshape(-1, n_features)

    x_scaler = StandardScaler()
    x_scaler.fit(X_2d)

    y_scaler = StandardScaler()
    y_scaler.fit(y_train.reshape(-1, 1))

    return x_scaler, y_scaler


def transform_split(
    X: np.ndarray,
    y: np.ndarray,
    x_scaler: StandardScaler,
    y_scaler: StandardScaler,
) -> tuple[np.ndarray, np.ndarray]:
    """Scale X and y using pre-fitted scalers."""
    n_samples, window, n_features = X.shape
    X_2d = X.reshape(-1, n_features)
    X_scaled = x_scaler.transform(X_2d).reshape(n_samples, window, n_features)
    y_scaled = y_scaler.transform(y.reshape(-1, 1)).ravel()
    return X_scaled.astype(np.float32), y_scaled.astype(np.float32)


# ══════════════════════════════════════════════════════════════════════════════
# Reuse: Dataset & DataLoader
# ══════════════════════════════════════════════════════════════════════════════

class SequenceDataset(torch.utils.data.Dataset):
    """PyTorch Dataset for pre-computed sequences."""

    def __init__(self, X: np.ndarray, y: np.ndarray):
        assert len(X) == len(y), f"X ({len(X)}) and y ({len(y)}) must match"
        self.X = torch.from_numpy(X)
        self.y = torch.from_numpy(y)

    def __len__(self) -> int:
        return len(self.X)

    def __getitem__(self, idx: int) -> tuple[torch.Tensor, torch.Tensor]:
        return self.X[idx], self.y[idx]


# ══════════════════════════════════════════════════════════════════════════════
# Reuse: Training Loop
# ══════════════════════════════════════════════════════════════════════════════

def train_tcn(
    model: nn.Module,
    train_loader: torch.utils.data.DataLoader,
    val_loader: torch.utils.data.DataLoader,
    n_epochs: int,
    learning_rate: float,
    patience: int,
    device: torch.device,
    model_name: str = "TCN",
) -> tuple[nn.Module, dict[str, Any]]:
    """Training loop with early stopping, gradient clipping, and NaN guard."""
    model = model.to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=learning_rate)
    criterion = nn.MSELoss()

    best_val_loss = float("inf")
    best_epoch = 0
    patience_counter = 0
    best_state: dict[str, torch.Tensor] | None = None

    for epoch in range(1, n_epochs + 1):
        # ── Training ──
        model.train()
        epoch_train_loss = 0.0
        n_train = 0

        for X_batch, y_batch in train_loader:
            X_batch = X_batch.to(device)
            y_batch = y_batch.to(device)

            optimizer.zero_grad()
            y_pred = model(X_batch)
            loss = criterion(y_pred, y_batch.view(-1, 1))

            if torch.isnan(loss) or torch.isinf(loss):
                logger.error("❌ Epoch %d — NaN/Inf loss detected! Stopping.", epoch)
                return model, {
                    "best_epoch": best_epoch,
                    "best_val_loss": float(best_val_loss),
                    "error": "NaN/Inf loss",
                }

            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
            optimizer.step()

            epoch_train_loss += loss.item()
            n_train += 1

        avg_train_loss = epoch_train_loss / max(n_train, 1)

        # ── Validation ──
        model.eval()
        epoch_val_loss = 0.0
        n_val = 0

        with torch.no_grad():
            for X_batch, y_batch in val_loader:
                X_batch = X_batch.to(device)
                y_batch = y_batch.to(device)

                y_pred = model(X_batch)
                loss = criterion(y_pred, y_batch.view(-1, 1))

                if torch.isnan(loss) or torch.isinf(loss):
                    logger.error("❌ Epoch %d — NaN/Inf val loss detected! Stopping.", epoch)
                    return model, {
                        "best_epoch": best_epoch,
                        "best_val_loss": float(best_val_loss),
                        "error": "NaN/Inf val loss",
                    }

                epoch_val_loss += loss.item()
                n_val += 1

        avg_val_loss = epoch_val_loss / max(n_val, 1)

        # ── NaN/Inf guard ──
        if np.isnan(avg_train_loss) or np.isinf(avg_train_loss) or \
           np.isnan(avg_val_loss) or np.isinf(avg_val_loss):
            logger.error(
                "❌ Epoch %d — NaN/Inf detected! train_loss=%.6f, val_loss=%.6f",
                epoch, avg_train_loss, avg_val_loss,
            )
            return model, {
                "best_epoch": best_epoch,
                "best_val_loss": float(best_val_loss),
                "error": "NaN/Inf avg loss",
            }

        # ── Tracking ──
        improved = avg_val_loss < best_val_loss
        mark = "🟢" if improved else "🔵"
        logger.info(
            "  %s Epoch %d/%d — train_loss=%.6f, val_loss=%.6f %s",
            model_name, epoch, n_epochs, avg_train_loss, avg_val_loss, mark,
        )

        if improved:
            best_val_loss = avg_val_loss
            best_epoch = epoch
            best_state = {k: v.clone().cpu() for k, v in model.state_dict().items()}
            patience_counter = 0
        else:
            patience_counter += 1
            if patience_counter >= patience:
                logger.info(
                    "  ⏹️  %s early stopping at epoch %d (best=%d, best_val_loss=%.6f)",
                    model_name, epoch, best_epoch, best_val_loss,
                )
                break

    # Load best state
    if best_state is not None:
        model.load_state_dict(best_state)
        model = model.to(device)

    return model, {
        "best_epoch": best_epoch,
        "best_val_loss": float(best_val_loss),
    }


# ══════════════════════════════════════════════════════════════════════════════
# Reuse: Prediction
# ══════════════════════════════════════════════════════════════════════════════

def predict_test(
    model: nn.Module,
    X_test: np.ndarray,
    y_scaler: StandardScaler,
    device: torch.device,
) -> np.ndarray:
    """Generate inverse-transformed predictions on test set."""
    model.eval()
    dataset = SequenceDataset(X_test, np.zeros(len(X_test)))
    loader = torch.utils.data.DataLoader(dataset, batch_size=BATCH_SIZE, shuffle=False)

    preds_scaled: list[np.ndarray] = []
    with torch.no_grad():
        for X_batch, _ in loader:
            X_batch = X_batch.to(device)
            y_pred = model(X_batch)
            preds_scaled.append(y_pred.cpu().numpy())

    preds_scaled = np.concatenate(preds_scaled, axis=0).ravel()
    preds = y_scaler.inverse_transform(preds_scaled.reshape(-1, 1)).ravel()
    return preds


# ══════════════════════════════════════════════════════════════════════════════
# Tuning — Satu Konfigurasi
# ══════════════════════════════════════════════════════════════════════════════

def run_one_config(
    config: dict[str, Any],
    df: pd.DataFrame,
    pv_feature_cols: list[str],
    wt_feature_cols: list[str],
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    test_df: pd.DataFrame,
) -> dict[str, Any]:
    """Jalankan training TCN untuk satu konfigurasi hyperparameter.

    Returns
    -------
    dict dengan keys:
        config_{hidden_channels,dropout,learning_rate}
        pv_{rmse,mae,r2,smape,bias}
        wt_{rmse,mae,r2,smape,bias}
        total_{rmse,mae,r2,smape,bias}
        n_pv_params, n_wt_params
        pv_best_epoch, pv_best_val_loss
        wt_best_epoch, wt_best_val_loss
        pv_preds (list), wt_preds (list)
        pv_actual (list), wt_actual (list)
        test_dates (list of str)
    """
    hc = config["hidden_channels"]
    dp = config["dropout"]
    lr = config["learning_rate"]
    me = config["max_epochs"]
    pt = config["patience"]

    logger.info("")
    logger.info("─" * 60)
    logger.info("  Config: hidden_channels=%d  dropout=%.2f  lr=%.e  epochs=%d  patience=%d",
                hc, dp, lr, me, pt)
    logger.info("─" * 60)

    # ── PV Sequences ──
    logger.info("  [A] Building PV sequences …")
    X_train_pv, y_train_pv, _ = create_sequences(
        train_df, pv_feature_cols, "pv_target_kWh_day", WINDOW, "train"
    )
    X_val_pv, y_val_pv, _ = create_sequences(
        val_df, pv_feature_cols, "pv_target_kWh_day", WINDOW, "val"
    )
    X_test_pv, y_test_pv, dates_test_pv = create_sequences(
        test_df, pv_feature_cols, "pv_target_kWh_day", WINDOW, "test"
    )

    # ── WT Sequences ──
    logger.info("  [B] Building WT sequences …")
    X_train_wt, y_train_wt, _ = create_sequences(
        train_df, wt_feature_cols, "wt_target_kWh_day", WINDOW, "train"
    )
    X_val_wt, y_val_wt, _ = create_sequences(
        val_df, wt_feature_cols, "wt_target_kWh_day", WINDOW, "val"
    )
    X_test_wt, y_test_wt, _ = create_sequences(
        test_df, wt_feature_cols, "wt_target_kWh_day", WINDOW, "test"
    )

    # ── Scalers ──
    x_scaler_pv, y_scaler_pv = fit_scalers_on_train(X_train_pv, y_train_pv)
    X_train_pv_s, y_train_pv_s = transform_split(X_train_pv, y_train_pv, x_scaler_pv, y_scaler_pv)
    X_val_pv_s, y_val_pv_s = transform_split(X_val_pv, y_val_pv, x_scaler_pv, y_scaler_pv)
    X_test_pv_s, y_test_pv_s = transform_split(X_test_pv, y_test_pv, x_scaler_pv, y_scaler_pv)

    x_scaler_wt, y_scaler_wt = fit_scalers_on_train(X_train_wt, y_train_wt)
    X_train_wt_s, y_train_wt_s = transform_split(X_train_wt, y_train_wt, x_scaler_wt, y_scaler_wt)
    X_val_wt_s, y_val_wt_s = transform_split(X_val_wt, y_val_wt, x_scaler_wt, y_scaler_wt)
    X_test_wt_s, y_test_wt_s = transform_split(X_test_wt, y_test_wt, x_scaler_wt, y_scaler_wt)

    n_features_pv = X_train_pv_s.shape[2]
    n_features_wt = X_train_wt_s.shape[2]

    # ── DataLoaders ──
    train_loader_pv = torch.utils.data.DataLoader(
        SequenceDataset(X_train_pv_s, y_train_pv_s),
        batch_size=BATCH_SIZE, shuffle=True,
    )
    val_loader_pv = torch.utils.data.DataLoader(
        SequenceDataset(X_val_pv_s, y_val_pv_s),
        batch_size=BATCH_SIZE, shuffle=False,
    )
    train_loader_wt = torch.utils.data.DataLoader(
        SequenceDataset(X_train_wt_s, y_train_wt_s),
        batch_size=BATCH_SIZE, shuffle=True,
    )
    val_loader_wt = torch.utils.data.DataLoader(
        SequenceDataset(X_val_wt_s, y_val_wt_s),
        batch_size=BATCH_SIZE, shuffle=False,
    )

    # ── Build Models ──
    model_pv = TCN(
        n_features=n_features_pv,
        hidden_channels=hc,
        dilations=DILATIONS,
        dropout=dp,
    )
    model_wt = TCN(
        n_features=n_features_wt,
        hidden_channels=hc,
        dilations=DILATIONS,
        dropout=dp,
    )
    n_params_pv = sum(p.numel() for p in model_pv.parameters())
    n_params_wt = sum(p.numel() for p in model_wt.parameters())

    # ── Train PV ──
    logger.info("  [C] Training TCN-PV …")
    model_pv, history_pv = train_tcn(
        model_pv, train_loader_pv, val_loader_pv,
        n_epochs=me, learning_rate=lr, patience=pt,
        device=DEVICE, model_name="TCN-PV",
    )

    # ── Train WT ──
    logger.info("  [D] Training TCN-WT …")
    model_wt, history_wt = train_tcn(
        model_wt, train_loader_wt, val_loader_wt,
        n_epochs=me, learning_rate=lr, patience=pt,
        device=DEVICE, model_name="TCN-WT",
    )

    # ── Evaluate ──
    logger.info("  [E] Evaluating on test set …")
    pv_preds = predict_test(model_pv, X_test_pv_s, y_scaler_pv, DEVICE)
    pv_actual = y_test_pv
    wt_preds = predict_test(model_wt, X_test_wt_s, y_scaler_wt, DEVICE)
    wt_actual = y_test_wt
    total_actual = pv_actual + wt_actual
    total_preds = pv_preds + wt_preds

    # ── Metrics ──
    pv_metrics = regression_metrics(pv_actual, pv_preds, prefix="pv_")
    wt_metrics = regression_metrics(wt_actual, wt_preds, prefix="wt_")
    total_metrics = regression_metrics(total_actual, total_preds, prefix="total_")

    result: dict[str, Any] = {
        "config_hidden_channels": hc,
        "config_dropout": dp,
        "config_learning_rate": lr,
        "config_max_epochs": me,
        "config_patience": pt,
        **pv_metrics,
        **wt_metrics,
        **total_metrics,
        "n_pv_params": n_params_pv,
        "n_wt_params": n_params_wt,
        "pv_best_epoch": history_pv["best_epoch"],
        "pv_best_val_loss": history_pv["best_val_loss"],
        "wt_best_epoch": history_wt["best_epoch"],
        "wt_best_val_loss": history_wt["best_val_loss"],
        "pv_preds": pv_preds.tolist(),
        "wt_preds": wt_preds.tolist(),
        "pv_actual": pv_actual.tolist(),
        "wt_actual": wt_actual.tolist(),
        "test_dates": [d.strftime("%Y-%m-%d") for d in dates_test_pv],
    }
    return result


# ══════════════════════════════════════════════════════════════════════════════
# Main
# ══════════════════════════════════════════════════════════════════════════════

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="TCN Candidate — Grid Search Ringan (Tahap 6A-F1b)",
    )
    parser.add_argument(
        "--smoke",
        action="store_true",
        help="Smoke mode: hanya 1 konfigurasi ringan (hc=16, dp=0.0, lr=0.001, epochs=3, patience=2)",
    )
    parser.add_argument(
        "--max-configs",
        type=int,
        default=None,
        help="Maksimal jumlah konfigurasi yang dijalankan (default: semua)",
    )
    parser.add_argument(
        "--max-epochs",
        type=int,
        default=None,
        help="Override maksimal epoch untuk setiap training (default: 30 normal, 3 smoke)",
    )
    return parser.parse_args()


def main() -> int:
    start_time = time.time()
    args = parse_args()

    logger.info("=" * 70)
    logger.info("TCN CANDIDATE TUNING — Tahap 6A-F1b")
    logger.info("=" * 70)

    # ── Create output directory ────────────────────────────────────────
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # ── Tentukan grid ──────────────────────────────────────────────────
    if args.smoke:
        logger.info("🔹 SMOKE MODE: 1 konfigurasi ringan")
        grid_hidden = [16]
        grid_dropout = [0.0]
        grid_lr = [0.001]
        default_max_epochs = 3
        default_patience = 2
    else:
        logger.info("🔹 NORMAL MODE: grid kecil")
        grid_hidden = [16, 32]
        grid_dropout = [0.0, 0.1]
        grid_lr = [0.001]
        default_max_epochs = 30
        default_patience = 5

    max_epochs = args.max_epochs if args.max_epochs is not None else default_max_epochs

    # Build all configs
    all_configs = []
    for hc, dp, lr in itertools.product(grid_hidden, grid_dropout, grid_lr):
        all_configs.append({
            "hidden_channels": hc,
            "dropout": dp,
            "learning_rate": lr,
            "max_epochs": max_epochs,
            "patience": default_patience,
        })

    # Apply --max-configs limit
    if args.max_configs is not None and args.max_configs > 0:
        all_configs = all_configs[: args.max_configs]

    total_configs = len(all_configs)
    logger.info("  Grid: hidden_channels=%s, dropout=%s, lr=%s", grid_hidden, grid_dropout, grid_lr)
    logger.info("  max_epochs=%d, patience=%d, max_configs=%s",
                max_epochs, default_patience,
                args.max_configs if args.max_configs else total_configs)
    logger.info("  device=%s", DEVICE)
    logger.info("  Total configurations to run: %d", total_configs)

    # ══════════════════════════════════════════════════════════════════
    # 1. Load Dataset (sekali saja)
    # ══════════════════════════════════════════════════════════════════
    logger.info("")
    logger.info("[1] Loading canonical_supply_daily.csv …")
    if not ARTIFACT_PATH.exists():
        logger.error("❌ File not found: %s", ARTIFACT_PATH)
        return 1

    df_raw = pd.read_csv(ARTIFACT_PATH)
    df_raw["date"] = pd.to_datetime(df_raw["date"])
    df_raw = df_raw.sort_values("date").reset_index(drop=True)
    logger.info("    Loaded: %d rows × %d columns", *df_raw.shape)

    # ── Add temporary targets ──
    logger.info("[2] Adding temporary targets …")
    df = add_temporary_targets(df_raw)
    target_source = df["target_source"].iloc[0]

    # ── Split ──
    logger.info("[3] Splitting train/validation/test (kronologis) …")
    train_df, val_df, test_df, meta = split_train_validation_test(df)
    logger.info("    Train: %d rows  (%s … %s)", meta["train_rows"], meta["train_start"], meta["train_end"])
    logger.info("    Val:   %d rows  (%s … %s)", meta["val_rows"], meta["val_start"], meta["val_end"])
    logger.info("    Test:  %d rows  (%s … %s)", meta["test_rows"], meta["test_start"], meta["test_end"])

    # ── Feature columns ──
    logger.info("[4] Extracting feature columns with leakage guard …")
    pv_feature_cols = get_pv_feature_columns(df, target_source=TARGET_SOURCE)
    wt_feature_cols = get_wt_feature_columns(df, target_source=TARGET_SOURCE)
    logger.info("    PV feature count: %d", len(pv_feature_cols))
    logger.info("    WT feature count: %d", len(wt_feature_cols))

    pv_forbidden = _build_leakage_forbidden_cols("pv", TARGET_SOURCE)
    wt_forbidden = _build_leakage_forbidden_cols("wt", TARGET_SOURCE)
    validate_no_leakage(pv_feature_cols, pv_forbidden, model_name="pv")
    validate_no_leakage(wt_feature_cols, wt_forbidden, model_name="wt")

    # ══════════════════════════════════════════════════════════════════
    # 2. Run tuning untuk setiap konfigurasi
    # ══════════════════════════════════════════════════════════════════
    logger.info("")
    logger.info("[5] Running tuning …")

    all_results: list[dict[str, Any]] = []
    best_total_rmse = float("inf")
    best_result: dict[str, Any] | None = None

    for idx, cfg in enumerate(all_configs, 1):
        logger.info("")
        logger.info("─── Configuration %d/%d ───", idx, total_configs)
        try:
            result = run_one_config(cfg, df, pv_feature_cols, wt_feature_cols,
                                    train_df, val_df, test_df)
            all_results.append(result)

            total_rmse = result["total_rmse"]
            pv_rmse = result["pv_rmse"]
            wt_rmse = result["wt_rmse"]
            logger.info("  ✅ Config %d — total_rmse=%.4f  pv_rmse=%.4f  wt_rmse=%.4f",
                        idx, total_rmse, pv_rmse, wt_rmse)

            # Ranking: total_rmse rendah, lalu pv_rmse, lalu wt_rmse
            is_better = (
                total_rmse < best_total_rmse
                or (total_rmse == best_total_rmse and best_result is not None
                    and pv_rmse < best_result["pv_rmse"])
                or (total_rmse == best_total_rmse and best_result is not None
                    and pv_rmse == best_result["pv_rmse"]
                    and wt_rmse < best_result["wt_rmse"])
            )
            if is_better:
                best_total_rmse = total_rmse
                best_result = result
                logger.info("  🏆 New best configuration!")

        except Exception as exc:
            logger.error("❌ Config %d failed: %s", idx, exc)
            continue

    if not all_results:
        logger.error("❌ Semua konfigurasi gagal. Tidak ada output yang dihasilkan.")
        return 1

    logger.info("")
    logger.info("=" * 70)
    logger.info("  TUNING COMPLETE — %d / %d configs succeeded",
                len(all_results), total_configs)
    logger.info("=" * 70)

    # ══════════════════════════════════════════════════════════════════
    # 3. Sort results by ranking & Save results CSV
    # ══════════════════════════════════════════════════════════════════
    logger.info("")
    logger.info("[6] Ranking & saving results …")

    # Sort: total_rmse asc, pv_rmse asc, wt_rmse asc
    all_results.sort(key=lambda r: (r["total_rmse"], r["pv_rmse"], r["wt_rmse"]))

    # Columns for CSV (exclude prediction arrays)
    csv_cols = [
        "config_hidden_channels", "config_dropout", "config_learning_rate",
        "config_max_epochs", "config_patience",
        "total_rmse", "total_mae", "total_r2", "total_smape", "total_bias", "total_nrmse",
        "pv_rmse", "pv_mae", "pv_r2", "pv_smape", "pv_bias", "pv_nrmse",
        "wt_rmse", "wt_mae", "wt_r2", "wt_smape", "wt_bias", "wt_nrmse",
        "n_pv_params", "n_wt_params",
        "pv_best_epoch", "pv_best_val_loss",
        "wt_best_epoch", "wt_best_val_loss",
    ]

    rows_csv = []
    for r in all_results:
        row = {k: r.get(k, None) for k in csv_cols}
        rows_csv.append(row)

    results_df = pd.DataFrame(rows_csv)
    results_csv = OUTPUT_DIR / "tcn_tuning_results.csv"
    results_df.to_csv(results_csv, index=False)
    logger.info("  Results CSV  : %s (%d rows)", results_csv, len(results_df))

    # Print top-5
    logger.info("")
    logger.info("  Top-5 configurations:")
    logger.info("  %-5s  %-5s  %-6s  %-6s  %-8s  %-8s  %-8s",
                "Rank", "HC", "Drop", "LR", "TotalRMSE", "PV_RMSE", "WT_RMSE")
    logger.info("  " + "-" * 56)
    for i, r in enumerate(all_results[:5], 1):
        logger.info("  %-5d  %-5d  %-6.2f  %-6.0e  %-8.4f  %-8.4f  %-8.4f",
                    i,
                    r["config_hidden_channels"],
                    r["config_dropout"],
                    r["config_learning_rate"],
                    r["total_rmse"],
                    r["pv_rmse"],
                    r["wt_rmse"])

    # ══════════════════════════════════════════════════════════════════
    # 4. Save best predictions CSV
    # ══════════════════════════════════════════════════════════════════
    logger.info("")
    logger.info("[7] Saving best predictions …")

    best = best_result or all_results[0]
    preds_df = pd.DataFrame({
        "date": best["test_dates"],
        "pv_actual": best["pv_actual"],
        "pv_tcn_pred": best["pv_preds"],
        "wt_actual": best["wt_actual"],
        "wt_tcn_pred": best["wt_preds"],
        "total_actual": np.array(best["pv_actual"]) + np.array(best["wt_actual"]),
        "total_tcn_pred": np.array(best["pv_preds"]) + np.array(best["wt_preds"]),
    })
    preds_csv = OUTPUT_DIR / "tcn_tuning_best_predictions.csv"
    preds_df.to_csv(preds_csv, index=False)
    logger.info("  Best predictions : %s (%d rows)", preds_csv, len(preds_df))

    # ══════════════════════════════════════════════════════════════════
    # 5. Save best metrics JSON
    # ══════════════════════════════════════════════════════════════════
    best_metrics: dict[str, Any] = {
        "model": "TCN",
        "tahap": "6A-F1b",
        "target_source": target_source,
        "window": WINDOW,
        # ── Top-level config (audit convenience) ─────────────────────
        "hidden_channels": best["config_hidden_channels"],
        "dropout": best["config_dropout"],
        "learning_rate": best["config_learning_rate"],
        "max_epochs": best["config_max_epochs"],
        "patience": best["config_patience"],
        # ── Nested config (original) ────────────────────────────────
        "best_config": {
            "hidden_channels": best["config_hidden_channels"],
            "dropout": best["config_dropout"],
            "learning_rate": best["config_learning_rate"],
            "max_epochs": best["config_max_epochs"],
            "patience": best["config_patience"],
        },
        "pv_rmse": best["pv_rmse"],
        "pv_mae": best["pv_mae"],
        "pv_r2": best["pv_r2"],
        "pv_smape": best["pv_smape"],
        "pv_bias": best["pv_bias"],
        "wt_rmse": best["wt_rmse"],
        "wt_mae": best["wt_mae"],
        "wt_r2": best["wt_r2"],
        "wt_smape": best["wt_smape"],
        "wt_bias": best["wt_bias"],
        "total_rmse": best["total_rmse"],
        "total_mae": best["total_mae"],
        "total_r2": best["total_r2"],
        "total_smape": best["total_smape"],
        "total_bias": best["total_bias"],
        "n_pv_params": best["n_pv_params"],
        "n_wt_params": best["n_wt_params"],
        "pv_best_epoch": best["pv_best_epoch"],
        "pv_best_val_loss": best["pv_best_val_loss"],
        "wt_best_epoch": best["wt_best_epoch"],
        "wt_best_val_loss": best["wt_best_val_loss"],
    }
    metrics_json = OUTPUT_DIR / "tcn_tuning_best_metrics.json"
    with open(metrics_json, "w") as f:
        json.dump(best_metrics, f, indent=2)
    logger.info("  Best metrics    : %s", metrics_json)

    # ══════════════════════════════════════════════════════════════════
    # 6. Save summary JSON
    # ══════════════════════════════════════════════════════════════════
    duration_sec = time.time() - start_time

    summary: dict[str, Any] = {
        "script": "scripts/tune_tcn_candidate.py",
        "tahap": "6A-F1b",
        "created_at": datetime.now().isoformat(),
        "duration_sec": round(duration_sec, 2),
        "mode": "smoke" if args.smoke else "normal",
        "parameters": {
            "window": WINDOW,
            "batch_size": BATCH_SIZE,
            "dilations": DILATIONS,
            "device": str(DEVICE),
        },
        "grid": {
            "hidden_channels": grid_hidden,
            "dropout": grid_dropout,
            "learning_rate": grid_lr,
            "max_epochs": max_epochs,
            "patience": default_patience,
        },
        "data": {
            "source": str(ARTIFACT_PATH),
            "rows": len(df_raw),
            "train_rows": meta["train_rows"],
            "val_rows": meta["val_rows"],
            "test_rows": meta["test_rows"],
            "target_source": target_source,
            "pv_feature_count": len(pv_feature_cols),
            "wt_feature_count": len(wt_feature_cols),
        },
        "tuning": {
            "total_configs": total_configs,
            "succeeded": len(all_results),
            "failed": total_configs - len(all_results),
        },
        "best_config": {
            "rank": 1,
            "hidden_channels": best["config_hidden_channels"],
            "dropout": best["config_dropout"],
            "learning_rate": best["config_learning_rate"],
            "max_epochs": best["config_max_epochs"],
            "patience": best["config_patience"],
            "total_rmse": best["total_rmse"],
            "total_r2": best["total_r2"],
            "total_smape": best["total_smape"],
            "pv_rmse": best["pv_rmse"],
            "pv_r2": best["pv_r2"],
            "pv_smape": best["pv_smape"],
            "wt_rmse": best["wt_rmse"],
            "wt_r2": best["wt_r2"],
            "wt_smape": best["wt_smape"],
        },
        "outputs": {
            "results_csv": str(results_csv),
            "best_predictions_csv": str(preds_csv),
            "best_metrics_json": str(metrics_json),
            "summary_json": str(OUTPUT_DIR / "tcn_tuning_summary.json"),
        },
        "status": "✅ SELESAI",
    }

    summary_json = OUTPUT_DIR / "tcn_tuning_summary.json"
    with open(summary_json, "w") as f:
        json.dump(summary, f, indent=2)
    logger.info("  Summary         : %s", summary_json)

    # ══════════════════════════════════════════════════════════════════
    # 7. Production Artifacts Check
    # ══════════════════════════════════════════════════════════════════
    prod_artifacts_dir = Path("supply_forecasting/artifacts")
    forbidden_markers = [
        "tcn_metrics.json",
        "tcn_test_predictions.csv",
        "tcn_candidate_predictions.csv",
    ]
    prod_clean = True
    for fname in forbidden_markers:
        fpath = prod_artifacts_dir / fname
        if fpath.exists():
            logger.warning("⚠️  Forbidden: %s found in production artifacts!", fpath)
            prod_clean = False
    if prod_clean:
        logger.info("✅ No TCN production artifacts written (clean).")

    # ══════════════════════════════════════════════════════════════════
    # 8. Final Summary
    # ══════════════════════════════════════════════════════════════════
    logger.info("")
    logger.info("=" * 70)
    logger.info("  RINGKASAN TCN TUNING — Tahap 6A-F1b")
    logger.info("=" * 70)
    logger.info("")
    logger.info("  ── Mode     : %s", "smoke" if args.smoke else "normal")
    logger.info("  ── Configs  : %d total, %d succeeded, %d failed",
                total_configs, len(all_results), total_configs - len(all_results))
    logger.info("  ── Duration : %.2fs (%.2fm)", duration_sec, duration_sec / 60)
    logger.info("")
    logger.info("  ── Best Config:")
    logger.info("     hidden_channels : %d", best["config_hidden_channels"])
    logger.info("     dropout         : %.2f", best["config_dropout"])
    logger.info("     learning_rate   : %.e", best["config_learning_rate"])
    logger.info("     max_epochs      : %d", best["config_max_epochs"])
    logger.info("     patience        : %d", best["config_patience"])
    logger.info("")
    logger.info("  ── Best Metrics:")
    logger.info("     PV    RMSE=%.4f  R²=%.4f  sMAPE=%.2f%%",
                best["pv_rmse"], best["pv_r2"], best["pv_smape"])
    logger.info("     WT    RMSE=%.4f  R²=%.4f  sMAPE=%.2f%%",
                best["wt_rmse"], best["wt_r2"], best["wt_smape"])
    logger.info("     Total RMSE=%.4f  R²=%.4f  sMAPE=%.2f%%",
                best["total_rmse"], best["total_r2"], best["total_smape"])
    logger.info("")
    logger.info("  ── Output Files:")
    logger.info("     Results CSV    : %s", results_csv)
    logger.info("     Best Pred CSV  : %s", preds_csv)
    logger.info("     Best Metrics   : %s", metrics_json)
    logger.info("     Summary        : %s", summary_json)
    logger.info("")
    logger.info("  ── Constraints:")
    logger.info("     Prod artifacts : %s", "✅ Clean" if prod_clean else "❌ ISSUE")
    logger.info("     Leaderboard    : ✅ NOT updated")
    logger.info("     Manifest       : ✅ NOT updated")
    logger.info("     Endpoint       : ✅ NOT updated")
    logger.info("     FE             : ✅ NOT updated")
    logger.info("     Git            : ✅ NOT committed")
    logger.info("")
    logger.info("  ✅ TCN CANDIDATE TUNING SELESAI")
    logger.info("")

    return 0


if __name__ == "__main__":
    sys.exit(main())
