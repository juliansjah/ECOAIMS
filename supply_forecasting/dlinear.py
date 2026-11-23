"""
DLinear Model untuk Forecasting Supply (PV & WT)
==================================================

Referensi:
    Zeng, A., Chen, M., Zhang, L., & Xu, Q. (2023).
    "Are Transformers Effective for Time Series Forecasting?"
    Proceedings of the AAAI Conference on Artificial Intelligence, 37(9), 11121-11128.
    https://doi.org/10.1609/aaai.v37i9.26317

Arsitektur DLinear (ringkasan):
    - Decompose input menjadi trend (moving average) + seasonal (residual)
    - Masing-masing komponen dilewatkan ke linear layer terpisah
    - Output dijumlahkan untuk prediksi akhir

Desain untuk dua target terpisah:
    - PV: model DLinear dengan fitur PV
    - WT: model DLinear dengan fitur WT

Asumsi default awal:
    - input window : 30 hari
    - horizon      : 1 hari (next-step forecast)
    - device       : CPU
    - loss         : MSELoss
    - optimizer    : Adam
    - early stopping disiapkan (belum dijalankan penuh)

Shape tensor:
    - input  : [batch, window, features]   (batch_size, 30, n_features)
    - output : [batch, 1]                  (prediksi satu hari ke depan)
    - target : [batch, 1]                  (nilai aktual untuk loss)

Cara pakai (hanya skeleton — belum training penuh):
    from supply_forecasting.dlinear import DLinearModel, make_dlinear_windows
    windows = make_dlinear_windows(X, y, window_size=30)
    model = DLinearModel(window=30, n_features=35)
    out = model(windows[0][0].unsqueeze(0))  # forward 1 batch
    print(out.shape)  # torch.Size([1, 1])
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import torch
import torch.nn as nn
from sklearn.preprocessing import StandardScaler

logger = logging.getLogger(__name__)

# ── Default hyperparameters ──────────────────────────────────────────────
WINDOW_SIZE: int = 30
HORIZON: int = 1
LEARNING_RATE: float = 1e-3
N_EPOCHS: int = 200
BATCH_SIZE: int = 64
PATIENCE: int = 15            # early stopping patience (disiapkan)
WEIGHT_DECAY: float = 1e-4
MOVING_AVG_KERNEL: int = 7   # kernel size untuk decomposisi trend

# ── Temporary checkpoint directory ───────────────────────────────────────
TEMP_CHECKPOINT_DIR = Path("output/tmp/dlinear")


# ══════════════════════════════════════════════════════════════════════
# 1. DLinear Config
# ══════════════════════════════════════════════════════════════════════
@dataclass
class DLinearConfig:
    """Konfigurasi hyperparameter DLinear.

    Attributes
    ----------
    window : int
        Panjang sliding window (hari). Default 30.
    horizon : int
        Forecast horizon (hari ke depan). Default 1.
    n_features : int
        Jumlah fitur input per timestep.
    hidden_dim : int
        Dimensi hidden layer (opsional, tidak digunakan di DLinear murni).
    moving_avg_kernel : int
        Kernel size untuk moving average decomposisi trend. Default 7.
    learning_rate : float
        Learning rate optimizer Adam. Default 1e-3.
    batch_size : int
        Batch size untuk training. Default 64.
    n_epochs : int
        Maksimum epochs. Default 200.
    patience : int
        Patience early stopping. Default 15.
    weight_decay : float
        Weight decay (L2 regularization). Default 1e-4.
    device : torch.device
        Device untuk training/inference. Default CPU.
    """
    window: int = WINDOW_SIZE
    horizon: int = HORIZON
    n_features: int = 35
    moving_avg_kernel: int = MOVING_AVG_KERNEL
    learning_rate: float = LEARNING_RATE
    batch_size: int = BATCH_SIZE
    n_epochs: int = N_EPOCHS
    patience: int = PATIENCE
    weight_decay: float = WEIGHT_DECAY
    device: torch.device = field(default_factory=lambda: torch.device("cpu"))

    def __post_init__(self) -> None:
        """Validasi konfigurasi."""
        if self.window < 1:
            raise ValueError(f"window harus >= 1, got {self.window}")
        if self.horizon < 1:
            raise ValueError(f"horizon harus >= 1, got {self.horizon}")
        if self.n_features < 1:
            raise ValueError(f"n_features harus >= 1, got {self.n_features}")
        if self.moving_avg_kernel < 1:
            raise ValueError(
                f"moving_avg_kernel harus >= 1, got {self.moving_avg_kernel}"
            )


# ══════════════════════════════════════════════════════════════════════
# 2. DLinear Model (PyTorch nn.Module)
# ══════════════════════════════════════════════════════════════════════
class DLinearModel(nn.Module):
    """DLinear: Decomposition-Linear model untuk time series forecasting.

    Arsitektur:
        1. Series decomposition: input → trend (via moving average) + seasonal (residual)
        2. Linear layer untuk trend component   : flatten → Linear → output
        3. Linear layer untuk seasonal component: flatten → Linear → output
        4. Summation: pred = trend_pred + seasonal_pred

    Shape:
        - Input  : [batch, window, n_features]
        - Output : [batch, horizon]

    Parameters
    ----------
    config : DLinearConfig
        Konfigurasi model.
    """

    def __init__(self, config: DLinearConfig) -> None:
        super().__init__()
        self.config = config

        # ── Series decomposition ──────────────────────────────────────
        #   Padding untuk menjaga dimensi setelah average pooling
        #   padding = kernel // 2 (same convolution style)
        pad = config.moving_avg_kernel // 2
        self.avg_pool = nn.AvgPool1d(
            kernel_size=config.moving_avg_kernel,
            stride=1,
            padding=pad,
        )

        # ── Linear layers ─────────────────────────────────────────────
        #   Input: flatten(window * n_features)
        #   Output: horizon
        flat_dim = config.window * config.n_features

        self.linear_trend = nn.Linear(flat_dim, config.horizon)
        self.linear_seasonal = nn.Linear(flat_dim, config.horizon)

        # ── Inisialisasi bobot ────────────────────────────────────────
        self._init_weights()

        logger.info(
            "DLinearModel initialized: window=%d, n_features=%d, "
            "moving_avg_kernel=%d, horizon=%d, device=%s",
            config.window,
            config.n_features,
            config.moving_avg_kernel,
            config.horizon,
            config.device,
        )

    def _init_weights(self) -> None:
        """Inisialisasi bobot linear dengan Xavier uniform."""
        for layer in [self.linear_trend, self.linear_seasonal]:
            nn.init.xavier_uniform_(layer.weight)
            if layer.bias is not None:
                nn.init.zeros_(layer.bias)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """Forward pass.

        Parameters
        ----------
        x : torch.Tensor
            Input tensor shape [batch, window, n_features].

        Returns
        -------
        torch.Tensor
            Prediksi shape [batch, horizon].
        """
        # ── Decompose ─────────────────────────────────────────────────
        # x: [B, W, C] → permute to [B, C, W] for AvgPool1d
        x_perm = x.permute(0, 2, 1)  # [B, C, W]

        # Trend: moving average across time dimension (W)
        trend = self.avg_pool(x_perm)  # [B, C, W]
        trend = trend.permute(0, 2, 1)  # [B, W, C]

        # Seasonal: residual (input - trend)
        seasonal = x - trend  # [B, W, C]

        # ── Flatten ───────────────────────────────────────────────────
        # [B, W, C] → [B, W * C]
        batch_size = x.shape[0]
        trend_flat = trend.reshape(batch_size, -1)
        seasonal_flat = seasonal.reshape(batch_size, -1)

        # ── Linear projection ─────────────────────────────────────────
        trend_pred = self.linear_trend(trend_flat)       # [B, horizon]
        seasonal_pred = self.linear_seasonal(seasonal_flat)  # [B, horizon]

        # ── Summation ─────────────────────────────────────────────────
        output = trend_pred + seasonal_pred  # [B, horizon]

        return output


# ══════════════════════════════════════════════════════════════════════
# 3. Dataset Sliding Window
# ══════════════════════════════════════════════════════════════════════
class DLinearWindowDataset(torch.utils.data.Dataset):
    """Dataset sliding window untuk DLinear.

    Mengubah array fitur 2D [n_timesteps, n_features] menjadi
    sequence 3D [n_windows, window, n_features] dengan target [n_windows, 1].

    Parameters
    ----------
    X : np.ndarray
        Array fitur shape [n_timesteps, n_features].
    y : np.ndarray
        Array target shape [n_timesteps] atau [n_timesteps, 1].
    window : int
        Panjang sliding window.
    horizon : int
        Forecast horizon (default 1).
    """

    def __init__(
        self,
        X: np.ndarray,
        y: np.ndarray,
        window: int = WINDOW_SIZE,
        horizon: int = HORIZON,
    ) -> None:
        if X.ndim != 2:
            raise ValueError(
                f"X harus 2D [n_timesteps, n_features], got shape {X.shape}"
            )
        if len(X) != len(y):
            raise ValueError(
                f"Panjang X ({len(X)}) dan y ({len(y)}) harus sama"
            )
        if len(X) < window + horizon:
            raise ValueError(
                f"n_timesteps ({len(X)}) harus >= window + horizon ({window + horizon})"
            )

        self.X = X
        self.y = y
        self.window = window
        self.horizon = horizon
        self.n_samples = len(X) - window - horizon + 1

    def __len__(self) -> int:
        return self.n_samples

    def __getitem__(self, idx: int) -> tuple[torch.Tensor, torch.Tensor]:
        """Ambil sample ke-idx.

        Returns
        -------
        tuple[torch.Tensor, torch.Tensor]
            - X_seq : [window, n_features] (float32)
            - y_seq : [1] (float32) — target horizon hari ke depan
        """
        x_start = idx
        x_end = idx + self.window
        y_idx = idx + self.window + self.horizon - 1

        X_seq = torch.from_numpy(self.X[x_start:x_end]).float()
        y_val = torch.tensor([self.y[y_idx]], dtype=torch.float32)

        return X_seq, y_val


# ══════════════════════════════════════════════════════════════════════
# 4. make_dlinear_windows — factory function
# ══════════════════════════════════════════════════════════════════════
def make_dlinear_windows(
    X: np.ndarray,
    y: np.ndarray,
    window: int = WINDOW_SIZE,
    horizon: int = HORIZON,
    batch_size: int = BATCH_SIZE,
    shuffle: bool = True,
) -> torch.utils.data.DataLoader:
    """Buat DataLoader sliding window dari array fitur dan target.

    Parameters
    ----------
    X : np.ndarray
        Array fitur shape [n_timesteps, n_features].
    y : np.ndarray
        Array target shape [n_timesteps] atau [n_timesteps, 1].
    window : int
        Panjang sliding window. Default 30.
    horizon : int
        Forecast horizon. Default 1.
    batch_size : int
        Batch size untuk DataLoader. Default 64.
    shuffle : bool
        Apakah shuffle samples. Default True (untuk training loader).

    Returns
    -------
    torch.utils.data.DataLoader
        DataLoader yang yield (X_batch, y_batch):
        - X_batch: [batch, window, n_features]
        - y_batch: [batch, 1]
    """
    dataset = DLinearWindowDataset(X, y, window=window, horizon=horizon)
    loader = torch.utils.data.DataLoader(
        dataset,
        batch_size=batch_size,
        shuffle=shuffle,
        drop_last=False,
    )
    return loader


# ══════════════════════════════════════════════════════════════════════
# 5. train_dlinear_one_target — Training loop
# # ══════════════════════════════════════════════════════════════════════
def train_dlinear_one_target(
    model: DLinearModel,
    train_loader: torch.utils.data.DataLoader,
    val_loader: torch.utils.data.DataLoader,
    config: DLinearConfig | None = None,
    *,
    epochs: int = 1,
    max_train_batches: int | None = None,
    max_val_batches: int | None = None,
    device: torch.device | None = None,
    learning_rate: float = 1e-3,
    weight_decay: float = 1e-4,
    seed: int = 42,
) -> dict[str, Any]:
    """Training DLinear untuk satu target (PV atau WT).

    Parameters
    ----------
    model : DLinearModel
        Instance model DLinear.
    train_loader : DataLoader
        DataLoader training.
    val_loader : DataLoader
        DataLoader validation.
    config : DLinearConfig, optional
        Konfigurasi training (digunakan sebagai fallback).
    epochs : int, optional
        Jumlah epoch. Default 1.
    max_train_batches : int, optional
        Batasi jumlah batch per epoch (dry run). Default None (semua).
    max_val_batches : int, optional
        Batasi jumlah batch validasi. Default None (semua).
    device : torch.device, optional
        Device untuk training. Default CPU.
    learning_rate : float, optional
        Learning rate optimizer Adam. Default 1e-3.
    weight_decay : float, optional
        Weight decay (L2). Default 1e-4.
    seed : int, optional
        Random seed untuk reproducibility. Default 42.

    Returns
    -------
    dict[str, Any]
        Dictionary metrics hasil training.
    """
    _cfg = config or DLinearConfig(n_features=model.config.n_features)
    _device = device or _cfg.device
    _train_batches = max_train_batches if max_train_batches is not None else len(train_loader)
    _val_batches = max_val_batches if max_val_batches is not None else len(val_loader)

    # ── Set seed ────────────────────────────────────────────────────
    torch.manual_seed(seed)
    np.random.seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)

    # ── Pindahkan model ke device ───────────────────────────────────
    model = model.to(_device)

    # ── Optimizer & Loss ────────────────────────────────────────────
    optimizer = torch.optim.Adam(
        model.parameters(),
        lr=learning_rate,
        weight_decay=weight_decay,
    )
    criterion = nn.MSELoss()

    logger.info(
        "train_dlinear_one_target() — starting dry run training.\n"
        "  device          : %s\n"
        "  epochs          : %d\n"
        "  max_train_batches: %s\n"
        "  max_val_batches : %s\n"
        "  learning_rate   : %.2e\n"
        "  weight_decay    : %.2e\n"
        "  seed            : %d\n"
        "  model params    : %d",
        _device,
        epochs,
        _train_batches if max_train_batches else "all",
        _val_batches if max_val_batches else "all",
        learning_rate,
        weight_decay,
        seed,
        sum(p.numel() for p in model.parameters()),
    )

    # ── Training Loop ────────────────────────────────────────────────
    train_losses: list[float] = []
    val_losses: list[float] = []

    for epoch in range(1, epochs + 1):
        # ── Training phase ──────────────────────────────────────────
        model.train()
        epoch_train_loss = 0.0
        n_train_batches = 0

        for batch_idx, (X_batch, y_batch) in enumerate(train_loader):
            if max_train_batches is not None and batch_idx >= max_train_batches:
                break

            X_batch = X_batch.to(_device)
            y_batch = y_batch.to(_device)

            optimizer.zero_grad()
            y_pred = model(X_batch)
            loss = criterion(y_pred, y_batch)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
            optimizer.step()

            epoch_train_loss += loss.item()
            n_train_batches += 1

        avg_train_loss = epoch_train_loss / max(n_train_batches, 1)
        train_losses.append(avg_train_loss)

        # ── Validation phase ────────────────────────────────────────
        model.eval()
        epoch_val_loss = 0.0
        n_val_batches = 0

        with torch.no_grad():
            for batch_idx, (X_batch, y_batch) in enumerate(val_loader):
                if max_val_batches is not None and batch_idx >= max_val_batches:
                    break

                X_batch = X_batch.to(_device)
                y_batch = y_batch.to(_device)

                y_pred = model(X_batch)
                loss = criterion(y_pred, y_batch)

                epoch_val_loss += loss.item()
                n_val_batches += 1

        avg_val_loss = epoch_val_loss / max(n_val_batches, 1)
        val_losses.append(avg_val_loss)

        logger.info(
            "Epoch %d/%d — train_loss=%.6f, val_loss=%.6f",
            epoch,
            epochs,
            avg_train_loss,
            avg_val_loss,
        )

    final_train_loss = train_losses[-1] if train_losses else float("nan")
    final_val_loss = val_losses[-1] if val_losses else float("nan")
    is_nan_inf = any(
        t in (float("nan"), float("inf"), float("-inf"))
        or (isinstance(t, float) and (t != t or t == float("inf") or t == float("-inf")))
        for t in [final_train_loss, final_val_loss]
    )

    # ── Metrics ─────────────────────────────────────────────────────
    metrics: dict[str, Any] = {
        "status": "dry_run_ok" if not is_nan_inf else "nan_or_inf",
        "train_loss": final_train_loss,
        "val_loss": final_val_loss,
        "is_nan_inf": is_nan_inf,
        "epochs_completed": epochs,
        "n_train_batches": n_train_batches,
        "n_val_batches": n_val_batches,
        "train_losses": train_losses,
        "val_losses": val_losses,
        "config": {
            "window": _cfg.window,
            "n_features": _cfg.n_features,
            "learning_rate": learning_rate,
            "weight_decay": weight_decay,
            "batch_size": _cfg.batch_size,
            "n_epochs": epochs,
            "device": str(_device),
            "seed": seed,
        },
    }

    if is_nan_inf:
        logger.error("❌ Loss mengandung NaN atau Inf — training gagal!")
    else:
        logger.info(
            "✅ Training selesai — train_loss=%.6f, val_loss=%.6f",
            final_train_loss,
            final_val_loss,
        )

    return metrics


# ══════════════════════════════════════════════════════════════════════
# 6. predict_dlinear — STUB (belum inference penuh)
# ══════════════════════════════════════════════════════════════════════
def predict_dlinear(
    model: DLinearModel,
    loader: torch.utils.data.DataLoader,
    device: torch.device | None = None,
) -> np.ndarray:
    """STUB: Predict DLinear untuk satu target.

    Fungsi ini masih berupa skeleton yang siap diisi dengan inference loop penuh.

    Parameters
    ----------
    model : DLinearModel
        Instance model DLinear (trained).
    loader : DataLoader
        DataLoader untuk data yang akan diprediksi (biasanya test set).
    device : torch.device, optional
        Device untuk inference. Default dari parameter model.

    Returns
    -------
    np.ndarray
        Array prediksi shape [n_samples] (placeholder, dummy).
    """
    _device = device or next(model.parameters()).device

    logger.info(
        "predict_dlinear() dipanggil — STUB, belum inference penuh.\n"
        "  model device : %s\n"
        "  n_batches    : %d",
        _device,
        len(loader),
    )

    # ── Inference loop (disiapkan, belum dijalankan) ─────────────────
    # model.eval()
    # predictions = []
    # with torch.no_grad():
    #     for X_batch, _ in loader:
    #         X_batch = X_batch.to(_device)
    #         y_pred = model(X_batch)
    #         predictions.append(y_pred.cpu().numpy())
    # return np.concatenate(predictions, axis=0).ravel()

    # Dummy output (placeholder)
    dummy_pred = np.array([], dtype=float)
    return dummy_pred


# ══════════════════════════════════════════════════════════════════════
# 7. Scaling Helpers — StandardScaler (tanpa leakage)
# ══════════════════════════════════════════════════════════════════════


def fit_dlinear_scalers(
    X_train: np.ndarray,
    y_train: np.ndarray,
) -> tuple[StandardScaler, StandardScaler]:
    """Fitur scaler (X) dan target scaler (y) hanya pada train split.

    Parameters
    ----------
    X_train : np.ndarray
        Array fitur training shape [n_timesteps_train, n_features].
    y_train : np.ndarray
        Array target training shape [n_timesteps_train].

    Returns
    -------
    tuple[StandardScaler, StandardScaler]
        - x_scaler : StandardScaler yang sudah di-fit pada X_train
        - y_scaler : StandardScaler yang sudah di-fit pada y_train (reshape 2D)
    """
    logger.info("Fitting scalers on train split only...")
    logger.info("  X_train shape: %s", X_train.shape)
    logger.info("  y_train shape: %s", y_train.shape)

    x_scaler = StandardScaler()
    x_scaler.fit(X_train)

    # Fit target scaler on 2D array [n_samples, 1]
    y_scaler = StandardScaler()
    y_scaler.fit(y_train.reshape(-1, 1))

    logger.info("  X_scaler mean (first 5): %s", x_scaler.mean_[:5].tolist())
    logger.info("  X_scaler var (first 5): %s", x_scaler.var_[:5].tolist())
    logger.info("  y_scaler mean: %.4f", y_scaler.mean_[0])
    logger.info("  y_scaler var : %.4f", y_scaler.var_[0])

    return x_scaler, y_scaler


def transform_dlinear_split(
    X: np.ndarray,
    y: np.ndarray,
    x_scaler: StandardScaler,
    y_scaler: StandardScaler,
) -> tuple[np.ndarray, np.ndarray]:
    """Transform array fitur dan target menggunakan scaler yang sudah di-fit.

    Scaler hanya di-fit pada train split. Val dan test hanya transform
    (tanpa refit) untuk mencegah data leakage.

    Parameters
    ----------
    X : np.ndarray
        Array fitur shape [n_timesteps, n_features].
    y : np.ndarray
        Array target shape [n_timesteps] atau [n_timesteps, 1].
    x_scaler : StandardScaler
        Scaler untuk X yang sudah di-fit.
    y_scaler : StandardScaler
        Scaler untuk y yang sudah di-fit.

    Returns
    -------
    tuple[np.ndarray, np.ndarray]
        - X_scaled : array fitur yang sudah di-transform (float32)
        - y_scaled : array target yang sudah di-transform, ravel() (float32)
    """
    X_scaled = x_scaler.transform(X).astype(np.float32)
    y_2d = y.reshape(-1, 1)
    y_scaled = y_scaler.transform(y_2d).ravel().astype(np.float32)

    return X_scaled, y_scaled


def inverse_transform_target(
    y_scaled: np.ndarray,
    y_scaler: StandardScaler,
) -> np.ndarray:
    """Inverse transform target kembali ke skala asli.

    Parameters
    ----------
    y_scaled : np.ndarray
        Array target yang sudah di-scale, shape [n_samples] atau [n_samples, 1].
    y_scaler : StandardScaler
        Scaler untuk y yang sudah di-fit pada y_train.

    Returns
    -------
    np.ndarray
        Array target dalam skala asli, shape [n_samples].
    """
    y_2d = np.asarray(y_scaled).reshape(-1, 1)
    y_orig = y_scaler.inverse_transform(y_2d).ravel()
    return y_orig


# ══════════════════════════════════════════════════════════════════════
# 8. Temporary Checkpoint Helpers
# ══════════════════════════════════════════════════════════════════════


def _ensure_temp_dir() -> Path:
    """Pastikan direktori temporary checkpoint ada."""
    TEMP_CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)
    return TEMP_CHECKPOINT_DIR


def save_dlinear_checkpoint_temp(
    model: DLinearModel,
    target: str,
    epoch: int,
    train_loss: float,
    val_loss: float,
    config: DLinearConfig | None = None,
) -> Path:
    """Simpan temporary checkpoint DLinear ke output/tmp/dlinear/.

    Parameters
    ----------
    model : DLinearModel
        Model DLinear yang akan disimpan state_dict-nya.
    target : str
        Nama target ('pv' atau 'wt').
    epoch : int
        Epoch terakhir.
    train_loss : float
        Training loss terakhir.
    val_loss : float
        Validation loss terakhir.
    config : DLinearConfig, optional
        Konfigurasi model (jika tidak ada, diambil dari model.config).

    Returns
    -------
    Path
        Path ke file checkpoint yang baru disimpan.
    """
    _ensure_temp_dir()

    cfg = config or model.config
    filename = f"dlinear_{target}_temp.pt"
    checkpoint_path = TEMP_CHECKPOINT_DIR / filename

    checkpoint = {
        "model_state_dict": model.state_dict(),
        "config": {
            "window": cfg.window,
            "horizon": cfg.horizon,
            "n_features": cfg.n_features,
            "moving_avg_kernel": cfg.moving_avg_kernel,
            "batch_size": cfg.batch_size,
            "learning_rate": cfg.learning_rate,
            "weight_decay": cfg.weight_decay,
            "n_epochs": cfg.n_epochs,
        },
        "target": target,
        "epoch": epoch,
        "train_loss": train_loss,
        "val_loss": val_loss,
        "created_at": datetime.now().isoformat(),
    }

    torch.save(checkpoint, checkpoint_path)

    logger.info(
        "Temporary checkpoint saved: %s\n"
        "  target   : %s\n"
        "  epoch    : %d\n"
        "  train_loss: %.6f\n"
        "  val_loss  : %.6f",
        checkpoint_path,
        target,
        epoch,
        train_loss,
        val_loss,
    )

    return checkpoint_path


def load_dlinear_checkpoint_temp(
    target: str,
    model: DLinearModel | None = None,
) -> dict[str, Any]:
    """Load temporary checkpoint DLinear dari output/tmp/dlinear/.

    Parameters
    ----------
    target : str
        Nama target ('pv' atau 'wt').
    model : DLinearModel, optional
        Instance model untuk load state_dict. Jika None, hanya return metadata.

    Returns
    -------
    dict[str, Any]
        Dictionary berisi seluruh konten checkpoint:
        - model_state_dict
        - config
        - target
        - epoch
        - train_loss
        - val_loss
        - created_at
    """
    _ensure_temp_dir()

    filename = f"dlinear_{target}_temp.pt"
    checkpoint_path = TEMP_CHECKPOINT_DIR / filename

    if not checkpoint_path.exists():
        raise FileNotFoundError(
            f"Temporary checkpoint not found: {checkpoint_path}"
        )

    checkpoint = torch.load(checkpoint_path, map_location="cpu")

    if model is not None:
        model.load_state_dict(checkpoint["model_state_dict"])
        logger.info("Model state_dict loaded from: %s", checkpoint_path)

    logger.info(
        "Temporary checkpoint loaded: %s\n"
        "  target    : %s\n"
        "  epoch     : %d\n"
        "  train_loss: %.6f\n"
        "  val_loss  : %.6f\n"
        "  created_at: %s",
        checkpoint_path,
        checkpoint.get("target", "?"),
        checkpoint.get("epoch", -1),
        checkpoint.get("train_loss", float("nan")),
        checkpoint.get("val_loss", float("nan")),
        checkpoint.get("created_at", "?"),
    )

    return checkpoint


# ══════════════════════════════════════════════════════════════════════
# 9. CLI Quick Test (skeleton check)
# ══════════════════════════════════════════════════════════════════════
def main() -> None:
    """CLI quick test — ``python -m supply_forecasting.dlinear``.

    Memverifikasi bahwa:
    - Model DLinear dapat diinstansiasi
    - Forward pass 1 batch menghasilkan shape yang benar
    - Sliding window dataset berfungsi
    """
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    print()
    print("=" * 60)
    print("  DLINER — SKELETON QUICK TEST")
    print("=" * 60)

    # ── 1. Test config ───────────────────────────────────────────────
    print("\n  [1] Config default...")
    cfg = DLinearConfig(n_features=35)
    print(f"      window={cfg.window}, n_features={cfg.n_features}, "
          f"horizon={cfg.horizon}, kernel={cfg.moving_avg_kernel}")

    # ── 2. Test model initialization ─────────────────────────────────
    print("\n  [2] Model initialization...")
    model = DLinearModel(cfg)
    print(f"      Model parameters: {sum(p.numel() for p in model.parameters()):,}")

    # ── 3. Test forward pass dummy ───────────────────────────────────
    print("\n  [3] Forward pass (dummy data)...")
    dummy_x = torch.randn(4, cfg.window, cfg.n_features)  # [B=4, W, C]
    with torch.no_grad():
        out = model(dummy_x)
    print(f"      Input shape : {tuple(dummy_x.shape)}  ← [batch, window, features]")
    print(f"      Output shape: {tuple(out.shape)}  ← [batch, horizon]")
    assert out.shape == (4, cfg.horizon), f"Expected (4, {cfg.horizon}), got {out.shape}"
    print("      ✅ Shape OK")

    # ── 4. Test window dataset ───────────────────────────────────────
    print("\n  [4] Sliding window dataset...")
    n_timesteps = 100
    dummy_X = np.random.randn(n_timesteps, cfg.n_features).astype(np.float32)
    dummy_y = np.random.randn(n_timesteps).astype(np.float32)
    dataset = DLinearWindowDataset(dummy_X, dummy_y, window=cfg.window)
    loader = torch.utils.data.DataLoader(dataset, batch_size=8, shuffle=False)
    X_batch, y_batch = next(iter(loader))
    print(f"      Dataset samples : {len(dataset)}")
    print(f"      X_batch shape   : {tuple(X_batch.shape)}  ← [batch, window, features]")
    print(f"      y_batch shape   : {tuple(y_batch.shape)}  ← [batch, 1]")
    assert X_batch.shape[1:] == (cfg.window, cfg.n_features), \
        f"Expected ({cfg.window}, {cfg.n_features}), got {X_batch.shape[1:]}"
    print("      ✅ Shape OK")

    # ── 5. Test forward via loader ───────────────────────────────────
    print("\n  [5] Forward pass via DataLoader...")
    model.eval()
    with torch.no_grad():
        X_batch = X_batch.to(cfg.device)
        out_batch = model(X_batch)
    print(f"      Output shape: {tuple(out_batch.shape)}  ← [batch, horizon]")
    assert out_batch.shape == (8, cfg.horizon), \
        f"Expected (8, {cfg.horizon}), got {out_batch.shape}"
    print("      ✅ Shape OK")

    print()
    print("=" * 60)
    print("  ✅ DLINER SKELETON — SEMUA SHAPE VALID")
    print("  ⚠️  Catatan: Belum ada training penuh, hanya skeleton.")
    print("=" * 60)
    print()


if __name__ == "__main__":
    main()