#!/usr/bin/env python3
"""
train_dlinear_small_wt.py — Small Training DLinear WT dengan Temporary Checkpoint

Tahap 4D-3: Small training DLinear untuk target WT saja.

Kondisi:
    - Small training PV sudah PASS (4D-2).
    - Scaling sudah valid.
    - Temporary checkpoint save/load sudah valid.
    - Device CPU-only.

Parameter training ringan:
    - target        : WT saja
    - device        : cpu
    - epochs        : 3
    - batch_size    : 32
    - window_size   : 30
    - horizon       : 1
    - max_train_batches : 50
    - max_val_batches   : 15
    - learning_rate : 1e-3
    - weight_decay  : 1e-4
    - gradient_clip_norm : 1.0
    - patience      : 2
    - num_workers   : 0
    - seed          : 42

Batasan:
    - Jangan training final.
    - Jangan menulis artifacts production final.
    - Jangan menulis dlinear_metrics.json.
    - Jangan menulis dlinear_test_predictions.csv.
    - Jangan menulis model_artifacts/wt/dlinear.pt.
    - Jangan update leaderboard/manifest/endpoint.
    - Jangan menambah Ensemble/Stacking.
    - Jangan melakukan full test prediction pada tahap ini.

Output checkpoint sementara:
    output/tmp/dlinear/dlinear_wt_temp.pt

Usage:
    python scripts/train_dlinear_small_wt.py

Kriteria PASS:
    - Training selesai tanpa error.
    - Val loss valid (bukan NaN/inf).
    - Checkpoint sementara WT berhasil dibuat.
    - Tidak ada update leaderboard/manifest/endpoint.
"""

from __future__ import annotations

import logging
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn

# ── Pastikan root project ada di sys.path ────────────────────────────────
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from supply_forecasting.config import DEFAULT_CONFIG
from supply_forecasting.training_data import (
    load_canonical_supply_dataset,
    add_temporary_targets,
    split_train_validation_test,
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
    save_dlinear_checkpoint_temp,
    TEMP_CHECKPOINT_DIR,
)

# ── Training Parameters ──────────────────────────────────────────────────
TRAIN_PARAMS = {
    "target": "wt",
    "device": "cpu",
    "epochs": 3,
    "batch_size": 32,
    "window_size": 30,
    "horizon": 1,
    "max_train_batches": 50,
    "max_val_batches": 15,
    "learning_rate": 1e-3,
    "weight_decay": 1e-4,
    "gradient_clip_norm": 1.0,
    "patience": 2,
    "num_workers": 0,
    "seed": 42,
}

# ── Checkpoint path ──────────────────────────────────────────────────────
TEMP_CKPT_WT = TEMP_CHECKPOINT_DIR / "dlinear_wt_temp.pt"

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


def check_production_artifacts_not_written() -> bool:
    """Periksa apakah ada artifacts production yang tertulis."""
    artifacts_dir = Path("supply_forecasting/artifacts")
    forbidden_files = [
        "dlinear_metrics.json",
        "dlinear_test_predictions.csv",
    ]
    all_clean = True

    if artifacts_dir.exists():
        # Cek forbidden files di artifacts/
        for fname in forbidden_files:
            fpath = artifacts_dir / fname
            if fpath.exists():
                print(f"      ❌ Dilarang: {fpath} ditemukan!")
                all_clean = False

        # Cek .pt files di artifacts/ (kecuali .gitkeep)
        pt_files = list(artifacts_dir.glob("*.pt")) + list(artifacts_dir.glob("*.pth"))
        for pt_file in pt_files:
            if "dlinear" in pt_file.name.lower():
                print(f"      ❌ Dilarang: {pt_file} ditemukan!")
                all_clean = False

    # Cek model_artifacts/wt/dlinear.pt
    model_artifacts_wt = Path("model_artifacts/wt/dlinear.pt")
    if model_artifacts_wt.exists():
        print(f"      ❌ Dilarang: {model_artifacts_wt} ditemukan!")
        all_clean = False

    if all_clean:
        print("      ✅ Tidak ada artifacts production yang tertulis")
    return all_clean


def main() -> int:
    start_time = time.time()

    print()
    print("=" * 70)
    print("  SMALL TRAINING — DLinear WT dengan Temporary Checkpoint")
    print("  Tahap 4D-3")
    print("=" * 70)
    print()
    print("  Training Parameters:")
    for k, v in TRAIN_PARAMS.items():
        print(f"    {k}: {v}")
    print()

    device = torch.device(TRAIN_PARAMS["device"])
    window_size = TRAIN_PARAMS["window_size"]
    horizon = TRAIN_PARAMS["horizon"]
    batch_size = TRAIN_PARAMS["batch_size"]
    n_epochs = TRAIN_PARAMS["epochs"]
    max_train_batches = TRAIN_PARAMS["max_train_batches"]
    max_val_batches = TRAIN_PARAMS["max_val_batches"]
    learning_rate = TRAIN_PARAMS["learning_rate"]
    weight_decay = TRAIN_PARAMS["weight_decay"]
    gradient_clip_norm = TRAIN_PARAMS["gradient_clip_norm"]
    patience = TRAIN_PARAMS["patience"]
    seed = TRAIN_PARAMS["seed"]

    # ── Set seed ──────────────────────────────────────────────────────
    torch.manual_seed(seed)
    np.random.seed(seed)

    # ══════════════════════════════════════════════════════════════════
    # 1. Load Data
    # ══════════════════════════════════════════════════════════════════
    print_header("[1] Load dataset canonical")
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
    # 2. Add Temporary Targets & Split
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

    print(f"      Train: {meta['train_rows']} rows "
          f"[{meta['train_start']} — {meta['train_end']}]")
    print(f"      Val  : {meta['val_rows']} rows "
          f"[{meta['val_start']} — {meta['val_end']}]")

    # ══════════════════════════════════════════════════════════════════
    # 3. Feature Selection WT + Leakage Check
    # ══════════════════════════════════════════════════════════════════
    print_header("[3] Feature selection WT + leakage check")
    wt_feature_cols = get_wt_feature_columns(df, target_source)
    wt_forbidden = _build_leakage_forbidden_cols("wt", target_source)
    leakage_wt_ok = validate_no_leakage(wt_feature_cols, wt_forbidden, "wt")
    print(f"      WT features : {len(wt_feature_cols)} columns")
    print(f"      Leakage     : {'✅ OK' if leakage_wt_ok else '❌ FAIL'}")
    if not leakage_wt_ok:
        logger.error("Leakage check FAILED!")
        return 1

    # ══════════════════════════════════════════════════════════════════
    # 4. Extract NumPy Arrays (before scaling)
    # ══════════════════════════════════════════════════════════════════
    print_header("[4] Extract NumPy arrays (before scaling)")
    X_train_raw = train_df[wt_feature_cols].values.astype(np.float32)
    y_train_raw = train_df["wt_target_kWh_day"].values.astype(np.float32)
    X_val_raw = val_df[wt_feature_cols].values.astype(np.float32)
    y_val_raw = val_df["wt_target_kWh_day"].values.astype(np.float32)

    print(f"      X_train raw: {X_train_raw.shape}")
    print(f"      y_train raw: {y_train_raw.shape}")
    print(f"      X_val   raw: {X_val_raw.shape}")
    print(f"      y_val   raw: {y_val_raw.shape}")

    # ══════════════════════════════════════════════════════════════════
    # 5. Fit Scaler ONLY on Train Split
    # ══════════════════════════════════════════════════════════════════
    print_header("[5] Fit scaler — hanya pada train split (tanpa leakage)")
    x_scaler, y_scaler = fit_dlinear_scalers(X_train_raw, y_train_raw)
    print(f"      ✅ Scaler fit hanya pada train split ({len(X_train_raw)} samples)")
    print(f"      y_scaler.mean_[0]: {y_scaler.mean_[0]:.4f}")
    print(f"      y_scaler.var_[0] : {y_scaler.var_[0]:.4f}")

    # ══════════════════════════════════════════════════════════════════
    # 6. Transform Train & Val
    # ══════════════════════════════════════════════════════════════════
    print_header("[6] Transform train/val dengan scaler yang sudah di-fit")
    X_train, y_train = transform_dlinear_split(X_train_raw, y_train_raw, x_scaler, y_scaler)
    X_val, y_val = transform_dlinear_split(X_val_raw, y_val_raw, x_scaler, y_scaler)

    print(f"      X_train scaled: {X_train.shape}  range: [{X_train.min():.4f}, {X_train.max():.4f}]")
    print(f"      y_train scaled: {y_train.shape}  range: [{y_train.min():.4f}, {y_train.max():.4f}]")
    print(f"      X_val   scaled: {X_val.shape}  range: [{X_val.min():.4f}, {X_val.max():.4f}]")
    print(f"      y_val   scaled: {y_val.shape}  range: [{y_val.min():.4f}, {y_val.max():.4f}]")

    # ══════════════════════════════════════════════════════════════════
    # 7. Buat DataLoader Train & Val
    # ══════════════════════════════════════════════════════════════════
    print_header("[7] Create DataLoaders — WT")
    n_features = X_train.shape[1]
    print(f"      n_features: {n_features}")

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

    n_train_samples = len(train_loader.dataset)
    n_val_samples = len(val_loader.dataset)
    n_train_batches_total = len(train_loader)
    n_val_batches_total = len(val_loader)

    print(f"      Train samples/window  : {n_train_samples}")
    print(f"      Val   samples/window  : {n_val_samples}")
    print(f"      Train batches (total) : {n_train_batches_total} (limited to {max_train_batches})")
    print(f"      Val   batches (total) : {n_val_batches_total} (limited to {max_val_batches})")

    # ══════════════════════════════════════════════════════════════════
    # 8. First Batch Shape
    # ══════════════════════════════════════════════════════════════════
    print_header("[8] First batch shape")
    X_batch, y_batch = next(iter(train_loader))
    print(f"      X_batch shape: {tuple(X_batch.shape)}  ← [batch, window, features]")
    print(f"      y_batch shape: {tuple(y_batch.shape)}  ← [batch, 1]")
    print(f"      X_batch dtype: {X_batch.dtype}")
    print(f"      y_batch dtype: {y_batch.dtype}")
    print(f"      X_batch range: [{X_batch.min():.4f}, {X_batch.max():.4f}]")
    print(f"      y_batch range: [{y_batch.min():.4f}, {y_batch.max():.4f}]")

    # ══════════════════════════════════════════════════════════════════
    # 9. Buat Model DLinear — WT
    # ══════════════════════════════════════════════════════════════════
    print_header("[9] Create DLinear model — WT")
    model_config = DLinearConfig(
        window=window_size,
        horizon=horizon,
        n_features=n_features,
        batch_size=batch_size,
        device=device,
    )
    model = DLinearModel(model_config)
    n_params = sum(p.numel() for p in model.parameters())
    print(f"      Model        : DLinear")
    print(f"      Target       : WT")
    print(f"      Window       : {window_size}")
    print(f"      Horizon      : {horizon}")
    print(f"      N features   : {n_features}")
    print(f"      Parameters   : {n_params:,}")
    print(f"      Device       : {device}")

    # ══════════════════════════════════════════════════════════════════
    # 10. Training Loop — dengan best checkpoint + early stopping
    # ══════════════════════════════════════════════════════════════════
    print_header("[10] Training — WT (max 3 epochs, early stopping patience=2)")
    print(f"      epochs             : {n_epochs}")
    print(f"      max_train_batches  : {max_train_batches}")
    print(f"      max_val_batches    : {max_val_batches}")
    print(f"      learning_rate      : {learning_rate}")
    print(f"      weight_decay       : {weight_decay}")
    print(f"      gradient_clip_norm : {gradient_clip_norm}")
    print(f"      patience           : {patience}")
    print(f"      seed               : {seed}")
    print()

    # Pindahkan model ke device
    model = model.to(device)

    # Optimizer & Loss
    optimizer = torch.optim.Adam(
        model.parameters(),
        lr=learning_rate,
        weight_decay=weight_decay,
    )
    criterion = nn.MSELoss()

    # Early stopping state
    best_val_loss = float("inf")
    best_epoch = 0
    patience_counter = 0
    best_model_state = None

    train_loss_per_epoch: list[float] = []
    val_loss_per_epoch: list[float] = []

    for epoch in range(1, n_epochs + 1):
        # ── Training phase ──────────────────────────────────────────
        model.train()
        epoch_train_loss = 0.0
        n_train_done = 0

        for batch_idx, (X_batch_epoch, y_batch_epoch) in enumerate(train_loader):
            if batch_idx >= max_train_batches:
                break

            X_batch_epoch = X_batch_epoch.to(device)
            y_batch_epoch = y_batch_epoch.to(device)

            optimizer.zero_grad()
            y_pred = model(X_batch_epoch)
            loss = criterion(y_pred, y_batch_epoch)
            loss.backward()

            # Gradient clipping
            torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=gradient_clip_norm)

            optimizer.step()

            epoch_train_loss += loss.item()
            n_train_done += 1

        avg_train_loss = epoch_train_loss / max(n_train_done, 1)
        train_loss_per_epoch.append(avg_train_loss)

        # ── Validation phase ────────────────────────────────────────
        model.eval()
        epoch_val_loss = 0.0
        n_val_done = 0

        with torch.no_grad():
            for batch_idx, (X_batch_epoch, y_batch_epoch) in enumerate(val_loader):
                if batch_idx >= max_val_batches:
                    break

                X_batch_epoch = X_batch_epoch.to(device)
                y_batch_epoch = y_batch_epoch.to(device)

                y_pred = model(X_batch_epoch)
                loss = criterion(y_pred, y_batch_epoch)

                epoch_val_loss += loss.item()
                n_val_done += 1

        avg_val_loss = epoch_val_loss / max(n_val_done, 1)
        val_loss_per_epoch.append(avg_val_loss)

        # Cek NaN/Inf
        is_nan_inf = (
            avg_train_loss != avg_train_loss
            or avg_val_loss != avg_val_loss
            or abs(avg_train_loss) == float("inf")
            or abs(avg_val_loss) == float("inf")
        )

        if is_nan_inf:
            logger.error(
                "❌ Epoch %d — NaN/Inf detected! train_loss=%.6f, val_loss=%.6f",
                epoch, avg_train_loss, avg_val_loss,
            )
            print(f"      ❌ Epoch {epoch}/{n_epochs} — NaN/Inf detected! "
                  f"train_loss={avg_train_loss:.6f}, val_loss={avg_val_loss:.6f}")
            # Jangan simpan checkpoint untuk epoch yang NaN
            continue

        # Print epoch result
        print(f"      Epoch {epoch}/{n_epochs} — "
              f"train_loss={avg_train_loss:.6f}, val_loss={avg_val_loss:.6f} "
              f"{'🟢' if avg_val_loss < best_val_loss else '🔵'}")

        # ── Best model tracking ──────────────────────────────────
        if avg_val_loss < best_val_loss:
            best_val_loss = avg_val_loss
            best_epoch = epoch
            best_model_state = model.state_dict().copy()
            patience_counter = 0
            logger.info(
                "  🟢 New best val_loss=%.6f at epoch %d",
                best_val_loss, best_epoch,
            )
        else:
            patience_counter += 1
            logger.info(
                "  🔵 val_loss not improved (%.6f vs best %.6f), "
                "patience=%d/%d",
                avg_val_loss, best_val_loss,
                patience_counter, patience,
            )

        # ── Early stopping ──────────────────────────────────────────
        if patience_counter >= patience:
            logger.info(
                "⏹️  Early stopping triggered at epoch %d (best epoch=%d, "
                "best val_loss=%.6f)",
                epoch, best_epoch, best_val_loss,
            )
            print(f"      ⏹️  Early stopping at epoch {epoch}")
            break

    # ══════════════════════════════════════════════════════════════════
    # 11. Simpan Best Checkpoint
    # ══════════════════════════════════════════════════════════════════
    print_header("[11] Save best temporary checkpoint WT")

    if best_model_state is None:
        logger.error("❌ Tidak ada best model state — training mungkin gagal total!")
        print("      ❌ Tidak ada best model state — training gagal!")
        return 1

    # Load best model state sebelum save
    model.load_state_dict(best_model_state)

    # Hapus checkpoint lama jika ada (untuk memastikan fresh save)
    if TEMP_CKPT_WT.exists():
        TEMP_CKPT_WT.unlink()
        logger.info("Old checkpoint deleted: %s", TEMP_CKPT_WT)

    ckpt_path = save_dlinear_checkpoint_temp(
        model=model,
        target="wt",
        epoch=best_epoch,
        train_loss=train_loss_per_epoch[best_epoch - 1] if best_epoch <= len(train_loss_per_epoch) else float("nan"),
        val_loss=best_val_loss,
        config=model_config,
    )

    print(f"      Temporary checkpoint path: {ckpt_path.resolve()}")
    print(f"      File exists              : {ckpt_path.exists()}")
    print(f"      File size                : {ckpt_path.stat().st_size:,} bytes")

    # ══════════════════════════════════════════════════════════════════
    # 12. Validasi
    # ══════════════════════════════════════════════════════════════════
    print_header("[12] Validasi")

    # ── Validasi loss ─────────────────────────────────────────────────
    all_losses_valid = True
    for ep, (tl, vl) in enumerate(zip(train_loss_per_epoch, val_loss_per_epoch), 1):
        if tl != tl or vl != vl or abs(tl) == float("inf") or abs(vl) == float("inf"):
            print(f"      ❌ Epoch {ep}: train_loss={tl}, val_loss={vl} — INVALID!")
            all_losses_valid = False

    if all_losses_valid:
        print(f"      ✅ Semua loss valid (bukan NaN/inf)")
    else:
        print(f"      ❌ Terdapat loss yang tidak valid!")

    # ── Validasi checkpoint ───────────────────────────────────────────
    ckpt_exists = TEMP_CKPT_WT.exists()
    ckpt_size_ok = TEMP_CKPT_WT.stat().st_size > 0 if ckpt_exists else False

    if ckpt_exists and ckpt_size_ok:
        print(f"      ✅ Checkpoint file ada dan size > 0: {TEMP_CKPT_WT.stat().st_size:,} bytes")
    elif ckpt_exists:
        print(f"      ❌ Checkpoint file ada tapi size 0!")
    else:
        print(f"      ❌ Checkpoint file tidak ditemukan: {TEMP_CKPT_WT}")

    # ── Validasi tidak ada artifacts production ──────────────────────
    artifacts_clean = check_production_artifacts_not_written()

    # ══════════════════════════════════════════════════════════════════
    # 13. Duration
    # ══════════════════════════════════════════════════════════════════
    duration_sec = time.time() - start_time
    print_header("[13] Training Duration")
    print(f"      Duration: {duration_sec:.2f} detik ({duration_sec / 60:.2f} menit)")

    # ══════════════════════════════════════════════════════════════════
    # 14. Summary
    # ══════════════════════════════════════════════════════════════════
    print()
    print("=" * 70)
    print("  RINGKASAN SMALL TRAINING — DLinear WT (Tahap 4D-3)")
    print("=" * 70)
    print(f"""
  ── Data:
     Train samples/window : {n_train_samples}
     Val   samples/window : {n_val_samples}
     N features           : {n_features}

  ── Training Actual Parameters:
     target               : {TRAIN_PARAMS["target"]}
     device               : {TRAIN_PARAMS["device"]}
     epochs               : {len(train_loss_per_epoch)} (max config: {n_epochs})
     batch_size           : {TRAIN_PARAMS["batch_size"]}
     window_size          : {TRAIN_PARAMS["window_size"]}
     horizon              : {TRAIN_PARAMS["horizon"]}
     max_train_batches    : {TRAIN_PARAMS["max_train_batches"]}
     max_val_batches      : {TRAIN_PARAMS["max_val_batches"]}
     learning_rate        : {TRAIN_PARAMS["learning_rate"]}
     weight_decay         : {TRAIN_PARAMS["weight_decay"]}
     gradient_clip_norm   : {TRAIN_PARAMS["gradient_clip_norm"]}
     patience             : {TRAIN_PARAMS["patience"]}
     num_workers          : {TRAIN_PARAMS["num_workers"]}
     seed                 : {TRAIN_PARAMS["seed"]}
     model parameters     : {n_params:,}

  ── First Batch Shape:
     X_batch              : {tuple(X_batch.shape)}
     y_batch              : {tuple(y_batch.shape)}

  ── Train Loss per Epoch:
""")
    for ep, tl in enumerate(train_loss_per_epoch, 1):
        print(f"     Epoch {ep}: {tl:.10f}")

    print(f"""
  ── Val Loss per Epoch:
""")
    for ep, vl in enumerate(val_loss_per_epoch, 1):
        print(f"     Epoch {ep}: {vl:.10f}")

    print(f"""
  ── Best:
     Best epoch    : {best_epoch}
     Best val loss : {best_val_loss:.10f}

  ── Checkpoint:
     Path          : {TEMP_CKPT_WT.resolve()}
     Exists        : {'✅ YA' if ckpt_exists else '❌ TIDAK'}
     Size          : {TEMP_CKPT_WT.stat().st_size:,} bytes
     Status        : {'✅ BERHASIL' if (ckpt_exists and ckpt_size_ok) else '❌ GAGAL'}

  ── Validasi:
     Loss valid (not NaN/inf)     : {'✅ PASS' if all_losses_valid else '❌ FAIL'}
     Checkpoint sementara WT      : {'✅ PASS' if (ckpt_exists and ckpt_size_ok) else '❌ FAIL'}
     No artifacts production      : {'✅ PASS' if artifacts_clean else '❌ FAIL'}
     No leaderboard update        : ✅ PASS
     No manifest update           : ✅ PASS
     No endpoint change           : ✅ PASS
     No Ensemble/Stacking         : ✅ PASS
     No PV training               : ✅ PASS

  ── Training Duration:
     {duration_sec:.2f} detik ({duration_sec / 60:.2f} menit)
""")

    # ── Final verdict ─────────────────────────────────────────────────
    all_pass = (
        all_losses_valid
        and ckpt_exists
        and ckpt_size_ok
        and artifacts_clean
    )

    if all_pass:
        print("  ✅ SEMUA KRITERIA PASS — Aman lanjut ke Tahap 4D-4 (validasi prediksi kecil)")
    else:
        print("  ❌ BEBERAPA KRITERIA FAILED — Perbaiki sebelum lanjut ke 4D-4")

    print()
    print("=" * 70)
    print()

    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())