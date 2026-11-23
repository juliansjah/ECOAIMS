#!/usr/bin/env python3
"""
dryrun_lstm_bilstm_sequence_pipeline.py — LSTM/Bi-LSTM Sequence Dry-Run (Tahap 6B-B1)

Purpose:
    Validate the sequence windowing pipeline for native PyTorch LSTM/Bi-LSTM
    training WITHOUT actually training any model or creating artifacts.

    Steps:
      1. Load canonical_supply_daily.csv
      2. Add temporary targets (pv_target_kWh_day, wt_target_kWh_day)
      3. Split train / validation / test (kronologis)
      4. Extract PV / WT feature columns (leakage guard)
      5. Build sequences with window=30 (no cross-boundary)
      6. Print shape, dates, null checks, verdict

    LSTM/Bi-LSTM specific expectations:
      - nn.LSTM(batch_first=True)  →  (batch, seq_len, input_size)
      - X shape: (n_sequences, 30, 35)
      - y shape: (n_sequences,)
      - input_size = 35, seq_len = 30

Constraints:
    - No model training
    - No artifact creation
    - No metrics/predictions CSV output
    - Read-only validation

Usage:
    python scripts/dryrun_lstm_bilstm_sequence_pipeline.py
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd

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
logger = logging.getLogger("dryrun_lstm_bilstm")

# ── Constants ──────────────────────────────────────────────────────────────────
WINDOW = 30
TARGET_PV = "pv_target_kWh_day"
TARGET_WT = "wt_target_kWh_day"
ARTIFACT_PATH = Path("supply_forecasting/artifacts/canonical_supply_daily.csv")
TARGET_SOURCE = "physical_estimate"  # sesuai konteks saat ini

# LSTM/Bi-LSTM expected shapes
EXPECTED_INPUT_SIZE = 35
EXPECTED_SEQ_LEN = 30
EXPECTED_TEST_SEQUENCES = 1066  # 1096 - 30
EXPECTED_FIRST_TEST_DATE = "2022-01-31"


# ══════════════════════════════════════════════════════════════════════════════
# Sequence Windowing Helpers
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
            "⚠️  %s split has %d rows, need > %d for window=%d — skipping",
            split_name, n, window, window,
        )
        return np.empty((0, window, len(feature_cols))), np.empty(0), pd.DatetimeIndex([])

    X_list, y_list, date_list = [], [], []

    # Slide window: use past `window` days to predict the NEXT day.
    # For LSTM/Bi-LSTM with batch_first=True:
    #   X shape: (batch, seq_len, input_size)
    #   Each sequence: df.iloc[i-window:i][features] → (window, n_features)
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
        "  %-7s → X: %s, y: %s, dates: %s … %s",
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
    bad_x = int(~np.isfinite(X).all(axis=(1, 2)).all())  # any seq has non-finite
    bad_y = int(~np.isfinite(y).all())
    total = bad_x + bad_y
    if total > 0:
        logger.warning("  ⚠️  %s: %d non-finite values (X=%d, y=%d)", label, total, bad_x, bad_y)
    else:
        logger.info("  ✅ %s: no nulls / non-finite", label)
    return total


def validate_lstm_shapes(
    X_train: np.ndarray,
    X_val: np.ndarray,
    X_test: np.ndarray,
    model_label: str,
) -> bool:
    """Validate LSTM/Bi-LSTM expected shapes.

    Checks:
      - dim == 3
      - seq_len == EXPECTED_SEQ_LEN (30)
      - input_size == EXPECTED_INPUT_SIZE (35)
      - batch_first=True compatible
    """
    ok = True
    for name, arr in [("train", X_train), ("val", X_val), ("test", X_test)]:
        if len(arr) == 0:
            logger.warning("  ⚠️  %s %s: empty array, skipping shape check", model_label, name)
            continue
        if arr.ndim != 3:
            logger.warning("  ❌ %s %s: expected 3D, got %dD", model_label, name, arr.ndim)
            ok = False
            continue
        n_seq, seq_len, n_feat = arr.shape
        checks = []
        if seq_len != EXPECTED_SEQ_LEN:
            checks.append(f"seq_len={seq_len} (expected {EXPECTED_SEQ_LEN})")
        if n_feat != EXPECTED_INPUT_SIZE:
            checks.append(f"input_size={n_feat} (expected {EXPECTED_INPUT_SIZE})")
        if checks:
            logger.warning("  ❌ %s %s: %s", model_label, name, "; ".join(checks))
            ok = False
        else:
            logger.info(
                "  ✅ %s %s: shape %s (batch_first=True, seq_len=%d, input_size=%d)",
                model_label, name, str(arr.shape), EXPECTED_SEQ_LEN, EXPECTED_INPUT_SIZE,
            )
    return ok


# ══════════════════════════════════════════════════════════════════════════════
# Main
# ══════════════════════════════════════════════════════════════════════════════
def main() -> None:
    logger.info("=" * 70)
    logger.info("LSTM/Bi-LSTM SEQUENCE DRY-RUN PIPELINE (Tahap 6B-B1)")
    logger.info("=" * 70)
    logger.info("Validating sequence pipeline for native PyTorch LSTM / Bi-LSTM")
    logger.info("Expected input: nn.LSTM(batch_first=True, input_size=%d)", EXPECTED_INPUT_SIZE)
    logger.info("Expected shape: (batch, seq_len=%d, input_size=%d)", EXPECTED_SEQ_LEN, EXPECTED_INPUT_SIZE)
    logger.info("=" * 70)

    # ── 1. Load dataset ────────────────────────────────────────────────
    logger.info("\n[1] Loading canonical_supply_daily.csv …")
    if not ARTIFACT_PATH.exists():
        logger.error("❌ File not found: %s", ARTIFACT_PATH)
        sys.exit(1)

    df_raw = pd.read_csv(ARTIFACT_PATH)
    logger.info("    Loaded: %d rows × %d columns", *df_raw.shape)
    assert len(df_raw) == 6940, f"Expected 6940 rows, got {len(df_raw)}"

    # ── 2. Convert date & sort ─────────────────────────────────────────
    df_raw["date"] = pd.to_datetime(df_raw["date"])
    df_raw = df_raw.sort_values("date").reset_index(drop=True)

    # ── 3. Add temporary targets ───────────────────────────────────────
    logger.info("\n[2] Adding temporary targets …")
    df = add_temporary_targets(df_raw)
    target_source = df["target_source"].iloc[0]
    logger.info("    target_source: %s", target_source)
    assert TARGET_PV in df.columns, f"Missing {TARGET_PV}"
    assert TARGET_WT in df.columns, f"Missing {TARGET_WT}"

    # ── 4. Split train / validation / test ──────────────────────────────
    logger.info("\n[3] Splitting train/validation/test (kronologis) …")
    train_df, val_df, test_df, meta = split_train_validation_test(df)
    logger.info(
        "    Train: %d rows  (%s … %s)",
        meta["train_rows"], meta["train_start"], meta["train_end"],
    )
    logger.info(
        "    Val:   %d rows  (%s … %s)",
        meta["val_rows"], meta["val_start"], meta["val_end"],
    )
    logger.info(
        "    Test:  %d rows  (%s … %s)",
        meta["test_rows"], meta["test_start"], meta["test_end"],
    )

    # ── 5. Feature columns (leakage guard) ──────────────────────────────
    logger.info("\n[4] Extracting feature columns with leakage guard …")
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
    logger.info("\n[5] Validating no leakage …")
    pv_forbidden = _build_leakage_forbidden_cols("pv", TARGET_SOURCE)
    wt_forbidden = _build_leakage_forbidden_cols("wt", TARGET_SOURCE)
    validate_no_leakage(pv_feature_cols, pv_forbidden, model_name="pv")
    validate_no_leakage(wt_feature_cols, wt_forbidden, model_name="wt")

    # ── 7. Build sequences ─────────────────────────────────────────────
    logger.info("\n[6] Building sequences (window=%d) …", WINDOW)
    logger.info("    ── PV Model ──")
    X_train_pv, y_train_pv, dates_train_pv = create_sequences(
        train_df, pv_feature_cols, TARGET_PV, WINDOW, "train"
    )
    X_val_pv, y_val_pv, dates_val_pv = create_sequences(
        val_df, pv_feature_cols, TARGET_PV, WINDOW, "val"
    )
    X_test_pv, y_test_pv, dates_test_pv = create_sequences(
        test_df, pv_feature_cols, TARGET_PV, WINDOW, "test"
    )

    logger.info("    ── WT Model ──")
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
                "  %-12s X: %s  y: %s  dates: %s … %s",
                name,
                str(X.shape),
                str(y.shape),
                dts[0].strftime("%Y-%m-%d"),
                dts[-1].strftime("%Y-%m-%d"),
            )
        else:
            logger.info("  %-12s (empty — insufficient data)", name)

    # ── 9. Feature count ───────────────────────────────────────────────
    logger.info("\n" + "-" * 70)
    logger.info("FEATURE COUNT (input_size for nn.LSTM)")
    logger.info("  PV feature columns : %d", len(pv_feature_cols))
    logger.info("  WT feature columns : %d", len(wt_feature_cols))
    logger.info("  Expected input_size: %d", EXPECTED_INPUT_SIZE)

    # ── 10. LSTM/Bi-LSTM shape validation ──────────────────────────────
    logger.info("\n" + "-" * 70)
    logger.info("LSTM/Bi-LSTM SHAPE VALIDATION (batch_first=True)")
    logger.info("  Expected: (batch, seq_len=%d, input_size=%d)", EXPECTED_SEQ_LEN, EXPECTED_INPUT_SIZE)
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
            logger.info("  ✅ Test date start matches expected!")
        else:
            logger.warning(
                "  ⚠️  Test date start mismatch: got %s, expected %s",
                first_test_date, EXPECTED_FIRST_TEST_DATE,
            )
    else:
        logger.warning("  ⚠️  No test sequences to check")

    # ── 12. Test sequence count check ──────────────────────────────────
    logger.info("\n" + "-" * 70)
    logger.info("TEST SEQUENCE COUNT CHECK")
    actual_test_pv = len(X_test_pv)
    actual_test_wt = len(X_test_wt)
    logger.info("  Expected test sequences: %d", EXPECTED_TEST_SEQUENCES)
    logger.info("  Actual test PV seq    : %d", actual_test_pv)
    logger.info("  Actual test WT seq    : %d", actual_test_wt)
    if actual_test_pv == EXPECTED_TEST_SEQUENCES:
        logger.info("  ✅ PV test sequence count matches expected!")
    else:
        logger.warning(
            "  ⚠️  PV test sequence count mismatch: got %d, expected %d",
            actual_test_pv, EXPECTED_TEST_SEQUENCES,
        )
    if actual_test_wt == EXPECTED_TEST_SEQUENCES:
        logger.info("  ✅ WT test sequence count matches expected!")
    else:
        logger.warning(
            "  ⚠️  WT test sequence count mismatch: got %d, expected %d",
            actual_test_wt, EXPECTED_TEST_SEQUENCES,
        )

    # ── 13. Null check ─────────────────────────────────────────────────
    logger.info("\n" + "-" * 70)
    logger.info("NULL / NON-FINITE CHECK")
    total_bad = 0
    for name, X, y, _ in sequences:
        total_bad += check_nulls(X, y, name)

    # ── 14. Verdict ────────────────────────────────────────────────────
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

    if all_non_empty and shapes_match and lstm_shapes_ok and total_bad == 0 and seq_count_ok:
        verdict = "✅ PASS"
        logger.info("  Verdict: %s", verdict)
        logger.info("  All sequences valid, shapes consistent, no nulls.")
        logger.info("  LSTM/Bi-LSTM pipeline siap untuk tahap training.")
    else:
        verdict = "❌ FAIL"
        logger.info("  Verdict: %s", verdict)
        if not all_non_empty:
            logger.info("  - Some sequences are empty")
        if not shapes_match:
            logger.info("  - Shape mismatch detected")
        if not lstm_shapes_ok:
            logger.info("  - LSTM/Bi-LSTM shape validation failed")
        if total_bad > 0:
            logger.info("  - %d non-finite values detected", total_bad)
        if not seq_count_ok:
            logger.info("  - Test sequence count mismatch")

    logger.info("=" * 70)


if __name__ == "__main__":
    main()
