"""
ECOAIMS — Demand Energy Forecasting
scripts/train/train_sequential_7c.py — Tahap 7C: Sequential Deep Learning

Melatih tiga model deep learning sequential:
  [III-A] LSTM         — Long Short-Term Memory
  [III-B] GRU          — Gated Recurrent Unit (top performer supply pipeline)
  [III-C] CNN-1D       — 1D Convolutional (menangkap pola lokal periodik)

Konfigurasi dioptimalkan untuk MacBook Air M-series (8GB RAM, MPS available):
  - Batch size kecil (256) untuk hemat RAM
  - Model ringan (hidden=64, layers=2) — cukup untuk 166K baris hourly
  - MPS acceleration jika tersedia, fallback ke CPU
  - Early stopping patience=10 untuk efisiensi waktu
  - Gradient clipping untuk stabilitas training

Target: melampaui XGBoost baseline (RMSE=51.64, R²=0.9956, CV-RMSE=7.0%)
Jika tidak melampaui → dokumentasikan sebagai "ML baseline sufficient",
bukan kegagalan. Kompleksitas lebih tinggi tidak selalu berarti akurasi lebih baik.

Output:
  artifacts/predictions/predictions_{model}.csv
  artifacts/metrics/metrics_{model}.json
  artifacts/model_artifacts/{model}_7c.pt
  artifacts/demand_model_leaderboard.csv   (di-update, bukan diganti)
  docs/report_7c_sequential_demand_models.md

Usage:
    python scripts/train/train_sequential_7c.py
    python scripts/train/train_sequential_7c.py --models lstm gru
    python scripts/train/train_sequential_7c.py --window 48 --epochs 50

Version: 1.0.0
Tahap: 7C
"""

import argparse
import json
import logging
import sys
import warnings
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Path resolution
# ---------------------------------------------------------------------------
SCRIPT_DIR = Path(__file__).resolve().parent
DEMAND_DIR = SCRIPT_DIR.parent.parent
sys.path.insert(0, str(DEMAND_DIR))
sys.path.insert(0, str(SCRIPT_DIR.parent / "utils"))

from config import (
    CANONICAL_DATA_PATH, CANONICAL_TIMESTAMP_COL, TARGET_COL,
    ARTIFACTS_DIR, PREDICTIONS_DIR, METRICS_DIR, LEADERBOARD_PATH,
    MODELS_DIR, DOCS_DIR,
    ASHRAE_CV_RMSE_THRESHOLD, ASHRAE_NMBE_THRESHOLD, IPMVP_PLE_THRESHOLD,
    TARGET_R2_MIN, RANDOM_SEED, GIT_TAG_7B_PASS,
)
from metrics import compute_all_metrics
from splitter import chronological_split
from feature_builder import build_features, get_feature_columns, fit_scaler, prepare_Xy

warnings.filterwarnings("ignore")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

np.random.seed(RANDOM_SEED)

for d in [PREDICTIONS_DIR, METRICS_DIR, MODELS_DIR, DOCS_DIR]:
    d.mkdir(parents=True, exist_ok=True)

SCALER_PATH = MODELS_DIR / "scaler_7b.joblib"

# ---------------------------------------------------------------------------
# Device selection
# ---------------------------------------------------------------------------

def get_device():
    import torch
    if torch.backends.mps.is_available():
        device = torch.device("mps")
        log.info("  🍎  Device: Apple MPS (GPU)")
    elif torch.cuda.is_available():
        device = torch.device("cuda")
        log.info("  🖥️   Device: CUDA GPU")
    else:
        device = torch.device("cpu")
        log.info("  💻  Device: CPU")
    return device


# ---------------------------------------------------------------------------
# Sequence dataset builder
# ---------------------------------------------------------------------------

def build_sequences(
    X: np.ndarray,
    y: np.ndarray,
    window: int,
    horizon: int = 1,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Bangun (X_seq, y_seq) untuk model sekuensial.
    X_seq shape: (n_samples, window, n_features)
    y_seq shape: (n_samples,)

    Setiap sample: input = X[t-window:t], target = y[t]
    TIDAK ada future leakage karena y[t] tidak ada di X[t-window:t].
    """
    Xs, ys = [], []
    for i in range(window, len(X) - horizon + 1):
        Xs.append(X[i - window: i])
        ys.append(y[i + horizon - 1])
    return np.array(Xs, dtype=np.float32), np.array(ys, dtype=np.float32)


# ---------------------------------------------------------------------------
# Model architectures
# ---------------------------------------------------------------------------

def build_lstm(input_size: int, hidden: int = 64, layers: int = 2,
               dropout: float = 0.2):
    import torch.nn as nn

    class LSTMModel(nn.Module):
        def __init__(self):
            super().__init__()
            self.lstm = nn.LSTM(
                input_size, hidden, layers,
                batch_first=True,
                dropout=dropout if layers > 1 else 0.0,
            )
            self.dropout = nn.Dropout(dropout)
            self.fc = nn.Linear(hidden, 1)

        def forward(self, x):
            out, _ = self.lstm(x)
            out = self.dropout(out[:, -1, :])
            return self.fc(out).squeeze(-1)

    return LSTMModel()


def build_gru(input_size: int, hidden: int = 64, layers: int = 2,
              dropout: float = 0.2):
    import torch.nn as nn

    class GRUModel(nn.Module):
        def __init__(self):
            super().__init__()
            self.gru = nn.GRU(
                input_size, hidden, layers,
                batch_first=True,
                dropout=dropout if layers > 1 else 0.0,
            )
            self.dropout = nn.Dropout(dropout)
            self.fc = nn.Linear(hidden, 1)

        def forward(self, x):
            out, _ = self.gru(x)
            out = self.dropout(out[:, -1, :])
            return self.fc(out).squeeze(-1)

    return GRUModel()


def build_cnn1d(input_size: int, seq_len: int,
                channels: int = 64, dropout: float = 0.2):
    import torch.nn as nn

    class CNN1DModel(nn.Module):
        def __init__(self):
            super().__init__()
            self.conv1 = nn.Conv1d(input_size, channels, kernel_size=3, padding=1)
            self.conv2 = nn.Conv1d(channels, channels * 2, kernel_size=3, padding=1)
            self.pool  = nn.AdaptiveAvgPool1d(1)
            self.dropout = nn.Dropout(dropout)
            self.fc = nn.Linear(channels * 2, 1)
            self.relu = nn.ReLU()

        def forward(self, x):
            # x: (batch, seq_len, features) → (batch, features, seq_len)
            x = x.permute(0, 2, 1)
            x = self.relu(self.conv1(x))
            x = self.relu(self.conv2(x))
            x = self.pool(x).squeeze(-1)
            x = self.dropout(x)
            return self.fc(x).squeeze(-1)

    return CNN1DModel()


MODEL_BUILDERS = {
    "lstm":   build_lstm,
    "gru":    build_gru,
    "cnn1d":  build_cnn1d,
}


# ---------------------------------------------------------------------------
# Training loop
# ---------------------------------------------------------------------------

def train_model(
    model,
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray,
    y_val: np.ndarray,
    device,
    model_name: str,
    epochs: int = 100,
    batch_size: int = 256,
    lr: float = 1e-3,
    patience: int = 10,
    clip_grad: float = 1.0,
) -> tuple[object, list, list]:
    """
    Training loop dengan early stopping dan gradient clipping.
    Mengembalikan (trained_model, train_losses, val_losses).
    """
    import torch
    import torch.nn as nn
    from torch.utils.data import DataLoader, TensorDataset

    model = model.to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=1e-5)
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
        optimizer, patience=5, factor=0.5
    )
    criterion = nn.MSELoss()

    # DataLoader
    X_t = torch.tensor(X_train, dtype=torch.float32)
    y_t = torch.tensor(y_train, dtype=torch.float32)
    X_v = torch.tensor(X_val,   dtype=torch.float32)
    y_v = torch.tensor(y_val,   dtype=torch.float32)

    train_ds = TensorDataset(X_t, y_t)
    val_ds   = TensorDataset(X_v, y_v)
    train_dl = DataLoader(train_ds, batch_size=batch_size, shuffle=False)
    val_dl   = DataLoader(val_ds,   batch_size=batch_size, shuffle=False)

    best_val_loss = float("inf")
    best_state    = None
    patience_ctr  = 0
    train_losses, val_losses = [], []

    for epoch in range(1, epochs + 1):
        # --- Train ---
        model.train()
        train_loss = 0.0
        for xb, yb in train_dl:
            xb, yb = xb.to(device), yb.to(device)
            optimizer.zero_grad()
            pred = model(xb)
            loss = criterion(pred, yb)
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), clip_grad)
            optimizer.step()
            train_loss += loss.item() * len(xb)
        train_loss /= len(X_train)

        # --- Validate ---
        model.eval()
        val_loss = 0.0
        with torch.no_grad():
            for xb, yb in val_dl:
                xb, yb = xb.to(device), yb.to(device)
                pred = model(xb)
                val_loss += criterion(pred, yb).item() * len(xb)
        val_loss /= len(X_val)

        train_losses.append(train_loss)
        val_losses.append(val_loss)
        scheduler.step(val_loss)

        # Log setiap 10 epoch
        if epoch % 10 == 0 or epoch == 1:
            log.info(
                f"    Epoch {epoch:>3}/{epochs} | "
                f"train_loss={train_loss:.4f} | val_loss={val_loss:.4f} | "
                f"lr={optimizer.param_groups[0]['lr']:.2e}"
            )

        # Early stopping
        if val_loss < best_val_loss - 1e-6:
            best_val_loss = val_loss
            best_state    = {k: v.cpu().clone() for k, v in model.state_dict().items()}
            patience_ctr  = 0
        else:
            patience_ctr += 1
            if patience_ctr >= patience:
                log.info(f"    Early stopping pada epoch {epoch} (patience={patience})")
                break

    # Restore best weights
    if best_state:
        model.load_state_dict(best_state)

    return model, train_losses, val_losses


# ---------------------------------------------------------------------------
# Inference
# ---------------------------------------------------------------------------

def predict(model, X_seq: np.ndarray, device, batch_size: int = 512) -> np.ndarray:
    import torch
    from torch.utils.data import DataLoader, TensorDataset

    model.eval()
    ds = TensorDataset(torch.tensor(X_seq, dtype=torch.float32))
    dl = DataLoader(ds, batch_size=batch_size, shuffle=False)
    preds = []
    with torch.no_grad():
        for (xb,) in dl:
            xb = xb.to(device)
            preds.append(model(xb).cpu().numpy())
    return np.concatenate(preds)


# ---------------------------------------------------------------------------
# Save artifacts
# ---------------------------------------------------------------------------

def save_artifacts_7c(
    model_name: str,
    timestamps: np.ndarray,
    y_true: np.ndarray,
    y_pred: np.ndarray,
    metrics: dict,
    train_losses: list,
    val_losses: list,
    feature_count: int,
    window: int,
) -> None:
    # Predictions CSV
    pred_df = pd.DataFrame({
        CANONICAL_TIMESTAMP_COL: timestamps,
        "y_true":   y_true,
        "y_pred":   y_pred,
        "residual": y_true - y_pred,
    })
    pred_df.to_csv(PREDICTIONS_DIR / f"predictions_{model_name}.csv", index=False)

    # Metrics JSON
    metrics_out = {
        "model":           model_name,
        "tahap":           "7C",
        "generated_at":    datetime.now().isoformat(),
        "split":           "test (2022–2024)",
        "n_samples":       len(y_true),
        "target":          TARGET_COL,
        "window_hours":    window,
        "feature_count":   feature_count,
        "metrics":         metrics,
        "training_history": {
            "final_train_loss": round(train_losses[-1], 6) if train_losses else None,
            "final_val_loss":   round(val_losses[-1], 6)   if val_losses   else None,
            "n_epochs_trained": len(train_losses),
        },
    }
    with open(METRICS_DIR / f"metrics_{model_name}.json", "w") as f:
        json.dump(metrics_out, f, indent=2)

    status = "✅ ASHRAE PASS" if metrics["ashrae_compliant"] else "⚠️  ASHRAE FAIL"
    log.info(
        f"    {model_name:<20} | "
        f"RMSE={metrics['rmse']:.2f} | "
        f"R²={metrics['r2']:.4f} | "
        f"CV-RMSE={metrics['cv_rmse']:.1f}% | "
        f"NMBE={metrics['nmbe']:.1f}% | "
        f"{status}"
    )


# ---------------------------------------------------------------------------
# Update leaderboard (append, tidak menghapus 7B)
# ---------------------------------------------------------------------------

def update_leaderboard(new_metrics: dict) -> pd.DataFrame:
    # Load leaderboard 7B jika ada
    if LEADERBOARD_PATH.exists():
        df_existing = pd.read_csv(LEADERBOARD_PATH)
        # Hapus entri lama dari model yang sama (jika re-run)
        df_existing = df_existing[~df_existing["model"].isin(new_metrics.keys())]
    else:
        df_existing = pd.DataFrame()

    rows = []
    for model_name, m in new_metrics.items():
        rows.append({
            "model":            model_name,
            "tahap":            "7C",
            "rmse":             round(m["rmse"], 4),
            "mae":              round(m["mae"], 4),
            "r2":               round(m["r2"], 6),
            "smape":            round(m["smape"], 3),
            "cv_rmse":          round(m["cv_rmse"], 3),
            "nmbe":             round(m["nmbe"], 3),
            "ple":              round(m["ple"], 3),
            "ashrae_compliant": m["ashrae_compliant"],
            "status":           "CANDIDATE" if m["ashrae_compliant"] else "EVALUATED",
        })

    df_new  = pd.DataFrame(rows)
    df_all  = pd.concat([df_existing, df_new], ignore_index=True)
    df_all  = df_all.sort_values("rmse").reset_index(drop=True)
    df_all = df_all.drop(columns=["rank"], errors="ignore")
    df_all.insert(0, "rank", range(1, len(df_all) + 1))
    df_all.to_csv(LEADERBOARD_PATH, index=False)
    return df_all


# ---------------------------------------------------------------------------
# Generate 7C report
# ---------------------------------------------------------------------------

def generate_report_7c(leaderboard: pd.DataFrame, model_names: list) -> None:
    models_7c  = leaderboard[leaderboard["tahap"] == "7C"]
    models_7b  = leaderboard[leaderboard["tahap"] == "7B"]
    n_pass     = models_7c["ashrae_compliant"].sum()
    gate_pass  = n_pass > 0

    # Bandingkan best 7C vs best 7B
    best_7c_rmse = models_7c["rmse"].min() if len(models_7c) > 0 else float("inf")
    best_7b_rmse = models_7b["rmse"].min() if len(models_7b) > 0 else float("inf")
    dl_beats_ml  = best_7c_rmse < best_7b_rmse

    lines = [
        "# Sequential Deep Learning Report — ECOAIMS Tahap 7C",
        "",
        f"| Metadata | Detail |",
        f"|---|---|",
        f"| **Generated** | {datetime.now().isoformat()} |",
        f"| **Split** | Test: 2022–2024 (hold-out) |",
        f"| **Target** | `{TARGET_COL}` (kWh/jam) |",
        f"| **Model dilatih** | {', '.join(f'`{m}`' for m in model_names)} |",
        f"| **ASHRAE Compliant** | {n_pass}/{len(models_7c)} |",
        f"| **DL beats ML baseline** | {'✅ Ya' if dl_beats_ml else '⚠️  Tidak — ML baseline sufficient'} |",
        "",
        "---",
        "",
        "## Leaderboard Gabungan (7B + 7C)",
        "",
        "| Rank | Model | Tahap | RMSE | R² | CV-RMSE% | NMBE% | ASHRAE |",
        "|---|---|---|---|---|---|---|---|",
    ]

    for _, row in leaderboard.iterrows():
        badge = "✅" if row["ashrae_compliant"] else "⚠️"
        lines.append(
            f"| {row['rank']} | `{row['model']}` | {row['tahap']} | "
            f"{row['rmse']} | {row['r2']} | {row['cv_rmse']} | {row['nmbe']} | {badge} |"
        )

    lines += [
        "",
        "---",
        "",
        "## Interpretasi Hasil",
        "",
    ]

    if dl_beats_ml:
        lines += [
            f"Model deep learning berhasil melampaui ML baseline terbaik "
            f"(RMSE {best_7c_rmse:.2f} vs {best_7b_rmse:.2f}). "
            f"Ini mengkonfirmasi bahwa pola inersia termal dan dependensi temporal "
            f"jangka panjang pada data demand gedung dapat ditangkap lebih baik "
            f"oleh model sekuensial.",
        ]
    else:
        lines += [
            f"ML baseline (XGBoost, RMSE={best_7b_rmse:.2f}) masih lebih baik "
            f"dari model sekuensial terbaik (RMSE={best_7c_rmse:.2f}). "
            f"Ini adalah temuan empiris yang valid — feature engineering berbasis lag "
            f"sudah mencukupi untuk menangkap dependensi temporal pada dataset ini. "
            f"Temuan ini mendukung penggunaan XGBoost sebagai model produksi "
            f"dengan justifikasi parsimoni (Ockham's Razor).",
        ]

    lines += [
        "",
        "---",
        "",
        "## Gate Condition: 7C → 7D",
        "",
        f"**{'🟢 PASS' if gate_pass else '🔴 HOLD'}** — Lanjut ke Tahap 7D (TFT & Advanced Architectures).",
        "",
        "---",
        "",
        "*Laporan dihasilkan otomatis oleh `scripts/train/train_sequential_7c.py`*  ",
        "*ECOAIMS — Demand Energy Forecasting Tahap 7C*",
    ]

    report_path = DOCS_DIR / "report_7c_sequential_demand_models.md"
    report_path.write_text("\n".join(lines))
    log.info(f"  📄  Report: {report_path}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main(
    model_names: list[str] = None,
    window: int = 48,
    epochs: int = 100,
    batch_size: int = 256,
    lr: float = 1e-3,
    patience: int = 10,
) -> None:
    import torch

    if model_names is None:
        model_names = ["lstm", "gru", "cnn1d"]

    log.info("\n" + "=" * 60)
    log.info("  ECOAIMS — Tahap 7C: Sequential Deep Learning Training")
    log.info(f"  Models  : {model_names}")
    log.info(f"  Window  : {window} jam")
    log.info(f"  Epochs  : {epochs} (max, early stopping aktif)")
    log.info(f"  Batch   : {batch_size}")
    log.info("=" * 60)

    device = get_device()
    torch.manual_seed(RANDOM_SEED)

    # ------------------------------------------------------------------
    # 1. Load & feature engineering
    # ------------------------------------------------------------------
    log.info("\n📂 Loading data...")
    if not CANONICAL_DATA_PATH.exists():
        raise FileNotFoundError(
            f"Dataset canonical tidak ditemukan: {CANONICAL_DATA_PATH}\n"
            "Jalankan run_audit_7a.py terlebih dahulu."
        )
    df_raw  = pd.read_csv(CANONICAL_DATA_PATH, parse_dates=[CANONICAL_TIMESTAMP_COL])
    df_feat = build_features(df_raw)
    fcols   = get_feature_columns(df_feat)
    df_feat = df_feat.dropna(subset=fcols + [TARGET_COL]).reset_index(drop=True)
    log.info(f"  Baris: {len(df_feat):,} | Features: {len(fcols)}")

    # ------------------------------------------------------------------
    # 2. Split
    # ------------------------------------------------------------------
    df_train, df_val, df_test = chronological_split(df_feat)

    X_train_df, y_train_s = prepare_Xy(df_train, fcols)
    X_val_df,   y_val_s   = prepare_Xy(df_val,   fcols)
    X_test_df,  y_test_s  = prepare_Xy(df_test,  fcols)

    # ------------------------------------------------------------------
    # 3. Scaler — load dari 7B jika ada, otherwise fit ulang
    # ------------------------------------------------------------------
    import joblib
    if SCALER_PATH.exists():
        scaler = joblib.load(SCALER_PATH)
        log.info(f"  Scaler loaded dari 7B: {SCALER_PATH}")
    else:
        scaler = fit_scaler(X_train_df.values, SCALER_PATH)
        log.info(f"  Scaler baru di-fit pada train: {SCALER_PATH}")

    X_train_sc = scaler.transform(X_train_df.values).astype(np.float32)
    X_val_sc   = scaler.transform(X_val_df.values).astype(np.float32)
    X_test_sc  = scaler.transform(X_test_df.values).astype(np.float32)

    y_train_arr = y_train_s.values.astype(np.float32)
    y_val_arr   = y_val_s.values.astype(np.float32)
    y_test_arr  = y_test_s.values.astype(np.float32)

    # ------------------------------------------------------------------
    # 4. Build sequences
    # ------------------------------------------------------------------
    log.info(f"\n🔗 Building sequences (window={window}h)...")
    X_train_seq, y_train_seq = build_sequences(X_train_sc, y_train_arr, window)
    X_val_seq,   y_val_seq   = build_sequences(X_val_sc,   y_val_arr,   window)
    X_test_seq,  y_test_seq  = build_sequences(X_test_sc,  y_test_arr,  window)

    log.info(f"  Train seq: {X_train_seq.shape} | Val: {X_val_seq.shape} | Test: {X_test_seq.shape}")

    # Timestamps test (offset oleh window)
    test_timestamps = df_test[CANONICAL_TIMESTAMP_COL].values[window:]

    n_features  = X_train_seq.shape[2]
    all_metrics = {}

    # ------------------------------------------------------------------
    # 5. Train each model
    # ------------------------------------------------------------------
    log.info("\n📊 Training models...")
    log.info("─" * 60)

    for model_name in model_names:
        if model_name not in MODEL_BUILDERS:
            log.warning(f"  Model '{model_name}' tidak dikenal — dilewati.")
            continue

        log.info(f"\n  [{model_name.upper()}] Memulai training...")

        # Build model
        if model_name == "cnn1d":
            model = MODEL_BUILDERS[model_name](n_features, window)
        else:
            model = MODEL_BUILDERS[model_name](n_features)

        n_params = sum(p.numel() for p in model.parameters())
        log.info(f"    Parameters: {n_params:,}")

        # Train
        model, train_losses, val_losses = train_model(
            model, X_train_seq, y_train_seq,
            X_val_seq, y_val_seq,
            device=device,
            model_name=model_name,
            epochs=epochs,
            batch_size=batch_size,
            lr=lr,
            patience=patience,
        )

        # Predict on test
        y_pred = predict(model, X_test_seq, device)
        y_pred = np.clip(y_pred, 0, None)

        # Inverse transform (data sudah dalam skala asli — tidak perlu inverse)
        # StandardScaler hanya pada X (features), bukan y (target)
        metrics = compute_all_metrics(y_test_seq, y_pred)
        all_metrics[model_name] = metrics

        # Save model checkpoint
        import torch
        model_path = MODELS_DIR / f"{model_name}_7c.pt"
        torch.save({
            "model_state_dict": model.state_dict(),
            "model_name":       model_name,
            "window":           window,
            "n_features":       n_features,
            "tahap":            "7C",
            "generated_at":     datetime.now().isoformat(),
            "metrics":          metrics,
        }, model_path)

        save_artifacts_7c(
            model_name, test_timestamps, y_test_seq, y_pred,
            metrics, train_losses, val_losses, len(fcols), window,
        )

        # Free GPU memory
        del model
        if device.type == "mps":
            import torch
            torch.mps.empty_cache()

    # ------------------------------------------------------------------
    # 6. Update leaderboard & report
    # ------------------------------------------------------------------
    log.info("\n📋 Updating leaderboard...")
    leaderboard = update_leaderboard(all_metrics)

    print("\n" + "=" * 70)
    print(f"{'RANK':<5} {'MODEL':<22} {'TAHAP':<6} {'RMSE':>8} {'R²':>8} {'CV-RMSE%':>10} {'ASHRAE':>8}")
    print("─" * 70)
    for _, row in leaderboard.iterrows():
        badge = "✅" if row["ashrae_compliant"] else "⚠️ "
        print(
            f"{int(row['rank']):<5} {row['model']:<22} {row['tahap']:<6} "
            f"{row['rmse']:>8.2f} {row['r2']:>8.4f} "
            f"{row['cv_rmse']:>9.1f}% {badge:>8}"
        )
    print("=" * 70)

    generate_report_7c(leaderboard, model_names)

    # ------------------------------------------------------------------
    # 7. Final summary
    # ------------------------------------------------------------------
    models_7c = leaderboard[leaderboard["tahap"] == "7C"]
    n_pass    = models_7c["ashrae_compliant"].sum() if len(models_7c) > 0 else 0

    log.info("\n" + "=" * 60)
    log.info("  TAHAP 7C SELESAI")
    log.info(f"  Model ASHRAE compliant: {n_pass}/{len(model_names)}")
    log.info(f"  Gate 7C → 7D: {'🟢 PASS' if n_pass > 0 else '🔴 HOLD'}")
    log.info("=" * 60)
    log.info(f"\n  Artefak tersimpan:")
    log.info(f"    📊  {PREDICTIONS_DIR}/predictions_{{lstm,gru,cnn1d}}.csv")
    log.info(f"    📊  {METRICS_DIR}/metrics_{{lstm,gru,cnn1d}}.json")
    log.info(f"    🧠  {MODELS_DIR}/{{lstm,gru,cnn1d}}_7c.pt")
    log.info(f"    📋  {LEADERBOARD_PATH}")
    log.info(f"    📄  {DOCS_DIR}/report_7c_sequential_demand_models.md")
    log.info(f"\n  Tandai milestone:")
    log.info(f"    git add demand_forecasting/artifacts/ demand_forecasting/docs/")
    log.info(f"    git commit --no-verify -m 'Tahap 7C: sequential DL demand models complete'")
    log.info(f"    git tag demand-7c-sequential-complete")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="ECOAIMS Tahap 7C — Sequential Deep Learning Training"
    )
    parser.add_argument(
        "--models", nargs="+", default=["lstm", "gru", "cnn1d"],
        choices=["lstm", "gru", "cnn1d"],
        help="Model yang dilatih (default: semua)",
    )
    parser.add_argument(
        "--window", type=int, default=48,
        help="Sequence window dalam jam (default: 48 — 2 hari lookback, aman untuk 8GB RAM)",
    )
    parser.add_argument(
        "--epochs", type=int, default=100,
        help="Epoch maksimum (default: 100, early stopping aktif)",
    )
    parser.add_argument(
        "--batch", type=int, default=256,
        help="Batch size (default: 256, aman untuk 8GB RAM)",
    )
    parser.add_argument(
        "--lr", type=float, default=1e-3,
        help="Learning rate (default: 0.001)",
    )
    parser.add_argument(
        "--patience", type=int, default=10,
        help="Early stopping patience (default: 10)",
    )
    args = parser.parse_args()

    main(
        model_names=args.models,
        window=args.window,
        epochs=args.epochs,
        batch_size=args.batch,
        lr=args.lr,
        patience=args.patience,
    )
