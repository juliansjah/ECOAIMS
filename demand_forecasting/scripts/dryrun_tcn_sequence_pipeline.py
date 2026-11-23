#!/usr/bin/env python3
"""
dryrun_tcn_sequence_pipeline.py — TCN Sequence Dry-Run Pipeline (Tahap 6A-D1)

Purpose:
    Validate the sequence windowing pipeline for native PyTorch TCN training
    WITHOUT actually training any model or creating artifacts.

    Steps:
      1. Load canonical_supply_daily.csv
      2. Add temporary targets (pv_target_kWh_day, wt_target_kWh_day)
      3. Split train / validation / test (kronologis)
      4. Extract PV / WT feature columns (leakage guard)
      5. Build sequences with window=30 (no cross-boundary)
      6. Print shape, dates, null checks, verdict

Constraints:
    - No model training
    - No artifact creation
    - No metrics/predictions CSV output
    - Read-only validation

Usage:
    python scripts/dryrun_tcn_sequence_pipeline.py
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
logger = logging.getLogger("dryrun_tcn")

# ── Constants ──────────────────────────────────────────────────────────────────
WINDOW = 30
TARGET_PV = "pv_target_kWh_day"
TARGET_WT = "wt_target_kWh_day"
ARTIFACT_PATH = Path("supply_forecasting/artifacts/canonical_supply_daily.csv")
TARGET_SOURCE = "physical_estimate"  # sesuai konteks saat ini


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

    # Slide window: end index goes from window to n
    # target (y) is at position i-1 (the day after the window ends)
    # Actually, for TCN: use past `window` days to predict the NEXT day.
    # So for i from window to n-1:
    #   X = df.iloc[i-window:i][features]  ← window days of features
    #   y = df.iloc[i][target]              ← target at the day after window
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


# ══════════════════════════════════════════════════════════════════════════════
# Main
# ══════════════════════════════════════════════════════════════════════════════
def main() -> None:
    logger.info("=" * 70)
    logger.info("TCN SEQUENCE DRY-RUN PIPELINE (Tahap 6A-D1)")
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
    assert len(pv_feature_cols) == 35, f"Expected 35 PV features, got {len(pv_feature_cols)}"
    assert len(wt_feature_cols) == 35, f"Expected 35 WT features, got {len(wt_feature_cols)}"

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
    logger.info("FEATURE COUNT")
    logger.info("  PV feature columns : %d", len(pv_feature_cols))
    logger.info("  WT feature columns : %d", len(wt_feature_cols))

    # ── 10. Test target date check ─────────────────────────────────────
    logger.info("\n" + "-" * 70)
    logger.info("TEST TARGET DATE CHECK (window=%d)", WINDOW)
    if len(X_test_pv) > 0:
        first_test_date = dates_test_pv[0].strftime("%Y-%m-%d")
        expected_start = "2022-01-31"
        logger.info("  First test target date : %s", first_test_date)
        logger.info("  Expected start         : %s (2022-01-01 + %d days)", expected_start, WINDOW)
        if first_test_date == expected_start:
            logger.info("  ✅ Test date start matches expected!")
        else:
            logger.warning(
                "  ⚠️  Test date start mismatch: got %s, expected %s",
                first_test_date, expected_start,
            )
    else:
        logger.warning("  ⚠️  No test sequences to check")

    # ── 11. Null check ─────────────────────────────────────────────────
    logger.info("\n" + "-" * 70)
    logger.info("NULL / NON-FINITE CHECK")
    total_bad = 0
    for name, X, y, _ in sequences:
        total_bad += check_nulls(X, y, name)

    # ── 12. Verdict ────────────────────────────────────────────────────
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

    if all_non_empty and shapes_match and total_bad == 0:
        verdict = "✅ PASS"
        logger.info("  Verdict: %s", verdict)
        logger.info("  All sequences valid, shapes consistent, no nulls.")
        logger.info("  Pipeline siap untuk tahap training.")
    else:
        verdict = "❌ FAIL"
        logger.info("  Verdict: %s", verdict)
        if not all_non_empty:
            logger.info("  - Some sequences are empty")
        if not shapes_match:
            logger.info("  - Shape mismatch detected")
        if total_bad > 0:
            logger.info("  - %d non-finite values detected", total_bad)

    logger.info("=" * 70)

    # ── Print expected test rows for verification ─────────────────────
    expected_test_seq = len(test_df) - WINDOW  # 1096 - 30 = 1066
    logger.info("\nExpected test sequences: %d (1096 - %d)", expected_test_seq, WINDOW)
    logger.info("Actual test PV seq    : %d", len(X_test_pv))
    logger.info("Actual test WT seq    : %d", len(X_test_wt))


if __name__ == "__main__":
    main()
