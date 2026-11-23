#!/usr/bin/env python3
"""
dryrun_transformer_nwp_shape_pipeline.py — Transformer + NWP Shape Dry-Run (Tahap 6D-D1)

Purpose:
    Validate historical sequence windowing, NWP feature vector extraction, AND
    Transformer encoder tensor shapes WITHOUT actually training any model or
    creating artifacts.

    Transformer + NWP Architecture:
      1. Historical input: (batch, seq_len=30, input_size=35)
         ← sliding window from canonical supply features
      2. Project historical features to d_model=64:
         nn.Linear(35, 64) → (batch, 30, 64)
      3. NWP feature vector: (batch, nwp_size=10)
         ← from NWP forecast columns
      4. Project NWP vector to d_model=64 token:
         nn.Linear(10, 64) → (batch, 64)
         unsqueeze → (batch, 1, 64)
      5. Concatenate historical tokens + NWP token:
         → (batch, 31, 64)
      6. TransformerEncoder(d_model=64, nhead=4, num_layers=1):
         → (batch, 31, 64)
      7. Last token or pooled representation:
         → (batch, 64)
      8. Regression head nn.Linear(64, 1):
         → (batch, 1)

Steps:
    1. Load canonical_supply_daily.csv
    2. Load NWP sample (or generate if missing)
    3. Add temporary targets (pv_target_kWh_day, wt_target_kWh_day)
    4. Split train / validation / test (kronologis)
    5. Extract PV / WT feature columns (leakage guard)
    6. Build historical sequences with window=30
    7. Extract NWP feature vectors (10 forecast columns)
    8. Validate shapes, nulls, leakage guard
    9. Simulate Transformer encoder shapes with dummy batch
    10. Verdict

Constraints:
    - No model training
    - No artifact creation
    - No metrics/predictions CSV output
    - Read-only validation

Usage:
    python scripts/dryrun_transformer_nwp_shape_pipeline.py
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
logger = logging.getLogger("dryrun_transformer_nwp")

# ── Constants ──────────────────────────────────────────────────────────────────
WINDOW = 30
TARGET_PV = "pv_target_kWh_day"
TARGET_WT = "wt_target_kWh_day"
ARTIFACT_PATH = Path("supply_forecasting/artifacts/canonical_supply_daily.csv")
NWP_SAMPLE_PATH = Path("output/tmp/nwp_contract/sample_nwp_daily_contract.csv")
TARGET_SOURCE = "physical_estimate"

# Expected shapes
EXPECTED_INPUT_SIZE = 35       # supply feature count for PV and WT
EXPECTED_NWP_FEATURE_SIZE = 10  # 10 NWP forecast columns
EXPECTED_SEQ_LEN = 30
EXPECTED_TEST_SEQUENCES = 1066  # 1096 - 30
EXPECTED_FIRST_TEST_DATE = "2022-01-31"

# Transformer hyperparameters (dry-run only)
D_MODEL = 64
NHEAD = 4
NUM_LAYERS = 1
BATCH_SIZE = 8

# NWP forecast columns (required by contract)
NWP_FEATURE_COLS = [
    "ghi_daily_forecast",
    "ghi_mean_forecast",
    "ghi_max_forecast",
    "temperature_mean_forecast",
    "temperature_max_forecast",
    "temperature_min_forecast",
    "humidity_mean_forecast",
    "wind_speed_mean_forecast",
    "wind_speed_max_forecast",
    "wind_speed_min_forecast",
]


# ══════════════════════════════════════════════════════════════════════════════
# Sequence Windowing Helpers (reused from CNN-LSTM dry-run)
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
# Transformer + NWP Shape Simulation (no training)
# ══════════════════════════════════════════════════════════════════════════════
def simulate_transformer_nwp_shapes(
    X_sample: np.ndarray,
    nwp_sample: np.ndarray,
    label: str,
) -> bool:
    """Simulate Transformer + NWP forward shapes using dummy batches.

    Architecture:
        Historical: (batch, 30, 35)
          → Linear(35→64) → (batch, 30, 64)
        NWP: (batch, 10)
          → Linear(10→64) → (batch, 64)
          → unsqueeze → (batch, 1, 64)
        Concat: (batch, 31, 64)
        TransformerEncoder(d_model=64, nhead=4, num_layers=1):
          → (batch, 31, 64)
        Last token / pooled:
          → (batch, 64)
        Linear(64→1):
          → (batch, 1)

    Returns True if all shapes match expectations.
    """
    logger.info("\n  \u2500" * 30)
    logger.info("  TRANSFORMER + NWP SHAPE SIMULATION (%s)", label)
    logger.info("  \u2500" * 30)

    batch = min(BATCH_SIZE, len(X_sample), len(nwp_sample))
    x_hist_np = X_sample[:batch]   # (batch, 30, 35)
    x_nwp_np = nwp_sample[:batch]  # (batch, 10)

    # ── Historical tensor ─────────────────────────────────────────────────
    x_hist = torch.from_numpy(x_hist_np)
    assert x_hist.shape == (batch, EXPECTED_SEQ_LEN, EXPECTED_INPUT_SIZE), (
        f"Historical tensor: expected ({batch}, {EXPECTED_SEQ_LEN}, {EXPECTED_INPUT_SIZE}), "
        f"got {tuple(x_hist.shape)}"
    )
    logger.info("  \u2705 Historical input    : %s  (batch, seq_len=%d, input_size=%d)",
                str(tuple(x_hist.shape)), EXPECTED_SEQ_LEN, EXPECTED_INPUT_SIZE)

    # ── Project historical to d_model ──────────────────────────────────────
    proj_hist = nn.Linear(EXPECTED_INPUT_SIZE, D_MODEL)
    with torch.no_grad():
        hist_tokens = proj_hist(x_hist)  # (batch, 30, 64)

    assert hist_tokens.shape == (batch, EXPECTED_SEQ_LEN, D_MODEL), (
        f"Historical projected: expected ({batch}, {EXPECTED_SEQ_LEN}, {D_MODEL}), "
        f"got {tuple(hist_tokens.shape)}"
    )
    logger.info("  \u2705 Historical projected: %s  (batch, seq_len=%d, d_model=%d)",
                str(tuple(hist_tokens.shape)), EXPECTED_SEQ_LEN, D_MODEL)

    # ── NWP tensor ─────────────────────────────────────────────────────────
    x_nwp = torch.from_numpy(x_nwp_np)
    assert x_nwp.shape == (batch, EXPECTED_NWP_FEATURE_SIZE), (
        f"NWP tensor: expected ({batch}, {EXPECTED_NWP_FEATURE_SIZE}), "
        f"got {tuple(x_nwp.shape)}"
    )
    logger.info("  \u2705 NWP input           : %s  (batch, nwp_size=%d)",
                str(tuple(x_nwp.shape)), EXPECTED_NWP_FEATURE_SIZE)

    # ── Project NWP to d_model token ──────────────────────────────────────
    proj_nwp = nn.Linear(EXPECTED_NWP_FEATURE_SIZE, D_MODEL)
    with torch.no_grad():
        nwp_token = proj_nwp(x_nwp)  # (batch, 64)

    assert nwp_token.shape == (batch, D_MODEL), (
        f"NWP projected: expected ({batch}, {D_MODEL}), "
        f"got {tuple(nwp_token.shape)}"
    )
    logger.info("  \u2705 NWP projected       : %s  (batch, d_model=%d)",
                str(tuple(nwp_token.shape)), D_MODEL)

    # Unsqueeze → (batch, 1, 64)
    nwp_token = nwp_token.unsqueeze(1)  # (batch, 1, 64)
    assert nwp_token.shape == (batch, 1, D_MODEL), (
        f"NWP token: expected ({batch}, 1, {D_MODEL}), "
        f"got {tuple(nwp_token.shape)}"
    )
    logger.info("  \u2705 NWP token           : %s  (batch, 1, d_model=%d)",
                str(tuple(nwp_token.shape)), D_MODEL)

    # ── Concatenate historical + NWP token ─────────────────────────────────
    transformer_in = torch.cat([hist_tokens, nwp_token], dim=1)  # (batch, 31, 64)
    assert transformer_in.shape == (batch, EXPECTED_SEQ_LEN + 1, D_MODEL), (
        f"Transformer input: expected ({batch}, {EXPECTED_SEQ_LEN + 1}, {D_MODEL}), "
        f"got {tuple(transformer_in.shape)}"
    )
    logger.info("  \u2705 Transformer input   : %s  (batch, %d, d_model=%d)",
                str(tuple(transformer_in.shape)), EXPECTED_SEQ_LEN + 1, D_MODEL)

    # ── TransformerEncoder ─────────────────────────────────────────────────
    encoder_layer = nn.TransformerEncoderLayer(
        d_model=D_MODEL,
        nhead=NHEAD,
        batch_first=True,
        dim_feedforward=256,  # default
        dropout=0.1,
        activation="relu",
    )
    transformer = nn.TransformerEncoder(encoder_layer, num_layers=NUM_LAYERS)

    with torch.no_grad():
        transformer_out = transformer(transformer_in)  # (batch, 31, 64)

    assert transformer_out.shape == transformer_in.shape, (
        f"Transformer output: expected {tuple(transformer_in.shape)}, "
        f"got {tuple(transformer_out.shape)}"
    )
    logger.info("  \u2705 Transformer output  : %s  (batch, %d, d_model=%d)",
                str(tuple(transformer_out.shape)), EXPECTED_SEQ_LEN + 1, D_MODEL)

    # ── Last token (NWP token position) or pooled ──────────────────────────
    # Take last token (corresponding to NWP position)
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
    logger.info("  Transformer + NWP shape chain for %s:", label)
    logger.info("    Historical input   : %s", str(tuple(x_hist.shape)))
    logger.info("    \u2192 Proj historical: %s", str(tuple(hist_tokens.shape)))
    logger.info("    NWP input          : %s", str(tuple(x_nwp.shape)))
    logger.info("    \u2192 Proj NWP token : %s", str(tuple(nwp_token.shape)))
    logger.info("    \u2192 Concat         : %s", str(tuple(transformer_in.shape)))
    logger.info("    \u2192 Transformer     : %s", str(tuple(transformer_out.shape)))
    logger.info("    \u2192 Last token     : %s", str(tuple(last_token.shape)))
    logger.info("    \u2192 Head           : %s", str(tuple(output.shape)))
    logger.info("  \u2705 All Transformer + NWP shapes VALID for %s", label)

    return True


# ══════════════════════════════════════════════════════════════════════════════
# Leakage Guard for NWP
# ══════════════════════════════════════════════════════════════════════════════
def check_nwp_leakage_guard(df_nwp: pd.DataFrame) -> bool:
    """Check NWP sample for data leakage indicators.

    1. is_synthetic must be True
    2. source must not contain actual/observed/observation
    3. provider must not contain actual/observed/observation
    """
    ok = True
    reasons: list[str] = []

    # Check 1: is_synthetic
    is_synth_col = "is_synthetic"
    if is_synth_col in df_nwp.columns:
        synth_vals = df_nwp[is_synth_col].unique()
        # Check if all values are truthy (True/1/1.0)
        all_synth = all(bool(v) for v in synth_vals)
        if all_synth:
            logger.info("  \u2705 [NWP Leakage] is_synthetic = True ................... PASS")
        else:
            ok = False
            reasons.append(f"is_synthetic has non-True values: {synth_vals}")
            logger.warning("  \u274c [NWP Leakage] is_synthetic not all True: %s", synth_vals)
    else:
        ok = False
        reasons.append("is_synthetic column not found")
        logger.warning("  \u274c [NWP Leakage] is_synthetic column missing")

    # Check 2: source
    leak_keywords = ["actual", "observed", "observation"]
    for col_name in ["source", "provider"]:
        if col_name in df_nwp.columns:
            col_vals = df_nwp[col_name].astype(str).str.lower().unique()
            found_leak = [kw for kw in leak_keywords if any(kw in v for v in col_vals)]
            if found_leak:
                ok = False
                reasons.append(f"{col_name} contains leakage keywords: {found_leak}")
                logger.warning("  \u274c [NWP Leakage] %s contains leakage keywords: %s", col_name, found_leak)
            else:
                logger.info("  \u2705 [NWP Leakage] %s (no leakage keywords) ....... PASS", col_name)
        else:
            ok = False
            reasons.append(f"{col_name} column not found")
            logger.warning("  \u274c [NWP Leakage] %s column missing", col_name)

    if ok:
        logger.info("  \u2705 [NWP Leakage] Guard ......... PASS")
    else:
        logger.info("  \u274c [NWP Leakage] Guard ......... FAIL — %s", "; ".join(reasons))

    return ok


# ══════════════════════════════════════════════════════════════════════════════
# Main
# ══════════════════════════════════════════════════════════════════════════════
def main() -> None:
    logger.info("=" * 70)
    logger.info("  TAHAP 6D-D1: TRANSFORMER + NWP SHAPE DRY-RUN")
    logger.info("=" * 70)
    logger.info("  Validating historical sequences + NWP features + Transformer shapes")
    logger.info("  Architecture: Historical(n_features=35) + NWP(n_features=10)")
    logger.info("    \u2192 Project to d_model=%d \u2192 Concat \u2192 TransformerEncoder \u2192 Head",
                D_MODEL)
    logger.info("  Window=%d | n_features=%d | nwp_size=%d | batch=%d | d_model=%d | nhead=%d",
                WINDOW, EXPECTED_INPUT_SIZE, EXPECTED_NWP_FEATURE_SIZE,
                BATCH_SIZE, D_MODEL, NHEAD)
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
    # STEP 2: Load NWP sample
    # ═══════════════════════════════════════════════════════════════════════
    logger.info("\n[2] Loading NWP sample \u2026")
    if not NWP_SAMPLE_PATH.exists():
        logger.warning(
            "\u26a0\ufe0f  NWP sample not found at %s.\n"
            "    Jalankan terlebih dahulu:\n"
            "      python scripts/dryrun_nwp_contract_validator.py\n"
            "    untuk menghasilkan sample NWP synthetic.",
            NWP_SAMPLE_PATH,
        )
        logger.info("    Mencoba generate langsung dari validator \u2026")
        try:
            # Reuse the generator from the validator script (import-safe)
            from scripts.dryrun_nwp_contract_validator import generate_synthetic_nwp_csv
            NWP_SAMPLE_PATH.parent.mkdir(parents=True, exist_ok=True)
            generate_synthetic_nwp_csv(str(NWP_SAMPLE_PATH), num_rows=45)
            logger.info("    NWP sample generated successfully.")
        except (ImportError, AttributeError) as exc:
            logger.error(
                "\u274c Gagal mengimpor generator: %s\n"
                "    Jalankan secara manual:\n"
                "      python scripts/dryrun_nwp_contract_validator.py",
                exc,
            )
            sys.exit(1)

    df_nwp = pd.read_csv(NWP_SAMPLE_PATH)
    logger.info("    Loaded: %d rows \u00d7 %d columns", *df_nwp.shape)

    # Convert date columns
    df_nwp["date"] = pd.to_datetime(df_nwp["date"])
    df_nwp = df_nwp.sort_values("date").reset_index(drop=True)

    # ═══════════════════════════════════════════════════════════════════════
    # STEP 3: Add temporary targets
    # ═══════════════════════════════════════════════════════════════════════
    logger.info("\n[3] Adding temporary targets \u2026")
    df = add_temporary_targets(df_raw)
    target_source = df["target_source"].iloc[0]
    logger.info("    target_source: %s", target_source)
    assert TARGET_PV in df.columns, f"Missing {TARGET_PV}"
    assert TARGET_WT in df.columns, f"Missing {TARGET_WT}"

    # ═══════════════════════════════════════════════════════════════════════
    # STEP 4: Split train / validation / test
    # ═══════════════════════════════════════════════════════════════════════
    logger.info("\n[4] Splitting train/validation/test (kronologis) \u2026")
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
    # STEP 5: Feature columns with leakage guard
    # ═══════════════════════════════════════════════════════════════════════
    logger.info("\n[5] Extracting feature columns with leakage guard \u2026")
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
    # STEP 6: Validate no leakage (historical features)
    # ═══════════════════════════════════════════════════════════════════════
    logger.info("\n[6] Validating no leakage (historical features) \u2026")
    pv_forbidden = _build_leakage_forbidden_cols("pv", TARGET_SOURCE)
    wt_forbidden = _build_leakage_forbidden_cols("wt", TARGET_SOURCE)
    validate_no_leakage(pv_feature_cols, pv_forbidden, model_name="pv")
    validate_no_leakage(wt_feature_cols, wt_forbidden, model_name="wt")

    # ═══════════════════════════════════════════════════════════════════════
    # STEP 7: Build historical sequences (window=30)
    # ═══════════════════════════════════════════════════════════════════════
    logger.info("\n[7] Building historical sequences (window=%d) \u2026", WINDOW)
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
    # STEP 8: Validate NWP feature columns
    # ═══════════════════════════════════════════════════════════════════════
    logger.info("\n[8] Validating NWP feature columns \u2026")
    nwp_available = [c for c in NWP_FEATURE_COLS if c in df_nwp.columns]
    nwp_missing = [c for c in NWP_FEATURE_COLS if c not in df_nwp.columns]
    logger.info("    NWP features available: %d / %d", len(nwp_available), len(NWP_FEATURE_COLS))
    if nwp_missing:
        logger.warning("    \u26a0\ufe0f  Missing NWP columns: %s", nwp_missing)
    assert len(nwp_available) == EXPECTED_NWP_FEATURE_SIZE, (
        f"Expected {EXPECTED_NWP_FEATURE_SIZE} NWP features, got {len(nwp_available)}"
    )
    logger.info("    \u2705 NWP feature count = %d (matches expected)", EXPECTED_NWP_FEATURE_SIZE)

    # Extract NWP feature matrix
    nwp_features = df_nwp[nwp_available].values.astype(np.float32)
    logger.info("    NWP feature matrix : %s", str(nwp_features.shape))
    assert nwp_features.shape[1] == EXPECTED_NWP_FEATURE_SIZE, (
        f"NWP feature size: expected {EXPECTED_NWP_FEATURE_SIZE}, got {nwp_features.shape[1]}"
    )

    # ═══════════════════════════════════════════════════════════════════════
    # STEP 9: Print sequence shape summary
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
    # STEP 10: Validate historical shapes
    # ═══════════════════════════════════════════════════════════════════════
    logger.info("\n" + "-" * 70)
    logger.info("  HISTORICAL SEQUENCE SHAPE VALIDATION (window=%d, n_features=%d)",
                EXPECTED_SEQ_LEN, EXPECTED_INPUT_SIZE)
    pv_shapes_ok = validate_lstm_shapes(X_train_pv, X_val_pv, X_test_pv, "PV")
    wt_shapes_ok = validate_lstm_shapes(X_train_wt, X_val_wt, X_test_wt, "WT")

    # ═══════════════════════════════════════════════════════════════════════
    # STEP 11: Test target date check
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
    # STEP 12: Test sequence count check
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
    # STEP 13: Null / non-finite check (historical sequences)
    # ═══════════════════════════════════════════════════════════════════════
    logger.info("\n" + "-" * 70)
    logger.info("  NULL / NON-FINITE CHECK (Historical Sequences)")
    total_bad_hist = 0
    for name, X, y, _ in sequences:
        total_bad_hist += check_nulls(X, y, name)

    # ═══════════════════════════════════════════════════════════════════════
    # STEP 14: Null / non-finite check (NWP features)
    # ═══════════════════════════════════════════════════════════════════════
    logger.info("\n" + "-" * 70)
    logger.info("  NULL / NON-FINITE CHECK (NWP Features)")
    nwp_bad = int(~np.isfinite(nwp_features).all(axis=1).all())
    if nwp_bad > 0:
        logger.warning("    \u26a0\ufe0f  NWP features: %d rows with non-finite values", nwp_bad)
    else:
        logger.info("    \u2705 NWP features: no nulls / non-finite")
    logger.info("    NWP feature matrix shape: %s", str(nwp_features.shape))

    # ═══════════════════════════════════════════════════════════════════════
    # STEP 15: NWP Leakage Guard
    # ═══════════════════════════════════════════════════════════════════════
    logger.info("\n" + "-" * 70)
    logger.info("  NWP LEAKAGE GUARD")
    nwp_leakage_ok = check_nwp_leakage_guard(df_nwp)

    # ═══════════════════════════════════════════════════════════════════════
    # STEP 16: Transformer + NWP Shape Simulation
    # ═══════════════════════════════════════════════════════════════════════
    logger.info("\n" + "=" * 70)
    logger.info("  TRANSFORMER + NWP SHAPE SIMULATION")
    logger.info("=" * 70)
    logger.info("  Dummy batch size: %d", BATCH_SIZE)
    logger.info("  Architecture:")
    logger.info("    Historical        : (batch, %d, %d)", EXPECTED_SEQ_LEN, EXPECTED_INPUT_SIZE)
    logger.info("    \u2192 Linear(%d\u2192%d) : (batch, %d, %d)",
                EXPECTED_INPUT_SIZE, D_MODEL, EXPECTED_SEQ_LEN, D_MODEL)
    logger.info("    NWP               : (batch, %d)", EXPECTED_NWP_FEATURE_SIZE)
    logger.info("    \u2192 Linear(%d\u2192%d) : (batch, %d)", EXPECTED_NWP_FEATURE_SIZE, D_MODEL, D_MODEL)
    logger.info("    \u2192 Unsqueeze   : (batch, 1, %d)", D_MODEL)
    logger.info("    \u2192 Concat      : (batch, %d, %d)", EXPECTED_SEQ_LEN + 1, D_MODEL)
    logger.info("    \u2192 TransformerEncoder(d_model=%d, nhead=%d, layers=%d) : (batch, %d, %d)",
                D_MODEL, NHEAD, NUM_LAYERS, EXPECTED_SEQ_LEN + 1, D_MODEL)
    logger.info("    \u2192 Last token  : (batch, %d)", D_MODEL)
    logger.info("    \u2192 Linear(%d\u21921) : (batch, 1)", D_MODEL)

    pv_tfm_ok = simulate_transformer_nwp_shapes(X_train_pv, nwp_features, "PV")
    wt_tfm_ok = simulate_transformer_nwp_shapes(X_train_wt, nwp_features, "WT")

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
        and total_bad_hist == 0
        and nwp_bad == 0
        and seq_count_ok
        and tfm_ok
        and nwp_leakage_ok
    ):
        verdict = "\u2705 PASS"
        logger.info("  Verdict: %s", verdict)
        logger.info("  All historical sequences valid, shapes consistent, no nulls.")
        logger.info("  NWP features valid: %d columns, no nulls.", EXPECTED_NWP_FEATURE_SIZE)
        logger.info("  NWP leakage guard PASS.")
        logger.info("  Transformer + NWP shapes validated for both PV and WT.")
        logger.info("  Pipeline siap untuk tahap training.")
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
        if total_bad_hist > 0:
            logger.info("  - %d non-finite values in historical sequences", total_bad_hist)
        if nwp_bad > 0:
            logger.info("  - %d non-finite values in NWP features", nwp_bad)
        if not seq_count_ok:
            logger.info("  - Test sequence count mismatch")
        if not tfm_ok:
            logger.info("  - Transformer + NWP shape simulation failed")
        if not nwp_leakage_ok:
            logger.info("  - NWP leakage guard FAILED")
        exit_code = 1

    logger.info("=" * 70)
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
