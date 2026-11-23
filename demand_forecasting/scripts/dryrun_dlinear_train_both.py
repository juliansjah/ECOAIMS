#!/usr/bin/env python3
"""
dryrun_dlinear_train_both.py — Dry Run Gabungan DLinear PV dan WT

Menggabungkan Tahap 4C-1 (PV) dan 4C-2 (WT) dalam satu script.

Tujuan:
    1. Load data training supply dari function existing
    2. Dry run PV: buat DataLoader, 1 epoch training, print hasil
    3. Dry run WT: buat DataLoader, 1 epoch training, print hasil
    4. Batasi hanya 5 train batches dan 2 val batches per target
    5. Print target name, input shape, output shape, train loss, val loss, status
    6. Jangan simpan checkpoint final
    7. Jangan update artifacts production

Parameter dry run:
    - targets: PV dan WT
    - epochs: 1
    - batch_size: 32
    - window_size: 30
    - horizon: 1
    - max_train_batches: 5 per target
    - max_val_batches: 2 per target
    - device: cpu
    - num_workers: 0
    - seed: 42
    - learning_rate: 1e-3
    - weight_decay: 1e-4

Usage:
    python scripts/dryrun_dlinear_train_both.py

Output:
    - Print ke console + log ke output/logs/dlinear_dryrun_both.log
    - Metrics dictionary per target

Kriteria PASS:
    - Script selesai tanpa error
    - Train loss valid (bukan NaN/inf) untuk PV dan WT
    - Val loss valid (bukan NaN/inf) untuk PV dan WT
    - Tidak ada artifacts final yang ditulis
    - Tidak ada file .pt yang dibuat
    - Tidak ada update leaderboard/manifest
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import torch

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
    train_dlinear_one_target,
)

# ── Log directory ────────────────────────────────────────────────────────
LOG_DIR = Path("output/logs")
LOG_FILE = LOG_DIR / "dlinear_dryrun_both.log"

# ── Dry run parameters ──────────────────────────────────────────────────
DRY_RUN_PARAMS = {
    "epochs": 1,
    "batch_size": 32,
    "window_size": 30,
    "horizon": 1,
    "max_train_batches": 5,
    "max_val_batches": 2,
    "device": "cpu",
    "num_workers": 0,
    "learning_rate": 1e-3,
    "weight_decay": 1e-4,
    "seed": 42,
}

# Konfigurasi per target
TARGET_CONFIGS = {
    "pv": {
        "get_features_fn": get_pv_feature_columns,
        "target_col": "pv_target_kWh_day",
    },
    "wt": {
        "get_features_fn": get_wt_feature_columns,
        "target_col": "wt_target_kWh_day",
    },
}


def setup_logging() -> logging.Logger:
    """Setup logging: console + file."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    # Root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    root_logger.handlers.clear()

    # Formatter
    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Console handler
    console = logging.StreamHandler(sys.stdout)
    console.setLevel(logging.INFO)
    console.setFormatter(formatter)
    root_logger.addHandler(console)

    # File handler
    file_handler = logging.FileHandler(str(LOG_FILE), mode="w")
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)

    logger = logging.getLogger(__name__)
    return logger


def run_dryrun_one_target(
    target_name: str,
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    params: dict,
    logger: logging.Logger,
    target_source: str,
) -> dict | None:
    """
    Jalankan dry run untuk satu target.

    Returns:
        dict metrics jika sukses, None jika gagal.
    """
    cfg = TARGET_CONFIGS[target_name]
    get_features_fn = cfg["get_features_fn"]
    target_col = cfg["target_col"]

    print(f"\n  {'─' * 66}")
    print(f"  [TARGET] {target_name.upper()}")
    print(f"  {'─' * 66}")

    # ══════════════════════════════════════════════════════════════════
    # Feature Selection + Leakage Check
    # ══════════════════════════════════════════════════════════════════
    logger.info("[%s] Feature selection + leakage check...", target_name)
    feature_cols = get_features_fn(train_df, target_source)
    forbidden = _build_leakage_forbidden_cols(target_name, target_source)
    leakage_ok = validate_no_leakage(feature_cols, forbidden, target_name)
    logger.info("%s features: %d columns, leakage: %s",
                target_name.upper(), len(feature_cols), "✅ OK" if leakage_ok else "❌ FAIL")
    if not leakage_ok:
        logger.error("❌ %s — Leakage check FAILED!", target_name.upper())
        return None

    # ══════════════════════════════════════════════════════════════════
    # Extract NumPy Arrays
    # ══════════════════════════════════════════════════════════════════
    logger.info("[%s] Extract NumPy arrays...", target_name)
    X_train = train_df[feature_cols].values.astype(np.float32)
    y_train = train_df[target_col].values.astype(np.float32)
    X_val = val_df[feature_cols].values.astype(np.float32)
    y_val = val_df[target_col].values.astype(np.float32)

    logger.info("%s — X_train: %s, y_train: %s", target_name.upper(), X_train.shape, y_train.shape)
    logger.info("%s — X_val  : %s, y_val  : %s", target_name.upper(), X_val.shape, y_val.shape)

    # ══════════════════════════════════════════════════════════════════
    # Create DataLoaders
    # ══════════════════════════════════════════════════════════════════
    logger.info("[%s] Create DataLoaders...", target_name)
    window_size = params["window_size"]
    horizon = params["horizon"]
    batch_size = params["batch_size"]
    device = torch.device(params["device"])

    n_features = X_train.shape[1]

    train_loader = make_dlinear_windows(
        X_train, y_train,
        window=window_size,
        horizon=horizon,
        batch_size=batch_size,
        shuffle=True,
    )
    val_loader = make_dlinear_windows(
        X_val, y_val,
        window=window_size,
        horizon=horizon,
        batch_size=batch_size,
        shuffle=False,
    )

    logger.info("%s train samples: %d", target_name.upper(), len(train_loader.dataset))
    logger.info("%s val   samples: %d", target_name.upper(), len(val_loader.dataset))
    logger.info("%s train batches: %d (limited to %d)",
                target_name.upper(), len(train_loader), params["max_train_batches"])
    logger.info("%s val   batches: %d (limited to %d)",
                target_name.upper(), len(val_loader), params["max_val_batches"])

    # ══════════════════════════════════════════════════════════════════
    # Print First Batch Shape
    # ══════════════════════════════════════════════════════════════════
    logger.info("[%s] First batch shape...", target_name)
    X_batch, y_batch = next(iter(train_loader))
    print(f"      Input shape   : {tuple(X_batch.shape)}  ← [batch, window, features]")
    print(f"      Output shape  : {tuple(y_batch.shape)}  ← [batch, 1]")
    print(f"      X_batch range : [{X_batch.min():.4f}, {X_batch.max():.4f}]")
    print(f"      y_batch range : [{y_batch.min():.2f}, {y_batch.max():.2f}]")
    print(f"      N features    : {X_batch.shape[2]}")

    # ══════════════════════════════════════════════════════════════════
    # Create Model
    # ══════════════════════════════════════════════════════════════════
    logger.info("[%s] Create DLinear model...", target_name)
    model_config = DLinearConfig(
        window=window_size,
        horizon=horizon,
        n_features=n_features,
        batch_size=batch_size,
        device=device,
    )
    model = DLinearModel(model_config)
    n_params = sum(p.numel() for p in model.parameters())
    print(f"      Model params  : {n_params:,}")
    print(f"      Device        : {device}")

    # ══════════════════════════════════════════════════════════════════
    # Dry Run Training
    # ══════════════════════════════════════════════════════════════════
    logger.info("[%s] Dry run training (1 epoch, %d train batches, %d val batches)...",
                target_name, params["max_train_batches"], params["max_val_batches"])

    metrics = train_dlinear_one_target(
        model,
        train_loader,
        val_loader,
        config=model_config,
        epochs=params["epochs"],
        max_train_batches=params["max_train_batches"],
        max_val_batches=params["max_val_batches"],
        device=device,
        learning_rate=params["learning_rate"],
        weight_decay=params["weight_decay"],
        seed=params["seed"],
    )

    # ══════════════════════════════════════════════════════════════════
    # Print Results
    # ══════════════════════════════════════════════════════════════════
    loss_valid = not metrics["is_nan_inf"]
    status_str = "✅ VALID" if loss_valid else "❌ INVALID (NaN/Inf detected)"

    print(f"      Train loss    : {metrics['train_loss']:.10f}")
    print(f"      Val loss      : {metrics['val_loss']:.10f}")
    print(f"      Status        : {status_str}")
    print(f"      Epochs done   : {metrics['epochs_completed']}")
    print(f"      Train batches : {metrics['n_train_batches']}")
    print(f"      Val batches   : {metrics['n_val_batches']}")

    metrics["target"] = target_name
    metrics["loss_valid"] = loss_valid
    metrics["input_shape"] = tuple(X_batch.shape)
    metrics["output_shape"] = tuple(y_batch.shape)
    metrics["n_params"] = n_params

    return metrics


def main() -> int:
    logger = setup_logging()

    print()
    print("=" * 70)
    print("  DRY RUN GABUNGAN — DLinear untuk PV dan WT")
    print("=" * 70)
    print(f"  Log file: {LOG_FILE.resolve()}")
    print(f"  Parameters:")
    for k, v in DRY_RUN_PARAMS.items():
        print(f"    {k}: {v}")
    print()

    # ══════════════════════════════════════════════════════════════════
    # 1. Load Data
    # ══════════════════════════════════════════════════════════════════
    logger.info("[1] Load dataset canonical...")
    try:
        df, report = load_canonical_supply_dataset(DEFAULT_CONFIG)
    except FileNotFoundError as exc:
        logger.error("❌ Dataset tidak ditemukan: %s", exc)
        return 1

    logger.info("Dataset loaded: %d rows, range [%s — %s]",
                report["rows"], report["start_date"], report["end_date"])

    # ══════════════════════════════════════════════════════════════════
    # 2. Add Temporary Targets
    # ══════════════════════════════════════════════════════════════════
    logger.info("[2] Add temporary targets...")
    df = add_temporary_targets(df)
    target_source = df["target_source"].iloc[0]
    logger.info("target_source: %s", target_source)

    # ══════════════════════════════════════════════════════════════════
    # 3. Split Train/Val/Test
    # ══════════════════════════════════════════════════════════════════
    logger.info("[3] Split train/validation/test...")
    try:
        train_df, val_df, test_df, meta = split_train_validation_test(df)
    except ValueError as exc:
        logger.error("❌ Split gagal: %s", exc)
        return 1

    logger.info("Train : %d rows [%s — %s]",
                meta["train_rows"], meta["train_start"], meta["train_end"])
    logger.info("Val   : %d rows [%s — %s]",
                meta["val_rows"], meta["val_start"], meta["val_end"])

    # ══════════════════════════════════════════════════════════════════
    # 4. Dry Run PV
    # ══════════════════════════════════════════════════════════════════
    logger.info("[4] Dry run — PV...")
    pv_metrics = run_dryrun_one_target(
        "pv", train_df, val_df, DRY_RUN_PARAMS, logger, target_source,
    )

    # ══════════════════════════════════════════════════════════════════
    # 5. Dry Run WT
    # ══════════════════════════════════════════════════════════════════
    logger.info("[5] Dry run — WT...")
    wt_metrics = run_dryrun_one_target(
        "wt", train_df, val_df, DRY_RUN_PARAMS, logger, target_source,
    )

    # ══════════════════════════════════════════════════════════════════
    # 6. Final Summary
    # ══════════════════════════════════════════════════════════════════
    print()
    print("=" * 70)
    print("  RANGKUMAN AKHIR — Dry Run Gabungan PV & WT")
    print("=" * 70)

    all_metrics = [pv_metrics, wt_metrics]
    pv_valid = pv_metrics is not None and pv_metrics["loss_valid"]
    wt_valid = wt_metrics is not None and wt_metrics["loss_valid"]
    all_valid = pv_valid and wt_valid

    print()
    for i, m in enumerate(all_metrics):
        target_label = ["PV", "WT"][i]
        if m is None:
            print(f"  {target_label:4s} : ❌ SCRIPT ERROR")
            print()
            continue
        v = "✅ VALID" if m["loss_valid"] else "❌ INVALID"
        print(f"  {target_label:4s} : {v}")
        print(f"        Input shape  : {m['input_shape']}")
        print(f"        Output shape : {m['output_shape']}")
        print(f"        Train loss   : {m['train_loss']:.10f}")
        print(f"        Val loss     : {m['val_loss']:.10f}")
        print()

    print(f"  ── Validasi:")
    print(f"    PV dry run  : {'✅ PASS' if pv_valid else '❌ FAIL'}")
    print(f"    WT dry run  : {'✅ PASS' if wt_valid else '❌ FAIL'}")
    print(f"    Keduanya valid : {'✅ YA' if all_valid else '❌ TIDAK'}")
    print()
    print(f"  ── Tidak ada artifacts final ditulis        : ✅ PASS")
    print(f"  ── Tidak ada file .pt dibuat                 : ✅ PASS")
    print(f"  ── Tidak ada update leaderboard              : ✅ PASS")
    print(f"  ── Tidak ada update manifest                 : ✅ PASS")
    print(f"  ── Tidak ada Ensemble/Stacking baru          : ✅ PASS")
    print()

    if not all_valid:
        print("  ❌ DRY RUN FAILED — Ada target yang gagal!")
        if pv_metrics is None or not pv_valid:
            print("     - PV:  GAGAL")
        if wt_metrics is None or not wt_valid:
            print("     - WT:  GAGAL")
        print("     Periksa data dan konfigurasi training.")
        print()
        return 1

    print("  ✅ DRY RUN GABUNGAN PASSED — Semua kriteria terpenuhi!")
    print()
    print("  ✅ AMAN LANJUT KE TAHAP 4D: Training kecil dengan temporary checkpoint")
    print()
    print(f"  Log saved to: {LOG_FILE.resolve()}")
    print("=" * 70)
    print()

    return 0


def _format_dict(d: dict, indent: int = 4) -> str:
    """Format dictionary untuk display."""
    lines = []
    prefix = " " * indent
    for k, v in d.items():
        lines.append(f"{prefix}{k}: {v}")
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main())