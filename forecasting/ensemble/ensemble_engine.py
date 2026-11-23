"""
M1EnsembleForecaster — Ensemble model for ECOAIMS forecasting.

Combines DLinear (Ridge), LightGBM, and optionally TCN (darts) predictions
using configurable weights. Implements singleton pattern so models are loaded
once per process. Falls back gracefully if TCN checkpoint is missing or RAM
is insufficient.

Key design decisions:
- Ridge & LightGBM are **single-step** predictors; multi-step forecasts are
  produced via iterative (autoregressive) prediction.
- TCN is a **multi-step** predictor; it can forecast the full horizon in one
  shot and is wrapped for direct inference.
"""

from __future__ import annotations

import gc
import logging
import os
import time
from pathlib import Path
from typing import Any, Optional

import numpy as np
import psutil

from forecasting.ensemble.config import CONFIG

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Lazy imports — each model backend is imported only when first used
# ---------------------------------------------------------------------------


def _import_ridge():
    from sklearn.linear_model import Ridge
    return Ridge


def _import_lgbm():
    import lightgbm as lgb
    return lgb


def _import_darts_tcn():
    from darts.models import TCNModel
    return TCNModel


# ---------------------------------------------------------------------------
# TCN Availability Detection — graceful fallback if torch/darts not installed
# ---------------------------------------------------------------------------

TCN_AVAILABLE = False
try:
    import torch
    from darts.models import TCNModel
    TCN_AVAILABLE = True
except ImportError as e:
    TCN_AVAILABLE = False
    logger.warning(
        "⚠️ TCN not available (torch/darts not installed or import failed: %s). "
        "Ensemble will use only DLinear + LightGBM without TCN.",
        e
    )


# ---------------------------------------------------------------------------
# Singleton holder
# ---------------------------------------------------------------------------

_INSTANCE: Optional["M1EnsembleForecaster"] = None


def get_ensemble_forecaster() -> "M1EnsembleForecaster":
    """Return the singleton M1EnsembleForecaster instance."""
    global _INSTANCE
    if _INSTANCE is None:
        _INSTANCE = M1EnsembleForecaster()
    return _INSTANCE


# ---------------------------------------------------------------------------
# Core ensemble class
# ---------------------------------------------------------------------------


class M1EnsembleForecaster:
    """Ensemble forecaster combining DLinear (Ridge) + LightGBM + TCN.

    All three models are trained once on the synthetic 15-min dataset and
    cached. At inference time, the final output is a weighted average of
    individual model predictions based on the forecast horizon.
    """

    def __init__(self, config: Optional[dict] = None):
        self.cfg = config or CONFIG
        self.model_dlinear: Any = None
        self.model_lgbm: Any = None
        self.model_tcn: Any = None
        self._models_loaded: bool = False
        self._tcn_available: bool = False  # Set to True only if TCN loads successfully
        self._lag: int = 96  # 24 hours at 15-min resolution
        # Global TCN availability flag (set at module import time)
        self._tcn_supported: bool = TCN_AVAILABLE

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def load_models(self) -> dict[str, Any]:
        """Load / train all available models.

        Returns a status dict indicating which models are ready.
        """
        if self._models_loaded:
            return self._status()

        status: dict[str, Any] = {"DLinear": False, "LightGBM": False, "TCN": False}

        # ── 1. DLinear (Ridge) ────────────────────────────────────────
        try:
            Ridge = _import_ridge()
            X, y = self._load_training_data()
            if X is not None and y is not None:
                self.model_dlinear = Ridge(alpha=1.0)
                self.model_dlinear.fit(X, y)
                status["DLinear"] = True
                logger.info("DLinear (Ridge) trained on %d samples, %d features", *X.shape)
        except Exception as exc:
            logger.warning("DLinear init failed: %s", exc)

        # ── 2. LightGBM ───────────────────────────────────────────────
        try:
            lgb = _import_lgbm()
            X, y = self._load_training_data()
            if X is not None and y is not None:
                self.model_lgbm = lgb.LGBMRegressor(
                    n_estimators=200,
                    max_depth=8,
                    learning_rate=0.05,
                    num_threads=2,
                    verbose=-1,
                    random_state=42,
                )
                self.model_lgbm.fit(X, y)
                status["LightGBM"] = True
                logger.info("LightGBM trained on %d samples, %d features", *X.shape)
        except Exception as exc:
            logger.warning("LightGBM init failed: %s", exc)

        # ── 3. TCN (darts) — load from checkpoint if exists ─────────
        # Only attempt TCN if torch/darts was successfully imported at module level
        if self._tcn_supported:
            self._tcn_available = self._try_load_tcn()
        else:
            logger.info("Skipping TCN initialization: torch/darts not available at module level")
            self._tcn_available = False
        status["TCN"] = self._tcn_available

        self._models_loaded = True
        logger.info("Ensemble models loaded: %s", status)
        return status

    def predict(self, data: np.ndarray, horizon: int) -> np.ndarray:
        """Generate ensemble prediction for the given input sequence.

        Parameters
        ----------
        data : np.ndarray
            Input lag features of shape (96,) — the last 96 actual P_AVE values.
        horizon : int
            Number of forecast steps ahead (at 15-min resolution).

        Returns
        -------
        np.ndarray
            Ensemble prediction of shape (horizon,).
        """
        if not self._models_loaded:
            raise RuntimeError("Models not loaded. Call load_models() first.")

        # Ensure we have at least 96 values for lag features
        lag_values = np.asarray(data, dtype=float).flatten()
        if len(lag_values) < self._lag:
            # Pad with the first value if too short
            pad = np.full(self._lag - len(lag_values), lag_values[0] if len(lag_values) > 0 else 0.0)
            lag_values = np.concatenate([pad, lag_values])
        lag_values = lag_values[-self._lag:]

        # Determine weights based on horizon
        is_short = horizon <= self.cfg["horizon_threshold"]
        weights = (
            self.cfg["weights"]["short_horizon"]
            if is_short
            else self.cfg["weights"]["long_horizon"]
        )

        # FALLBACK: If TCN is not available, adjust weights to exclude TCN
        # and redistribute among DLinear and LightGBM
        if not self._tcn_available:
            if weights.get("TCN", 0) > 0:
                tcn_weight = weights.get("TCN", 0)
                dlinear_weight = weights.get("DLinear", 0.2)
                lgbm_weight = weights.get("LightGBM", 0.5)
                total = dlinear_weight + lgbm_weight
                if total > 0:
                    # Redistribute TCN weight proportionally
                    weights["DLinear"] = dlinear_weight + (tcn_weight * dlinear_weight / total)
                    weights["LightGBM"] = lgbm_weight + (tcn_weight * lgbm_weight / total)
                weights["TCN"] = 0
                logger.debug(
                    "TCN unavailable — redistributing weights. New: DLinear=%.2f, LightGBM=%.2f",
                    weights["DLinear"],
                    weights["LightGBM"],
                )

        # Check RAM for TCN
        ram_free = psutil.virtual_memory().available / (1024**3)
        use_tcn = (
            self._tcn_available
            and weights.get("TCN", 0) > 0
            and ram_free > self.cfg["fallback_ram_gb"]
            and horizon <= self.cfg["tcn_max_horizon"]
        )

        predictions: dict[str, Optional[np.ndarray]] = {}

        # ── DLinear (iterative / autoregressive) ──────────────────────
        if self.model_dlinear is not None and weights.get("DLinear", 0) > 0:
            try:
                pred = self._predict_autoregressive(self.model_dlinear.predict, lag_values, horizon)
                predictions["DLinear"] = pred
            except Exception as exc:
                logger.warning("DLinear predict failed: %s", exc)

        # ── LightGBM (iterative / autoregressive) ─────────────────────
        if self.model_lgbm is not None and weights.get("LightGBM", 0) > 0:
            try:
                pred = self._predict_autoregressive(self.model_lgbm.predict, lag_values, horizon)
                predictions["LightGBM"] = pred
            except Exception as exc:
                logger.warning("LightGBM predict failed: %s", exc)

        # ── TCN (multi-step, one-shot) ────────────────────────────────
        if use_tcn and self.model_tcn is not None:
            try:
                pred_tcn = self._predict_tcn(lag_values, horizon)
                if pred_tcn is not None:
                    predictions["TCN"] = pred_tcn
            except Exception as exc:
                logger.warning("TCN predict failed: %s", exc)

        # ── Weighted ensemble ─────────────────────────────────────────
        if not predictions:
            raise RuntimeError("All ensemble models failed to produce predictions")

        # Normalise weights to the models that actually produced output
        active_models = set(predictions.keys())
        active_weights = {k: v for k, v in weights.items() if k in active_models}
        total_w = sum(active_weights.values())
        if total_w <= 0:
            active_weights = {k: 1.0 / len(active_models) for k in active_models}
        else:
            active_weights = {k: v / total_w for k, v in active_weights.items()}

        # Weighted combination (all predictions should be same length = horizon)
        result = np.zeros(horizon, dtype=float)
        for name, pred in predictions.items():
            if pred is not None:
                w = active_weights.get(name, 0)
                p = np.asarray(pred, dtype=float).flatten()[:horizon]
                # Pad if shorter
                if len(p) < horizon:
                    p = np.pad(p, (0, horizon - len(p)), mode="edge")
                result += w * p

        return result

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _predict_autoregressive(
        predict_fn: callable,
        lag_values: np.ndarray,
        horizon: int,
    ) -> np.ndarray:
        """Iterative (autoregressive) prediction for single-step models.

        At each step, the model predicts the next value, then the prediction
        is appended to the lag window and the window slides forward.
        """
        preds = []
        window = lag_values.copy()
        for _ in range(horizon):
            # Model expects shape (1, n_features)
            x = window.reshape(1, -1)
            y_next = predict_fn(x).flatten()[0]
            preds.append(y_next)
            # Slide window: drop oldest, append newest prediction
            window = np.roll(window, -1)
            window[-1] = y_next
        return np.array(preds, dtype=float)

    def _load_training_data(self) -> tuple[Optional[np.ndarray], Optional[np.ndarray]]:
        """Load the 15-min synthetic CSV and build lag features for training.

        Returns (X, y) where X has 96 lag columns, or (None, None) if the
        CSV cannot be found.
        """
        csv_path = self._resolve_data_path()
        if csv_path is None or not os.path.isfile(csv_path):
            logger.warning("Training data not found at %s; ensemble models cannot train", csv_path)
            return None, None

        import pandas as pd
        df = pd.read_csv(csv_path, parse_dates=["timestamp"])
        y_raw = df["P_AVE"].values.astype(float)

        lag = self._lag
        if len(y_raw) <= lag:
            logger.warning("Too few rows (%d) for lag=%d", len(y_raw), lag)
            return None, None

        X = np.column_stack([np.roll(y_raw, i) for i in range(1, lag + 1)])[lag:]
        y = y_raw[lag:]
        return X, y

    def _try_load_tcn(self) -> bool:
        """Attempt to load a pre-trained TCN checkpoint from disk.

        Falls back silently if the checkpoint doesn't exist or can't be loaded
        (e.g. PyTorch version mismatch, torch not installed).

        Returns True if successful, False otherwise.
        """
        # Early exit if torch/darts not available at module level
        if not TCN_AVAILABLE:
            logger.debug("TCN_AVAILABLE=False; skipping _try_load_tcn()")
            return False

        ckpt_path = self._resolve_tcn_checkpoint()
        if ckpt_path is None or not os.path.isfile(ckpt_path):
            logger.info("TCN checkpoint not found — skipping TCN")
            return False

        # PyTorch ≥2.6 enforces weights_only=True by default, which rejects
        # full checkpoints containing model classes and optimiser state.
        # We temporarily patch torch.load to use weights_only=False since
        # the checkpoint is a local trusted file.
        try:
            import torch
            _orig_load = torch.load

            def _allow_full_load(f, **kwargs):
                kwargs.pop("weights_only", None)
                return _orig_load(f, weights_only=False, **kwargs)

            torch.load = _allow_full_load
            TCNModel = _import_darts_tcn()
            self.model_tcn = TCNModel.load(ckpt_path)
            logger.info("TCN loaded from %s", ckpt_path)
            return True
        except ImportError as exc:
            logger.warning(
                "Failed to import torch/darts for TCN loading (will skip TCN): %s", exc
            )
            return False
        except Exception as exc:
            logger.warning("Failed to load TCN checkpoint (will skip TCN): %s", exc)
            return False
        finally:
            if "torch" in locals():
                torch.load = _orig_load

    def _predict_tcn(self, lag_values: np.ndarray, horizon: int) -> Optional[np.ndarray]:
        """Run TCN inference on the last ``input_chunk_length`` values.
        
        Returns None if TCN is not available or inference fails.
        """
        # Early exit if TCN not available
        if not self._tcn_available or self.model_tcn is None:
            return None

        # Early exit if darts not importable
        if not TCN_AVAILABLE:
            return None

        try:
            from darts import TimeSeries

            # Use the last 48 values (input_chunk_length) as context
            series_len = 48  # input_chunk_length
            vals = lag_values[-series_len:].astype(np.float32)
            ts = TimeSeries.from_values(vals)
            pred = self.model_tcn.predict(n=horizon, series=ts)
            return pred.values().flatten()[:horizon]
        except ImportError as exc:
            logger.warning("Failed to import darts for TCN inference: %s", exc)
            return None
        except Exception as exc:
            logger.warning("TCN inference error: %s", exc)
            return None

    @staticmethod
    def _resolve_data_path() -> Optional[str]:
        """Resolve the path to the 15-min training CSV."""
        candidates = [
            "data/p_ave_15min_clean.csv",
            str(Path(__file__).resolve().parent.parent.parent / "data" / "p_ave_15min_clean.csv"),
        ]
        for p in candidates:
            if os.path.isfile(p):
                return p
        return None

    @staticmethod
    def _resolve_tcn_checkpoint() -> Optional[str]:
        """Resolve the path to the TCN model checkpoint."""
        candidates = [
            "models/tcn_checkpoint.pt",
            str(Path(__file__).resolve().parent.parent.parent / "models" / "tcn_checkpoint.pt"),
        ]
        for p in candidates:
            if os.path.isfile(p):
                return p
        return None

    def _status(self) -> dict[str, Any]:
        return {
            "DLinear": self.model_dlinear is not None,
            "LightGBM": self.model_lgbm is not None,
            "TCN": self._tcn_available,
        }

    def __repr__(self) -> str:
        return f"M1EnsembleForecaster(models={self._status()})"
