#!/usr/bin/env python3
"""
check_dlinear_shapes.py — Validasi Shape DLinear dengan Data Nyata

Tujuan:
    1. Load data training supply dari fungsi existing
    2. Buat sliding windows untuk PV dan WT
    3. Print shape X_train, y_train, X_val, y_val, X_test, y_test
    4. Ambil batch kecil
    5. Forward pass 1 batch dengan model DLinear
    6. Print output shape
    7. JANGAN training loop penuh
    8. JANGAN tulis artifacts final

Usage:
    python scripts/check_dlinear_shapes.py

Output:
    - Shape train/val/test untuk PV dan WT
    - Hasil forward pass 1 batch
    - Verifikasi tidak ada error
    - Status kesiapan untuk Tahap 4C

Target keberhasilan:
    ✅ DLinear skeleton ada
    ✅ Sliding window berhasil dibuat
    ✅ Forward pass 1 batch berhasil
    ❌ Belum ada training penuh
    ❌ Belum ada perubahan leaderboard/manifest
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
    get_wt_feature_columns,
    validate_no_leakage,
    _build_leakage_forbidden_cols,
)
from supply_forecasting.dlinear import (
    DLinearConfig,
    DLinearModel,
    DLinearWindowDataset,
    make_dlinear_windows,
)

logger = logging.getLogger(__name__)


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    print()
    print("=" * 70)
    print("  CHECK DLINER SHAPES — VALIDASI SKELETON DENGAN DATA NYATA")
    print("=" * 70)

    # ══════════════════════════════════════════════════════════════════
    # 1. Load Data
    # ══════════════════════════════════════════════════════════════════
    print("\n  [1] Load dataset canonical...")
    try:
        df, report = load_canonical_supply_dataset(DEFAULT_CONFIG)
    except FileNotFoundError as exc:
        print(f"\n  ❌ ERROR: {exc}")
        return 1

    print(f"      ✅ Dataset loaded: {report['rows']} rows")
    print(f"      Range: {report['start_date']} → {report['end_date']}")
    print(f"      Validasi dataset: {'✅' if report['valid'] else '❌'}")

    # ══════════════════════════════════════════════════════════════════
    # 2. Add Temporary Targets
    # ══════════════════════════════════════════════════════════════════
    print("\n  [2] Add temporary targets...")
    df = add_temporary_targets(df)
    target_source = df["target_source"].iloc[0]
    print(f"      target_source: {target_source}")
    print(f"      pv_target range: {df['pv_target_kWh_day'].min():.2f} → {df['pv_target_kWh_day'].max():.2f} kWh/day")
    print(f"      wt_target range: {df['wt_target_kWh_day'].min():.2f} → {df['wt_target_kWh_day'].max():.2f} kWh/day")

    # ══════════════════════════════════════════════════════════════════
    # 3. Split Train/Val/Test
    # ══════════════════════════════════════════════════════════════════
    print("\n  [3] Split train/validation/test...")
    try:
        train_df, val_df, test_df, meta = split_train_validation_test(df)
    except ValueError as exc:
        print(f"\n  ❌ ERROR split: {exc}")
        return 1

    print(f"      Train : {meta['train_rows']:>5} rows  ({meta['train_start']} → {meta['train_end']})")
    print(f"      Val   : {meta['val_rows']:>5} rows  ({meta['val_start']} → {meta['val_end']})")
    print(f"      Test  : {meta['test_rows']:>5} rows  ({meta['test_start']} → {meta['test_end']})")
    print(f"      Overlap: {'❌ ADA!' if meta['overlap'] else '✅ Tidak ada'}")
    print(f"      Gaps   : {meta['gaps']} hari")

    # ══════════════════════════════════════════════════════════════════
    # 4. Feature Selection + Leakage Check
    # ══════════════════════════════════════════════════════════════════
    print("\n  [4] Feature selection & leakage check...")

    pv_feature_cols = get_pv_feature_columns(df, target_source)
    wt_feature_cols = get_wt_feature_columns(df, target_source)
    pv_forbidden = _build_leakage_forbidden_cols("pv", target_source)
    wt_forbidden = _build_leakage_forbidden_cols("wt", target_source)

    leakage_pv_ok = validate_no_leakage(pv_feature_cols, pv_forbidden, "pv")
    leakage_wt_ok = validate_no_leakage(wt_feature_cols, wt_forbidden, "wt")

    print(f"      PV features    : {len(pv_feature_cols)} columns  →  leakage: {'✅' if leakage_pv_ok else '❌'}")
    print(f"      WT features    : {len(wt_feature_cols)} columns  →  leakage: {'✅' if leakage_wt_ok else '❌'}")

    # ══════════════════════════════════════════════════════════════════
    # 5. Extract NumPy Arrays untuk PV & WT
    # ══════════════════════════════════════════════════════════════════
    print("\n  [5] Extract NumPy arrays...")

    # ── PV ───────────────────────────────────────────────────────────
    X_pv_train = train_df[pv_feature_cols].values.astype(np.float32)
    y_pv_train = train_df["pv_target_kWh_day"].values.astype(np.float32)
    X_pv_val = val_df[pv_feature_cols].values.astype(np.float32)
    y_pv_val = val_df["pv_target_kWh_day"].values.astype(np.float32)
    X_pv_test = test_df[pv_feature_cols].values.astype(np.float32)
    y_pv_test = test_df["pv_target_kWh_day"].values.astype(np.float32)

    # ── WT ───────────────────────────────────────────────────────────
    X_wt_train = train_df[wt_feature_cols].values.astype(np.float32)
    y_wt_train = train_df["wt_target_kWh_day"].values.astype(np.float32)
    X_wt_val = val_df[wt_feature_cols].values.astype(np.float32)
    y_wt_val = val_df["wt_target_kWh_day"].values.astype(np.float32)
    X_wt_test = test_df[wt_feature_cols].values.astype(np.float32)
    y_wt_test = test_df["wt_target_kWh_day"].values.astype(np.float32)

    print(f"      PV —  X_train: {X_pv_train.shape}  y_train: {y_pv_train.shape}")
    print(f"      PV —  X_val  : {X_pv_val.shape}  y_val  : {y_pv_val.shape}")
    print(f"      PV —  X_test : {X_pv_test.shape}  y_test : {y_pv_test.shape}")
    print(f"      WT —  X_train: {X_wt_train.shape}  y_train: {y_wt_train.shape}")
    print(f"      WT —  X_val  : {X_wt_val.shape}  y_val  : {y_wt_val.shape}")
    print(f"      WT —  X_test : {X_wt_test.shape}  y_test : {y_wt_test.shape}")

    # ══════════════════════════════════════════════════════════════════
    # 6. Buat Sliding Windows — PV
    # ══════════════════════════════════════════════════════════════════
    print("\n  [6] Sliding windows — PV (window=30 hari, horizon=1)...")

    config = DLinearConfig(
        window=30,
        horizon=1,
        n_features=X_pv_train.shape[1],
    )

    pv_train_loader = make_dlinear_windows(
        X_pv_train, y_pv_train,
        window=config.window,
        horizon=config.horizon,
        batch_size=64,
        shuffle=True,
    )
    pv_val_loader = make_dlinear_windows(
        X_pv_val, y_pv_val,
        window=config.window,
        horizon=config.horizon,
        batch_size=64,
        shuffle=False,
    )
    pv_test_loader = make_dlinear_windows(
        X_pv_test, y_pv_test,
        window=config.window,
        horizon=config.horizon,
        batch_size=64,
        shuffle=False,
    )

    # Ambil 1 batch untuk cek shape
    X_pv_batch, y_pv_batch = next(iter(pv_train_loader))

    print(f"      Dataset train samples: {len(pv_train_loader.dataset)}")
    print(f"      Dataset val   samples: {len(pv_val_loader.dataset)}")
    print(f"      Dataset test  samples: {len(pv_test_loader.dataset)}")
    print(f"      X_batch shape: {tuple(X_pv_batch.shape)}  ← [batch, window, features]")
    print(f"      y_batch shape: {tuple(y_pv_batch.shape)}  ← [batch, 1]")

    # ══════════════════════════════════════════════════════════════════
    # 7. Buat Sliding Windows — WT
    # ══════════════════════════════════════════════════════════════════
    print("\n  [7] Sliding windows — WT (window=30 hari, horizon=1)...")

    config_wt = DLinearConfig(
        window=30,
        horizon=1,
        n_features=X_wt_train.shape[1],
    )

    wt_train_loader = make_dlinear_windows(
        X_wt_train, y_wt_train,
        window=config_wt.window,
        horizon=config_wt.horizon,
        batch_size=64,
        shuffle=True,
    )
    wt_val_loader = make_dlinear_windows(
        X_wt_val, y_wt_val,
        window=config_wt.window,
        horizon=config_wt.horizon,
        batch_size=64,
        shuffle=False,
    )
    wt_test_loader = make_dlinear_windows(
        X_wt_test, y_wt_test,
        window=config_wt.window,
        horizon=config_wt.horizon,
        batch_size=64,
        shuffle=False,
    )

    # Ambil 1 batch untuk cek shape
    X_wt_batch, y_wt_batch = next(iter(wt_train_loader))

    print(f"      Dataset train samples: {len(wt_train_loader.dataset)}")
    print(f"      Dataset val   samples: {len(wt_val_loader.dataset)}")
    print(f"      Dataset test  samples: {len(wt_test_loader.dataset)}")
    print(f"      X_batch shape: {tuple(X_wt_batch.shape)}  ← [batch, window, features]")
    print(f"      y_batch shape: {tuple(y_wt_batch.shape)}  ← [batch, 1]")

    # ══════════════════════════════════════════════════════════════════
    # 8. Forward Pass 1 Batch — PV
    # ══════════════════════════════════════════════════════════════════
    print("\n  [8] Forward pass 1 batch — PV DLinear...")

    pv_model = DLinearModel(config)
    print(f"      Model parameter count: {sum(p.numel() for p in pv_model.parameters()):,}")

    pv_model.eval()
    with torch.no_grad():
        pv_pred = pv_model(X_pv_batch)

    print(f"      Input shape : {tuple(X_pv_batch.shape)}  ← [batch, window, features]")
    print(f"      Output shape: {tuple(pv_pred.shape)}  ← [batch, horizon]")
    print(f"      y_batch     : {tuple(y_pv_batch.shape)}  ← [batch, 1]")
    print(f"      Output values (first 5): {pv_pred[:5].flatten().tolist()}")

    # ── Validasi shape ──────────────────────────────────────────────
    assert X_pv_batch.shape[1] == config.window, \
        f"Expected window={config.window}, got {X_pv_batch.shape[1]}"
    assert X_pv_batch.shape[2] == config.n_features, \
        f"Expected n_features={config.n_features}, got {X_pv_batch.shape[2]}"
    assert pv_pred.shape == (X_pv_batch.shape[0], config.horizon), \
        f"Expected ({X_pv_batch.shape[0]}, {config.horizon}), got {pv_pred.shape}"
    assert y_pv_batch.shape == (X_pv_batch.shape[0], 1), \
        f"Expected ({X_pv_batch.shape[0]}, 1), got {y_pv_batch.shape}"
    print("      ✅ PV shape validation PASSED")

    # ══════════════════════════════════════════════════════════════════
    # 9. Forward Pass 1 Batch — WT
    # ══════════════════════════════════════════════════════════════════
    print("\n  [9] Forward pass 1 batch — WT DLinear...")

    wt_model = DLinearModel(config_wt)
    print(f"      Model parameter count: {sum(p.numel() for p in wt_model.parameters()):,}")

    wt_model.eval()
    with torch.no_grad():
        wt_pred = wt_model(X_wt_batch)

    print(f"      Input shape : {tuple(X_wt_batch.shape)}  ← [batch, window, features]")
    print(f"      Output shape: {tuple(wt_pred.shape)}  ← [batch, horizon]")
    print(f"      y_batch     : {tuple(y_wt_batch.shape)}  ← [batch, 1]")
    print(f"      Output values (first 5): {wt_pred[:5].flatten().tolist()}")

    # ── Validasi shape ──────────────────────────────────────────────
    assert X_wt_batch.shape[1] == config_wt.window, \
        f"Expected window={config_wt.window}, got {X_wt_batch.shape[1]}"
    assert X_wt_batch.shape[2] == config_wt.n_features, \
        f"Expected n_features={config_wt.n_features}, got {X_wt_batch.shape[2]}"
    assert wt_pred.shape == (X_wt_batch.shape[0], config_wt.horizon), \
        f"Expected ({X_wt_batch.shape[0]}, {config_wt.horizon}), got {wt_pred.shape}"
    assert y_wt_batch.shape == (X_wt_batch.shape[0], 1), \
        f"Expected ({X_wt_batch.shape[0]}, 1), got {y_wt_batch.shape}"
    print("      ✅ WT shape validation PASSED")

    # ══════════════════════════════════════════════════════════════════
    # 10. Ringkasan Akhir
    # ══════════════════════════════════════════════════════════════════
    print()
    print("=" * 70)
    print("  HASIL VALIDASI SHAPE DLINEAR")
    print("=" * 70)

    print(f"""
  ┌─────────────────────────────────────────────────────────────────────┐
  │  PV — Shapes                                                        │
  │    X_train: {str(X_pv_train.shape):>22s}           │
  │    X_val  : {str(X_pv_val.shape):>22s}           │
  │    X_test : {str(X_pv_test.shape):>22s}           │
  │    Window dataset: {len(pv_train_loader.dataset):>5d} samples                  │
  │    Forward pass  : {str(pv_pred.shape):>22s}                     │
  │                                                                     │
  │  WT — Shapes                                                        │
  │    X_train: {str(X_wt_train.shape):>22s}           │
  │    X_val  : {str(X_wt_val.shape):>22s}           │
  │    X_test : {str(X_wt_test.shape):>22s}           │
  │    Window dataset: {len(wt_train_loader.dataset):>5d} samples                  │
  │    Forward pass  : {str(wt_pred.shape):>22s}                     │
  │                                                                     │
  │  Target shape (y): [batch, 1]                                       │
  │  Target type     : np.float32 / torch.float32                       │
  └─────────────────────────────────────────────────────────────────────┘
    """)

    # ── Cek konsistensi ──────────────────────────────────────────────
    checks_ok = True

    if X_pv_train.shape[0] < config.window:
        print("  ❌ PV: X_train terlalu kecil untuk window size!")
        checks_ok = False

    if X_wt_train.shape[0] < config_wt.window:
        print("  ❌ WT: X_train terlalu kecil untuk window size!")
        checks_ok = False

    if pv_pred.shape[1] != config.horizon:
        print(f"  ❌ PV output horizon mismatch: expected {config.horizon}, got {pv_pred.shape[1]}")
        checks_ok = False

    if wt_pred.shape[1] != config_wt.horizon:
        print(f"  ❌ WT output horizon mismatch: expected {config_wt.horizon}, got {wt_pred.shape[1]}")
        checks_ok = False

    print()
    if checks_ok:
        print("  ✅ SEMUA CHECK SHAPE BERHASIL — DLinear skeleton siap untuk Tahap 4C")
    else:
        print("  ❌ ADA ERROR — Periksa log di atas")
        return 1

    print("""
  ⚠️  Catatan Penting:
    1. Belum ada training penuh — hanya skeleton + forward pass
    2. Belum ada artifacts yang ditulis
    3. Belum ada perubahan leaderboard/manifest
    4. StandardScaler belum diterapkan (akan di Tahap 4C)
    5. PV dan WT menggunakan konfigurasi DLinear terpisah

  File artifacts yang akan dibuat di Tahap 4C (rencana):
    ✅ supply_forecasting/artifacts/dlinear_metrics.json
    ✅ supply_forecasting/artifacts/dlinear_test_predictions.csv
    ✅ supply_forecasting/artifacts/model_artifacts/pv/dlinear.pt
    ✅ supply_forecasting/artifacts/model_artifacts/wt/dlinear.pt
    ✅ supply_forecasting/artifacts/model_artifacts/pv/dlinear_scaler.joblib
    ✅ supply_forecasting/artifacts/model_artifacts/wt/dlinear_scaler.joblib
    """)

    print("=" * 70)
    return 0


if __name__ == "__main__":
    sys.exit(main())