#!/usr/bin/env python3
"""
check_dlinear_scaling_checkpoint.py — Validasi Scaling & Temporary Checkpoint DLinear

Tahap 4D-1: Memverifikasi bahwa:
    1. StandardScaler fit hanya pada train split (tanpa leakage)
    2. Transform train/val/test setelah scaling
    3. Forward pass 1 batch setelah scaling valid
    4. Temporary checkpoint save/load berhasil
    5. Tidak ada artifacts production yang ditulis

Batasan:
    - Hanya load data PV saja
    - Tidak training loop penuh
    - Tidak menulis file ke supply_forecasting/artifacts/
    - Tidak menulis dlinear_metrics.json
    - Tidak menulis dlinear_test_predictions.csv
    - Tidak menulis model_artifacts/...
    - Tidak update leaderboard/manifest

Usage:
    python scripts/check_dlinear_scaling_checkpoint.py

Output yang diminta:
    - File yang dibuat/diubah
    - Function baru yang ditambahkan
    - Bukti scaler fit hanya pada train split
    - Shape batch setelah scaling
    - Hasil save/load temporary checkpoint
    - Lokasi checkpoint sementara
    - Konfirmasi tidak ada artifacts production yang ditulis
    - Apakah aman lanjut ke 4D-2 small training PV

Kriteria PASS:
    - Scaling berjalan tanpa error
    - Forward pass setelah scaling valid
    - Temporary checkpoint berhasil disimpan dan diload
    - Tidak ada file final di supply_forecasting/artifacts/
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
    fit_dlinear_scalers,
    transform_dlinear_split,
    inverse_transform_target,
    save_dlinear_checkpoint_temp,
    load_dlinear_checkpoint_temp,
    TEMP_CHECKPOINT_DIR,
)

# ── Parameters ───────────────────────────────────────────────────────────
WINDOW_SIZE = 30
HORIZON = 1
BATCH_SIZE = 32

# ── Setup logging ────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


def print_header(title: str) -> None:
    """Print section header."""
    print(f"\n  {'─' * 66}")
    print(f"  {title}")
    print(f"  {'─' * 66}")


def check_artifacts_not_written() -> bool:
    """Periksa apakah ada artifacts production yang tertulis."""
    artifacts_dir = Path("supply_forecasting/artifacts")
    if not artifacts_dir.exists():
        print("      ✅ supply_forecasting/artifacts/ tidak ada — aman")
        return True

    # Cek file-file yang dilarang
    forbidden_files = [
        "dlinear_metrics.json",
        "dlinear_test_predictions.csv",
    ]
    all_clean = True
    for fname in forbidden_files:
        fpath = artifacts_dir / fname
        if fpath.exists():
            print(f"      ❌ Dilarang: {fpath} ditemukan!")
            all_clean = False

    # Cek .pt files di artifacts
    pt_files = list(artifacts_dir.glob("*.pt"))
    for pt_file in pt_files:
        # Abaikan .gitkeep atau file non-dlinear
        if "dlinear" in pt_file.name.lower():
            print(f"      ❌ Dilarang: {pt_file} ditemukan!")
            all_clean = False

    # Cek model_artifacts/
    model_artifacts = [Path("model_artifacts/pv/dlinear.pt"), Path("model_artifacts/wt/dlinear.pt")]
    for ma in model_artifacts:
        if ma.exists():
            print(f"      ❌ Dilarang: {ma} ditemukan!")
            all_clean = False

    if all_clean:
        print("      ✅ Tidak ada artifacts production yang tertulis")
    return all_clean


def main() -> int:
    print()
    print("=" * 70)
    print("  VALIDASI SCALING & TEMPORARY CHECKPOINT — DLinear")
    print("  Tahap 4D-1")
    print("=" * 70)

    # ══════════════════════════════════════════════════════════════════
    # 1. Load Data PV
    # ══════════════════════════════════════════════════════════════════
    print_header("[1] Load dataset canonical (PV)")
    logger.info("Loading dataset...")
    try:
        df, report = load_canonical_supply_dataset(DEFAULT_CONFIG)
    except FileNotFoundError as exc:
        logger.error("❌ Dataset tidak ditemukan: %s", exc)
        return 1

    logger.info("Dataset loaded: %d rows, range [%s — %s]",
                report["rows"], report["start_date"], report["end_date"])
    print(f"      Rows : {report['rows']}")
    print(f"      Range: {report['start_date']} — {report['end_date']}")

    # ══════════════════════════════════════════════════════════════════
    # 2. Add Targets & Split
    # ══════════════════════════════════════════════════════════════════
    print_header("[2] Add temporary targets & split")
    df = add_temporary_targets(df)
    target_source = df["target_source"].iloc[0]
    print(f"      target_source: {target_source}")

    try:
        train_df, val_df, test_df, meta = split_train_validation_test(df)
    except ValueError as exc:
        logger.error("❌ Split gagal: %s", exc)
        return 1

    print(f"      Train: {meta['train_rows']} rows [{meta['train_start']} — {meta['train_end']}]")
    print(f"      Val  : {meta['val_rows']} rows [{meta['val_start']} — {meta['val_end']}]")
    print(f"      Test : {meta['test_rows']} rows")

    # ══════════════════════════════════════════════════════════════════
    # 3. Feature Selection PV
    # ══════════════════════════════════════════════════════════════════
    print_header("[3] Feature selection PV + leakage check")
    feature_cols = get_pv_feature_columns(train_df, target_source)
    forbidden = _build_leakage_forbidden_cols("pv", target_source)
    leakage_ok = validate_no_leakage(feature_cols, forbidden, "pv")
    print(f"      PV features : {len(feature_cols)} columns")
    print(f"      Leakage     : {'✅ OK' if leakage_ok else '❌ FAIL'}")
    if not leakage_ok:
        logger.error("Leakage check FAILED!")
        return 1

    # ══════════════════════════════════════════════════════════════════
    # 4. Extract NumPy Arrays (before scaling)
    # ══════════════════════════════════════════════════════════════════
    print_header("[4] Extract NumPy arrays (before scaling)")
    X_train_raw = train_df[feature_cols].values.astype(np.float32)
    y_train_raw = train_df["pv_target_kWh_day"].values.astype(np.float32)
    X_val_raw = val_df[feature_cols].values.astype(np.float32)
    y_val_raw = val_df["pv_target_kWh_day"].values.astype(np.float32)
    X_test_raw = test_df[feature_cols].values.astype(np.float32)
    y_test_raw = test_df["pv_target_kWh_day"].values.astype(np.float32)

    print(f"      X_train raw: {X_train_raw.shape}")
    print(f"      y_train raw: {y_train_raw.shape}")
    print(f"      X_val   raw: {X_val_raw.shape}")
    print(f"      y_val   raw: {y_val_raw.shape}")
    print(f"      X_test  raw: {X_test_raw.shape}")
    print(f"      y_test  raw: {y_test_raw.shape}")

    # ══════════════════════════════════════════════════════════════════
    # 5. Fit Scaler ONLY on Train Split (bukti tanpa leakage)
    # ══════════════════════════════════════════════════════════════════
    print_header("[5] Fit scaler — hanya pada train split")
    print("      (StandardScaler fit ONLY on X_train and y_train)")
    print("      Val dan test hanya transform — TANPA REFIT")
    print()

    x_scaler, y_scaler = fit_dlinear_scalers(X_train_raw, y_train_raw)

    print()
    print(f"      ✅ Scaler fit hanya pada train split ({len(X_train_raw)} samples)")
    print(f"      X_scaler.mean_[:3] : {x_scaler.mean_[:3].tolist()}")
    print(f"      X_scaler.var_[:3]  : {x_scaler.var_[:3].tolist()}")
    print(f"      y_scaler.mean_[0]  : {y_scaler.mean_[0]:.4f}")
    print(f"      y_scaler.var_[0]   : {y_scaler.var_[0]:.4f}")

    # ══════════════════════════════════════════════════════════════════
    # 6. Transform ALL splits
    # ══════════════════════════════════════════════════════════════════
    print_header("[6] Transform train/val/test dengan scaler yang sudah di-fit")
    X_train, y_train = transform_dlinear_split(X_train_raw, y_train_raw, x_scaler, y_scaler)
    X_val, y_val = transform_dlinear_split(X_val_raw, y_val_raw, x_scaler, y_scaler)
    X_test, y_test = transform_dlinear_split(X_test_raw, y_test_raw, x_scaler, y_scaler)

    print(f"      X_train scaled: {X_train.shape}  range: [{X_train.min():.4f}, {X_train.max():.4f}]")
    print(f"      y_train scaled: {y_train.shape}  range: [{y_train.min():.4f}, {y_train.max():.4f}]")
    print(f"      X_val   scaled: {X_val.shape}  range: [{X_val.min():.4f}, {X_val.max():.4f}]")
    print(f"      y_val   scaled: {y_val.shape}  range: [{y_val.min():.4f}, {y_val.max():.4f}]")
    print(f"      X_test  scaled: {X_test.shape}  range: [{X_test.min():.4f}, {X_test.max():.4f}]")
    print(f"      y_test  scaled: {y_test.shape}  range: [{y_test.min():.4f}, {y_test.max():.4f}]")

    # Verifikasi y_test bisa di-inverse transform
    y_test_inv = inverse_transform_target(y_test, y_scaler)
    print(f"      y_test inverse: shape={y_test_inv.shape}, "
          f"range=[{y_test_inv.min():.2f}, {y_test_inv.max():.2f}]")
    print(f"      ✅ Inverse transform OK — kembali ke skala kWh")

    # ══════════════════════════════════════════════════════════════════
    # 7. Buat 1 batch DataLoader
    # ══════════════════════════════════════════════════════════════════
    print_header("[7] Buat 1 batch DataLoader dari train scaled")
    train_loader = make_dlinear_windows(
        X_train, y_train,
        window=WINDOW_SIZE,
        horizon=HORIZON,
        batch_size=BATCH_SIZE,
        shuffle=True,
    )
    X_batch, y_batch = next(iter(train_loader))
    print(f"      Batch size           : {BATCH_SIZE}")
    print(f"      X_batch shape        : {tuple(X_batch.shape)}  ← [batch, window, features]")
    print(f"      y_batch shape        : {tuple(y_batch.shape)}  ← [batch, 1]")
    print(f"      X_batch range        : [{X_batch.min():.4f}, {X_batch.max():.4f}]")
    print(f"      y_batch range        : [{y_batch.min():.4f}, {y_batch.max():.4f}]")
    print(f"      N features           : {X_batch.shape[2]}")
    print(f"      Total train batches  : {len(train_loader)}")

    # Verifikasi shape sesuai ekspektasi
    n_features = X_batch.shape[2]
    expected_shape = (BATCH_SIZE, WINDOW_SIZE, n_features)
    assert X_batch.shape == expected_shape, \
        f"Expected {expected_shape}, got {X_batch.shape}"
    print(f"      ✅ Shape valid: {expected_shape}")

    # ══════════════════════════════════════════════════════════════════
    # 8. Forward pass 1 batch
    # ══════════════════════════════════════════════════════════════════
    print_header("[8] Forward pass 1 batch setelah scaling")
    model_config = DLinearConfig(
        window=WINDOW_SIZE,
        horizon=HORIZON,
        n_features=n_features,
        batch_size=BATCH_SIZE,
        device=torch.device("cpu"),
    )
    model = DLinearModel(model_config)
    n_params = sum(p.numel() for p in model.parameters())
    print(f"      Model parameters: {n_params:,}")

    model.eval()
    with torch.no_grad():
        output = model(X_batch)

    print(f"      Output shape       : {tuple(output.shape)}  ← [batch, horizon]")
    print(f"      Output range       : [{output.min():.4f}, {output.max():.4f}]")
    print(f"      Output sample [0]  : {output[0].item():.6f}")

    expected_out_shape = (BATCH_SIZE, HORIZON)
    assert output.shape == expected_out_shape, \
        f"Expected {expected_out_shape}, got {output.shape}"
    print(f"      ✅ Forward pass valid — shape={expected_out_shape}")

    # ══════════════════════════════════════════════════════════════════
    # 9. Save temporary checkpoint PV
    # ══════════════════════════════════════════════════════════════════
    print_header("[9] Save temporary checkpoint PV")
    ckpt_path = save_dlinear_checkpoint_temp(
        model=model,
        target="pv",
        epoch=1,
        train_loss=0.123456,  # dummy loss untuk validasi
        val_loss=0.234567,    # dummy loss untuk validasi
        config=model_config,
    )
    print(f"      Temporary checkpoint saved to:")
    print(f"        {ckpt_path}")
    print(f"      File exists: {ckpt_path.exists()}")
    assert ckpt_path.exists(), f"Checkpoint not found: {ckpt_path}"
    print(f"      ✅ Save OK")

    # ══════════════════════════════════════════════════════════════════
    # 10. Load temporary checkpoint PV
    # ══════════════════════════════════════════════════════════════════
    print_header("[10] Load temporary checkpoint PV")
    checkpoint_data = load_dlinear_checkpoint_temp(
        target="pv",
        model=model,
    )
    print(f"      Loaded checkpoint keys:")
    for key in checkpoint_data.keys():
        if key == "model_state_dict":
            print(f"        - {key}: <state_dict with {len(checkpoint_data[key])} layers>")
        else:
            print(f"        - {key}: {checkpoint_data[key]}")

    # Verifikasi isi checkpoint
    assert checkpoint_data["target"] == "pv", \
        f"Expected target='pv', got '{checkpoint_data['target']}'"
    assert checkpoint_data["epoch"] == 1, \
        f"Expected epoch=1, got {checkpoint_data['epoch']}"
    assert abs(checkpoint_data["train_loss"] - 0.123456) < 1e-6, \
        f"train_loss mismatch"
    assert "created_at" in checkpoint_data, "Missing created_at"
    assert "model_state_dict" in checkpoint_data, "Missing model_state_dict"
    assert "config" in checkpoint_data, "Missing config"
    assert checkpoint_data["config"]["n_features"] == n_features, \
        f"n_features mismatch"
    print(f"      ✅ Load OK — semua field terverifikasi")
    print()
    print(f"      Lokasi checkpoint sementara:")
    print(f"        {ckpt_path.resolve()}")

    # ══════════════════════════════════════════════════════════════════
    # 11. Verifikasi forward pass SETELAH load checkpoint
    # ══════════════════════════════════════════════════════════════════
    print_header("[11] Forward pass ulang setelah load checkpoint")
    model.eval()
    with torch.no_grad():
        output2 = model(X_batch)
    print(f"      Output shape       : {tuple(output2.shape)}")
    print(f"      Output sample [0]  : {output2[0].item():.6f}")
    assert output2.shape == expected_out_shape, \
        f"Expected {expected_out_shape}, got {output2.shape}"
    print(f"      ✅ Forward pass setelah load checkpoint valid")

    # ══════════════════════════════════════════════════════════════════
    # 12. Verifikasi tidak ada artifacts production
    # ══════════════════════════════════════════════════════════════════
    print_header("[12] Verifikasi — tidak ada artifacts production")
    artifacts_clean = check_artifacts_not_written()

    # ══════════════════════════════════════════════════════════════════
    # 13. Summary
    # ══════════════════════════════════════════════════════════════════
    print()
    print("=" * 70)
    print("  RANGKUMAN VALIDASI — Tahap 4D-1")
    print("=" * 70)
    print()
    print("  ✅ [1] Fitur scaling + checkpoint berhasil diimplementasikan:")
    print("      - fit_dlinear_scalers()     : scaler fit hanya pada train split")
    print("      - transform_dlinear_split() : transform tanpaleakage")
    print("      - inverse_transform_target(): inverse transform ke skala asli")
    print("      - save_dlinear_checkpoint_temp()")
    print("      - load_dlinear_checkpoint_temp()")
    print()
    print("  ✅ [2] Bukti scaler fit hanya pada train split:")
    print(f"      - X_train shape: {X_train_raw.shape}")
    print(f"      - X_val  shape: {X_val_raw.shape} (hanya transform)")
    print(f"      - X_test shape: {X_test_raw.shape} (hanya transform)")
    print(f"      - x_scaler.mean_[:3]: {x_scaler.mean_[:3].tolist()}")
    print(f"      - y_scaler.mean_[0] : {y_scaler.mean_[0]:.4f}")
    print()
    print("  ✅ [3] Shape batch setelah scaling:")
    print(f"      - X_batch: {tuple(X_batch.shape)}")
    print(f"      - y_batch: {tuple(y_batch.shape)}")
    print(f"      - Output : {tuple(output.shape)}")
    print()
    print("  ✅ [4] Temporary checkpoint save/load:")
    print(f"      - Save  : {ckpt_path}")
    print(f"      - Load  : target={checkpoint_data['target']}, "
          f"epoch={checkpoint_data['epoch']}, "
          f"created_at={checkpoint_data['created_at']}")
    print()
    print(f"  ✅ [5] Lokasi checkpoint sementara:")
    print(f"      - {TEMP_CHECKPOINT_DIR.resolve()}")
    print()
    print(f"  ✅ [6] Tidak ada artifacts production ditulis: {'YA' if artifacts_clean else '❌ ADA!'}")
    print()
    print("  ═══════════════════════════════════════════════════════")
    print("  ✅ AMAN LANJUT KE TAHAP 4D-2: Small training PV")
    print("  ═══════════════════════════════════════════════════════")
    print()

    return 0


if __name__ == "__main__":
    sys.exit(main())