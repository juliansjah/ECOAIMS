from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd


logger = logging.getLogger(__name__)


@dataclass
class ForecastResult:
    """Hasil prediksi satu langkah untuk seluruh end-use."""
    timestamp: Optional[pd.Timestamp]
    values: Dict[str, float]


@dataclass
class MultiStepForecastResult:
    """Hasil prediksi multi-step untuk seluruh end-use."""
    start_timestamp: Optional[pd.Timestamp]
    horizon: int
    values: list[Dict[str, float]]


class MultiEndUseForecaster:
    def __init__(
        self,
        end_use_cols: List[str],
        sequence_length: int = 24,
        forecast_horizon: int = 1,
        model_type: str = "auto",
        scaler_type: str = "standard",
        random_seed: int = 42,
        lag_steps: tuple[int, ...] = (1, 24),
        rolling_windows: tuple[int, ...] = (3, 24),
        include_calendar_features: bool = True,
        include_lag_features: bool = True,
        include_rolling_features: bool = True,
        weather_feature_candidates: tuple[str, ...] = ("temperature", "humidity", "wind_speed", "ghi"),
        holiday_dates: Optional[list[str]] = None,
    ):
        """Inisialisasi forecaster multi-end-use dengan konfigurasi model dan fitur."""
        self.end_use_cols = end_use_cols
        self.sequence_length = int(sequence_length)
        self.forecast_horizon = int(forecast_horizon)
        self.model_type = model_type
        self.scaler_type = scaler_type
        self.random_seed = random_seed
        self.lag_steps = tuple(sorted(set(int(x) for x in lag_steps if int(x) > 0)))
        self.rolling_windows = tuple(sorted(set(int(x) for x in rolling_windows if int(x) > 1)))
        self.include_calendar_features = include_calendar_features
        self.include_lag_features = include_lag_features
        self.include_rolling_features = include_rolling_features
        self.weather_feature_candidates = weather_feature_candidates
        self.holiday_dates = set(holiday_dates or [])
        self.model_backend: Optional[str] = None
        self.model: Any = None
        self._linear_w: Optional[np.ndarray] = None
        self._linear_b: Optional[np.ndarray] = None
        self._feature_cols: list[str] = []
        self._target_cols: list[str] = list(self.end_use_cols)
        self._feature_mean: Optional[np.ndarray] = None
        self._feature_std: Optional[np.ndarray] = None
        self._feature_min: Optional[np.ndarray] = None
        self._feature_max: Optional[np.ndarray] = None
        self._target_mean: Optional[np.ndarray] = None
        self._target_std: Optional[np.ndarray] = None
        self._target_min: Optional[np.ndarray] = None
        self._target_max: Optional[np.ndarray] = None
        self.history_df = pd.DataFrame()
        self._updates_since_retrain = 0
        if self.sequence_length < 1:
            raise ValueError("sequence_length must be >= 1")
        if self.forecast_horizon < 1:
            raise ValueError("forecast_horizon must be >= 1")
        if not self.end_use_cols:
            raise ValueError("end_use_cols cannot be empty")
        if self.scaler_type not in ("standard", "minmax"):
            raise ValueError("scaler_type must be 'standard' or 'minmax'")

    def _validate_columns(self, df: pd.DataFrame) -> None:
        """Validasi bahwa semua kolom end-use tersedia di dataframe."""
        missing = [c for c in self.end_use_cols if c not in df.columns]
        if missing:
            raise ValueError(f"Missing required end-use columns: {missing}")

    def _sanitize_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        """Membersihkan input: parsing timestamp, casting numerik, dan imputasi missing."""
        if df is None or len(df) == 0:
            raise ValueError("Input dataframe is empty")
        clean = df.copy()
        self._validate_columns(df)
        if "timestamp" in clean.columns:
            clean["timestamp"] = pd.to_datetime(clean["timestamp"], errors="coerce")
            clean = clean.sort_values("timestamp").reset_index(drop=True)
        numeric_candidates = set(self.end_use_cols)
        numeric_candidates.update([c for c in self.weather_feature_candidates if c in clean.columns])
        for col in numeric_candidates:
            clean[col] = pd.to_numeric(clean[col], errors="coerce")
        clean = clean.replace([np.inf, -np.inf], np.nan)
        clean = clean.interpolate(method="linear", limit_direction="both")
        clean = clean.ffill().bfill()
        for col in numeric_candidates:
            if clean[col].isna().any():
                clean[col] = clean[col].fillna(0.0)
        return clean

    def _build_feature_frame(self, df: pd.DataFrame, fit: bool) -> pd.DataFrame:
        """Membangun fitur model dari data mentah termasuk kalender, lag, rolling, dan cuaca."""
        data = self._sanitize_dataframe(df)
        feat = data.copy()
        if self.include_calendar_features and "timestamp" in feat.columns:
            ts = feat["timestamp"]
            hour = ts.dt.hour.astype(float)
            weekday = ts.dt.weekday.astype(float)
            feat["hour_sin"] = np.sin(2 * np.pi * hour / 24.0)
            feat["hour_cos"] = np.cos(2 * np.pi * hour / 24.0)
            feat["weekday_sin"] = np.sin(2 * np.pi * weekday / 7.0)
            feat["weekday_cos"] = np.cos(2 * np.pi * weekday / 7.0)
            feat["is_weekend"] = (weekday >= 5).astype(float)
            if self.holiday_dates:
                normalized_dates = ts.dt.strftime("%Y-%m-%d")
                feat["is_holiday"] = normalized_dates.isin(self.holiday_dates).astype(float)
            else:
                feat["is_holiday"] = 0.0
        if self.include_lag_features:
            for col in self.end_use_cols:
                for lag in self.lag_steps:
                    feat[f"{col}_lag_{lag}"] = feat[col].shift(lag)
        if self.include_rolling_features:
            for col in self.end_use_cols:
                for w in self.rolling_windows:
                    feat[f"{col}_roll_mean_{w}"] = feat[col].rolling(window=w, min_periods=1).mean()
                    feat[f"{col}_roll_std_{w}"] = feat[col].rolling(window=w, min_periods=1).std().fillna(0.0)
        for w_col in self.weather_feature_candidates:
            if w_col in feat.columns:
                feat[f"{w_col}_roll_mean_3"] = feat[w_col].rolling(window=3, min_periods=1).mean()
        feat = feat.replace([np.inf, -np.inf], np.nan).ffill().bfill().reset_index(drop=True)
        numeric_cols = [c for c in feat.columns if c != "timestamp"]
        for col in numeric_cols:
            feat[col] = pd.to_numeric(feat[col], errors="coerce").fillna(0.0)
        if fit:
            self._feature_cols = numeric_cols
        else:
            for col in self._feature_cols:
                if col not in feat.columns:
                    feat[col] = 0.0
            feat = feat[[c for c in feat.columns if c == "timestamp"] + self._feature_cols]
        return feat

    def _fit_scalers(self, feature_values: np.ndarray, target_values: np.ndarray) -> None:
        """Fitting parameter normalisasi fitur dan target sesuai scaler yang dipilih."""
        n_feat = int(feature_values.shape[1]) if feature_values.ndim == 2 else 0
        n_tgt = int(target_values.shape[1]) if target_values.ndim == 2 else 0
        if self.scaler_type == "standard":
            if feature_values.shape[0] == 0:
                # Guard: fallback aman untuk data kosong (hindari NaN/inf)
                self._feature_mean = np.zeros((n_feat,), dtype=float)
                self._feature_std = np.ones((n_feat,), dtype=float)
            else:
                self._feature_mean = feature_values.mean(axis=0)
                self._feature_std = feature_values.std(axis=0)
                self._feature_std[self._feature_std == 0] = 1.0
            if target_values.shape[0] == 0:
                # Guard: fallback aman untuk data kosong (hindari NaN/inf)
                self._target_mean = np.zeros((n_tgt,), dtype=float)
                self._target_std = np.ones((n_tgt,), dtype=float)
            else:
                self._target_mean = target_values.mean(axis=0)
                self._target_std = target_values.std(axis=0)
                self._target_std[self._target_std == 0] = 1.0
        else:
            if feature_values.shape[0] == 0:
                # Guard: fallback aman untuk data kosong (hindari NaN/inf)
                self._feature_min = np.zeros((n_feat,), dtype=float)
                self._feature_max = np.ones((n_feat,), dtype=float)
            else:
                self._feature_min = feature_values.min(axis=0)
                self._feature_max = feature_values.max(axis=0)
                f_range = self._feature_max - self._feature_min
                f_range[f_range == 0] = 1.0
                self._feature_max = self._feature_min + f_range
            if target_values.shape[0] == 0:
                # Guard: fallback aman untuk data kosong (hindari NaN/inf)
                self._target_min = np.zeros((n_tgt,), dtype=float)
                self._target_max = np.ones((n_tgt,), dtype=float)
            else:
                self._target_min = target_values.min(axis=0)
                self._target_max = target_values.max(axis=0)
                t_range = self._target_max - self._target_min
                t_range[t_range == 0] = 1.0
                self._target_max = self._target_min + t_range

    def _transform_features(self, values: np.ndarray) -> np.ndarray:
        """Mentransformasi fitur ke ruang skala model."""
        if self.scaler_type == "standard":
            if self._feature_mean is None or self._feature_std is None:
                raise RuntimeError("Feature scaler is not initialized")
            return (values - self._feature_mean) / self._feature_std
        if self._feature_min is None or self._feature_max is None:
            raise RuntimeError("Feature scaler is not initialized")
        return (values - self._feature_min) / (self._feature_max - self._feature_min)

    def _transform_targets(self, values: np.ndarray) -> np.ndarray:
        """Mentransformasi target ke ruang skala model."""
        if self.scaler_type == "standard":
            if self._target_mean is None or self._target_std is None:
                raise RuntimeError("Target scaler is not initialized")
            return (values - self._target_mean) / self._target_std
        if self._target_min is None or self._target_max is None:
            raise RuntimeError("Target scaler is not initialized")
        return (values - self._target_min) / (self._target_max - self._target_min)

    def _inverse_transform_targets(self, values: np.ndarray) -> np.ndarray:
        """Mengembalikan target dari ruang skala model ke skala asli."""
        if self.scaler_type == "standard":
            if self._target_mean is None or self._target_std is None:
                raise RuntimeError("Target scaler is not initialized")
            return values * self._target_std + self._target_mean
        if self._target_min is None or self._target_max is None:
            raise RuntimeError("Target scaler is not initialized")
        return values * (self._target_max - self._target_min) + self._target_min

    def _build_sequences(
        self,
        feature_values_scaled: np.ndarray,
        target_values_scaled: np.ndarray,
        horizon: int,
    ) -> tuple[np.ndarray, np.ndarray]:
        """Membuat sequence input-output untuk pelatihan forecasting multi-step."""
        if len(feature_values_scaled) <= self.sequence_length + horizon - 1:
            raise ValueError("Insufficient rows to create sequences")
        X_list = []
        y_list = []
        for i in range(self.sequence_length, len(feature_values_scaled) - horizon + 1):
            X_list.append(feature_values_scaled[i - self.sequence_length:i, :])
            next_targets = target_values_scaled[i:i + horizon, :]
            y_list.append(next_targets.reshape(-1))
        X = np.asarray(X_list, dtype=float)
        y = np.asarray(y_list, dtype=float)
        return X, y

    def make_sequences(self, df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        """Membentuk sequence ter-skala dari dataframe time-series multi-end-use."""
        feature_df = self._build_feature_frame(df, fit=True)
        feature_values = feature_df[self._feature_cols].values.astype(float)
        target_values = feature_df[self._target_cols].values.astype(float)
        self._fit_scalers(feature_values, target_values)
        xf = self._transform_features(feature_values)
        yt = self._transform_targets(target_values)
        return self._build_sequences(xf, yt, horizon=self.forecast_horizon)

    def build_lstm_model(self, input_shape: tuple[int, int], output_size: int):
        """Membangun model LSTM multi-output dengan output fleksibel.

        Menggunakan tf_keras (legacy Keras 2) jika tersedia untuk menghindari
        threading deadlock pada Keras 3 / macOS. Fallback ke tf.keras (Keras 3).

        Catatan:
        - input_shape dari numpy (X.shape[1], X.shape[2]) menghasilkan
          numpy int64, yang tidak diterima oleh tf_keras.layers.Input().
          Konversi eksplisit ke Python int dilakukan di sini.
        - tf_keras 2.17.0 memiliki bug: keras.utils.set_random_seed()
          menyebabkan TypeError: 'float' object cannot be interpreted as an integer
          dari Python random.randint() saat membangun Sequential.
          Oleh karena itu set_random_seed TIDAK dipanggil di sini.
          Random seed sudah diatur oleh caller (np.random.seed / random.seed).
        """
        keras = self._get_keras_module()
        # Konversi numpy int64 -> Python int untuk kompatibilitas tf_keras
        safe_shape = (int(input_shape[0]), int(input_shape[1]))
        # NOTE: Tidak memanggil keras.utils.set_random_seed() karena bug
        # tf_keras 2.17.0 yang menyebabkan TypeError saat membangun Sequential.
        # Random seed sudah diatur oleh caller.
        model = keras.Sequential(
            [
                keras.layers.Input(shape=safe_shape),
                keras.layers.LSTM(96),
                keras.layers.Dense(64, activation="relu"),
                keras.layers.Dense(output_size),
            ]
        )
        model.compile(optimizer="adam", loss="mse")
        return model

    @staticmethod
    def _get_keras_module():
        """Return the Keras module to use — prefers tf_keras (legacy Keras 2)."""
        try:
            import tf_keras as keras
            logger.info("Menggunakan tf_keras (legacy Keras 2) untuk backend LSTM")
            return keras
        except ImportError:
            logger.debug("tf_keras tidak tersedia, mencoba tf.keras...")
        try:
            import tensorflow as tf
            logger.info("Menggunakan tf.keras (TensorFlow %s) untuk backend LSTM", tf.__version__)
            return tf.keras
        except ImportError:
            raise ImportError(
                "TensorFlow tidak terinstall. LSTM backend tidak tersedia. "
                "Install TensorFlow: pip install tensorflow tf-keras"
            ) from None
        except Exception as e:
            raise ImportError(
                f"TensorFlow gagal dimuat: {type(e).__name__}: {e}. "
                f"LSTM backend tidak tersedia. "
                f"Coba install ulang: pip install --force-reinstall tensorflow tf-keras"
            ) from e

    def _fit_linear_sequence(
        self,
        Xn: np.ndarray,
        yn: np.ndarray,
        epochs: int,
        lr: float = 0.01,
    ) -> list[float]:
        """Melatih backend linear-sequence secara incremental dengan gradient descent."""
        rng = np.random.default_rng(self.random_seed)
        Xf = Xn.reshape(Xn.shape[0], -1)
        out_size = yn.shape[1]
        if self._linear_w is None or self._linear_b is None:
            self._linear_w = rng.normal(0, 0.05, size=(Xf.shape[1], out_size))
            self._linear_b = np.zeros((out_size,), dtype=float)
        loss_history = []
        n = max(1, Xf.shape[0])
        for epoch_idx in range(max(1, epochs)):
            pred = Xf @ self._linear_w + self._linear_b
            err = pred - yn
            grad_w = (2.0 / n) * Xf.T @ err
            grad_b = (2.0 / n) * err.sum(axis=0)
            self._linear_w -= lr * grad_w
            self._linear_b -= lr * grad_b
            mse = float(np.mean(err ** 2))
            logger.info("linear_sequence epoch=%s loss=%s", epoch_idx + 1, mse)
            loss_history.append(mse)
        return loss_history

    def _predict_linear_sequence(self, Xn: np.ndarray) -> np.ndarray:
        """Melakukan inferensi pada backend linear-sequence."""
        if self._linear_w is None or self._linear_b is None:
            raise RuntimeError("Linear sequence model is not trained")
        Xf = Xn.reshape(Xn.shape[0], -1)
        return Xf @ self._linear_w + self._linear_b

    def build_model(self, input_shape: tuple[int, int], output_size: int) -> str:
        """Memilih backend model (LSTM, linear-sequence, atau ensemble) berdasarkan konfigurasi."""
        if self.model_type == "ensemble":
            # Ensemble — load pre-trained models via singleton
            from forecasting.ensemble.ensemble_engine import get_ensemble_forecaster
            forecaster = get_ensemble_forecaster()
            forecaster.load_models()
            self.model = forecaster
            self.model_backend = "ensemble"
            return self.model_backend
        use_lstm = self.model_type in ("auto", "lstm")
        if use_lstm:
            try:
                self.model = self.build_lstm_model(input_shape=input_shape, output_size=output_size)
                self.model_backend = "lstm"
                logger.info("LSTM berhasil dibangun — backend=%s", self.model_backend)
                return self.model_backend
            except Exception as exc:
                logger.warning(
                    "LSTM gagal dibangun: %s: %s. "
                    "Fallback ke Linear Regression untuk model_type='%s'. "
                    "Install TensorFlow kompatibel untuk mengaktifkan LSTM. "
                    "Cek status via GET /api/models/status.",
                    type(exc).__name__, exc, self.model_type,
                )
        self.model_backend = "linear_sequence"
        self.model = None
        logger.info(
            "Menggunakan backend Linear Regression (model_type=%s, fallback=%s)",
            self.model_type,
            "yes" if use_lstm else "no",
        )
        return self.model_backend

    def _evaluate_metrics(self, y_true_scaled: np.ndarray, y_pred_scaled: np.ndarray) -> Dict[str, Any]:
        """Menghitung metrik evaluasi MAE, RMSE, dan MSE pada skala asli."""
        n_targets = len(self._target_cols)
        true_2d = y_true_scaled.reshape(-1, n_targets)
        pred_2d = y_pred_scaled.reshape(-1, n_targets)
        true_inv = self._inverse_transform_targets(true_2d)
        pred_inv = self._inverse_transform_targets(pred_2d)
        err = pred_inv - true_inv
        mse_per = np.mean(err ** 2, axis=0)
        rmse_per = np.sqrt(mse_per)
        mae_per = np.mean(np.abs(err), axis=0)
        metrics = {
            "MSE": {c: float(v) for c, v in zip(self._target_cols, mse_per)},
            "RMSE": {c: float(v) for c, v in zip(self._target_cols, rmse_per)},
            "MAE": {c: float(v) for c, v in zip(self._target_cols, mae_per)},
            "overall": {
                "MSE": float(np.mean(mse_per)),
                "RMSE": float(np.mean(rmse_per)),
                "MAE": float(np.mean(mae_per)),
            },
        }
        logger.info("evaluation metrics=%s", metrics["overall"])
        return metrics

    def train(
        self,
        df: pd.DataFrame,
        epochs: int = 20,
        batch_size: int = 32,
        verbose: int = 0,
        validation_split: float = 0.1,
        patience: int = 5,
    ) -> Dict[str, Any]:
        """Melatih model forecasting multi-end-use dengan evaluasi metrik lengkap."""
        if self.model_type == "ensemble":
            # Ensemble — models are pre-trained; no training needed
            feature_df = self._build_feature_frame(df, fit=True)
            feature_values = feature_df[self._feature_cols].values.astype(float)
            target_values = feature_df[self._target_cols].values.astype(float)
            self._fit_scalers(feature_values, target_values)
            self.build_model(input_shape=(0, 0), output_size=0)
            self.history_df = df.copy().reset_index(drop=True)
            return {
                "backend": "ensemble",
                "loss_history": [],
                "n_sequences": 0,
                "forecast_horizon": self.forecast_horizon,
                "metrics": {"MSE": {}, "RMSE": {}, "MAE": {}, "overall": {"MSE": 0.0, "RMSE": 0.0, "MAE": 0.0}},
            }
        feature_df = self._build_feature_frame(df, fit=True)
        feature_values = feature_df[self._feature_cols].values.astype(float)
        target_values = feature_df[self._target_cols].values.astype(float)
        self._fit_scalers(feature_values, target_values)
        xf = self._transform_features(feature_values)
        yt = self._transform_targets(target_values)
        X, y = self._build_sequences(xf, yt, horizon=self.forecast_horizon)
        backend = self.build_model(input_shape=(X.shape[1], X.shape[2]), output_size=y.shape[1])
        if backend == "lstm":
            keras = self._get_keras_module()

            class _LogEpoch(keras.callbacks.Callback):
                def on_epoch_end(self, epoch, logs=None):
                    logs = logs or {}
                    val = logs.get("val_loss", "N/A")
                    logger.info("lstm epoch=%s loss=%s val_loss=%s", epoch + 1, logs.get("loss"), val)

            callbacks: list[keras.callbacks.Callback] = [_LogEpoch()]
            fit_kwargs: Dict[str, Any] = {
                "epochs": epochs,
                "batch_size": batch_size,
                "verbose": verbose,
                "callbacks": callbacks,
            }
            if validation_split > 0:
                fit_kwargs["validation_split"] = min(0.5, max(0.05, float(validation_split)))
                callbacks.insert(
                    0,
                    keras.callbacks.EarlyStopping(
                        monitor="val_loss",
                        patience=max(1, int(patience)),
                        restore_best_weights=True,
                    ),
                )
            hist = self.model.fit(X, y, **fit_kwargs)
            loss_hist = [float(v) for v in hist.history.get("loss", [])]
            y_pred = self.model.predict(X, verbose=0)
        else:
            effective_epochs = max(5, epochs)
            loss_hist = self._fit_linear_sequence(X, y, epochs=effective_epochs, lr=0.01)
            y_pred = self._predict_linear_sequence(X)
        metrics = self._evaluate_metrics(y, y_pred)
        self.history_df = df.copy().reset_index(drop=True)
        return {
            "backend": backend,
            "loss_history": loss_hist,
            "n_sequences": int(X.shape[0]),
            "forecast_horizon": self.forecast_horizon,
            "metrics": metrics,
        }

    def _predict_from_recent_df(self, recent_df: pd.DataFrame) -> np.ndarray:
        """Menghasilkan prediksi ter-skala dari jendela data terbaru."""
        feature_df = self._build_feature_frame(recent_df, fit=False)
        if len(feature_df) < self.sequence_length:
            raise ValueError("Insufficient rows for forecasting")
        x_last = feature_df[self._feature_cols].values.astype(float)[-self.sequence_length:, :][None, :, :]
        xn = self._transform_features(x_last.reshape(-1, x_last.shape[-1])).reshape(x_last.shape)
        if self.model_backend == "lstm":
            yn_pred = self.model.predict(xn, verbose=0)
        elif self.model_backend == "linear_sequence":
            yn_pred = self._predict_linear_sequence(xn)
        elif self.model_backend == "ensemble":
            # Ensemble — predict from raw P_AVE values using lag features
            # (the ensemble model was trained on 96-lag features of raw P_AVE)
            lag = 96
            # Use the last lag values of each end-use column
            raw_df = self._sanitize_dataframe(recent_df)
            n_targets = len(self._target_cols)
            horizon = self.forecast_horizon
            preds = []
            for col in self._target_cols:
                values = raw_df[col].values.astype(float)
                if len(values) < lag:
                    # Pad with the first value if insufficient
                    pad = np.full(lag - len(values), values[0] if len(values) > 0 else 0.0)
                    lag_features = np.concatenate([pad, values])
                else:
                    lag_features = values[-lag:]
                p = self.model.predict(lag_features, horizon)
                preds.append(p)
            # Raw predictions shape: (horizon, n_targets)
            raw_preds = np.column_stack(preds)  # (horizon, n_targets)
            # Scale raw predictions to match the method contract (return scaled values).
            # forecast_multi_step() applies _inverse_transform_targets() on the result,
            # so we must return values in scaled space to avoid double-scaling.
            scaled_preds = self._transform_targets(raw_preds)
            yn_pred = scaled_preds.flatten()  # (horizon * n_targets,)
        else:
            raise RuntimeError("Model is not trained")
        return yn_pred

    def forecast_multi_step(
        self,
        recent_df: pd.DataFrame,
        horizon: Optional[int] = None,
        timestamp: Optional[pd.Timestamp] = None,
    ) -> MultiStepForecastResult:
        """Melakukan prediksi multi-step per end-use untuk horizon yang diminta."""
        use_horizon = int(horizon or self.forecast_horizon)
        if use_horizon < 1 or use_horizon > self.forecast_horizon:
            raise ValueError(f"horizon must be between 1 and {self.forecast_horizon}")
        yn_pred = self._predict_from_recent_df(recent_df)
        pred_2d = yn_pred.reshape(-1, self.forecast_horizon, len(self._target_cols))[0]
        pred_inv = self._inverse_transform_targets(pred_2d)
        pred_inv = pred_inv[:use_horizon, :]
        values = [{c: float(v) for c, v in zip(self._target_cols, row)} for row in pred_inv]
        start_ts = timestamp
        if start_ts is None and "timestamp" in recent_df.columns and len(recent_df["timestamp"]) > 0:
            try:
                start_ts = pd.to_datetime(recent_df["timestamp"].iloc[-1]) + pd.Timedelta(hours=1)
            except Exception:
                start_ts = None
        logger.info("forecast horizon=%s values=%s", use_horizon, values)
        return MultiStepForecastResult(start_timestamp=start_ts, horizon=use_horizon, values=values)

    def forecast_next(self, recent_df: pd.DataFrame, timestamp: Optional[pd.Timestamp] = None) -> ForecastResult:
        """Shortcut prediksi satu langkah ke depan."""
        multi = self.forecast_multi_step(recent_df=recent_df, horizon=1, timestamp=timestamp)
        return ForecastResult(timestamp=multi.start_timestamp, values=multi.values[0])

    def rolling_retrain(
        self,
        new_data: pd.DataFrame,
        retrain_window: int = 720,
        epochs: int = 2,
        batch_size: int = 32,
        verbose: int = 0,
        validation_split: float = 0.0,
        incremental: bool = True,
    ) -> Dict[str, Any]:
        """Memperbarui model dengan data baru melalui incremental atau full retrain."""
        if new_data is None or len(new_data) == 0:
            new_clean = pd.DataFrame(columns=self.history_df.columns if len(self.history_df.columns) > 0 else self.end_use_cols)
            merged = self.history_df.copy()
        else:
            new_clean = new_data.copy()
            self._validate_columns(new_data)
            merged = pd.concat([self.history_df, new_clean], ignore_index=True)
        if retrain_window > 0:
            merged = merged.tail(retrain_window).reset_index(drop=True)
        self.history_df = merged
        try:
            feature_df = self._build_feature_frame(self.history_df, fit=(self.model_backend is None))
        except Exception:
            return {"retrained": False, "reason": "insufficient_data"}
        if len(feature_df) <= self.sequence_length + self.forecast_horizon:
            return {"retrained": False, "reason": "insufficient_data"}
        if incremental and self.model_backend == "linear_sequence" and self._linear_w is not None:
            feat_vals = feature_df[self._feature_cols].values.astype(float)
            tgt_vals = feature_df[self._target_cols].values.astype(float)
            xf = self._transform_features(feat_vals)
            yt = self._transform_targets(tgt_vals)
            X, y = self._build_sequences(xf, yt, horizon=self.forecast_horizon)
            k_seed = len(new_clean) if len(new_clean) > 0 else self.sequence_length
            k = min(max(8, k_seed), len(X))
            X_inc = X[-k:]
            y_inc = y[-k:]
            loss_hist = self._fit_linear_sequence(X_inc, y_inc, epochs=max(1, epochs), lr=0.005)
            pred = self._predict_linear_sequence(X_inc)
            metrics = self._evaluate_metrics(y_inc, pred)
            return {
                "retrained": True,
                "mode": "incremental",
                "train_info": {
                    "backend": self.model_backend,
                    "loss_history": loss_hist,
                    "n_sequences": int(len(X_inc)),
                    "forecast_horizon": self.forecast_horizon,
                    "metrics": metrics,
                },
            }
        train_info = self.train(
            self.history_df,
            epochs=epochs,
            batch_size=batch_size,
            verbose=verbose,
            validation_split=validation_split,
            patience=max(2, epochs // 2),
        )
        return {"retrained": True, "mode": "full_or_finetune", "train_info": train_info}

    def update_from_feature_store(
        self,
        feature_store_df: pd.DataFrame,
        retrain_window: int = 720,
        epochs: int = 2,
        batch_size: int = 32,
        verbose: int = 0,
        validation_split: float = 0.0,
        incremental: bool = True,
    ) -> Dict[str, Any]:
        """Integrasi batch real-time feature store untuk rolling retrain model."""
        return self.rolling_retrain(
            new_data=feature_store_df,
            retrain_window=retrain_window,
            epochs=epochs,
            batch_size=batch_size,
            verbose=verbose,
            validation_split=validation_split,
            incremental=incremental,
        )

    def update_stream(
        self,
        sensor_row: Dict[str, Any] | pd.Series,
        retrain_every: int = 24,
        retrain_window: int = 720,
        epochs: int = 1,
        batch_size: int = 32,
        verbose: int = 0,
        validation_split: float = 0.0,
    ) -> Dict[str, Any]:
        """Update streaming satu event sensor dan kembalikan forecast terbaru."""
        if isinstance(sensor_row, pd.Series):
            row = sensor_row.to_dict()
        else:
            row = dict(sensor_row)
        row_df = pd.DataFrame([row])
        self._validate_columns(row_df)
        self.history_df = pd.concat([self.history_df, row_df], ignore_index=True)
        if retrain_window > 0:
            self.history_df = self.history_df.tail(retrain_window).reset_index(drop=True)
        self._updates_since_retrain += 1
        retrain_result = {"retrained": False}
        min_rows = self.sequence_length + self.forecast_horizon
        if self.model_backend is None and len(self.history_df) >= min_rows:
            train_info = self.train(self.history_df, epochs=max(2, epochs), batch_size=batch_size, verbose=verbose, validation_split=validation_split)
            retrain_result = {"retrained": True, "mode": "initial_train", "train_info": train_info}
            self._updates_since_retrain = 0
        elif len(self.history_df) >= min_rows and self._updates_since_retrain >= retrain_every:
            retrain_result = self.rolling_retrain(
                new_data=pd.DataFrame(columns=self.history_df.columns),
                retrain_window=retrain_window,
                epochs=epochs,
                batch_size=batch_size,
                verbose=verbose,
                validation_split=validation_split,
                incremental=True,
            )
            retrain_result["mode"] = "scheduled_incremental"
            self._updates_since_retrain = 0
        forecast = None
        if len(self.history_df) >= self.sequence_length and self.model_backend is not None:
            forecast = self.forecast_next(self.history_df).values
        return {"forecast": forecast, "train_update": retrain_result}


def simulate_multi_end_use_dataset(periods: int = 24 * 14, freq: str = "h", seed: int = 7) -> pd.DataFrame:
    """Membuat data simulasi multi-end-use lengkap dengan fitur cuaca sintetis."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range(start="2026-01-01", periods=periods, freq=freq)
    t = np.arange(periods, dtype=float)
    hour = (t % 24) / 24.0
    day = (t % (24 * 7)) / (24 * 7)
    temperature = 29 + 6 * np.sin(2 * np.pi * hour) + 1.2 * rng.normal(size=periods)
    humidity = 70 - 8 * np.sin(2 * np.pi * hour) + 1.5 * rng.normal(size=periods)
    wind_speed = 2.5 + 1.4 * np.sin(2 * np.pi * day) + 0.5 * rng.normal(size=periods)
    ghi = np.clip(700 * np.sin(np.pi * hour), 0, None) + 20 * rng.normal(size=periods)
    hvac = 55 + 1.1 * np.clip(temperature - 24, 0, None) * 4 + 4 * np.sin(2 * np.pi * hour) + 4 * rng.normal(size=periods)
    lighting = 18 + 0.8 * np.clip(1 - np.sin(np.pi * hour), 0, None) * 15 + 2 * rng.normal(size=periods)
    pump = 13 + 0.06 * np.clip(ghi, 0, None) + 2.2 * np.sin(2 * np.pi * (hour + 0.2)) + 2 * rng.normal(size=periods)
    df = pd.DataFrame(
        {
            "timestamp": idx,
            "HVAC": np.clip(hvac, 1, None),
            "Lighting": np.clip(lighting, 1, None),
            "Pump": np.clip(pump, 1, None),
            "temperature": temperature,
            "humidity": humidity,
            "wind_speed": wind_speed,
            "ghi": np.clip(ghi, 0, None),
        }
    )
    return df


def run_forecasting_demo(
    sequence_length: int = 24,
    forecast_horizon: int = 6,
    epochs: int = 8,
    batch_size: int = 16,
    verbose: int = 0,
) -> Dict[str, Any]:
    """Menjalankan contoh end-to-end training, multi-step forecast, dan rolling update."""
    df = simulate_multi_end_use_dataset()
    model = MultiEndUseForecaster(
        end_use_cols=["HVAC", "Lighting", "Pump"],
        sequence_length=sequence_length,
        forecast_horizon=forecast_horizon,
        model_type="auto",
        scaler_type="standard",
    )
    train_info = model.train(df, epochs=epochs, batch_size=batch_size, verbose=verbose, validation_split=0.15, patience=4)
    next_forecast = model.forecast_next(df).values
    multi_step_forecast = model.forecast_multi_step(df, horizon=min(6, forecast_horizon)).values
    new_rows = simulate_multi_end_use_dataset(periods=12, seed=21)[["timestamp", "HVAC", "Lighting", "Pump", "temperature", "humidity", "wind_speed", "ghi"]]
    rolling_info = model.rolling_retrain(
        new_rows,
        retrain_window=24 * 14,
        epochs=max(2, epochs // 3),
        batch_size=batch_size,
        verbose=verbose,
        incremental=True,
    )
    return {
        "train_info": train_info,
        "next_forecast": next_forecast,
        "multi_step_forecast": multi_step_forecast,
        "rolling_info": rolling_info,
    }
