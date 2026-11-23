#!/usr/bin/env python3
"""
train_cnn_lstm_candidate.py — Training Kandidat CNN-LSTM (PV & WT) — Tahap 6C-C1
=================================================================================

Purpose:
    Train a native PyTorch CNN-LSTM candidate for PV and WT supply forecasting,
    producing predictions, metrics, and summary artifacts under
    ``output/tmp/cnn_lstm_candidate/``.

    Architecture:
      Input (batch, 30, 35)
        -> transpose -> (batch, 35, 30)
        -> Conv1d(35->32, k=3, pad=1) -> ReLU
        -> transpose -> (batch, 30, 32)
        -> LSTM(32->32) -> (batch, 30, 32)
        -> last timestep -> (batch, 32)
        -> Linear(32->1)  -> (batch, 1)

    The script:
      1. Loads ``canonical_supply_daily.csv`` via pandas (direct read)
      2. Adds temporary targets and splits train/val/test kronologis
      3. Extracts PV/WT feature columns with leakage guard
      4. Builds sliding-window sequences (window=30)
      5. Standardizes X and y using StandardScaler (fit only on train)
      6. Trains CNN-LSTM for PV and WT separately (native PyTorch)
      7. Evaluates on test set
      8. Saves predictions CSV, metrics JSON, and summary JSON

Constraints (experimental — CNN-LSTM is NOT in production):
    - No production artifacts written to ``supply_forecasting/artifacts/``
    - No leaderboard / manifest / endpoint edits
    - No FE edits
    - No git add/commit/push
    - DLinear remains archived (NOT deleted, NOT compared here)
    - NO TensorFlow/Keras — native PyTorch only

Usage:
    python scripts/train_cnn_lstm_candidate.py
    python scripts/train_cnn_lstm_candidate.py --smoke
    python scripts/train_cnn_lstm_candidate.py --max-epochs 30

Output (``output/tmp/cnn_lstm_candidate/``):
    - cnn_lstm_candidate_predictions.csv
    - cnn_lstm_candidate_metrics.json
    - cnn_lstm_candidate_summary.json
"""

from __future__ import annotations

import argparse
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
logger = logging.getLogger("train_cnn_lstm")

# ── Default constants ─────────────────────────────────────────────────────────
WINDOW = 30
EPOCHS = 30
BATCH_SIZE = 64
LEARNING_RATE = 1e-3
PATIENCE = 5
CONV_CHANNELS = 32
LSTM_HIDDEN_SIZE = 32
NUM_LAYERS = 1
DROPOUT = 0.0
CONV_KERNEL_SIZE = 3

TARGET_SOURCE = "physical_estimate"
ARTIFACT_PATH = Path("supply_forecasting/artifacts/canonical_supply_daily.csv")
OUTPUT_DIR = Path("output/tmp/cnn_lstm_candidate")

# Device auto-detection
if torch.backends.mps.is_available():
    DEVICE = torch.device("mps")
elif torch.cuda.is_available():
    DEVICE = torch.device("cuda")
else:
    DEVICE = torch.device("cpu")


# ══════════════════════════════════════════════════════════════════════════════
# Native PyTorch CNN-LSTM
# ══════════════════════════════════════════════════════════════════════════════
class CNNLSTMModel(nn.Module):
    """CNN-LSTM hybrid for time-series forecasting.

    Architecture:
        Input (batch, seq_len=30, input_size=35)
          -> transpose -> (batch, input_size=35, seq_len=30)
          -> Conv1d(35 -> conv_channels, k=3, pad=1) -> ReLU
          -> transpose -> (batch, seq_len=30, conv_channels)
          -> LSTM(conv_channels -> lstm_hidden, batch_first=True)
          -> last timestep -> (batch, lstm_hidden)
          -> Linear(lstm_hidden -> 1)  -> (batch, 1)

    Expects input shape: (batch, seq_len=30, input_size=35)
    Output shape:        (batch, 1) — prediction for the next day
    """

    def __init__(
        self,
        input_size: int = 35,
        conv_channels: int = 32,
        kernel_size: int = 3,
        lstm_hidden: int = 32,
        num_layers: int = 1,
        dropout: float = 0.0,
    ):
        super().__init__()
        self.input_size = input_size
        self.conv_channels = conv_channels
        self.lstm_hidden = lstm_hidden
        self.num_layers = num_layers

        # Conv1d: extract local temporal patterns
        # Input: (batch, in_channels, length) -> (batch, out_channels, length)
        self.conv = nn.Conv1d(
            in_channels=input_size,
            out_channels=conv_channels,
            kernel_size=kernel_size,
            padding=kernel_size // 2,  # same padding
        )
        self.relu = nn.ReLU()

        # LSTM: capture sequential dependencies from CNN features
        # Input: (batch, seq_len, conv_channels)
        self.lstm = nn.LSTM(
            input_size=conv_channels,
            hidden_size=lstm_hidden,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout if num_layers > 1 else 0.0,
        )

        # Linear regression head: (batch, lstm_hidden) -> (batch, 1)
        self.fc = nn.Linear(lstm_hidden, 1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """Forward pass.

        Args:
            x: (batch, seq_len, input_size)

        Returns:
            (batch, 1)
        """
        # Step 1: Transpose for Conv1d
        # Conv1d expects (batch, channels, length)
        # x: (batch, seq_len, input_size) -> (batch, input_size, seq_len)
        x = x.transpose(1, 2)

        # Step 2: Conv1d + ReLU
        # (batch, input_size, seq_len) -> (batch, conv_channels, seq_len)
        x = self.conv(x)
        x = self.relu(x)

        # Step 3: Transpose back for LSTM
        # LSTM expects (batch, seq_len, input_size)
        # (batch, conv_channels, seq_len) -> (batch, seq_len, conv_channels)
        x = x.transpose(1, 2)

        # Step 4: LSTM
        # out: (batch, seq_len, lstm_hidden)
        out, _ = self.lstm(x)

        # Step 5: Take the last timestep
        # (batch, lstm_hidden)
        last_out = out[:, -1, :]

        # Step 6: Linear regression head
        # (batch, 1)
        y_pred = self.fc(last_out)
        return y_pred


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
            "\u26a0\ufe0f  %s split has %d rows, need > %d for window=%d \u2014 skipping",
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
        "  %-7s \u2192 X: %s, y: %s, dates: %s \u2026 %s",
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

    X shape: (n_samples, window, n_features) — reshaped to 2D for fitting.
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
def train_cnn_lstm(
    model: nn.Module,
    train_loader: torch.utils.data.DataLoader,
    val_loader: torch.utils.data.DataLoader,
    n_epochs: int,
    learning_rate: float,
    patience: int,
    device: torch.device,
    model_name: str = "CNNLSTM",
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
                logger.error("\u274c Epoch %d \u2014 NaN/Inf loss detected! Stopping.", epoch)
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
                        "\u274c Epoch %d \u2014 NaN/Inf val loss detected! Stopping.", epoch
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
                "\u274c Epoch %d \u2014 NaN/Inf detected! train_loss=%.6f, val_loss=%.6f",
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
        mark = "\U0001f7e2" if improved else "\U0001f535"
        logger.info(
            "Epoch %d/%d \u2014 train_loss=%.6f, val_loss=%.6f %s",
            epoch, n_epochs, avg_train_loss, avg_val_loss, mark,
        )

        if improved:
            best_val_loss = avg_val_loss
            best_epoch = epoch
            best_state = {k: v.clone().cpu() for k, v in model.state_dict().items()}
            patience_counter = 0
            logger.info("  \U0001f7e2 New best val_loss=%.6f at epoch %d", best_val_loss, best_epoch)
        else:
            patience_counter += 1
            logger.info(
                "  \U0001f535 val_loss not improved (%.6f vs best %.6f), patience=%d/%d",
                avg_val_loss, best_val_loss, patience_counter, patience,
            )

        if patience_counter >= patience:
            logger.info(
                "\u23f9\ufe0f  Early stopping at epoch %d (best epoch=%d, best val_loss=%.6f)",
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
# CLI argument parsing
# ══════════════════════════════════════════════════════════════════════════════
def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments for CNN-LSTM candidate training."""
    parser = argparse.ArgumentParser(
        description="Train CNN-LSTM candidate model untuk PV dan WT supply forecasting.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Contoh:\n"
            "  python scripts/train_cnn_lstm_candidate.py\n"
            "  python scripts/train_cnn_lstm_candidate.py --smoke\n"
            "  python scripts/train_cnn_lstm_candidate.py --max-epochs 30\n"
        ),
    )
    parser.add_argument(
        "--smoke",
        action="store_true",
        help="Smoke test mode: epochs=3, patience=2.",
    )
    parser.add_argument(
        "--max-epochs",
        type=int,
        default=None,
        help="Override max epochs (default: 30, smoke: 3).",
    )
    parser.add_argument(
        "--target",
        type=str,
        default=None,
        choices=["pv", "wt", "both"],
        help="Target to train: 'pv', 'wt', or 'both' (default: both).",
    )
    return parser.parse_args(argv)


# ══════════════════════════════════════════════════════════════════════════════
# Main
# ══════════════════════════════════════════════════════════════════════════════
def main() -> int:
    args = parse_args()
    start_time = time.time()

    # ── Apply CLI overrides ────────────────────────────────────────────────
    n_epochs = EPOCHS
    early_stop_patience = PATIENCE

    if args.smoke:
        n_epochs = 3
        early_stop_patience = 2
        logger.info("\U0001f525 SMOKE MODE: epochs=%d, patience=%d", n_epochs, early_stop_patience)

    if args.max_epochs is not None:
        n_epochs = args.max_epochs
        logger.info("  Override max-epochs=%d", n_epochs)

    # ── Target selection ──────────────────────────────────────────────────
    target = args.target or "both"
    logger.info("  Target: %s", target)

    logger.info("=" * 70)
    logger.info("CNN-LSTM CANDIDATE TRAINING \u2014 Tahap 6C-C1")
    logger.info("=" * 70)

    # ── Create output directories ────────────────────────────────────────
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # ── Log parameters ────────────────────────────────────────────────────
    logger.info("")
    logger.info("Parameters:")
    logger.info("  window          : %d", WINDOW)
    logger.info("  epochs          : %d", n_epochs)
    logger.info("  batch_size      : %d", BATCH_SIZE)
    logger.info("  learning_rate   : %.2e", LEARNING_RATE)
    logger.info("  patience        : %d", early_stop_patience)
    logger.info("  conv_channels   : %d", CONV_CHANNELS)
    logger.info("  kernel_size     : %d", CONV_KERNEL_SIZE)
    logger.info("  lstm_hidden     : %d", LSTM_HIDDEN_SIZE)
    logger.info("  num_layers      : %d", NUM_LAYERS)
    logger.info("  dropout         : %.2f", DROPOUT)
    logger.info("  device          : %s", DEVICE)
    logger.info("")

    # ══════════════════════════════════════════════════════════════════════
    # 1. Load Dataset
    # ══════════════════════════════════════════════════════════════════════
    logger.info("[1] Loading canonical_supply_daily.csv \u2026")
    if not ARTIFACT_PATH.exists():
        logger.error("\u274c File not found: %s", ARTIFACT_PATH)
        return 1

    df_raw = pd.read_csv(ARTIFACT_PATH)
    df_raw["date"] = pd.to_datetime(df_raw["date"])
    df_raw = df_raw.sort_values("date").reset_index(drop=True)
    logger.info("    Loaded: %d rows \u00d7 %d columns", *df_raw.shape)
    assert len(df_raw) == 6940, f"Expected 6940 rows, got {len(df_raw)}"

    # ══════════════════════════════════════════════════════════════════════
    # 2. Add Temporary Targets & Split
    # ══════════════════════════════════════════════════════════════════════
    logger.info("[2] Adding temporary targets \u2026")
    df = add_temporary_targets(df_raw)
    target_source = df["target_source"].iloc[0]
    logger.info("    target_source: %s", target_source)

    logger.info("[3] Splitting train/validation/test (kronologis) \u2026")
    train_df, val_df, test_df, meta = split_train_validation_test(df)
    logger.info("    Train: %d rows  (%s \u2026 %s)", meta["train_rows"], meta["train_start"], meta["train_end"])
    logger.info("    Val:   %d rows  (%s \u2026 %s)", meta["val_rows"], meta["val_start"], meta["val_end"])
    logger.info("    Test:  %d rows  (%s \u2026 %s)", meta["test_rows"], meta["test_start"], meta["test_end"])

    # ══════════════════════════════════════════════════════════════════════
    # 3. Feature Columns (Leakage Guard)
    # ══════════════════════════════════════════════════════════════════════
    logger.info("[4] Extracting feature columns with leakage guard \u2026")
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
    logger.info("[5] Building sequences (window=%d) \u2026", WINDOW)

    do_pv = target in ("pv", "both")
    do_wt = target in ("wt", "both")

    # ── PV ──
    if do_pv:
        logger.info("    \u2500\u2500 PV \u2500\u2500")
        X_train_pv, y_train_pv, dates_train_pv = create_sequences(
            train_df, pv_feature_cols, "pv_target_kWh_day", WINDOW, "train"
        )
        X_val_pv, y_val_pv, dates_val_pv = create_sequences(
            val_df, pv_feature_cols, "pv_target_kWh_day", WINDOW, "val"
        )
        X_test_pv, y_test_pv, dates_test_pv = create_sequences(
            test_df, pv_feature_cols, "pv_target_kWh_day", WINDOW, "test"
        )
    else:
        X_train_pv = X_val_pv = X_test_pv = np.empty((0,))
        y_train_pv = y_val_pv = y_test_pv = np.empty(0)
        dates_test_pv = pd.DatetimeIndex([])

    # ── WT ──
    if do_wt:
        logger.info("    \u2500\u2500 WT \u2500\u2500")
        X_train_wt, y_train_wt, dates_train_wt = create_sequences(
            train_df, wt_feature_cols, "wt_target_kWh_day", WINDOW, "train"
        )
        X_val_wt, y_val_wt, dates_val_wt = create_sequences(
            val_df, wt_feature_cols, "wt_target_kWh_day", WINDOW, "val"
        )
        X_test_wt, y_test_wt, dates_test_wt = create_sequences(
            test_df, wt_feature_cols, "wt_target_kWh_day", WINDOW, "test"
        )
    else:
        X_train_wt = X_val_wt = X_test_wt = np.empty((0,))
        y_train_wt = y_val_wt = y_test_wt = np.empty(0)
        dates_test_wt = pd.DatetimeIndex([])

    # ══════════════════════════════════════════════════════════════════════
    # 5. Fit Scalers (train only) & Transform
    # ══════════════════════════════════════════════════════════════════════
    logger.info("[6] Fitting StandardScaler on train split only \u2026")

    # ── PV scalers ──
    if do_pv:
        x_scaler_pv, y_scaler_pv = fit_scalers_on_train(X_train_pv, y_train_pv)
        X_train_pv_s, y_train_pv_s = transform_split(X_train_pv, y_train_pv, x_scaler_pv, y_scaler_pv)
        X_val_pv_s, y_val_pv_s = transform_split(X_val_pv, y_val_pv, x_scaler_pv, y_scaler_pv)
        X_test_pv_s, y_test_pv_s = transform_split(X_test_pv, y_test_pv, x_scaler_pv, y_scaler_pv)
        n_features_pv = X_train_pv_s.shape[2]
        logger.info("  \u2705 PV scalers fit: X_scaler mean shape=%s, y_scaler mean=%.4f",
                    str(x_scaler_pv.mean_.shape), float(y_scaler_pv.mean_[0]))
    else:
        x_scaler_pv = y_scaler_pv = None
        X_train_pv_s = X_val_pv_s = X_test_pv_s = np.empty((0, 1, 1))
        y_train_pv_s = y_val_pv_s = y_test_pv_s = np.empty(0)
        n_features_pv = 0

    # ── WT scalers ──
    if do_wt:
        x_scaler_wt, y_scaler_wt = fit_scalers_on_train(X_train_wt, y_train_wt)
        X_train_wt_s, y_train_wt_s = transform_split(X_train_wt, y_train_wt, x_scaler_wt, y_scaler_wt)
        X_val_wt_s, y_val_wt_s = transform_split(X_val_wt, y_val_wt, x_scaler_wt, y_scaler_wt)
        X_test_wt_s, y_test_wt_s = transform_split(X_test_wt, y_test_wt, x_scaler_wt, y_scaler_wt)
        n_features_wt = X_train_wt_s.shape[2]
        logger.info("  \u2705 WT scalers fit: X_scaler mean shape=%s, y_scaler mean=%.4f",
                    str(x_scaler_wt.mean_.shape), float(y_scaler_wt.mean_[0]))
    else:
        x_scaler_wt = y_scaler_wt = None
        X_train_wt_s = X_val_wt_s = X_test_wt_s = np.empty((0, 1, 1))
        y_train_wt_s = y_val_wt_s = y_test_wt_s = np.empty(0)
        n_features_wt = 0

    # ══════════════════════════════════════════════════════════════════════
    # 6. Create DataLoaders
    # ══════════════════════════════════════════════════════════════════════
    logger.info("[7] Creating DataLoaders \u2026")

    if do_pv:
        train_loader_pv = torch.utils.data.DataLoader(
            SequenceDataset(X_train_pv_s, y_train_pv_s),
            batch_size=BATCH_SIZE, shuffle=True,
        )
        val_loader_pv = torch.utils.data.DataLoader(
            SequenceDataset(X_val_pv_s, y_val_pv_s),
            batch_size=BATCH_SIZE, shuffle=False,
        )
        logger.info("  PV \u2014 train batches: %d, val batches: %d",
                    len(train_loader_pv), len(val_loader_pv))
    else:
        train_loader_pv = val_loader_pv = None

    if do_wt:
        train_loader_wt = torch.utils.data.DataLoader(
            SequenceDataset(X_train_wt_s, y_train_wt_s),
            batch_size=BATCH_SIZE, shuffle=True,
        )
        val_loader_wt = torch.utils.data.DataLoader(
            SequenceDataset(X_val_wt_s, y_val_wt_s),
            batch_size=BATCH_SIZE, shuffle=False,
        )
        logger.info("  WT \u2014 train batches: %d, val batches: %d",
                    len(train_loader_wt), len(val_loader_wt))
    else:
        train_loader_wt = val_loader_wt = None

    # ══════════════════════════════════════════════════════════════════════
    # 7. Build CNN-LSTM Models
    # ══════════════════════════════════════════════════════════════════════
    logger.info("[8] Building CNN-LSTM model(s) \u2026")

    n_params_pv = 0
    n_params_wt = 0

    if do_pv:
        cnn_lstm_pv = CNNLSTMModel(
            input_size=n_features_pv,
            conv_channels=CONV_CHANNELS,
            kernel_size=CONV_KERNEL_SIZE,
            lstm_hidden=LSTM_HIDDEN_SIZE,
            num_layers=NUM_LAYERS,
            dropout=DROPOUT,
        )
        n_params_pv = sum(p.numel() for p in cnn_lstm_pv.parameters())
        logger.info("  PV model parameters: %d", n_params_pv)
    else:
        cnn_lstm_pv = None

    if do_wt:
        cnn_lstm_wt = CNNLSTMModel(
            input_size=n_features_wt,
            conv_channels=CONV_CHANNELS,
            kernel_size=CONV_KERNEL_SIZE,
            lstm_hidden=LSTM_HIDDEN_SIZE,
            num_layers=NUM_LAYERS,
            dropout=DROPOUT,
        )
        n_params_wt = sum(p.numel() for p in cnn_lstm_wt.parameters())
        logger.info("  WT model parameters: %d", n_params_wt)
    else:
        cnn_lstm_wt = None

    # ══════════════════════════════════════════════════════════════════════
    # 8. Train PV
    # ══════════════════════════════════════════════════════════════════════
    history_pv: dict[str, Any] = {}
    if do_pv:
        logger.info("[9] Training CNN-LSTM-PV \u2026")
        cnn_lstm_pv, history_pv = train_cnn_lstm(
            cnn_lstm_pv, train_loader_pv, val_loader_pv,
            n_epochs=n_epochs, learning_rate=LEARNING_RATE,
            patience=early_stop_patience, device=DEVICE, model_name="CNNLSTM-PV",
        )
        logger.info("  \u2705 CNN-LSTM-PV training complete. Best epoch=%d, best val_loss=%.6f",
                    history_pv["best_epoch"], history_pv["best_val_loss"])

    # ══════════════════════════════════════════════════════════════════════
    # 9. Train WT
    # ══════════════════════════════════════════════════════════════════════
    history_wt: dict[str, Any] = {}
    if do_wt:
        logger.info("[10] Training CNN-LSTM-WT \u2026")
        cnn_lstm_wt, history_wt = train_cnn_lstm(
            cnn_lstm_wt, train_loader_wt, val_loader_wt,
            n_epochs=n_epochs, learning_rate=LEARNING_RATE,
            patience=early_stop_patience, device=DEVICE, model_name="CNNLSTM-WT",
        )
        logger.info("  \u2705 CNN-LSTM-WT training complete. Best epoch=%d, best val_loss=%.6f",
                    history_wt["best_epoch"], history_wt["best_val_loss"])

    # ══════════════════════════════════════════════════════════════════════
    # 10. Evaluate on Test Set
    # ══════════════════════════════════════════════════════════════════════
    logger.info("[11] Evaluating on test set \u2026")

    # ── PV predictions ──
    if do_pv and len(X_test_pv_s) > 0:
        pv_preds = predict_test(cnn_lstm_pv, X_test_pv_s, y_scaler_pv, DEVICE)
        pv_actual = y_test_pv
    else:
        pv_preds = np.empty(0)
        pv_actual = np.empty(0)

    # ── WT predictions ──
    if do_wt and len(X_test_wt_s) > 0:
        wt_preds = predict_test(cnn_lstm_wt, X_test_wt_s, y_scaler_wt, DEVICE)
        wt_actual = y_test_wt
    else:
        wt_preds = np.empty(0)
        wt_actual = np.empty(0)

    # ── Total ──
    if len(pv_actual) > 0 and len(wt_actual) > 0:
        total_actual = pv_actual + wt_actual
        total_preds = pv_preds + wt_preds
    else:
        total_actual = pv_actual if len(pv_actual) > 0 else wt_actual
        total_preds = pv_preds if len(pv_preds) > 0 else wt_preds

    # Determine which target dates to use for CSV
    all_dates = dates_test_pv if len(dates_test_pv) > 0 else dates_test_wt

    # ══════════════════════════════════════════════════════════════════════
    # 11. Compute Metrics
    # ══════════════════════════════════════════════════════════════════════
    logger.info("[12] Computing metrics \u2026")

    metrics: dict[str, Any] = {
        "model": "CNNLSTM",
        "conv_channels": CONV_CHANNELS,
        "kernel_size": CONV_KERNEL_SIZE,
        "lstm_hidden_size": LSTM_HIDDEN_SIZE,
        "target_source": target_source,
        "window": WINDOW,
        "num_layers": NUM_LAYERS,
        "dropout": DROPOUT,
        "target": target,
        "pv_feature_count": n_features_pv,
        "wt_feature_count": n_features_wt,
    }

    if do_pv and len(pv_actual) > 0:
        pv_metrics = regression_metrics(pv_actual, pv_preds, prefix="pv_")
        metrics.update(pv_metrics)
    if do_wt and len(wt_actual) > 0:
        wt_metrics = regression_metrics(wt_actual, wt_preds, prefix="wt_")
        metrics.update(wt_metrics)
    if len(total_actual) > 0:
        total_metrics = regression_metrics(total_actual, total_preds, prefix="total_")
        metrics.update(total_metrics)

    # ── Print metrics ──────────────────────────────────────────────────────
    logger.info("")
    logger.info("\u2500" * 60)
    logger.info("TEST SET METRICS")
    logger.info("\u2500" * 60)
    metric_prefixes = []
    if do_pv and "pv_rmse" in metrics:
        metric_prefixes.append(("PV", "pv_"))
    if do_wt and "wt_rmse" in metrics:
        metric_prefixes.append(("WT", "wt_"))
    if len(total_actual) > 0 and "total_rmse" in metrics:
        metric_prefixes.append(("Total", "total_"))
    for prefix_name, prefix_key in metric_prefixes:
        logger.info("  %s:", prefix_name)
        logger.info("    RMSE  : %.4f", metrics[f"{prefix_key}rmse"])
        logger.info("    R\u00b2    : %.4f", metrics[f"{prefix_key}r2"])
        logger.info("    Bias  : %.4f", metrics[f"{prefix_key}bias"])
        logger.info("    sMAPE : %.2f%%", metrics[f"{prefix_key}smape"])
    logger.info("\u2500" * 60)
    logger.info("")

    # ══════════════════════════════════════════════════════════════════════
    # 12. Save Predictions CSV
    # ══════════════════════════════════════════════════════════════════════
    logger.info("[13] Saving predictions \u2026")

    preds_data: dict[str, Any] = {"date": all_dates}
    if do_pv and len(pv_actual) > 0:
        preds_data["pv_actual"] = pv_actual
        preds_data["pv_cnn_lstm_pred"] = pv_preds
    if do_wt and len(wt_actual) > 0:
        preds_data["wt_actual"] = wt_actual
        preds_data["wt_cnn_lstm_pred"] = wt_preds
    if len(total_actual) > 0:
        preds_data["total_actual"] = total_actual
        preds_data["total_cnn_lstm_pred"] = total_preds

    preds_df = pd.DataFrame(preds_data)
    preds_csv = OUTPUT_DIR / "cnn_lstm_candidate_predictions.csv"
    preds_df.to_csv(preds_csv, index=False)
    logger.info("  Predictions saved: %s (%d rows)", preds_csv, len(preds_df))

    # ══════════════════════════════════════════════════════════════════════
    # 13. Save Metrics JSON
    # ══════════════════════════════════════════════════════════════════════
    metrics_json = OUTPUT_DIR / "cnn_lstm_candidate_metrics.json"
    with open(metrics_json, "w") as f:
        json.dump(metrics, f, indent=2)
    logger.info("  Metrics saved    : %s", metrics_json)

    # ══════════════════════════════════════════════════════════════════════
    # 14. Save Summary JSON
    # ══════════════════════════════════════════════════════════════════════
    duration_sec = time.time() - start_time

    summary_metrics: dict[str, Any] = {}
    if "pv_rmse" in metrics:
        summary_metrics["pv_rmse"] = metrics["pv_rmse"]
        summary_metrics["pv_r2"] = metrics["pv_r2"]
        summary_metrics["pv_smape"] = metrics["pv_smape"]
    if "wt_rmse" in metrics:
        summary_metrics["wt_rmse"] = metrics["wt_rmse"]
        summary_metrics["wt_r2"] = metrics["wt_r2"]
        summary_metrics["wt_smape"] = metrics["wt_smape"]
    if "total_rmse" in metrics:
        summary_metrics["total_rmse"] = metrics["total_rmse"]
        summary_metrics["total_r2"] = metrics["total_r2"]
        summary_metrics["total_smape"] = metrics["total_smape"]

    summary_training: dict[str, Any] = {}
    if do_pv:
        summary_training["pv_best_epoch"] = history_pv.get("best_epoch", 0)
        summary_training["pv_best_val_loss"] = history_pv.get("best_val_loss", 0.0)
        summary_training["pv_params"] = n_params_pv
    if do_wt:
        summary_training["wt_best_epoch"] = history_wt.get("best_epoch", 0)
        summary_training["wt_best_val_loss"] = history_wt.get("best_val_loss", 0.0)
        summary_training["wt_params"] = n_params_wt

    summary: dict[str, Any] = {
        "script": "scripts/train_cnn_lstm_candidate.py",
        "tahap": "6C-C1",
        "model": "CNNLSTM",
        "target": target,
        "conv_channels": CONV_CHANNELS,
        "kernel_size": CONV_KERNEL_SIZE,
        "lstm_hidden_size": LSTM_HIDDEN_SIZE,
        "created_at": datetime.now().isoformat(),
        "duration_sec": round(duration_sec, 2),
        "parameters": {
            "window": WINDOW,
            "epochs": n_epochs,
            "batch_size": BATCH_SIZE,
            "learning_rate": LEARNING_RATE,
            "patience": early_stop_patience,
            "conv_channels": CONV_CHANNELS,
            "kernel_size": CONV_KERNEL_SIZE,
            "lstm_hidden_size": LSTM_HIDDEN_SIZE,
            "num_layers": NUM_LAYERS,
            "dropout": DROPOUT,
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
        "training": summary_training,
        "metrics": summary_metrics,
        "outputs": {
            "predictions_csv": str(preds_csv),
            "metrics_json": str(metrics_json),
        },
        "status": "\u2705 SELESAI",
    }

    summary_json = OUTPUT_DIR / "cnn_lstm_candidate_summary.json"
    with open(summary_json, "w") as f:
        json.dump(summary, f, indent=2)
    logger.info("  Summary saved   : %s", summary_json)

    # ══════════════════════════════════════════════════════════════════════
    # 15. Production Artifacts Check
    # ══════════════════════════════════════════════════════════════════════
    prod_artifacts_dir = Path("supply_forecasting/artifacts")
    forbidden_markers = [
        "cnn_lstm_metrics.json",
        "cnn_lstm_test_predictions.csv",
        "cnn_lstm_candidate_predictions.csv",
        "bilstm_metrics.json",
        "bilstm_test_predictions.csv",
        "bilstm_candidate_predictions.csv",
        "lstm_metrics.json",
        "lstm_test_predictions.csv",
        "lstm_candidate_predictions.csv",
    ]
    prod_clean = True
    for fname in forbidden_markers:
        fpath = prod_artifacts_dir / fname
        if fpath.exists():
            logger.warning("\u26a0\ufe0f  Forbidden: %s found in production artifacts!", fpath)
            prod_clean = False
    if prod_clean:
        logger.info("\u2705 No CNN-LSTM / Bi-LSTM / LSTM production artifacts written (clean).")

    # ══════════════════════════════════════════════════════════════════════
    # 16. Summary Log
    # ══════════════════════════════════════════════════════════════════════
    logger.info("")
    logger.info("=" * 70)
    logger.info("  RINGKASAN CNN-LSTM CANDIDATE \u2014 Tahap 6C-C1")
    logger.info("=" * 70)
    logger.info("")
    logger.info("  \u2500\u2500 Data:")
    logger.info("     Train            : %d rows", meta["train_rows"])
    logger.info("     Validation       : %d rows", meta["val_rows"])
    logger.info("     Test             : %d rows", meta["test_rows"])
    logger.info("     Target           : %s", target)
    if do_pv:
        logger.info("     PV features      : %d", n_features_pv)
    if do_wt:
        logger.info("     WT features      : %d", n_features_wt)
    logger.info("")
    logger.info("  \u2500\u2500 Model CNN-LSTM:")
    logger.info("     Conv channels    : %d", CONV_CHANNELS)
    logger.info("     Kernel size      : %d", CONV_KERNEL_SIZE)
    logger.info("     LSTM hidden      : %d", LSTM_HIDDEN_SIZE)
    logger.info("     Num layers       : %d", NUM_LAYERS)
    logger.info("     Dropout          : %.2f", DROPOUT)
    if do_pv:
        logger.info("     PV parameters    : %d", n_params_pv)
    if do_wt:
        logger.info("     WT parameters    : %d", n_params_wt)
    logger.info("")
    logger.info("  \u2500\u2500 Training Progress:")
    if do_pv:
        logger.info("     PV best epoch    : %s", history_pv.get("best_epoch", "N/A"))
        logger.info("     PV best val loss : %s", f"{history_pv.get('best_val_loss', 'N/A'):.6f}" if isinstance(history_pv.get('best_val_loss'), float) else history_pv.get('best_val_loss', 'N/A'))
    if do_wt:
        logger.info("     WT best epoch    : %s", history_wt.get("best_epoch", "N/A"))
        logger.info("     WT best val loss : %s", f"{history_wt.get('best_val_loss', 'N/A'):.6f}" if isinstance(history_wt.get('best_val_loss'), float) else history_wt.get('best_val_loss', 'N/A'))
    logger.info("")
    logger.info("  \u2500\u2500 Test Metrics:")
    if "pv_rmse" in metrics:
        logger.info("     PV  RMSE=%.4f  R\u00b2=%.4f  sMAPE=%.2f%%  Bias=%.4f",
                    metrics["pv_rmse"], metrics["pv_r2"], metrics["pv_smape"], metrics["pv_bias"])
    if "wt_rmse" in metrics:
        logger.info("     WT  RMSE=%.4f  R\u00b2=%.4f  sMAPE=%.2f%%  Bias=%.4f",
                    metrics["wt_rmse"], metrics["wt_r2"], metrics["wt_smape"], metrics["wt_bias"])
    if "total_rmse" in metrics:
        logger.info("     Tot RMSE=%.4f  R\u00b2=%.4f  sMAPE=%.2f%%  Bias=%.4f",
                    metrics["total_rmse"], metrics["total_r2"], metrics["total_smape"], metrics["total_bias"])
    logger.info("")
    logger.info("  \u2500\u2500 Output Files:")
    logger.info("     Predictions    : %s", preds_csv)
    logger.info("     Metrics        : %s", metrics_json)
    logger.info("     Summary        : %s", summary_json)
    logger.info("")
    logger.info("  \u2500\u2500 Constraints:")
    logger.info("     DLinear archived : \u2705 NOT deleted (archived)")
    logger.info("     Prod artifacts   : %s", "\u2705 Clean" if prod_clean else "\u274c ISSUE")
    logger.info("     Leaderboard      : \u2705 NOT updated")
    logger.info("     Manifest         : \u2705 NOT updated")
    logger.info("     Endpoint         : \u2705 NOT updated")
    logger.info("     FE               : \u2705 NOT updated")
    logger.info("     Git              : \u2705 NOT committed")
    logger.info("")
    duration_str = f"{duration_sec:.2f}s ({duration_sec/60:.2f}m)"
    logger.info("  \u2500\u2500 Duration: %s", duration_str)
    logger.info("")
    logger.info("  \u2705 CNN-LSTM CANDIDATE TRAINING SELESAI")
    logger.info("")
    logger.info("=" * 70)

    return 0


if __name__ == "__main__":
    sys.exit(main())
