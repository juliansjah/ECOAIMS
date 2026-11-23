#!/usr/bin/env python3
"""
train_tcn_candidate.py — Training Kandidat TCN (PV & WT) — Tahap 6A-E1
=======================================================================

Purpose:
    Train a native PyTorch TCN (Temporal Convolutional Network) candidate
    for PV and WT supply forecasting, producing predictions, metrics,
    and summary artifacts under ``output/tmp/tcn_candidate/``.

    The script:
      1. Loads ``canonical_supply_daily.csv`` via ``training_data`` module
      2. Adds temporary targets and splits train/val/test kronologis
      3. Extracts PV/WT feature columns with leakage guard
      4. Builds sliding-window sequences (window=30)
      5. Trains TCN for PV and WT separately (native PyTorch)
      6. Evaluates on test set
      7. Saves predictions CSV, metrics JSON, and summary JSON

Constraints (experimental — TCN is NOT in production):
    - No production artifacts written to ``supply_forecasting/artifacts/``
    - No leaderboard / manifest / endpoint edits
    - No FE edits
    - No git add/commit/push
    - DLinear remains archived (NOT deleted, NOT compared here)

Architecture:
    TCN(
      (input_linear): Linear(n_features -> hidden_channels)
      (blocks): Sequential of TemporalBlocks with dilations [1,2,4]
      (output_linear): Linear(hidden_channels -> 1)
    )

    Each TemporalBlock:
        Conv1d -> ReLU -> Dropout -> Conv1d -> ReLU -> Dropout + residual

Usage:
    python scripts/train_tcn_candidate.py

Output (``output/tmp/tcn_candidate/``):
    - tcn_candidate_predictions.csv
    - tcn_candidate_metrics.json
    - tcn_candidate_summary.json

Parameters (adjustable at top of script):
    WINDOW, EPOCHS, BATCH_SIZE, LEARNING_RATE, PATIENCE,
    HIDDEN_CHANNELS, DROPOUT, DILATIONS
"""

from __future__ import annotations

import json
import logging
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import torch.nn.functional as F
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
    load_canonical_supply_dataset,
)
from supply_forecasting.config import DEFAULT_CONFIG
from supply_forecasting.metrics import regression_metrics

# ── Setup logging ──────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("train_tcn")

# ── Constants ──────────────────────────────────────────────────────────────────
WINDOW = 30
EPOCHS = 30
BATCH_SIZE = 64
LEARNING_RATE = 1e-3
PATIENCE = 5
HIDDEN_CHANNELS = 32
DROPOUT = 0.1
DILATIONS = [1, 2, 4]

TARGET_SOURCE = "physical_estimate"
ARTIFACT_PATH = Path("supply_forecasting/artifacts/canonical_supply_daily.csv")
OUTPUT_DIR = Path("output/tmp/tcn_candidate")
LOG_DIR = Path("output/logs")

# Device auto-detection
if torch.backends.mps.is_available():
    DEVICE = torch.device("mps")
elif torch.cuda.is_available():
    DEVICE = torch.device("cuda")
else:
    DEVICE = torch.device("cpu")


# ══════════════════════════════════════════════════════════════════════════════
# Native PyTorch TCN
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
        padding = (kernel_size - 1) * dilation  # same-length padding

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

        # Residual connection: 1x1 conv if channels differ
        self.downsample = (
            nn.Conv1d(in_channels, out_channels, kernel_size=1)
            if in_channels != out_channels
            else nn.Identity()
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """Forward pass.

        Args:
            x: (batch, channels, length)

        Returns:
            (batch, out_channels, length) — same length via padding
        """
        residual = self.downsample(x)

        # Remove trailing padding so length stays same
        out = self.conv1(x)
        out = out[:, :, : x.size(2)]  # trim padding
        out = self.relu(out)
        out = self.dropout(out)

        out = self.conv2(out)
        out = out[:, :, : x.size(2)]  # trim padding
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
        """Forward pass.

        Args:
            x: (batch, window, n_features)

        Returns:
            (batch, 1)
        """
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
# Sequence Windowing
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
        - ``X`` : shape ``(n_sequences, window, n_features)``
        - ``y`` : shape ``(n_sequences,)``
        - ``target_dates`` : index of target date for each sequence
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
# StandardScaler Helpers
# ══════════════════════════════════════════════════════════════════════════════
def fit_scalers_on_train(
    X_train: np.ndarray,
    y_train: np.ndarray,
) -> tuple[StandardScaler, StandardScaler]:
    """Fit StandardScaler on training data only.

    X shape: (n_samples, window, n_features) — will be reshaped to 2D for fitting.
    y shape: (n_samples,)
    """
    n_samples, window, n_features = X_train.shape
    X_2d = X_train.reshape(-1, n_features)  # (n_samples * window, n_features)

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
# Dataset & DataLoader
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
# Training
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
    """Training loop with early stopping, gradient clipping, and NaN guard.

    Returns
    -------
    tuple[nn.Module, dict[str, Any]]
        - model with best val loss state loaded
        - training history dict
    """
    model = model.to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=learning_rate)
    criterion = nn.MSELoss()

    best_val_loss = float("inf")
    best_epoch = 0
    patience_counter = 0
    best_state: dict[str, torch.Tensor] | None = None

    train_losses: list[float] = []
    val_losses: list[float] = []

    for epoch in range(1, n_epochs + 1):
        # ── Training ──────────────────────────────────────────────────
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
                    "train_losses": train_losses,
                    "val_losses": val_losses,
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
        train_losses.append(avg_train_loss)

        # ── Validation ──────────────────────────────────────────────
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
                    logger.error(
                        "❌ Epoch %d — NaN/Inf val loss detected! Stopping.", epoch
                    )
                    return model, {
                        "train_losses": train_losses,
                        "val_losses": val_losses,
                        "best_epoch": best_epoch,
                        "best_val_loss": float(best_val_loss),
                        "error": "NaN/Inf val loss",
                    }

                epoch_val_loss += loss.item()
                n_val += 1

        avg_val_loss = epoch_val_loss / max(n_val, 1)
        val_losses.append(avg_val_loss)

        # ── NaN/Inf guard for averages ──────────────────────────────
        if np.isnan(avg_train_loss) or np.isinf(avg_train_loss) or \
           np.isnan(avg_val_loss) or np.isinf(avg_val_loss):
            logger.error(
                "❌ Epoch %d — NaN/Inf detected! train_loss=%.6f, val_loss=%.6f",
                epoch, avg_train_loss, avg_val_loss,
            )
            return model, {
                "train_losses": train_losses,
                "val_losses": val_losses,
                "best_epoch": best_epoch,
                "best_val_loss": float(best_val_loss),
                "error": "NaN/Inf avg loss",
            }

        # ── Tracking ────────────────────────────────────────────────
        improved = avg_val_loss < best_val_loss
        mark = "🟢" if improved else "🔵"
        logger.info(
            "Epoch %d/%d — train_loss=%.6f, val_loss=%.6f %s",
            epoch, n_epochs, avg_train_loss, avg_val_loss, mark,
        )

        if improved:
            best_val_loss = avg_val_loss
            best_epoch = epoch
            best_state = {k: v.clone().cpu() for k, v in model.state_dict().items()}
            patience_counter = 0
            logger.info("  🟢 New best val_loss=%.6f at epoch %d", best_val_loss, best_epoch)
        else:
            patience_counter += 1
            logger.info(
                "  🔵 val_loss not improved (%.6f vs best %.6f), patience=%d/%d",
                avg_val_loss, best_val_loss, patience_counter, patience,
            )

        if patience_counter >= patience:
            logger.info(
                "⏹️  Early stopping at epoch %d (best epoch=%d, best val_loss=%.6f)",
                epoch, best_epoch, best_val_loss,
            )
            break

    # ── Load best state ─────────────────────────────────────────
    if best_state is not None:
        model.load_state_dict(best_state)
        model = model.to(device)

    return model, {
        "train_losses": train_losses,
        "val_losses": val_losses,
        "best_epoch": best_epoch,
        "best_val_loss": float(best_val_loss),
    }


# ══════════════════════════════════════════════════════════════════════════════
# Evaluation
# ══════════════════════════════════════════════════════════════════════════════
def predict_test(
    model: nn.Module,
    X_test: np.ndarray,
    y_scaler: StandardScaler,
    device: torch.device,
) -> np.ndarray:
    """Generate predictions on test set.

    Returns
    -------
    np.ndarray
        Inverse-transformed predictions shape (n_test,)
    """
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
# Main
# ══════════════════════════════════════════════════════════════════════════════
def main() -> int:
    start_time = time.time()
    logger.info("=" * 70)
    logger.info("TCN CANDIDATE TRAINING — Tahap 6A-E1")
    logger.info("=" * 70)

    # ── Create output directories ────────────────────────────────────────
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    # ── Log parameters ────────────────────────────────────────────────────
    logger.info("")
    logger.info("Parameters:")
    logger.info("  window          : %d", WINDOW)
    logger.info("  epochs          : %d", EPOCHS)
    logger.info("  batch_size      : %d", BATCH_SIZE)
    logger.info("  learning_rate   : %.2e", LEARNING_RATE)
    logger.info("  patience        : %d", PATIENCE)
    logger.info("  hidden_channels : %d", HIDDEN_CHANNELS)
    logger.info("  dropout         : %.2f", DROPOUT)
    logger.info("  dilations       : %s", DILATIONS)
    logger.info("  device          : %s", DEVICE)
    logger.info("")

    # ══════════════════════════════════════════════════════════════════════
    # 1. Load Dataset
    # ══════════════════════════════════════════════════════════════════════
    logger.info("[1] Loading canonical_supply_daily.csv …")
    if not ARTIFACT_PATH.exists():
        logger.error("❌ File not found: %s", ARTIFACT_PATH)
        return 1

    df_raw = pd.read_csv(ARTIFACT_PATH)
    df_raw["date"] = pd.to_datetime(df_raw["date"])
    df_raw = df_raw.sort_values("date").reset_index(drop=True)
    logger.info("    Loaded: %d rows × %d columns", *df_raw.shape)
    assert len(df_raw) == 6940, f"Expected 6940 rows, got {len(df_raw)}"

    # ══════════════════════════════════════════════════════════════════════
    # 2. Add Temporary Targets & Split
    # ══════════════════════════════════════════════════════════════════════
    logger.info("[2] Adding temporary targets …")
    df = add_temporary_targets(df_raw)
    target_source = df["target_source"].iloc[0]
    logger.info("    target_source: %s", target_source)

    logger.info("[3] Splitting train/validation/test (kronologis) …")
    train_df, val_df, test_df, meta = split_train_validation_test(df)
    logger.info("    Train: %d rows  (%s … %s)", meta["train_rows"], meta["train_start"], meta["train_end"])
    logger.info("    Val:   %d rows  (%s … %s)", meta["val_rows"], meta["val_start"], meta["val_end"])
    logger.info("    Test:  %d rows  (%s … %s)", meta["test_rows"], meta["test_start"], meta["test_end"])

    # ══════════════════════════════════════════════════════════════════════
    # 3. Feature Columns (Leakage Guard)
    # ══════════════════════════════════════════════════════════════════════
    logger.info("[4] Extracting feature columns with leakage guard …")
    pv_feature_cols = get_pv_feature_columns(df, target_source=TARGET_SOURCE)
    wt_feature_cols = get_wt_feature_columns(df, target_source=TARGET_SOURCE)
    logger.info("    PV feature count: %d", len(pv_feature_cols))
    logger.info("    WT feature count: %d", len(wt_feature_cols))

    # Validate no leakage
    pv_forbidden = _build_leakage_forbidden_cols("pv", TARGET_SOURCE)
    wt_forbidden = _build_leakage_forbidden_cols("wt", TARGET_SOURCE)
    validate_no_leakage(pv_feature_cols, pv_forbidden, model_name="pv")
    validate_no_leakage(wt_feature_cols, wt_forbidden, model_name="wt")

    # ══════════════════════════════════════════════════════════════════════
    # 4. Build Sequences
    # ══════════════════════════════════════════════════════════════════════
    logger.info("[5] Building sequences (window=%d) …", WINDOW)

    # ── PV ──
    logger.info("    ── PV ──")
    X_train_pv, y_train_pv, dates_train_pv = create_sequences(
        train_df, pv_feature_cols, "pv_target_kWh_day", WINDOW, "train"
    )
    X_val_pv, y_val_pv, dates_val_pv = create_sequences(
        val_df, pv_feature_cols, "pv_target_kWh_day", WINDOW, "val"
    )
    X_test_pv, y_test_pv, dates_test_pv = create_sequences(
        test_df, pv_feature_cols, "pv_target_kWh_day", WINDOW, "test"
    )

    # ── WT ──
    logger.info("    ── WT ──")
    X_train_wt, y_train_wt, dates_train_wt = create_sequences(
        train_df, wt_feature_cols, "wt_target_kWh_day", WINDOW, "train"
    )
    X_val_wt, y_val_wt, dates_val_wt = create_sequences(
        val_df, wt_feature_cols, "wt_target_kWh_day", WINDOW, "val"
    )
    X_test_wt, y_test_wt, dates_test_wt = create_sequences(
        test_df, wt_feature_cols, "wt_target_kWh_day", WINDOW, "test"
    )

    # ══════════════════════════════════════════════════════════════════════
    # 5. Fit Scalers (train only) & Transform
    # ══════════════════════════════════════════════════════════════════════
    logger.info("[6] Fitting StandardScaler on train split only …")

    # ── PV scalers ──
    x_scaler_pv, y_scaler_pv = fit_scalers_on_train(X_train_pv, y_train_pv)
    X_train_pv_s, y_train_pv_s = transform_split(X_train_pv, y_train_pv, x_scaler_pv, y_scaler_pv)
    X_val_pv_s, y_val_pv_s = transform_split(X_val_pv, y_val_pv, x_scaler_pv, y_scaler_pv)
    X_test_pv_s, y_test_pv_s = transform_split(X_test_pv, y_test_pv, x_scaler_pv, y_scaler_pv)
    logger.info("  ✅ PV scalers fit: X_scaler mean shape=%s, y_scaler mean=%.4f",
                str(x_scaler_pv.mean_.shape), float(y_scaler_pv.mean_[0]))

    # ── WT scalers ──
    x_scaler_wt, y_scaler_wt = fit_scalers_on_train(X_train_wt, y_train_wt)
    X_train_wt_s, y_train_wt_s = transform_split(X_train_wt, y_train_wt, x_scaler_wt, y_scaler_wt)
    X_val_wt_s, y_val_wt_s = transform_split(X_val_wt, y_val_wt, x_scaler_wt, y_scaler_wt)
    X_test_wt_s, y_test_wt_s = transform_split(X_test_wt, y_test_wt, x_scaler_wt, y_scaler_wt)
    logger.info("  ✅ WT scalers fit: X_scaler mean shape=%s, y_scaler mean=%.4f",
                str(x_scaler_wt.mean_.shape), float(y_scaler_wt.mean_[0]))

    # ══════════════════════════════════════════════════════════════════════
    # 6. Create DataLoaders
    # ══════════════════════════════════════════════════════════════════════
    logger.info("[7] Creating DataLoaders …")
    n_features_pv = X_train_pv_s.shape[2]
    n_features_wt = X_train_wt_s.shape[2]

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

    logger.info("  PV — train batches: %d, val batches: %d",
                len(train_loader_pv), len(val_loader_pv))
    logger.info("  WT — train batches: %d, val batches: %d",
                len(train_loader_wt), len(val_loader_wt))

    # ══════════════════════════════════════════════════════════════════════
    # 7. Build TCN Models
    # ══════════════════════════════════════════════════════════════════════
    logger.info("[8] Building TCN models …")

    tcn_pv = TCN(
        n_features=n_features_pv,
        hidden_channels=HIDDEN_CHANNELS,
        dilations=DILATIONS,
        dropout=DROPOUT,
    )
    tcn_wt = TCN(
        n_features=n_features_wt,
        hidden_channels=HIDDEN_CHANNELS,
        dilations=DILATIONS,
        dropout=DROPOUT,
    )

    n_params_pv = sum(p.numel() for p in tcn_pv.parameters())
    n_params_wt = sum(p.numel() for p in tcn_wt.parameters())
    logger.info("  PV model parameters: %d", n_params_pv)
    logger.info("  WT model parameters: %d", n_params_wt)

    # ══════════════════════════════════════════════════════════════════════
    # 8. Train PV
    # ══════════════════════════════════════════════════════════════════════
    logger.info("[9] Training TCN-PV …")
    tcn_pv, history_pv = train_tcn(
        tcn_pv, train_loader_pv, val_loader_pv,
        n_epochs=EPOCHS, learning_rate=LEARNING_RATE,
        patience=PATIENCE, device=DEVICE, model_name="TCN-PV",
    )
    logger.info("  ✅ TCN-PV training complete. Best epoch=%d, best val_loss=%.6f",
                history_pv["best_epoch"], history_pv["best_val_loss"])

    # ══════════════════════════════════════════════════════════════════════
    # 9. Train WT
    # ══════════════════════════════════════════════════════════════════════
    logger.info("[10] Training TCN-WT …")
    tcn_wt, history_wt = train_tcn(
        tcn_wt, train_loader_wt, val_loader_wt,
        n_epochs=EPOCHS, learning_rate=LEARNING_RATE,
        patience=PATIENCE, device=DEVICE, model_name="TCN-WT",
    )
    logger.info("  ✅ TCN-WT training complete. Best epoch=%d, best val_loss=%.6f",
                history_wt["best_epoch"], history_wt["best_val_loss"])

    # ══════════════════════════════════════════════════════════════════════
    # 10. Evaluate on Test Set
    # ══════════════════════════════════════════════════════════════════════
    logger.info("[11] Evaluating on test set …")

    # ── PV predictions ──
    pv_preds = predict_test(tcn_pv, X_test_pv_s, y_scaler_pv, DEVICE)
    pv_actual = y_test_pv  # already in original scale (not scaled)

    # ── WT predictions ──
    wt_preds = predict_test(tcn_wt, X_test_wt_s, y_scaler_wt, DEVICE)
    wt_actual = y_test_wt

    # ── Total ──
    total_actual = pv_actual + wt_actual
    total_preds = pv_preds + wt_preds

    # ══════════════════════════════════════════════════════════════════════
    # 11. Compute Metrics
    # ══════════════════════════════════════════════════════════════════════
    logger.info("[12] Computing metrics …")

    pv_metrics = regression_metrics(pv_actual, pv_preds, prefix="pv_")
    wt_metrics = regression_metrics(wt_actual, wt_preds, prefix="wt_")
    total_metrics = regression_metrics(total_actual, total_preds, prefix="total_")

    metrics: dict[str, Any] = {
        "model": "TCN",
        "target_source": target_source,
        "window": WINDOW,
        "hidden_channels": HIDDEN_CHANNELS,
        "dropout": DROPOUT,
        "dilations": DILATIONS,
        "pv_feature_count": n_features_pv,
        "wt_feature_count": n_features_wt,
        **pv_metrics,
        **wt_metrics,
        **total_metrics,
    }

    # ── Print metrics ──────────────────────────────────────────────────────
    logger.info("")
    logger.info("─" * 60)
    logger.info("TEST SET METRICS")
    logger.info("─" * 60)
    for prefix_name, prefix_key in [("PV", "pv_"), ("WT", "wt_"), ("Total", "total_")]:
        logger.info("  %s:", prefix_name)
        logger.info("    RMSE  : %.4f", metrics[f"{prefix_key}rmse"])
        logger.info("    MAE   : %.4f", metrics[f"{prefix_key}mae"])
        logger.info("    R²    : %.4f", metrics[f"{prefix_key}r2"])
        logger.info("    Bias  : %.4f", metrics[f"{prefix_key}bias"])
        logger.info("    sMAPE : %.2f%%", metrics[f"{prefix_key}smape"])
        logger.info("    nRMSE : %.4f", metrics[f"{prefix_key}nrmse"])
    logger.info("─" * 60)
    logger.info("")

    # ══════════════════════════════════════════════════════════════════════
    # 12. Save Predictions CSV
    # ══════════════════════════════════════════════════════════════════════
    logger.info("[13] Saving predictions …")

    preds_df = pd.DataFrame({
        "date": dates_test_pv,
        "pv_actual": pv_actual,
        "pv_tcn_pred": pv_preds,
        "wt_actual": wt_actual,
        "wt_tcn_pred": wt_preds,
        "total_actual": total_actual,
        "total_tcn_pred": total_preds,
    })
    preds_csv = OUTPUT_DIR / "tcn_candidate_predictions.csv"
    preds_df.to_csv(preds_csv, index=False)
    logger.info("  Predictions saved: %s (%d rows)", preds_csv, len(preds_df))

    # ══════════════════════════════════════════════════════════════════════
    # 13. Save Metrics JSON
    # ══════════════════════════════════════════════════════════════════════
    metrics_json = OUTPUT_DIR / "tcn_candidate_metrics.json"
    with open(metrics_json, "w") as f:
        json.dump(metrics, f, indent=2)
    logger.info("  Metrics saved    : %s", metrics_json)

    # ══════════════════════════════════════════════════════════════════════
    # 14. Save Summary JSON
    # ══════════════════════════════════════════════════════════════════════
    duration_sec = time.time() - start_time

    summary: dict[str, Any] = {
        "script": "scripts/train_tcn_candidate.py",
        "tahap": "6A-E1",
        "model": "TCN",
        "created_at": datetime.now().isoformat(),
        "duration_sec": round(duration_sec, 2),
        "parameters": {
            "window": WINDOW,
            "epochs": EPOCHS,
            "batch_size": BATCH_SIZE,
            "learning_rate": LEARNING_RATE,
            "patience": PATIENCE,
            "hidden_channels": HIDDEN_CHANNELS,
            "dropout": DROPOUT,
            "dilations": DILATIONS,
            "device": str(DEVICE),
        },
        "data": {
            "source": str(ARTIFACT_PATH),
            "rows": len(df_raw),
            "train_rows": meta["train_rows"],
            "val_rows": meta["val_rows"],
            "test_rows": meta["test_rows"],
            "target_source": target_source,
            "pv_feature_count": n_features_pv,
            "wt_feature_count": n_features_wt,
        },
        "training": {
            "pv_best_epoch": history_pv["best_epoch"],
            "pv_best_val_loss": history_pv["best_val_loss"],
            "pv_params": n_params_pv,
            "wt_best_epoch": history_wt["best_epoch"],
            "wt_best_val_loss": history_wt["best_val_loss"],
            "wt_params": n_params_wt,
        },
        "metrics": {
            "pv_rmse": metrics["pv_rmse"],
            "pv_r2": metrics["pv_r2"],
            "pv_smape": metrics["pv_smape"],
            "wt_rmse": metrics["wt_rmse"],
            "wt_r2": metrics["wt_r2"],
            "wt_smape": metrics["wt_smape"],
            "total_rmse": metrics["total_rmse"],
            "total_r2": metrics["total_r2"],
            "total_smape": metrics["total_smape"],
        },
        "outputs": {
            "predictions_csv": str(preds_csv),
            "metrics_json": str(metrics_json),
        },
        "status": "✅ SELESAI",
    }

    summary_json = OUTPUT_DIR / "tcn_candidate_summary.json"
    with open(summary_json, "w") as f:
        json.dump(summary, f, indent=2)
    logger.info("  Summary saved   : %s", summary_json)

    # ══════════════════════════════════════════════════════════════════════
    # 15. Production Artifacts Check
    # ══════════════════════════════════════════════════════════════════════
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

    # ══════════════════════════════════════════════════════════════════════
    # 16. Summary Log
    # ══════════════════════════════════════════════════════════════════════
    logger.info("")
    logger.info("=" * 70)
    logger.info("  RINGKASAN TCN CANDIDATE — Tahap 6A-E1")
    logger.info("=" * 70)
    logger.info("")
    logger.info("  ── Data:")
    logger.info("     Train            : %d rows", meta["train_rows"])
    logger.info("     Validation       : %d rows", meta["val_rows"])
    logger.info("     Test             : %d rows", meta["test_rows"])
    logger.info("     PV features      : %d", n_features_pv)
    logger.info("     WT features      : %d", n_features_wt)
    logger.info("")
    logger.info("  ── Model TCN:")
    logger.info("     Hidden channels  : %d", HIDDEN_CHANNELS)
    logger.info("     Dilations        : %s", DILATIONS)
    logger.info("     Dropout          : %.2f", DROPOUT)
    logger.info("     PV parameters    : %d", n_params_pv)
    logger.info("     WT parameters    : %d", n_params_wt)
    logger.info("")
    logger.info("  ── Training Progress:")
    logger.info("     PV best epoch    : %d", history_pv["best_epoch"])
    logger.info("     PV best val loss : %.6f", history_pv["best_val_loss"])
    logger.info("     WT best epoch    : %d", history_wt["best_epoch"])
    logger.info("     WT best val loss : %.6f", history_wt["best_val_loss"])
    logger.info("")
    logger.info("  ── Test Metrics:")
    logger.info("     PV  RMSE=%.4f  R²=%.4f  sMAPE=%.2f%%  Bias=%.4f",
                metrics["pv_rmse"], metrics["pv_r2"], metrics["pv_smape"], metrics["pv_bias"])
    logger.info("     WT  RMSE=%.4f  R²=%.4f  sMAPE=%.2f%%  Bias=%.4f",
                metrics["wt_rmse"], metrics["wt_r2"], metrics["wt_smape"], metrics["wt_bias"])
    logger.info("     Tot RMSE=%.4f  R²=%.4f  sMAPE=%.2f%%  Bias=%.4f",
                metrics["total_rmse"], metrics["total_r2"], metrics["total_smape"], metrics["total_bias"])
    logger.info("")
    logger.info("  ── Output Files:")
    logger.info("     Predictions    : %s", preds_csv)
    logger.info("     Metrics        : %s", metrics_json)
    logger.info("     Summary        : %s", summary_json)
    logger.info("")
    logger.info("  ── Constraints:")
    logger.info("     DLinear archived : ✅ NOT deleted (archived)")
    logger.info("     Prod artifacts   : %s", "✅ Clean" if prod_clean else "❌ ISSUE")
    logger.info("     Leaderboard      : ✅ NOT updated")
    logger.info("     Manifest         : ✅ NOT updated")
    logger.info("     Endpoint         : ✅ NOT updated")
    logger.info("     FE               : ✅ NOT updated")
    logger.info("     Git              : ✅ NOT committed")
    logger.info("")
    duration_str = f"{duration_sec:.2f}s ({duration_sec/60:.2f}m)"
    logger.info("  ── Duration: %s", duration_str)
    logger.info("")
    logger.info("  ✅ TCN CANDIDATE TRAINING SELESAI")
    logger.info("")
    logger.info("=" * 70)

    return 0


if __name__ == "__main__":
    sys.exit(main())
