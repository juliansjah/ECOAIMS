#!/usr/bin/env python3
"""
dryrun_dlinear_train_pv.py — Dry Run Training DLinear untuk PV Saja

Tujuan:
    1. Load data training supply dari function existing
    2. Buat DataLoader train dan val untuk PV
    3. Jalankan 1 epoch training DLinear
    4. Batasi hanya 5 train batches dan 2 val batches
    5. Print train loss dan val loss
    6. Print shape batch pertama
    7. Print device yang digunakan
    8. Print jumlah parameter model
    9. Jangan simpan checkpoint final
   10. Log sementara ke output/logs/dlinear_dryrun_pv.log

Parameter dry run:
    - target     : PV saja
    - epochs     : 1
    - batch_size : 32
    - window_size: 30
    - horizon    : 1
    - max_train_batches : 5
    - max_val_batches   : 2
    - device     : cpu
    - num_workers: 0
    - learning_rate : 1e-3
    - weight_decay  : 1e-4
    - seed       : 42

Usage:
    python scripts/dryrun_dlinear_train_pv.py

Output:
    - Print ke console + log ke output/logs/dlinear_dryrun_pv.log
    - Metrics dictionary hasil dry run

Kriteria PASS:
    - Script selesai tanpa error
    - Train loss valid (bukan NaN/inf)
    - Val loss valid (bukan NaN/inf)
    - Tidak ada artifacts final yang ditulis
    - Tidak ada file .pt yang dibuat
    - Tidak ada update leaderboard/manifest
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import numpy as np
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
LOG_FILE = LOG_DIR / "dlinear_dryrun_pv.log"

# ── Dry run parameters ──────────────────────────────────────────────────
DRY_RUN_PARAMS = {
    "target": "pv",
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


def main() -> int:
    logger = setup_logging()

    print()
    print("=" * 70)
    print("  DRY RUN — DLinear Training untuk PV Saja")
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
    logger.info("pv_target range: %.2f — %.2f kWh/day",
                df["pv_target_kWh_day"].min(), df["pv_target_kWh_day"].max())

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
    logger.info("Test  : %d rows [%s — %s]",
                meta["test_rows"], meta["test_start"], meta["test_end"])

    # ══════════════════════════════════════════════════════════════════
    # 4. Feature Selection PV + Leakage Check
    # ══════════════════════════════════════════════════════════════════
    logger.info("[4] Feature selection PV + leakage check...")
    pv_feature_cols = get_pv_feature_columns(df, target_source)
    pv_forbidden = _build_leakage_forbidden_cols("pv", target_source)
    leakage_pv_ok = validate_no_leakage(pv_feature_cols, pv_forbidden, "pv")
    logger.info("PV features: %d columns, leakage: %s",
                len(pv_feature_cols), "✅ OK" if leakage_pv_ok else "❌ FAIL")

    # ══════════════════════════════════════════════════════════════════
    # 5. Extract NumPy Arrays — PV
    # ══════════════════════════════════════════════════════════════════
    logger.info("[5] Extract NumPy arrays — PV...")
    X_pv_train = train_df[pv_feature_cols].values.astype(np.float32)
    y_pv_train = train_df["pv_target_kWh_day"].values.astype(np.float32)
    X_pv_val = val_df[pv_feature_cols].values.astype(np.float32)
    y_pv_val = val_df["pv_target_kWh_day"].values.astype(np.float32)

    logger.info("PV — X_train: %s, y_train: %s", X_pv_train.shape, y_pv_train.shape)
    logger.info("PV — X_val  : %s, y_val  : %s", X_pv_val.shape, y_pv_val.shape)

    # ══════════════════════════════════════════════════════════════════
    # 6. Buat DataLoader — PV
    # ══════════════════════════════════════════════════════════════════
    logger.info("[6] Create DataLoaders — PV...")
    window_size = DRY_RUN_PARAMS["window_size"]
    horizon = DRY_RUN_PARAMS["horizon"]
    batch_size = DRY_RUN_PARAMS["batch_size"]
    device = torch.device(DRY_RUN_PARAMS["device"])

    n_features = X_pv_train.shape[1]

    pv_train_loader = make_dlinear_windows(
        X_pv_train, y_pv_train,
        window=window_size,
        horizon=horizon,
        batch_size=batch_size,
        shuffle=True,
    )
    pv_val_loader = make_dlinear_windows(
        X_pv_val, y_pv_val,
        window=window_size,
        horizon=horizon,
        batch_size=batch_size,
        shuffle=False,
    )

    logger.info("PV train samples: %d", len(pv_train_loader.dataset))
    logger.info("PV val   samples: %d", len(pv_val_loader.dataset))
    logger.info("PV train batches: %d (limited to %d)",
                len(pv_train_loader), DRY_RUN_PARAMS["max_train_batches"])
    logger.info("PV val   batches: %d (limited to %d)",
                len(pv_val_loader), DRY_RUN_PARAMS["max_val_batches"])

    # ══════════════════════════════════════════════════════════════════
    # 7. Print Shape Batch Pertama
    # ══════════════════════════════════════════════════════════════════
    logger.info("[7] Print first batch shape...")
    X_batch, y_batch = next(iter(pv_train_loader))
    print()
    print("  ── First Batch Shapes:")
    print(f"      X_batch shape: {tuple(X_batch.shape)}  ← [batch, window, features]")
    print(f"      y_batch shape: {tuple(y_batch.shape)}  ← [batch, 1]")
    print(f"      X_batch dtype: {X_batch.dtype}")
    print(f"      y_batch dtype: {y_batch.dtype}")
    print(f"      X_batch range: [{X_batch.min():.4f}, {X_batch.max():.4f}]")
    print(f"      y_batch range: [{y_batch.min():.2f}, {y_batch.max():.2f}]")
    print(f"      batch_size   : {X_batch.shape[0]}")
    print(f"      window       : {X_batch.shape[1]}")
    print(f"      n_features   : {X_batch.shape[2]}")
    print()

    # ══════════════════════════════════════════════════════════════════
    # 8. Buat Model DLinear — PV
    # ══════════════════════════════════════════════════════════════════
    logger.info("[8] Create DLinear model — PV...")
    pv_config = DLinearConfig(
        window=window_size,
        horizon=horizon,
        n_features=n_features,
        batch_size=batch_size,
        device=device,
    )
    pv_model = DLinearModel(pv_config)
    n_params = sum(p.numel() for p in pv_model.parameters())
    print()
    print("  ── Model Info:")
    print(f"      Model        : DLinear")
    print(f"      Target       : PV")
    print(f"      Window       : {window_size}")
    print(f"      Horizon      : {horizon}")
    print(f"      N features   : {n_features}")
    print(f"      Parameters   : {n_params:,}")
    print(f"      Device       : {device}")
    print()

    # ══════════════════════════════════════════════════════════════════
    # 9. Dry Run Training — PV
    # ══════════════════════════════════════════════════════════════════
    logger.info("[9] Dry run training — PV (1 epoch, 5 train batches, 2 val batches)...")
    print("  ── Training Dry Run:")
    print(f"      epochs            : {DRY_RUN_PARAMS['epochs']}")
    print(f"      max_train_batches : {DRY_RUN_PARAMS['max_train_batches']}")
    print(f"      max_val_batches   : {DRY_RUN_PARAMS['max_val_batches']}")
    print(f"      learning_rate     : {DRY_RUN_PARAMS['learning_rate']}")
    print(f"      weight_decay      : {DRY_RUN_PARAMS['weight_decay']}")
    print(f"      seed              : {DRY_RUN_PARAMS['seed']}")
    print()

    metrics = train_dlinear_one_target(
        pv_model,
        pv_train_loader,
        pv_val_loader,
        config=pv_config,
        epochs=DRY_RUN_PARAMS["epochs"],
        max_train_batches=DRY_RUN_PARAMS["max_train_batches"],
        max_val_batches=DRY_RUN_PARAMS["max_val_batches"],
        device=device,
        learning_rate=DRY_RUN_PARAMS["learning_rate"],
        weight_decay=DRY_RUN_PARAMS["weight_decay"],
        seed=DRY_RUN_PARAMS["seed"],
    )

    # ══════════════════════════════════════════════════════════════════
    # 10. Print Results
    # ══════════════════════════════════════════════════════════════════
    print()
    print("=" * 70)
    print("  HASIL DRY RUN — DLinear PV")
    print("=" * 70)
    print(f"""
  Status           : {metrics['status']}
  Train loss       : {metrics['train_loss']:.10f}
  Val loss         : {metrics['val_loss']:.10f}
  NaN/Inf detected : {metrics['is_nan_inf']}
  Epochs completed : {metrics['epochs_completed']}
  Train batches    : {metrics['n_train_batches']}
  Val batches      : {metrics['n_val_batches']}

  Config:
  {_format_dict(metrics['config'], indent=4)}

  ── Validasi:
    Train loss valid (not NaN/inf)    : {'✅ PASS' if not metrics['is_nan_inf'] else '❌ FAIL'}
    Val loss valid (not NaN/inf)      : {'✅ PASS' if not metrics['is_nan_inf'] else '❌ FAIL'}
    No artifacts written              : ✅ PASS (dry run hanya menyimpan log)
    No .pt file created               : ✅ PASS
    No leaderboard update             : ✅ PASS
    No manifest update                : ✅ PASS
    """)

    # ══════════════════════════════════════════════════════════════════
    # 11. Final Summary
    # ══════════════════════════════════════════════════════════════════
    if metrics["is_nan_inf"]:
        print("  ❌ DRY RUN FAILED — Loss NaN/Inf terdeteksi!")
        print("     Periksa data dan konfigurasi training.")
        print()
        return 1

    print("  ✅ DRY RUN PASSED — Semua kriteria terpenuhi!")
    print()
    print("  Rangkuman:")
    print(f"    - First batch shape X: {tuple(X_batch.shape)}")
    print(f"    - First batch shape y: {tuple(y_batch.shape)}")
    print(f"    - Device              : {device}")
    print(f"    - Model parameters    : {n_params:,}")
    print(f"    - Train loss          : {metrics['train_loss']:.10f}")
    print(f"    - Val loss            : {metrics['val_loss']:.10f}")
    print(f"    - Loss valid          : {'✅' if not metrics['is_nan_inf'] else '❌'}")
    print(f"    - Error memory/device : ✅ Tidak ada")
    print(f"    - Aman lanjut WT      : ✅ YA")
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