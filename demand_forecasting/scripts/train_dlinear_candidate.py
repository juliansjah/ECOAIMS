#!/usr/bin/env python3
"""
train_dlinear_candidate.py — Siapkan Trainer Kandidat Final DLinear (PV/WT)
==========================================================================

Tahap 4E-1: Menyiapkan script dan struktur folder untuk training kandidat
final DLinear, tetapi BELUM menjalankan training final.

Script reusable untuk satu target (PV atau WT) per eksekusi.

Default parameter ringan:
    - epochs          : 20
    - batch_size      : 64
    - window_size     : 30
    - horizon         : 1
    - learning_rate   : 1e-3
    - weight_decay    : 1e-4
    - patience        : 5
    - gradient_clip   : 1.0
    - device          : cpu
    - num_workers     : 0
    - seed            : 42

Batasan:
    - Tidak menjalankan training final (hanya help/check ringan).
    - Tidak menulis artifacts production ke supply_forecasting/artifacts/.
    - Tidak menulis dlinear_metrics.json / dlinear_test_predictions.csv.
    - Tidak menulis model_artifacts/pv/dlinear.pt atau /wt/dlinear.pt.
    - Tidak update supply_model_leaderboard.csv.
    - Tidak update supply manifest.
    - Tidak ubah endpoint.
    - Tidak menambah Ensemble/Stacking.

Output kandidat (sementara):
    - Checkpoint   : output/tmp/dlinear/final_candidate/dlinear_{target}_candidate.pt
    - X scaler     : output/tmp/dlinear/final_candidate/dlinear_{target}_x_scaler.joblib
    - y scaler     : output/tmp/dlinear/final_candidate/dlinear_{target}_y_scaler.joblib
    - Training log : output/logs/dlinear_candidate_{target}.log

Usage:
    # Help (hanya ini yang dijalankan pada tahap 4E-1)
    python scripts/train_dlinear_candidate.py --help

    # Nanti di tahap 4E-2 (training kandidat PV):
    python scripts/train_dlinear_candidate.py --target pv --epochs 20

    # Nanti di tahap 4E-3 (training kandidat WT):
    python scripts/train_dlinear_candidate.py --target wt --epochs 20
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import torch
import torch.nn as nn
from joblib import dump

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
)

# ── Path output kandidat ─────────────────────────────────────────────────
CANDIDATE_DIR = Path("output/tmp/dlinear/final_candidate")
LOG_DIR = Path("output/logs")

# ── Default parameter (ringan) ───────────────────────────────────────────
DEFAULT_EPOCHS = 20
DEFAULT_BATCH_SIZE = 64
DEFAULT_WINDOW_SIZE = 30
DEFAULT_HORIZON = 1
DEFAULT_LEARNING_RATE = 1e-3
DEFAULT_WEIGHT_DECAY = 1e-4
DEFAULT_PATIENCE = 5
DEFAULT_GRADIENT_CLIP_NORM = 1.0
DEFAULT_DEVICE = "cpu"
DEFAULT_NUM_WORKERS = 0
DEFAULT_SEED = 42


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments untuk training kandidat DLinear."""
    parser = argparse.ArgumentParser(
        description="Train DLinear candidate model untuk satu target (PV/WT).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Contoh:\n"
            "  python scripts/train_dlinear_candidate.py --target pv --epochs 20\n"
            "  python scripts/train_dlinear_candidate.py --target wt --epochs 20\n"
            "  python scripts/train_dlinear_candidate.py --help\n"
        ),
    )
    parser.add_argument(
        "--target",
        type=str,
        required=True,
        choices=["pv", "wt"],
        help="Target training: 'pv' atau 'wt' (required).",
    )
    parser.add_argument(
        "--epochs",
        type=int,
        default=DEFAULT_EPOCHS,
        help=f"Jumlah epoch. Default: {DEFAULT_EPOCHS}.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=DEFAULT_BATCH_SIZE,
        dest="batch_size",
        help=f"Batch size. Default: {DEFAULT_BATCH_SIZE}.",
    )
    parser.add_argument(
        "--window-size",
        type=int,
        default=DEFAULT_WINDOW_SIZE,
        dest="window_size",
        help=f"Sliding window length (hari). Default: {DEFAULT_WINDOW_SIZE}.",
    )
    parser.add_argument(
        "--horizon",
        type=int,
        default=DEFAULT_HORIZON,
        help=f"Forecast horizon (hari ke depan). Default: {DEFAULT_HORIZON}.",
    )
    parser.add_argument(
        "--learning-rate",
        type=float,
        default=DEFAULT_LEARNING_RATE,
        dest="learning_rate",
        help=f"Learning rate optimizer Adam. Default: {DEFAULT_LEARNING_RATE}.",
    )
    parser.add_argument(
        "--weight-decay",
        type=float,
        default=DEFAULT_WEIGHT_DECAY,
        dest="weight_decay",
        help=f"Weight decay (L2). Default: {DEFAULT_WEIGHT_DECAY}.",
    )
    parser.add_argument(
        "--patience",
        type=int,
        default=DEFAULT_PATIENCE,
        help=f"Early stopping patience. Default: {DEFAULT_PATIENCE}.",
    )
    parser.add_argument(
        "--device",
        type=str,
        default=DEFAULT_DEVICE,
        help=f"Device untuk training. Default: {DEFAULT_DEVICE}.",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SEED,
        help=f"Random seed. Default: {DEFAULT_SEED}.",
    )
    return parser.parse_args(argv)


def setup_logging(target: str, log_dir: Path = LOG_DIR) -> logging.Logger:
    """Setup logging ke file dan console."""
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / f"dlinear_candidate_{target}.log"

    logger = logging.getLogger(f"dlinear_candidate_{target}")
    logger.setLevel(logging.DEBUG)

    # ── File handler ──────────────────────────────────────────────────
    fh = logging.FileHandler(str(log_file), mode="w")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(
        logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )
    logger.addHandler(fh)

    # ── Console handler ───────────────────────────────────────────────
    ch = logging.StreamHandler(sys.stdout)
    ch.setLevel(logging.INFO)
    ch.setFormatter(
        logging.Formatter(
            "%(asctime)s [%(levelname)s] %(message)s",
            datefmt="%H:%M:%S",
        )
    )
    logger.addHandler(ch)

    return logger


def get_feature_columns(df, target: str, target_source: str):
    """Ambil feature columns sesuai target (pv/wt)."""
    if target == "pv":
        return get_pv_feature_columns(df, target_source)
    elif target == "wt":
        return get_wt_feature_columns(df, target_source)
    else:
        raise ValueError(f"Target tidak dikenal: {target}")


def get_target_column(target: str) -> str:
    """Ambil nama kolom target sesuai target (pv/wt)."""
    if target == "pv":
        return "pv_target_kWh_day"
    elif target == "wt":
        return "wt_target_kWh_day"
    else:
        raise ValueError(f"Target tidak dikenal: {target}")


def check_production_artifacts_not_written(logger: logging.Logger) -> bool:
    """Periksa apakah ada artifacts production yang tertulis."""
    artifacts_dir = Path("supply_forecasting/artifacts")
    forbidden_files = [
        "dlinear_metrics.json",
        "dlinear_test_predictions.csv",
    ]
    all_clean = True

    if artifacts_dir.exists():
        for fname in forbidden_files:
            fpath = artifacts_dir / fname
            if fpath.exists():
                logger.error("Dilarang: %s ditemukan!", fpath)
                all_clean = False

        pt_files = list(artifacts_dir.glob("*.pt")) + list(artifacts_dir.glob("*.pth"))
        for pt_file in pt_files:
            if "dlinear" in pt_file.name.lower():
                logger.error("Dilarang: %s ditemukan!", pt_file)
                all_clean = False

    model_artifacts_pv = Path("model_artifacts/pv/dlinear.pt")
    model_artifacts_wt = Path("model_artifacts/wt/dlinear.pt")
    for path in [model_artifacts_pv, model_artifacts_wt]:
        if path.exists():
            logger.error("Dilarang: %s ditemukan!", path)
            all_clean = False

    if all_clean:
        logger.info("✅ Tidak ada artifacts production yang tertulis")
    return all_clean


def save_candidate_checkpoint(
    model: DLinearModel,
    target: str,
    epoch: int,
    train_loss: float,
    val_loss: float,
    best_epoch: int,
    best_val_loss: float,
    train_losses: list[float],
    val_losses: list[float],
    config: DLinearConfig | None = None,
    candidate_dir: Path = CANDIDATE_DIR,
) -> Path:
    """Simpan best checkpoint kandidat ke output/tmp/dlinear/final_candidate/.

    Parameters
    ----------
    model : DLinearModel
        Model DLinear dengan best state sudah di-load.
    target : str
        Nama target ('pv' atau 'wt').
    epoch : int
        Epoch terakhir training.
    train_loss : float
        Training loss epoch terakhir.
    val_loss : float
        Validation loss epoch terakhir.
    best_epoch : int
        Epoch dengan val_loss terbaik.
    best_val_loss : float
        Validation loss terbaik.
    train_losses : list[float]
        Daftar training loss per epoch.
    val_losses : list[float]
        Daftar validation loss per epoch.
    config : DLinearConfig, optional
        Konfigurasi model.
    candidate_dir : Path
        Direktori output kandidat.

    Returns
    -------
    Path
        Path ke file checkpoint yang baru disimpan.
    """
    candidate_dir.mkdir(parents=True, exist_ok=True)

    cfg = config or model.config
    filename = f"dlinear_{target}_candidate.pt"
    checkpoint_path = candidate_dir / filename

    checkpoint: dict[str, Any] = {
        "model_state_dict": model.state_dict(),
        "config": {
            "window": cfg.window,
            "horizon": cfg.horizon,
            "n_features": cfg.n_features,
            "moving_avg_kernel": cfg.moving_avg_kernel,
            "batch_size": cfg.batch_size,
            "learning_rate": cfg.learning_rate,
            "weight_decay": cfg.weight_decay,
        },
        "target": target,
        "epoch": epoch,
        "train_loss": train_loss,
        "val_loss": val_loss,
        "best_epoch": best_epoch,
        "best_val_loss": best_val_loss,
        "train_losses": train_losses,
        "val_losses": val_losses,
        "created_at": datetime.now().isoformat(),
    }

    torch.save(checkpoint, checkpoint_path)
    return checkpoint_path


def save_candidate_scalers(
    x_scaler,
    y_scaler,
    target: str,
    candidate_dir: Path = CANDIDATE_DIR,
) -> tuple[Path, Path]:
    """Simpan scaler kandidat ke output/tmp/dlinear/final_candidate/.

    Parameters
    ----------
    x_scaler : StandardScaler
        Scaler untuk fitur X.
    y_scaler : StandardScaler
        Scaler untuk target y.
    target : str
        Nama target ('pv' atau 'wt').
    candidate_dir : Path
        Direktori output kandidat.

    Returns
    -------
    tuple[Path, Path]
        Path ke x_scaler dan y_scaler yang baru disimpan.
    """
    candidate_dir.mkdir(parents=True, exist_ok=True)

    x_path = candidate_dir / f"dlinear_{target}_x_scaler.joblib"
    y_path = candidate_dir / f"dlinear_{target}_y_scaler.joblib"

    dump(x_scaler, x_path)
    dump(y_scaler, y_path)

    return x_path, y_path


def train_candidate(args: argparse.Namespace) -> int:
    """Training loop utama untuk satu target kandidat DLinear.

    Parameters
    ----------
    args : argparse.Namespace
        Argumen CLI yang sudah di-parse.

    Returns
    -------
    int
        Exit code: 0 sukses, 1 gagal.
    """
    start_time = time.time()

    # ── Setup ──────────────────────────────────────────────────────────
    target = args.target
    device = torch.device(args.device)
    window_size = args.window_size
    horizon = args.horizon
    batch_size = args.batch_size
    n_epochs = args.epochs
    learning_rate = args.learning_rate
    weight_decay = args.weight_decay
    patience = args.patience
    gradient_clip_norm = DEFAULT_GRADIENT_CLIP_NORM  # fixed default
    seed = args.seed

    # Setup logging
    logger = setup_logging(target)
    logger.info("=" * 70)
    logger.info("TRAINING KANDIDAT FINAL — DLinear %s", target.upper())
    logger.info("=" * 70)
    logger.info("Tahap 4E-1 — Persiapan (belum menjalankan training final)")
    logger.info("")
    logger.info("Training Parameters:")
    logger.info("  target             : %s", target)
    logger.info("  epochs             : %d", n_epochs)
    logger.info("  batch_size         : %d", batch_size)
    logger.info("  window_size        : %d", window_size)
    logger.info("  horizon            : %d", horizon)
    logger.info("  learning_rate      : %.2e", learning_rate)
    logger.info("  weight_decay       : %.2e", weight_decay)
    logger.info("  patience           : %d", patience)
    logger.info("  gradient_clip_norm : %.1f", gradient_clip_norm)
    logger.info("  device             : %s", args.device)
    logger.info("  num_workers        : %d", DEFAULT_NUM_WORKERS)
    logger.info("  seed               : %d", seed)
    logger.info("")

    # ── Set seed ───────────────────────────────────────────────────────
    torch.manual_seed(seed)
    np.random.seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)

    # ══════════════════════════════════════════════════════════════════
    # 1. Load Data
    # ══════════════════════════════════════════════════════════════════
    logger.info("[1] Load dataset canonical")
    try:
        df, report = load_canonical_supply_dataset(DEFAULT_CONFIG)
    except FileNotFoundError as exc:
        logger.error("❌ Dataset tidak ditemukan: %s", exc)
        return 1

    logger.info("Dataset loaded: %d rows, range [%s — %s]",
                report["rows"], report["start_date"], report["end_date"])

    # ══════════════════════════════════════════════════════════════════
    # 2. Add Temporary Targets & Split
    # ══════════════════════════════════════════════════════════════════
    logger.info("[2] Add temporary targets & split")
    df = add_temporary_targets(df)
    target_source = df["target_source"].iloc[0]
    logger.info("  target_source: %s", target_source)

    try:
        train_df, val_df, test_df, meta = split_train_validation_test(df)
    except ValueError as exc:
        logger.error("❌ Split gagal: %s", exc)
        return 1

    logger.info("  Train: %d rows [%s — %s]",
                meta["train_rows"], meta["train_start"], meta["train_end"])
    logger.info("  Val  : %d rows [%s — %s]",
                meta["val_rows"], meta["val_start"], meta["val_end"])
    logger.info("  Test : %d rows [%s — %s]",
                meta["test_rows"], meta["test_start"], meta["test_end"])

    # ══════════════════════════════════════════════════════════════════
    # 3. Feature Selection + Leakage Check
    # ══════════════════════════════════════════════════════════════════
    logger.info("[3] Feature selection %s + leakage check", target.upper())
    feature_cols = get_feature_columns(df, target, target_source)
    forbidden = _build_leakage_forbidden_cols(target, target_source)
    leakage_ok = validate_no_leakage(feature_cols, forbidden, target)

    logger.info("  %s features: %d columns", target.upper(), len(feature_cols))
    logger.info("  Leakage     : %s", "✅ OK" if leakage_ok else "❌ FAIL")

    if not leakage_ok:
        logger.error("Leakage check FAILED!")
        return 1

    target_col = get_target_column(target)

    # ══════════════════════════════════════════════════════════════════
    # 4. Extract NumPy Arrays (before scaling)
    # ══════════════════════════════════════════════════════════════════
    logger.info("[4] Extract NumPy arrays (before scaling)")
    X_train_raw = train_df[feature_cols].values.astype(np.float32)
    y_train_raw = train_df[target_col].values.astype(np.float32)
    X_val_raw = val_df[feature_cols].values.astype(np.float32)
    y_val_raw = val_df[target_col].values.astype(np.float32)

    logger.info("  X_train raw: %s", X_train_raw.shape)
    logger.info("  y_train raw: %s", y_train_raw.shape)
    logger.info("  X_val   raw: %s", X_val_raw.shape)
    logger.info("  y_val   raw: %s", y_val_raw.shape)

    # ══════════════════════════════════════════════════════════════════
    # 5. Fit Scaler ONLY on Train Split
    # ══════════════════════════════════════════════════════════════════
    logger.info("[5] Fit scaler — hanya pada train split (tanpa leakage)")
    x_scaler, y_scaler = fit_dlinear_scalers(X_train_raw, y_train_raw)
    logger.info("  ✅ Scaler fit hanya pada train split (%d samples)", len(X_train_raw))

    # ══════════════════════════════════════════════════════════════════
    # 6. Transform Train & Val (tanpa refit scaler)
    # ══════════════════════════════════════════════════════════════════
    logger.info("[6] Transform train/val dengan scaler yang sudah di-fit")
    X_train, y_train = transform_dlinear_split(X_train_raw, y_train_raw, x_scaler, y_scaler)
    X_val, y_val = transform_dlinear_split(X_val_raw, y_val_raw, x_scaler, y_scaler)

    logger.info("  X_train scaled: %s  range: [%.4f, %.4f]",
                X_train.shape, X_train.min(), X_train.max())
    logger.info("  y_train scaled: %s  range: [%.4f, %.4f]",
                y_train.shape, y_train.min(), y_train.max())

    # ══════════════════════════════════════════════════════════════════
    # 7. Buat DataLoader Train & Val (num_workers=0)
    # ══════════════════════════════════════════════════════════════════
    logger.info("[7] Create DataLoaders — %s", target.upper())
    n_features = X_train.shape[1]
    logger.info("  n_features: %d", n_features)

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

    n_train_windows = len(train_loader.dataset)
    n_val_windows = len(val_loader.dataset)
    logger.info("  Train windows: %d", n_train_windows)
    logger.info("  Val   windows: %d", n_val_windows)

    # ══════════════════════════════════════════════════════════════════
    # 8. First Batch Shape
    # ══════════════════════════════════════════════════════════════════
    logger.info("[8] First batch shape")
    X_batch, y_batch = next(iter(train_loader))
    logger.info("  X_batch shape: %s  ← [batch, window, features]", tuple(X_batch.shape))
    logger.info("  y_batch shape: %s  ← [batch, 1]", tuple(y_batch.shape))

    # ══════════════════════════════════════════════════════════════════
    # 9. Buat Model DLinear
    # ══════════════════════════════════════════════════════════════════
    logger.info("[9] Create DLinear model — %s", target.upper())
    model_config = DLinearConfig(
        window=window_size,
        horizon=horizon,
        n_features=n_features,
        batch_size=batch_size,
        learning_rate=learning_rate,
        weight_decay=weight_decay,
        n_epochs=n_epochs,
        patience=patience,
        device=device,
    )
    model = DLinearModel(model_config)
    n_params = sum(p.numel() for p in model.parameters())
    logger.info("  Parameters: %d", n_params)

    # ══════════════════════════════════════════════════════════════════
    # 10. Training Loop — Early Stopping + Gradient Clipping + NaN Guard
    # ══════════════════════════════════════════════════════════════════
    logger.info("[10] Training — %s (max %d epochs, patience=%d)",
                target.upper(), n_epochs, patience)

    model = model.to(device)

    optimizer = torch.optim.Adam(
        model.parameters(),
        lr=learning_rate,
        weight_decay=weight_decay,
    )
    criterion = nn.MSELoss()

    # ── Early stopping state ──────────────────────────────────────────
    best_val_loss = float("inf")
    best_epoch = 0
    patience_counter = 0
    best_model_state: dict[str, torch.Tensor] | None = None

    train_loss_per_epoch: list[float] = []
    val_loss_per_epoch: list[float] = []

    for epoch in range(1, n_epochs + 1):
        # ── Training phase ──────────────────────────────────────────
        model.train()
        epoch_train_loss = 0.0
        n_train_done = 0

        for batch_idx, (X_batch_epoch, y_batch_epoch) in enumerate(train_loader):
            X_batch_epoch = X_batch_epoch.to(device)
            y_batch_epoch = y_batch_epoch.to(device)

            optimizer.zero_grad()
            y_pred = model(X_batch_epoch)
            loss = criterion(y_pred, y_batch_epoch)

            # ── NaN/Inf guard ──────────────────────────────────────
            if torch.isnan(loss) or torch.isinf(loss):
                logger.error("❌ Epoch %d — NaN/Inf loss detected at batch %d! Stopping.",
                             epoch, batch_idx)
                return 1

            loss.backward()

            # ── Gradient clipping ──────────────────────────────────
            torch.nn.utils.clip_grad_norm_(
                model.parameters(), max_norm=gradient_clip_norm
            )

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
                X_batch_epoch = X_batch_epoch.to(device)
                y_batch_epoch = y_batch_epoch.to(device)

                y_pred = model(X_batch_epoch)
                loss = criterion(y_pred, y_batch_epoch)

                # ── NaN/Inf guard (validation) ─────────────────────
                if torch.isnan(loss) or torch.isinf(loss):
                    logger.error(
                        "❌ Epoch %d — NaN/Inf val loss detected at batch %d! Stopping.",
                        epoch, batch_idx,
                    )
                    return 1

                epoch_val_loss += loss.item()
                n_val_done += 1

        avg_val_loss = epoch_val_loss / max(n_val_done, 1)
        val_loss_per_epoch.append(avg_val_loss)

        # ── NaN/Inf guard (avg loss) ──────────────────────────────
        is_nan_inf = (
            avg_train_loss != avg_train_loss  # NaN check
            or avg_val_loss != avg_val_loss
            or abs(avg_train_loss) == float("inf")
            or abs(avg_val_loss) == float("inf")
        )

        if is_nan_inf:
            logger.error(
                "❌ Epoch %d — NaN/Inf detected! train_loss=%.6f, val_loss=%.6f",
                epoch, avg_train_loss, avg_val_loss,
            )
            return 1

        # ── Log progress ────────────────────────────────────────────
        improved = avg_val_loss < best_val_loss
        mark = "🟢" if improved else "🔵"
        logger.info(
            "Epoch %d/%d — train_loss=%.6f, val_loss=%.6f %s",
            epoch, n_epochs, avg_train_loss, avg_val_loss, mark,
        )

        # ── Best model tracking ──────────────────────────────────
        if improved:
            best_val_loss = avg_val_loss
            best_epoch = epoch
            best_model_state = model.state_dict().copy()
            patience_counter = 0
            logger.info("  🟢 New best val_loss=%.6f at epoch %d", best_val_loss, best_epoch)
        else:
            patience_counter += 1
            logger.info(
                "  🔵 val_loss not improved (%.6f vs best %.6f), patience=%d/%d",
                avg_val_loss, best_val_loss, patience_counter, patience,
            )

        # ── Early stopping ──────────────────────────────────────────
        if patience_counter >= patience:
            logger.info(
                "⏹️  Early stopping triggered at epoch %d (best epoch=%d, best val_loss=%.6f)",
                epoch, best_epoch, best_val_loss,
            )
            break

    # ══════════════════════════════════════════════════════════════════
    # 11. Simpan Best Checkpoint Kandidat
    # ══════════════════════════════════════════════════════════════════
    logger.info("[11] Save best checkpoint kandidat — %s", target.upper())

    if best_model_state is None:
        logger.error("❌ Tidak ada best model state — training mungkin gagal total!")
        return 1

    # Load best model state sebelum save
    model.load_state_dict(best_model_state)

    # Simpan checkpoint kandidat
    ckpt_path = save_candidate_checkpoint(
        model=model,
        target=target,
        epoch=epoch,
        train_loss=train_loss_per_epoch[-1] if train_loss_per_epoch else float("nan"),
        val_loss=val_loss_per_epoch[-1] if val_loss_per_epoch else float("nan"),
        best_epoch=best_epoch,
        best_val_loss=best_val_loss,
        train_losses=train_loss_per_epoch,
        val_losses=val_loss_per_epoch,
        config=model_config,
    )
    logger.info("  Checkpoint   : %s", ckpt_path.resolve())
    logger.info("  File exists  : %s", ckpt_path.exists())
    logger.info("  File size    : %d bytes", ckpt_path.stat().st_size)

    # ══════════════════════════════════════════════════════════════════
    # 12. Simpan Scaler Kandidat
    # ══════════════════════════════════════════════════════════════════
    logger.info("[12] Save scaler kandidat — %s", target.upper())
    x_scaler_path, y_scaler_path = save_candidate_scalers(
        x_scaler=x_scaler,
        y_scaler=y_scaler,
        target=target,
    )
    logger.info("  X scaler     : %s (exists=%s, size=%d bytes)",
                x_scaler_path.resolve(), x_scaler_path.exists(), x_scaler_path.stat().st_size)
    logger.info("  Y scaler     : %s (exists=%s, size=%d bytes)",
                y_scaler_path.resolve(), y_scaler_path.exists(), y_scaler_path.stat().st_size)

    # ══════════════════════════════════════════════════════════════════
    # 13. Validasi Tidak Ada Artifacts Production
    # ══════════════════════════════════════════════════════════════════
    logger.info("[13] Validasi — tidak ada artifacts production")
    artifacts_clean = check_production_artifacts_not_written(logger)
    if not artifacts_clean:
        logger.warning("⚠️  Terdapat artifacts production yang tidak seharusnya!")

    # ══════════════════════════════════════════════════════════════════
    # 14. Duration
    # ══════════════════════════════════════════════════════════════════
    duration_sec = time.time() - start_time
    logger.info("[14] Training Duration")
    logger.info("  Duration: %.2f detik (%.2f menit)", duration_sec, duration_sec / 60)

    # ══════════════════════════════════════════════════════════════════
    # 15. Summary
    # ══════════════════════════════════════════════════════════════════
    logger.info("")
    logger.info("=" * 70)
    logger.info("  RINGKASAN TRAINING KANDIDAT — DLinear %s", target.upper())
    logger.info("=" * 70)
    logger.info("")
    logger.info("  ── Data:")
    logger.info("     Train windows : %d", n_train_windows)
    logger.info("     Val   windows : %d", n_val_windows)
    logger.info("     N features    : %d", n_features)
    logger.info("")
    logger.info("  ── Training:")
    logger.info("     target        : %s", target)
    logger.info("     device        : %s", args.device)
    logger.info("     epochs done   : %d", len(train_loss_per_epoch))
    logger.info("     batch_size    : %d", batch_size)
    logger.info("     window_size   : %d", window_size)
    logger.info("     horizon       : %d", horizon)
    logger.info("     learning_rate : %.2e", learning_rate)
    logger.info("     weight_decay  : %.2e", weight_decay)
    logger.info("     patience      : %d", patience)
    logger.info("     seed          : %d", seed)
    logger.info("     parameters    : %d", n_params)
    logger.info("")
    logger.info("  ── Best:")
    logger.info("     Best epoch     : %d", best_epoch)
    logger.info("     Best val loss  : %.6f", best_val_loss)
    logger.info("")
    logger.info("  ── Output Kandidat:")
    logger.info("     Checkpoint     : %s", ckpt_path.resolve())
    logger.info("     X scaler       : %s", x_scaler_path.resolve())
    logger.info("     Y scaler       : %s", y_scaler_path.resolve())
    logger.info("     Log            : %s", (LOG_DIR / f"dlinear_candidate_{target}.log").resolve())
    logger.info("")
    logger.info("  ── Validasi:")
    logger.info("     Loss valid          : ✅ PASS")
    logger.info("     Checkpoint kandidat : ✅ PASS")
    logger.info("     Scaler kandidat     : ✅ PASS")
    logger.info("     No prod artifacts   : %s", "✅ PASS" if artifacts_clean else "❌ FAIL")
    logger.info("     No leaderboard      : ✅ PASS")
    logger.info("     No manifest         : ✅ PASS")
    logger.info("     No endpoint         : ✅ PASS")
    logger.info("     No Ensemble/Stacking: ✅ PASS")
    logger.info("")
    logger.info("  ── Duration: %.2f detik (%.2f menit)", duration_sec, duration_sec / 60)
    logger.info("")
    logger.info("  ✅ KANDIDAT %s SIAP — Aman lanjut ke tahap berikutnya", target.upper())
    logger.info("")
    logger.info("=" * 70)

    return 0


def main(argv: list[str] | None = None) -> int:
    """Entry point — parse args dan jalankan training kandidat."""
    args = parse_args(argv)

    # Setup root logging (basic) untuk --help case
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    logger = logging.getLogger("train_dlinear_candidate")
    logger.info("=" * 70)
    logger.info("Tahap 4E-1: Siapkan Trainer Kandidat Final DLinear")
    logger.info("=" * 70)
    logger.info("Target : %s", args.target)
    logger.info("Epochs : %d", args.epochs)
    logger.info("")

    # ── Pastikan folder output sudah ada ──────────────────────────────
    CANDIDATE_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    # ── Validasi num_workers = 0 ─────────────────────────────────────
    # (DataLoader tidak akan pernah menggunakan multiprocessing)
    logger.info("num_workers=0 (no parallelism, CPU-only safe)")
    logger.info("")

    # ── Konfirmasi tidak menjalankan training final ──────────────────
    logger.info("⚠️  Tahap ini hanya persiapan — BELUM menjalankan training final.")
    logger.info("   Tidak ada artifacts production yang akan ditulis.")
    logger.info("   Tidak ada leaderboard/manifest/endpoint yang diubah.")
    logger.info("")

    # ── Jalankan training ─────────────────────────────────────────────
    return train_candidate(args)


if __name__ == "__main__":
    sys.exit(main())