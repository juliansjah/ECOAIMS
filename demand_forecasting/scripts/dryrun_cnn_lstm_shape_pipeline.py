#!/usr/bin/env python3
"""
dryrun_cnn_lstm_shape_pipeline.py — CNN-LSTM Shape Dry-Run (Tahap 6C-B1)

Purpose:
    Validate sequence windowing AND CNN-LSTM tensor shapes for native PyTorch
    CNN-LSTM model WITHOUT actually training any model or creating artifacts.

    CNN-LSTM Architecture:
      1. Input:  (batch, seq_len=30, input_size=35)   ← from sliding window
      2. Transpose:  (batch, input_size=35, seq_len=30) ← Conv1d expects (batch, channels, length)
      3. Conv1d(in_channels=35, out_channels=32, kernel_size=3, padding=1)
         → (batch, 32, 30)
      4. Transpose:  (batch, seq_len=30, channels=32)  ← LSTM expects (batch, seq_len, input_size)
      5. LSTM(input_size=32, hidden_size=32, batch_first=True)
         → (batch, seq_len=30, hidden_size=32)
      6. Last timestep: (batch, hidden_size=32)
      7. Linear(head): → (batch, 1)

Steps:
    1. Load canonical_supply_daily.csv
    2. Add temporary targets (pv_target_kWh_day, wt_target_kWh_day)
    3. Split train / validation / test (kronologis)
    4. Extract PV / WT feature columns (leakage guard)
    5. Build sequences with window=30 (no cross-boundary)
    6. Print shape, dates, null checks
    7. Simulate CNN-LSTM shapes with dummy batch using nn.Conv1d + nn.LSTM
    8. Verdict

Constraints:
    - No model training
    - No artifact creation
    - No metrics/predictions CSV output
    - Read-only validation

Usage:
    python scripts/dryrun_cnn_lstm_shape_pipeline.py
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import torch.nn as nn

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

# ── Setup logging ──────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("dryrun_cnn_lstm")

# ── Constants ──────────────────────────────────────────────────────────────────
WINDOW = 30
TARGET_PV = "pv_target_kWh_day"
TARGET_WT = "wt_target_kWh_day"
ARTIFACT_PATH = Path("supply_forecasting/artifacts/canonical_supply_daily.csv")
TARGET_SOURCE = "physical_estimate"

# LSTM expected shapes (for base sequence validation)
EXPECTED_INPUT_SIZE = 35
EXPECTED_SEQ_LEN = 30
EXPECTED_TEST_SEQUENCES = 1066  # 1096 - 30
EXPECTED_FIRST_TEST_DATE = "2022-01-31"

# CNN-LSTM expected shapes
CNN_IN_CHANNELS = 35   # same as input_size
CNN_OUT_CHANNELS = 32
CNN_KERNEL_SIZE = 3
CNN_PADDING = 1
LSTM_INPUT_SIZE = 32   # same as CNN out_channels
LSTM_HIDDEN_SIZE = 32
BATCH_SIZE = 8


# ══════════════════════════════════════════════════════════════════════════════
# Sequence Windowing Helpers (identical to LSTM dry-run)
# ══════════════════════════════════════════════════════════════════════════════
def create_sequences(
    df: pd.DataFrame,
    feature_cols: list[str],
    target_col: str,
    window: int,
    split_name: str,
) -> tuple[np.ndarray, np.ndarray, pd.DatetimeIndex]:
    """Create sliding window sequences from a single split.

    Parameters
    ----------
    df : pd.DataFrame
        Data split (train/val/test) sorted by date ascending.
    feature_cols : list[str]
        Feature column names.
    target_col : str
        Target column name.
    window : int
        Sequence length (lookback window).
    split_name : str
        Label for logging (e.g. ``"train"``, ``"val"``, ``"test"``).

    Returns
    -------
    tuple[np.ndarray, np.ndarray, pd.DatetimeIndex]
        - ``X`` : shape ``(n_sequences, window, n_features)``
                 Compatible with nn.LSTM(batch_first=True) input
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

    # Slide window: use past `window` days to predict the NEXT day.
    for i in range(window, n):
        X_seq = df[feature_cols].iloc[i - window : i].values.astype(np.float32)
        y_val = df[target_col].iloc[i]
        target_date = df["date"].iloc[i]

        X_list.append(X_seq)
        y_list.append(y_val)
        date_list.append(target_date)

    X = np.stack(X_list, axis=0)       # (n-window, window, n_features)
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


def check_nulls(
    X: np.ndarray,
    y: np.ndarray,
    label: str,
) -> int:
    """Check for NaN/Inf in arrays, return total bad count."""
    bad_x = int(~np.isfinite(X).all(axis=(1, 2)).all())
    bad_y = int(~np.isfinite(y).all())
    total = bad_x + bad_y
    if total > 0:
        logger.warning("  \u26a0\ufe0f  %s: %d non-finite values (X=%d, y=%d)", label, total, bad_x, bad_y)
    else:
        logger.info("  \u2705 %s: no nulls / non-finite", label)
    return total


def validate_lstm_shapes(
    X_train: np.ndarray,
    X_val: np.ndarray,
    X_test: np.ndarray,
    model_label: str,
) -> bool:
    """Validate expected LSTM-compatible shapes (window=30, input_size=35)."""
    ok = True
    for name, arr in [("train", X_train), ("val", X_val), ("test", X_test)]:
        if len(arr) == 0:
            logger.warning("  \u26a0\ufe0f  %s %s: empty array, skipping shape check", model_label, name)
            continue
        if arr.ndim != 3:
            logger.warning("  \u274c %s %s: expected 3D, got %dD", model_label, name, arr.ndim)
            ok = False
            continue
        n_seq, seq_len, n_feat = arr.shape
        checks = []
        if seq_len != EXPECTED_SEQ_LEN:
            checks.append(f"seq_len={seq_len} (expected {EXPECTED_SEQ_LEN})")
        if n_feat != EXPECTED_INPUT_SIZE:
            checks.append(f"input_size={n_feat} (expected {EXPECTED_INPUT_SIZE})")
        if checks:
            logger.warning("  \u274c %s %s: %s", model_label, name, "; ".join(checks))
            ok = False
        else:
            logger.info(
                "  \u2705 %s %s: shape %s (seq_len=%d, input_size=%d)",
                model_label, name, str(arr.shape), EXPECTED_SEQ_LEN, EXPECTED_INPUT_SIZE,
            )
    return ok


# ══════════════════════════════════════════════════════════════════════════════
# CNN-LSTM Shape Simulation (no training)
# ══════════════════════════════════════════════════════════════════════════════
def simulate_cnn_lstm_shapes(
    X_sample: np.ndarray,
    label: str,
) -> bool:
    """Simulate CNN-LSTM forward shapes using a dummy batch.

    Architecture:
        Input (batch, 30, 35)
          → transpose → (batch, 35, 30)
          → Conv1d(35→32, k=3, pad=1) → (batch, 32, 30)
          → transpose → (batch, 30, 32)
          → LSTM(32→32) → (batch, 30, 32)
          → last timestep → (batch, 32)
          → Linear(32→1) → (batch, 1)

    Returns True if all shapes match expectations.
    """
    logger.info("\n  \u2500" * 30)
    logger.info("  CNN-LSTM SHAPE SIMULATION (%s)", label)
    logger.info("  \u2500" * 30)

    batch = min(BATCH_SIZE, len(X_sample))
    x_np = X_sample[:batch]  # (batch, 30, 35)

    # ── Tensor awal ─────────────────────────────────────────────────────
    x = torch.from_numpy(x_np)
    assert x.shape == (batch, EXPECTED_SEQ_LEN, EXPECTED_INPUT_SIZE), (
        f"Initial tensor: expected ({batch}, {EXPECTED_SEQ_LEN}, {EXPECTED_INPUT_SIZE}), "
        f"got {tuple(x.shape)}"
    )
    logger.info("  \u2705 Input tensor        : %s  (batch, seq_len, input_size)", str(tuple(x.shape)))

    # ── Conv1d ──────────────────────────────────────────────────────────
    # Conv1d expects (batch, channels, length)
    x_conv_in = x.transpose(1, 2)  # (batch, 35, 30)
    assert x_conv_in.shape == (batch, EXPECTED_INPUT_SIZE, EXPECTED_SEQ_LEN), (
        f"Conv1d input: expected ({batch}, {EXPECTED_INPUT_SIZE}, {EXPECTED_SEQ_LEN}), "
        f"got {tuple(x_conv_in.shape)}"
    )
    logger.info("  \u2705 Conv1d input        : %s  (batch, in_channels=%d, length=%d)",
                str(tuple(x_conv_in.shape)), CNN_IN_CHANNELS, EXPECTED_SEQ_LEN)

    conv1d = nn.Conv1d(
        in_channels=CNN_IN_CHANNELS,
        out_channels=CNN_OUT_CHANNELS,
        kernel_size=CNN_KERNEL_SIZE,
        padding=CNN_PADDING,
    )
    with torch.no_grad():
        x_conv_out = conv1d(x_conv_in)

    assert x_conv_out.shape == (batch, CNN_OUT_CHANNELS, EXPECTED_SEQ_LEN), (
        f"Conv1d output: expected ({batch}, {CNN_OUT_CHANNELS}, {EXPECTED_SEQ_LEN}), "
        f"got {tuple(x_conv_out.shape)}"
    )
    logger.info("  \u2705 Conv1d output       : %s  (batch, out_channels=%d, length=%d)",
                str(tuple(x_conv_out.shape)), CNN_OUT_CHANNELS, EXPECTED_SEQ_LEN)

    # ── Transpose back for LSTM ────────────────────────────────────────
    x_lstm_in = x_conv_out.transpose(1, 2)  # (batch, 30, 32)
    assert x_lstm_in.shape == (batch, EXPECTED_SEQ_LEN, LSTM_INPUT_SIZE), (
        f"LSTM input: expected ({batch}, {EXPECTED_SEQ_LEN}, {LSTM_INPUT_SIZE}), "
        f"got {tuple(x_lstm_in.shape)}"
    )
    logger.info("  \u2705 LSTM input          : %s  (batch, seq_len=%d, input_size=%d)",
                str(tuple(x_lstm_in.shape)), EXPECTED_SEQ_LEN, LSTM_INPUT_SIZE)

    # ── LSTM ────────────────────────────────────────────────────────────
    lstm = nn.LSTM(
        input_size=LSTM_INPUT_SIZE,
        hidden_size=LSTM_HIDDEN_SIZE,
        batch_first=True,
    )
    with torch.no_grad():
        lstm_out, (h_n, c_n) = lstm(x_lstm_in)

    assert lstm_out.shape == (batch, EXPECTED_SEQ_LEN, LSTM_HIDDEN_SIZE), (
        f"LSTM output: expected ({batch}, {EXPECTED_SEQ_LEN}, {LSTM_HIDDEN_SIZE}), "
        f"got {tuple(lstm_out.shape)}"
    )
    logger.info("  \u2705 LSTM output         : %s  (batch, seq_len=%d, hidden_size=%d)",
                str(tuple(lstm_out.shape)), EXPECTED_SEQ_LEN, LSTM_HIDDEN_SIZE)

    # ── Last timestep ────────────────────────────────────────────────────
    last_timestep = lstm_out[:, -1, :]  # (batch, hidden_size)
    assert last_timestep.shape == (batch, LSTM_HIDDEN_SIZE), (
        f"Last timestep: expected ({batch}, {LSTM_HIDDEN_SIZE}), "
        f"got {tuple(last_timestep.shape)}"
    )
    logger.info("  \u2705 Last timestep       : %s  (batch, hidden_size=%d)",
                str(tuple(last_timestep.shape)), LSTM_HIDDEN_SIZE)

    # ── Linear head ──────────────────────────────────────────────────────
    head = nn.Linear(LSTM_HIDDEN_SIZE, 1)
    with torch.no_grad():
        output = head(last_timestep)

    assert output.shape == (batch, 1), (
        f"Head output: expected ({batch}, 1), got {tuple(output.shape)}"
    )
    logger.info("  \u2705 Head output         : %s  (batch, 1)", str(tuple(output.shape)))

    # ── Summary ──────────────────────────────────────────────────────────
    logger.info("  \u2500" * 30)
    logger.info("  CNN-LSTM shape chain for %s:", label)
    logger.info("    Input      : %s", str(tuple(x.shape)))
    logger.info("    \u2192 Conv1d  : %s", str(tuple(x_conv_in.shape)))
    logger.info("    \u2192 Conv1d  : %s", str(tuple(x_conv_out.shape)))
    logger.info("    \u2192 LSTM in : %s", str(tuple(x_lstm_in.shape)))
    logger.info("    \u2192 LSTM out: %s", str(tuple(lstm_out.shape)))
    logger.info("    \u2192 Last ts : %s", str(tuple(last_timestep.shape)))
    logger.info("    \u2192 Head    : %s", str(tuple(output.shape)))
    logger.info("  \u2705 All CNN-LSTM shapes VALID for %s", label)

    return True


# ══════════════════════════════════════════════════════════════════════════════
# Main
# ══════════════════════════════════════════════════════════════════════════════
def main() -> None:
    logger.info("=" * 70)
    logger.info("CNN-LSTM SHAPE DRY-RUN PIPELINE (Tahap 6C-B1)")
    logger.info("=" * 70)
    logger.info("Validating sequence pipeline + CNN-LSTM tensor shapes")
    logger.info("Architecture: Input → Conv1d → LSTM → Linear")
    logger.info("Window=%d | input_size=%d | batch=%d",
                WINDOW, EXPECTED_INPUT_SIZE, BATCH_SIZE)
    logger.info("=" * 70)

    # ── 1. Load dataset ────────────────────────────────────────────────
    logger.info("\n[1] Loading canonical_supply_daily.csv \u2026")
    if not ARTIFACT_PATH.exists():
        logger.error("\u274c File not found: %s", ARTIFACT_PATH)
        sys.exit(1)

    df_raw = pd.read_csv(ARTIFACT_PATH)
    logger.info("    Loaded: %d rows \u00d7 %d columns", *df_raw.shape)
    assert len(df_raw) == 6940, f"Expected 6940 rows, got {len(df_raw)}"

    # ── 2. Convert date & sort ─────────────────────────────────────────
    df_raw["date"] = pd.to_datetime(df_raw["date"])
    df_raw = df_raw.sort_values("date").reset_index(drop=True)

    # ── 3. Add temporary targets ───────────────────────────────────────
    logger.info("\n[2] Adding temporary targets \u2026")
    df = add_temporary_targets(df_raw)
    target_source = df["target_source"].iloc[0]
    logger.info("    target_source: %s", target_source)
    assert TARGET_PV in df.columns, f"Missing {TARGET_PV}"
    assert TARGET_WT in df.columns, f"Missing {TARGET_WT}"

    # ── 4. Split train / validation / test ──────────────────────────────
    logger.info("\n[3] Splitting train/validation/test (kronologis) \u2026")
    train_df, val_df, test_df, meta = split_train_validation_test(df)
    logger.info(
        "    Train: %d rows  (%s \u2026 %s)",
        meta["train_rows"], meta["train_start"], meta["train_end"],
    )
    logger.info(
        "    Val:   %d rows  (%s \u2026 %s)",
        meta["val_rows"], meta["val_start"], meta["val_end"],
    )
    logger.info(
        "    Test:  %d rows  (%s \u2026 %s)",
        meta["test_rows"], meta["test_start"], meta["test_end"],
    )

    # ── 5. Feature columns (leakage guard) ──────────────────────────────
    logger.info("\n[4] Extracting feature columns with leakage guard \u2026")
    pv_feature_cols = get_pv_feature_columns(df, target_source=TARGET_SOURCE)
    wt_feature_cols = get_wt_feature_columns(df, target_source=TARGET_SOURCE)
    logger.info("    PV feature count: %d", len(pv_feature_cols))
    logger.info("    WT feature count: %d", len(wt_feature_cols))
    assert len(pv_feature_cols) == EXPECTED_INPUT_SIZE, (
        f"Expected {EXPECTED_INPUT_SIZE} PV features, got {len(pv_feature_cols)}"
    )
    assert len(wt_feature_cols) == EXPECTED_INPUT_SIZE, (
        f"Expected {EXPECTED_INPUT_SIZE} WT features, got {len(wt_feature_cols)}"
    )

    # ── 6. Validate no leakage ─────────────────────────────────────────
    logger.info("\n[5] Validating no leakage \u2026")
    pv_forbidden = _build_leakage_forbidden_cols("pv", TARGET_SOURCE)
    wt_forbidden = _build_leakage_forbidden_cols("wt", TARGET_SOURCE)
    validate_no_leakage(pv_feature_cols, pv_forbidden, model_name="pv")
    validate_no_leakage(wt_feature_cols, wt_forbidden, model_name="wt")

    # ── 7. Build sequences ─────────────────────────────────────────────
    logger.info("\n[6] Building sequences (window=%d) \u2026", WINDOW)
    logger.info("    \u2500\u2500 PV Model \u2500\u2500")
    X_train_pv, y_train_pv, dates_train_pv = create_sequences(
        train_df, pv_feature_cols, TARGET_PV, WINDOW, "train"
    )
    X_val_pv, y_val_pv, dates_val_pv = create_sequences(
        val_df, pv_feature_cols, TARGET_PV, WINDOW, "val"
    )
    X_test_pv, y_test_pv, dates_test_pv = create_sequences(
        test_df, pv_feature_cols, TARGET_PV, WINDOW, "test"
    )

    logger.info("    \u2500\u2500 WT Model \u2500\u2500")
    X_train_wt, y_train_wt, dates_train_wt = create_sequences(
        train_df, wt_feature_cols, TARGET_WT, WINDOW, "train"
    )
    X_val_wt, y_val_wt, dates_val_wt = create_sequences(
        val_df, wt_feature_cols, TARGET_WT, WINDOW, "val"
    )
    X_test_wt, y_test_wt, dates_test_wt = create_sequences(
        test_df, wt_feature_cols, TARGET_WT, WINDOW, "test"
    )

    # ── 8. Print summary ───────────────────────────────────────────────
    logger.info("\n" + "=" * 70)
    logger.info("SEQUENCE SHAPE SUMMARY")
    logger.info("=" * 70)

    sequences = [
        ("X_train_pv", X_train_pv, y_train_pv, dates_train_pv),
        ("X_val_pv",   X_val_pv,   y_val_pv,   dates_val_pv),
        ("X_test_pv",  X_test_pv,  y_test_pv,  dates_test_pv),
        ("X_train_wt", X_train_wt, y_train_wt, dates_train_wt),
        ("X_val_wt",   X_val_wt,   y_val_wt,   dates_val_wt),
        ("X_test_wt",  X_test_wt,  y_test_wt,  dates_test_wt),
    ]

    for name, X, y, dts in sequences:
        if len(X) > 0:
            logger.info(
                "  %-12s X: %s  y: %s  dates: %s \u2026 %s",
                name,
                str(X.shape),
                str(y.shape),
                dts[0].strftime("%Y-%m-%d"),
                dts[-1].strftime("%Y-%m-%d"),
            )
        else:
            logger.info("  %-12s (empty \u2014 insufficient data)", name)

    # ── 9. Feature count ───────────────────────────────────────────────
    logger.info("\n" + "-" * 70)
    logger.info("FEATURE COUNT (input_size for Conv1d in_channels)")
    logger.info("  PV feature columns : %d", len(pv_feature_cols))
    logger.info("  WT feature columns : %d", len(wt_feature_cols))
    logger.info("  Expected input_size: %d", EXPECTED_INPUT_SIZE)

    # ── 10. LSTM shape validation ──────────────────────────────────────
    logger.info("\n" + "-" * 70)
    logger.info("BASE SEQUENCE SHAPE VALIDATION (window=%d, input_size=%d)", EXPECTED_SEQ_LEN, EXPECTED_INPUT_SIZE)
    pv_shapes_ok = validate_lstm_shapes(X_train_pv, X_val_pv, X_test_pv, "PV")
    wt_shapes_ok = validate_lstm_shapes(X_train_wt, X_val_wt, X_test_wt, "WT")

    # ── 11. Test target date check ─────────────────────────────────────
    logger.info("\n" + "-" * 70)
    logger.info("TEST TARGET DATE CHECK (window=%d)", WINDOW)
    if len(X_test_pv) > 0:
        first_test_date = dates_test_pv[0].strftime("%Y-%m-%d")
        logger.info("  First test target date : %s", first_test_date)
        logger.info("  Expected start         : %s", EXPECTED_FIRST_TEST_DATE)
        if first_test_date == EXPECTED_FIRST_TEST_DATE:
            logger.info("  \u2705 Test date start matches expected!")
        else:
            logger.warning(
                "  \u26a0\ufe0f  Test date start mismatch: got %s, expected %s",
                first_test_date, EXPECTED_FIRST_TEST_DATE,
            )
    else:
        logger.warning("  \u26a0\ufe0f  No test sequences to check")

    # ── 12. Test sequence count check ──────────────────────────────────
    logger.info("\n" + "-" * 70)
    logger.info("TEST SEQUENCE COUNT CHECK")
    actual_test_pv = len(X_test_pv)
    actual_test_wt = len(X_test_wt)
    logger.info("  Expected test sequences: %d", EXPECTED_TEST_SEQUENCES)
    logger.info("  Actual test PV seq    : %d", actual_test_pv)
    logger.info("  Actual test WT seq    : %d", actual_test_wt)
    if actual_test_pv == EXPECTED_TEST_SEQUENCES:
        logger.info("  \u2705 PV test sequence count matches expected!")
    else:
        logger.warning(
            "  \u26a0\ufe0f  PV test sequence count mismatch: got %d, expected %d",
            actual_test_pv, EXPECTED_TEST_SEQUENCES,
        )
    if actual_test_wt == EXPECTED_TEST_SEQUENCES:
        logger.info("  \u2705 WT test sequence count matches expected!")
    else:
        logger.warning(
            "  \u26a0\ufe0f  WT test sequence count mismatch: got %d, expected %d",
            actual_test_wt, EXPECTED_TEST_SEQUENCES,
        )

    # ── 13. Null check ─────────────────────────────────────────────────
    logger.info("\n" + "-" * 70)
    logger.info("NULL / NON-FINITE CHECK")
    total_bad = 0
    for name, X, y, _ in sequences:
        total_bad += check_nulls(X, y, name)

    # ── 14. CNN-LSTM Shape Simulation ──────────────────────────────────
    logger.info("\n" + "=" * 70)
    logger.info("CNN-LSTM SHAPE SIMULATION")
    logger.info("=" * 70)
    logger.info("Dummy batch size: %d", BATCH_SIZE)
    logger.info("Architecture:")
    logger.info("  Input        : (batch, %d, %d)", EXPECTED_SEQ_LEN, EXPECTED_INPUT_SIZE)
    logger.info("  \u2192 Transpose : (batch, %d, %d)", EXPECTED_INPUT_SIZE, EXPECTED_SEQ_LEN)
    logger.info("  \u2192 Conv1d(%d\u2192%d, k=%d, p=%d) : (batch, %d, %d)",
                CNN_IN_CHANNELS, CNN_OUT_CHANNELS, CNN_KERNEL_SIZE, CNN_PADDING,
                CNN_OUT_CHANNELS, EXPECTED_SEQ_LEN)
    logger.info("  \u2192 Transpose : (batch, %d, %d)", EXPECTED_SEQ_LEN, LSTM_INPUT_SIZE)
    logger.info("  \u2192 LSTM(%d\u2192%d)    : (batch, %d, %d)",
                LSTM_INPUT_SIZE, LSTM_HIDDEN_SIZE, EXPECTED_SEQ_LEN, LSTM_HIDDEN_SIZE)
    logger.info("  \u2192 Last ts   : (batch, %d)", LSTM_HIDDEN_SIZE)
    logger.info("  \u2192 Linear(%d\u21921) : (batch, 1)", LSTM_HIDDEN_SIZE)

    pv_cnn_lstm_ok = simulate_cnn_lstm_shapes(X_train_pv, "PV")
    wt_cnn_lstm_ok = simulate_cnn_lstm_shapes(X_train_wt, "WT")

    # ── 15. Verdict ────────────────────────────────────────────────────
    logger.info("\n" + "=" * 70)
    logger.info("VERDICT")
    logger.info("=" * 70)

    all_non_empty = all(len(X) > 0 for name, X, y, dts in sequences)
    shapes_match = (
        X_train_pv.shape[2] == X_val_pv.shape[2] == X_test_pv.shape[2]
        and X_train_wt.shape[2] == X_val_wt.shape[2] == X_test_wt.shape[2]
        and X_train_pv.shape[1] == X_train_wt.shape[1] == WINDOW
        and X_val_pv.shape[1] == WINDOW and X_test_pv.shape[1] == WINDOW
    )
    lstm_shapes_ok = pv_shapes_ok and wt_shapes_ok
    seq_count_ok = (
        actual_test_pv == EXPECTED_TEST_SEQUENCES
        and actual_test_wt == EXPECTED_TEST_SEQUENCES
    )
    cnn_lstm_ok = pv_cnn_lstm_ok and wt_cnn_lstm_ok

    if all_non_empty and shapes_match and lstm_shapes_ok and total_bad == 0 and seq_count_ok and cnn_lstm_ok:
        verdict = "\u2705 PASS"
        logger.info("  Verdict: %s", verdict)
        logger.info("  All sequences valid, shapes consistent, no nulls.")
        logger.info("  CNN-LSTM shapes validated for both PV and WT.")
        logger.info("  Pipeline siap untuk tahap training.")
    else:
        verdict = "\u274c FAIL"
        logger.info("  Verdict: %s", verdict)
        if not all_non_empty:
            logger.info("  - Some sequences are empty")
        if not shapes_match:
            logger.info("  - Shape mismatch detected")
        if not lstm_shapes_ok:
            logger.info("  - Base sequence shape validation failed")
        if total_bad > 0:
            logger.info("  - %d non-finite values detected", total_bad)
        if not seq_count_ok:
            logger.info("  - Test sequence count mismatch")
        if not cnn_lstm_ok:
            logger.info("  - CNN-LSTM shape simulation failed")

    logger.info("=" * 70)


if __name__ == "__main__":
    main()
