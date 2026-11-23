#!/usr/bin/env python3
"""
dryrun_transformer_historical_shape_pipeline.py — Transformer Historical Baseline
Shape Dry-Run (Tahap 6D-F1)

Purpose:
    Validate historical sequence windowing and Transformer encoder tensor shapes
    for a Transformer baseline model that uses ONLY historical lookback features
    (NO NWP future tokens, NO training).

    Transformer Historical Baseline Architecture:
      1. Historical input: (batch, seq_len=30, input_size=35)
         ← sliding window from canonical supply features
      2. Project historical features to d_model=64:
         nn.Linear(35, 64) → (batch, 30, 64)
      3. Positional encoding (learned embedding):
         (1, 30, 64) → added to projected tokens
      4. TransformerEncoder(d_model=64, nhead=4, num_layers=1):
         → (batch, 30, 64)
      5. Last token representation:
         → (batch, 64)
      6. Regression head nn.Linear(64, 1):
         → (batch, 1)

    This baseline is designed to be FREE from data leakage because it only
    uses historical lookback features (no future NWP, no future information).

Constraints:
    - No model training
    - No prediction artifact creation
    - No metrics computation
    - No endpoint/API edits
    - No leaderboard/manifest edits
    - No writes to supply_forecasting/artifacts/
    - No commit/push/git add

Usage:
    python scripts/dryrun_transformer_historical_shape_pipeline.py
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
logger = logging.getLogger("dryrun_transformer_historical")

# ── Constants ──────────────────────────────────────────────────────────────────
WINDOW = 30
TARGET_PV = "pv_target_kWh_day"
TARGET_WT = "wt_target_kWh_day"
ARTIFACT_PATH = Path("supply_forecasting/artifacts/canonical_supply_daily.csv")
TARGET_SOURCE = "physical_estimate"

# Expected shapes
EXPECTED_INPUT_SIZE = 35       # supply feature count for PV and WT
EXPECTED_SEQ_LEN = 30
EXPECTED_TEST_SEQUENCES = 1066  # 1096 - 30
EXPECTED_FIRST_TEST_DATE = "2022-01-31"

# Transformer hyperparameters (dry-run only)
D_MODEL = 64
NHEAD = 4
NUM_LAYERS = 1
BATCH_SIZE = 8


# ══════════════════════════════════════════════════════════════════════════════
# Sequence Windowing Helpers (reused from CNN-LSTM / NWP dry-run)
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
        - ``y`` : shape ``(n_sequences,)``
        - ``target_dates`` : index of target date for each sequence
    """
    n = len(df)
    if n <= window:
        logger.warning(
            "  \u26a0\ufe0f  %s split has %d rows, need > %d for window=%d \u2014 skipping",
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
    """Validate expected shapes compatible with Transformer historical input (window=30, input_size=35)."""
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
# Transformer Historical Baseline Shape Simulation (no training)
# ══════════════════════════════════════════════════════════════════════════════
class PositionalEncoding(nn.Module):
    """Simple learned positional embedding.

    Parameters
    ----------
    d_model : int
        Embedding dimension.
    max_len : int
        Maximum sequence length.
    """
    def __init__(self, d_model: int, max_len: int = 30) -> None:
        super().__init__()
        self.pe = nn.Embedding(max_len, d_model)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """Add positional encoding to input tensor.

        Parameters
        ----------
        x : torch.Tensor
            Shape ``(batch, seq_len, d_model)``.

        Returns
        -------
        torch.Tensor
            ``x + positional_encoding``, same shape.
        """
        seq_len = x.size(1)
        positions = torch.arange(seq_len, device=x.device).unsqueeze(0)  # (1, seq_len)
        return x + self.pe(positions)


def simulate_transformer_historical_shapes(
    X_sample: np.ndarray,
    label: str,
) -> bool:
    """Simulate Transformer historical baseline forward shapes using dummy batches.

    Architecture (no NWP):
        Historical: (batch, 30, 35)
          → Linear(35→64) → (batch, 30, 64)
          → + PositionalEncoding(1, 30, 64) → (batch, 30, 64)
          → TransformerEncoder(d_model=64, nhead=4, num_layers=1):
              → (batch, 30, 64)
          → Last token:
              → (batch, 64)
          → Linear(64→1):
              → (batch, 1)

    Returns True if all shapes match expectations.
    """
    logger.info("\n  \u2500" * 30)
    logger.info("  TRANSFORMER HISTORICAL SHAPE SIMULATION (%s)", label)
    logger.info("  \u2500" * 30)

    batch = min(BATCH_SIZE, len(X_sample))
    x_np = X_sample[:batch]   # (batch, 30, 35)

    # ── Input tensor ───────────────────────────────────────────────────────
    x = torch.from_numpy(x_np)
    assert x.shape == (batch, EXPECTED_SEQ_LEN, EXPECTED_INPUT_SIZE), (
        f"Input tensor: expected ({batch}, {EXPECTED_SEQ_LEN}, {EXPECTED_INPUT_SIZE}), "
        f"got {tuple(x.shape)}"
    )
    logger.info("  \u2705 Historical input    : %s  (batch, seq_len=%d, input_size=%d)",
                str(tuple(x.shape)), EXPECTED_SEQ_LEN, EXPECTED_INPUT_SIZE)

    # ── Project historical to d_model ──────────────────────────────────────
    proj = nn.Linear(EXPECTED_INPUT_SIZE, D_MODEL)
    with torch.no_grad():
        tokens = proj(x)  # (batch, 30, 64)

    assert tokens.shape == (batch, EXPECTED_SEQ_LEN, D_MODEL), (
        f"Projected tokens: expected ({batch}, {EXPECTED_SEQ_LEN}, {D_MODEL}), "
        f"got {tuple(tokens.shape)}"
    )
    logger.info("  \u2705 Projected tokens    : %s  (batch, seq_len=%d, d_model=%d)",
                str(tuple(tokens.shape)), EXPECTED_SEQ_LEN, D_MODEL)

    # ── Positional encoding ─────────────────────────────────────────────────
    pos_encoder = PositionalEncoding(D_MODEL, max_len=EXPECTED_SEQ_LEN)
    with torch.no_grad():
        tokens_pe = pos_encoder(tokens)  # (batch, 30, 64)

    assert tokens_pe.shape == (batch, EXPECTED_SEQ_LEN, D_MODEL), (
        f"Positional encoded: expected ({batch}, {EXPECTED_SEQ_LEN}, {D_MODEL}), "
        f"got {tuple(tokens_pe.shape)}"
    )
    logger.info("  \u2705 + Positional enc   : %s  (batch, seq_len=%d, d_model=%d)",
                str(tuple(tokens_pe.shape)), EXPECTED_SEQ_LEN, D_MODEL)

    # ── TransformerEncoder ─────────────────────────────────────────────────
    encoder_layer = nn.TransformerEncoderLayer(
        d_model=D_MODEL,
        nhead=NHEAD,
        batch_first=True,
        dim_feedforward=256,
        dropout=0.1,
        activation="relu",
    )
    transformer = nn.TransformerEncoder(encoder_layer, num_layers=NUM_LAYERS)

    with torch.no_grad():
        transformer_out = transformer(tokens_pe)  # (batch, 30, 64)

    assert transformer_out.shape == (batch, EXPECTED_SEQ_LEN, D_MODEL), (
        f"Transformer output: expected ({batch}, {EXPECTED_SEQ_LEN}, {D_MODEL}), "
        f"got {tuple(transformer_out.shape)}"
    )
    logger.info("  \u2705 Transformer output  : %s  (batch, seq_len=%d, d_model=%d)",
                str(tuple(transformer_out.shape)), EXPECTED_SEQ_LEN, D_MODEL)

    # ── Last token ─────────────────────────────────────────────────────────
    last_token = transformer_out[:, -1, :]  # (batch, 64)
    assert last_token.shape == (batch, D_MODEL), (
        f"Last token: expected ({batch}, {D_MODEL}), "
        f"got {tuple(last_token.shape)}"
    )
    logger.info("  \u2705 Last token          : %s  (batch, d_model=%d)",
                str(tuple(last_token.shape)), D_MODEL)

    # ── Regression head ────────────────────────────────────────────────────
    head = nn.Linear(D_MODEL, 1)
    with torch.no_grad():
        output = head(last_token)  # (batch, 1)

    assert output.shape == (batch, 1), (
        f"Head output: expected ({batch}, 1), got {tuple(output.shape)}"
    )
    logger.info("  \u2705 Head output         : %s  (batch, 1)", str(tuple(output.shape)))

    # ── Summary ────────────────────────────────────────────────────────────
    logger.info("  \u2500" * 30)
    logger.info("  Transformer historical shape chain for %s:", label)
    logger.info("    Historical input   : %s", str(tuple(x.shape)))
    logger.info("    \u2192 Proj Linear(%d\u2192%d): %s",
                EXPECTED_INPUT_SIZE, D_MODEL, str(tuple(tokens.shape)))
    logger.info("    \u2192 +Pos enc      : %s", str(tuple(tokens_pe.shape)))
    logger.info("    \u2192 Transformer    : %s", str(tuple(transformer_out.shape)))
    logger.info("    \u2192 Last token     : %s", str(tuple(last_token.shape)))
    logger.info("    \u2192 Head Linear(%d\u21921): %s", D_MODEL, str(tuple(output.shape)))
    logger.info("  \u2705 All Transformer historical shapes VALID for %s", label)

    return True


# ══════════════════════════════════════════════════════════════════════════════
# Main
# ══════════════════════════════════════════════════════════════════════════════
def main() -> None:
    logger.info("=" * 70)
    logger.info("  TAHAP 6D-F1: TRANSFORMER HISTORICAL BASELINE SHAPE DRY-RUN")
    logger.info("=" * 70)
    logger.info("  Validating historical sequences + Transformer shapes")
    logger.info("  Architecture: Historical(n_features=35)")
    logger.info("    \u2192 Project to d_model=%d \u2192 +PosEnc \u2192 TransformerEncoder \u2192 Head",
                D_MODEL)
    logger.info("  Window=%d | n_features=%d | batch=%d | d_model=%d | nhead=%d | layers=%d",
                WINDOW, EXPECTED_INPUT_SIZE, BATCH_SIZE, D_MODEL, NHEAD, NUM_LAYERS)
    logger.info("=" * 70)

    # ═══════════════════════════════════════════════════════════════════════
    # STEP 1: Load canonical supply dataset
    # ═══════════════════════════════════════════════════════════════════════
    logger.info("\n[1] Loading canonical_supply_daily.csv \u2026")
    if not ARTIFACT_PATH.exists():
        logger.error("\u274c File not found: %s", ARTIFACT_PATH)
        sys.exit(1)

    df_raw = pd.read_csv(ARTIFACT_PATH)
    logger.info("    Loaded: %d rows \u00d7 %d columns", *df_raw.shape)
    assert len(df_raw) == 6940, f"Expected 6940 rows, got {len(df_raw)}"

    # Convert date & sort
    df_raw["date"] = pd.to_datetime(df_raw["date"])
    df_raw = df_raw.sort_values("date").reset_index(drop=True)

    # ═══════════════════════════════════════════════════════════════════════
    # STEP 2: Add temporary targets
    # ═══════════════════════════════════════════════════════════════════════
    logger.info("\n[2] Adding temporary targets \u2026")
    df = add_temporary_targets(df_raw)
    target_source = df["target_source"].iloc[0]
    logger.info("    target_source: %s", target_source)
    assert TARGET_PV in df.columns, f"Missing {TARGET_PV}"
    assert TARGET_WT in df.columns, f"Missing {TARGET_WT}"

    # ═══════════════════════════════════════════════════════════════════════
    # STEP 3: Split train / validation / test
    # ═══════════════════════════════════════════════════════════════════════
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

    # ═══════════════════════════════════════════════════════════════════════
    # STEP 4: Feature columns with leakage guard
    # ═══════════════════════════════════════════════════════════════════════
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

    # ═══════════════════════════════════════════════════════════════════════
    # STEP 5: Validate no leakage (historical features)
    # ═══════════════════════════════════════════════════════════════════════
    logger.info("\n[5] Validating no leakage (historical features) \u2026")
    pv_forbidden = _build_leakage_forbidden_cols("pv", TARGET_SOURCE)
    wt_forbidden = _build_leakage_forbidden_cols("wt", TARGET_SOURCE)
    validate_no_leakage(pv_feature_cols, pv_forbidden, model_name="pv")
    validate_no_leakage(wt_feature_cols, wt_forbidden, model_name="wt")

    # ═══════════════════════════════════════════════════════════════════════
    # STEP 6: Build historical sequences (window=30)
    # ═══════════════════════════════════════════════════════════════════════
    logger.info("\n[6] Building historical sequences (window=%d) \u2026", WINDOW)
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

    # ═══════════════════════════════════════════════════════════════════════
    # STEP 7: Print sequence shape summary
    # ═══════════════════════════════════════════════════════════════════════
    logger.info("\n" + "=" * 70)
    logger.info("  HISTORICAL SEQUENCE SHAPE SUMMARY")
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
                "  %-13s X: %s  y: %s  dates: %s \u2026 %s",
                name, str(X.shape), str(y.shape),
                dts[0].strftime("%Y-%m-%d"), dts[-1].strftime("%Y-%m-%d"),
            )
        else:
            logger.info("  %-13s (empty \u2014 insufficient data)", name)

    # ═══════════════════════════════════════════════════════════════════════
    # STEP 8: Validate historical shapes
    # ═══════════════════════════════════════════════════════════════════════
    logger.info("\n" + "-" * 70)
    logger.info("  HISTORICAL SEQUENCE SHAPE VALIDATION (window=%d, n_features=%d)",
                EXPECTED_SEQ_LEN, EXPECTED_INPUT_SIZE)
    pv_shapes_ok = validate_lstm_shapes(X_train_pv, X_val_pv, X_test_pv, "PV")
    wt_shapes_ok = validate_lstm_shapes(X_train_wt, X_val_wt, X_test_wt, "WT")

    # ═══════════════════════════════════════════════════════════════════════
    # STEP 9: Test target date check
    # ═══════════════════════════════════════════════════════════════════════
    logger.info("\n" + "-" * 70)
    logger.info("  TEST TARGET DATE CHECK (window=%d)", WINDOW)
    if len(X_test_pv) > 0:
        first_test_date = dates_test_pv[0].strftime("%Y-%m-%d")
        logger.info("    First test target date : %s", first_test_date)
        logger.info("    Expected start         : %s", EXPECTED_FIRST_TEST_DATE)
        if first_test_date == EXPECTED_FIRST_TEST_DATE:
            logger.info("    \u2705 Test date start matches expected!")
        else:
            logger.warning(
                "    \u26a0\ufe0f  Test date start mismatch: got %s, expected %s",
                first_test_date, EXPECTED_FIRST_TEST_DATE,
            )
    else:
        logger.warning("    \u26a0\ufe0f  No test sequences to check")

    # ═══════════════════════════════════════════════════════════════════════
    # STEP 10: Test sequence count check
    # ═══════════════════════════════════════════════════════════════════════
    logger.info("\n" + "-" * 70)
    logger.info("  TEST SEQUENCE COUNT CHECK")
    actual_test_pv = len(X_test_pv)
    actual_test_wt = len(X_test_wt)
    logger.info("    Expected test sequences: %d", EXPECTED_TEST_SEQUENCES)
    logger.info("    Actual test PV seq    : %d", actual_test_pv)
    logger.info("    Actual test WT seq    : %d", actual_test_wt)
    if actual_test_pv == EXPECTED_TEST_SEQUENCES:
        logger.info("    \u2705 PV test sequence count matches expected!")
    else:
        logger.warning(
            "    \u26a0\ufe0f  PV test sequence count mismatch: got %d, expected %d",
            actual_test_pv, EXPECTED_TEST_SEQUENCES,
        )
    if actual_test_wt == EXPECTED_TEST_SEQUENCES:
        logger.info("    \u2705 WT test sequence count matches expected!")
    else:
        logger.warning(
            "    \u26a0\ufe0f  WT test sequence count mismatch: got %d, expected %d",
            actual_test_wt, EXPECTED_TEST_SEQUENCES,
        )

    # ═══════════════════════════════════════════════════════════════════════
    # STEP 11: Null / non-finite check (historical sequences)
    # ═══════════════════════════════════════════════════════════════════════
    logger.info("\n" + "-" * 70)
    logger.info("  NULL / NON-FINITE CHECK (Historical Sequences)")
    total_bad = 0
    for name, X, y, _ in sequences:
        total_bad += check_nulls(X, y, name)

    # ═══════════════════════════════════════════════════════════════════════
    # STEP 12: Transformer Historical Shape Simulation
    # ═══════════════════════════════════════════════════════════════════════
    logger.info("\n" + "=" * 70)
    logger.info("  TRANSFORMER HISTORICAL SHAPE SIMULATION")
    logger.info("=" * 70)
    logger.info("  Dummy batch size: %d", BATCH_SIZE)
    logger.info("  Architecture (no NWP):")
    logger.info("    Historical        : (batch, %d, %d)", EXPECTED_SEQ_LEN, EXPECTED_INPUT_SIZE)
    logger.info("    \u2192 Linear(%d\u2192%d) : (batch, %d, %d)",
                EXPECTED_INPUT_SIZE, D_MODEL, EXPECTED_SEQ_LEN, D_MODEL)
    logger.info("    \u2192 +PosEnc    : (batch, %d, %d)", EXPECTED_SEQ_LEN, D_MODEL)
    logger.info("    \u2192 TransformerEncoder(d_model=%d, nhead=%d, layers=%d) : (batch, %d, %d)",
                D_MODEL, NHEAD, NUM_LAYERS, EXPECTED_SEQ_LEN, D_MODEL)
    logger.info("    \u2192 Last token  : (batch, %d)", D_MODEL)
    logger.info("    \u2192 Linear(%d\u21921) : (batch, 1)", D_MODEL)

    pv_tfm_ok = simulate_transformer_historical_shapes(X_train_pv, "PV")
    wt_tfm_ok = simulate_transformer_historical_shapes(X_train_wt, "WT")

    # ═══════════════════════════════════════════════════════════════════════
    # VERDICT
    # ═══════════════════════════════════════════════════════════════════════
    logger.info("\n" + "=" * 70)
    logger.info("  VERDICT")
    logger.info("=" * 70)

    all_non_empty = all(len(X) > 0 for _, X, _, _ in sequences)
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
    tfm_ok = pv_tfm_ok and wt_tfm_ok

    if (
        all_non_empty
        and shapes_match
        and lstm_shapes_ok
        and total_bad == 0
        and seq_count_ok
        and tfm_ok
    ):
        verdict = "\u2705 PASS"
        logger.info("  Verdict: %s", verdict)
        logger.info("  All historical sequences valid, shapes consistent, no nulls.")
        logger.info("  Transformer historical shapes validated for both PV and WT.")
        logger.info("  Pipeline siap untuk tahap training Transformer historical baseline.")
        exit_code = 0
    else:
        verdict = "\u274c FAIL"
        logger.info("  Verdict: %s", verdict)
        if not all_non_empty:
            logger.info("  - Some sequences are empty")
        if not shapes_match:
            logger.info("  - Shape mismatch detected")
        if not lstm_shapes_ok:
            logger.info("  - Historical sequence shape validation failed")
        if total_bad > 0:
            logger.info("  - %d non-finite values in historical sequences", total_bad)
        if not seq_count_ok:
            logger.info("  - Test sequence count mismatch")
        if not tfm_ok:
            logger.info("  - Transformer historical shape simulation failed")
        exit_code = 1

    logger.info("=" * 70)
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
