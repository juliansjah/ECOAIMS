from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import psutil

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


class StreamForecastPayload(BaseModel):
    stream_id: str = Field(default="default")
    sensor_row: dict[str, Any]
    end_use_cols: list[str] = Field(default_factory=lambda: ["HVAC", "Lighting", "Pump"])
    sequence_length: int = 24
    forecast_horizon: int = 1
    model_type: str = "auto"
    scaler_type: str = "standard"
    retrain_every: int = 1
    retrain_window: int = 720
    epochs: int = 1
    batch_size: int = 32
    verbose: int = 0
    validation_split: float = 0.0
    patience: int = 3
    bootstrap_rows: list[dict[str, Any]] | None = None


class StreamResetPayload(BaseModel):
    stream_id: str = Field(default="default")


class MultiStepForecastPayload(StreamForecastPayload):
    horizon: int = 6


def get_project_root() -> Path:
    """Cari root proyek dengan mencari folder 'scripts' atau file 'requirements.txt'.

    Strategy:
      1. Mulai dari direktori tempat file ini berada (api/routes/ai/).
      2. Naik ke parent directories satu per satu.
      3. Kembalikan parent pertama yang memiliki subfolder ``scripts/``
         ATAU file ``requirements.txt``.
      4. Fallback ke hardcoded depth 4 jika penanda tidak ditemukan.
    """
    current = Path(__file__).resolve()
    for parent in current.parents:
        if (parent / "scripts").exists() or (parent / "requirements.txt").exists():
            return parent
    # fallback ── asumsi struktur: <root>/api/routes/ai/forecasting.py
    return current.parent.parent.parent.parent


def _train_via_subprocess(
    *,
    model: Any,
    bootstrap_rows: list[dict[str, Any]],
    end_use_cols: list[str],
    sequence_length: int,
    forecast_horizon: int,
    model_type: str,
    scaler_type: str,
    epochs: int,
    batch_size: int,
    verbose: int,
    validation_split: float,
    patience: int,
) -> None:
    """Melatih model LSTM melalui subprocess terpisah untuk menghindari macOS threading deadlock.

    TensorFlow harus di-import SEBELUM pandas/numpy dalam proses yang sama.
    Karena uvicorn worker sudah memuat pandas/numpy saat startup, kita spawn
    subprocess baru yang meng-import TensorFlow terlebih dahulu.

    Path ke LSTM script di-resolve secara dinamis menggunakan :func:`get_project_root`
    agar kompatibel dengan struktur proyek di Docker maupun macOS lokal.
    """
    # ── Memory monitoring before LSTM training ────────────────────────────
    mem_before = psutil.virtual_memory()
    logger.info(
        "Memory before LSTM subprocess: total=%.1fGB, used=%.1fGB, percent=%.1f%%",
        mem_before.total / (1024**3),
        mem_before.used / (1024**3),
        mem_before.percent,
    )

    # ── Resolve path ke lstm_subprocess_train.py ──────────────────────────
    BASE_DIR = get_project_root()
    LSTM_SCRIPT = BASE_DIR / "scripts" / "lstm_subprocess_train.py"

    if not LSTM_SCRIPT.exists():
        raise FileNotFoundError(
            f"LSTM training script not found at {LSTM_SCRIPT}. "
            "Ensure 'scripts/lstm_subprocess_train.py' exists in the project root."
        )

    params = {
        "end_use_cols": end_use_cols,
        "sequence_length": sequence_length,
        "forecast_horizon": forecast_horizon,
        "model_type": model_type,
        "scaler_type": scaler_type,
        "bootstrap_rows": bootstrap_rows,
        "epochs": epochs,
        "batch_size": batch_size,
        "verbose": verbose,
        "validation_split": validation_split,
        "patience": patience,
    }

    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", prefix="lstm_input_", delete=False) as f_in:
        json.dump(params, f_in)
        input_path = f_in.name

    output_path = input_path.replace("lstm_input_", "lstm_output_")

    try:
        # Gunakan sys.executable (python interpreter yang sama dengan proses induk)
        # agar kompatibel di Docker maupun virtual environment lokal.
        python_exe = sys.executable or "python3"

        result = subprocess.run(
            [python_exe, str(LSTM_SCRIPT), input_path, output_path],
            capture_output=True,
            text=True,
            timeout=300,
            env=os.environ.copy(),
        )

        # ── Memory monitoring after LSTM training ─────────────────────────────
        mem_after = psutil.virtual_memory()
        logger.info(
            "Memory after LSTM subprocess: used=%.1fGB, percent=%.1f%%",
            mem_after.used / (1024**3),
            mem_after.percent,
        )
        logger.info("Memory change: %d bytes", mem_after.used - mem_before.used)

        if result.returncode != 0:
            logger.error("LSTM subprocess stderr: %s", result.stderr)
            raise RuntimeError(
                f"LSTM training failed (exit={result.returncode}): "
                f"{result.stderr.strip() or result.stdout.strip()}"
            )

        if not os.path.isfile(output_path):
            raise RuntimeError("subprocess did not produce output file")

        with open(output_path, "r") as f:
            output = json.load(f)

        if not output.get("success"):
            error_msg = output.get("error", "unknown error")
            logger.error("LSTM training failed: %s", error_msg)
            raise RuntimeError(f"LSTM training failed: {error_msg}")

        # Update the model's backend and loss history
        model.model_backend = output.get("backend")
        model._loss_history = output.get("loss_history", [])

    except subprocess.TimeoutExpired:
        logger.error("LSTM training timeout after 300 seconds")
        raise RuntimeError("LSTM training timed out after 300 seconds")
    except Exception as e:
        logger.error("LSTM subprocess error: %s", str(e))
        raise RuntimeError(f"LSTM subprocess error: {e}")
    finally:
        for p in [input_path, output_path]:
            try:
                if os.path.isfile(p):
                    os.unlink(p)
            except OSError:
                pass


def _build_fallback_warning(model_type: str, backend: str | None) -> str | None:
    """Membangun pesan peringatan jika LSTM gagal dan terjadi fallback."""
    if model_type in ("lstm", "auto") and backend == "linear_sequence":
        return (
            "LSTM gagal dimuat, fallback ke Linear Regression. "
            "Install TensorFlow kompatibel untuk mengaktifkan LSTM. "
            "Cek status via GET /api/models/status."
        )
    return None


def register_forecasting_routes(app: FastAPI, *, forecast_registry: Any, dashboard_service: Any, contract_version: str, contract_hash: str, logger: Any) -> None:
    @app.post("/ai/forecast/multi-end-use")
    def forecast_multi_end_use(payload: StreamForecastPayload):
        if payload.sequence_length < 1:
            raise HTTPException(status_code=400, detail="sequence_length must be >= 1")
        if payload.forecast_horizon < 1:
            raise HTTPException(status_code=400, detail="forecast_horizon must be >= 1")
        if payload.retrain_every < 1:
            raise HTTPException(status_code=400, detail="retrain_every must be >= 1")
        if payload.retrain_window < 1:
            raise HTTPException(status_code=400, detail="retrain_window must be >= 1")
        if payload.model_type not in ("auto", "lstm", "linear", "ensemble"):
            raise HTTPException(status_code=400, detail="model_type must be auto, lstm, linear, or ensemble")
        if payload.scaler_type not in ("standard", "minmax"):
            raise HTTPException(status_code=400, detail="scaler_type must be standard or minmax")

        model = forecast_registry.get_or_create(
            stream_id=payload.stream_id,
            end_use_cols=payload.end_use_cols,
            sequence_length=payload.sequence_length,
            forecast_horizon=payload.forecast_horizon,
            model_type=payload.model_type,
            scaler_type=payload.scaler_type,
        )
        if payload.bootstrap_rows and model.model_backend is None:
            try:
                import pandas as pd

                bootstrap_df = pd.DataFrame(payload.bootstrap_rows)
                if len(bootstrap_df) > payload.sequence_length:
                    # Gunakan subprocess untuk LSTM agar tidak terkena macOS threading deadlock
                    # (TensorFlow harus di-import sebelum pandas/numpy dalam proses yang sama)
                    if payload.model_type in ("lstm", "auto"):
                        _train_via_subprocess(
                            model=model,
                            bootstrap_rows=payload.bootstrap_rows,
                            end_use_cols=payload.end_use_cols,
                            sequence_length=payload.sequence_length,
                            forecast_horizon=payload.forecast_horizon,
                            model_type=payload.model_type,
                            scaler_type=payload.scaler_type,
                            epochs=payload.epochs,
                            batch_size=payload.batch_size,
                            verbose=payload.verbose,
                            validation_split=payload.validation_split,
                            patience=payload.patience,
                        )
                    else:
                        model.train(
                            bootstrap_df,
                            epochs=payload.epochs,
                            batch_size=payload.batch_size,
                            verbose=payload.verbose,
                            validation_split=payload.validation_split,
                            patience=payload.patience,
                        )
            except Exception as e:
                raise HTTPException(status_code=400, detail=f"invalid bootstrap_rows: {e}")

        try:
            result = model.update_stream(
                sensor_row=payload.sensor_row,
                retrain_every=payload.retrain_every,
                retrain_window=payload.retrain_window,
                epochs=payload.epochs,
                batch_size=payload.batch_size,
                verbose=payload.verbose,
                validation_split=payload.validation_split,
            )
        except Exception as e:
            raise HTTPException(status_code=400, detail=str(e))
        dashboard_service.update_forecast(
            stream_id=payload.stream_id,
            actual_row=payload.sensor_row,
            forecast_row=result.get("forecast"),
        )
        warning = _build_fallback_warning(payload.model_type, model.model_backend)
        return {
            "contract_manifest_id": "forecast_multi_end_use_contract",
            "contract_manifest_version": contract_version,
            "contract_manifest_hash": contract_hash,
            "stream_id": payload.stream_id,
            "backend": model.model_backend,
            "history_size": int(len(model.history_df)),
            "forecast": result.get("forecast"),
            "train_update": result.get("train_update"),
        } | ({"warning": warning} if warning else {})

    # ── Endpoint batch untuk kompatibilitas dengan frontend ────────────────
    # Frontend mengirim POST /ai/forecast/batch dengan body JSON:
    #   {"data": [{"HVAC": 45.2, ...}, ...], "horizon": 24}
    # Gunakan async def + Request langsung untuk menghindari error 422.
    @app.post("/ai/forecast/batch")
    async def forecast_batch(request: Request):
        """Menerima data historis dan horizon, mengembalikan forecast.

        Endpoint sederhana yang menggunakan linear regression untuk validasi.
        Frontend mengirim {"data": [...], "horizon": n}.
        """
        try:
            body = await request.json()
        except Exception:
            raise HTTPException(status_code=400, detail="invalid JSON body")

        data = body.get("data")
        horizon = body.get("horizon", 24)

        if not data or not isinstance(data, list):
            raise HTTPException(status_code=400, detail="data must be a non-empty array")
        if not isinstance(horizon, int) or horizon < 1:
            raise HTTPException(status_code=400, detail="horizon must be >= 1")

        # ── Simple linear regression forecast ──────────────────────────────
        import pandas as pd
        import numpy as np

        df = pd.DataFrame(data)
        numeric_cols = [c for c in df.columns if c not in ('timestamp', 'datetime') and pd.api.types.is_numeric_dtype(df[c])]
        if not numeric_cols:
            numeric_cols = ["HVAC", "Lighting", "Pump"]

        forecast_result = {}

        for col in numeric_cols:
            series = df[col].dropna().values
            if len(series) < 2:
                forecast_result[col] = float(series[-1]) if len(series) > 0 else 0.0
                continue

            # Simple linear regression: fit line y = a*x + b
            x = np.arange(len(series), dtype=float)
            y = series.astype(float)
            A = np.vstack([x, np.ones_like(x)]).T
            a, b = np.linalg.lstsq(A, y, rcond=None)[0]

            # Forecast next `horizon` steps
            preds = [float(a * (len(series) + i) + b) for i in range(horizon)]
            forecast_result[col] = preds

        # ── Build response ─────────────────────────────────────────────────
        return {
            "status": "success",
            "backend": "linear_regression",
            "forecast": forecast_result,
            "horizon": horizon,
            "columns": numeric_cols,
        }


    @app.post("/ai/forecast/multi-end-use/multi-step")
    def forecast_multi_end_use_multi_step(payload: MultiStepForecastPayload):
        if payload.horizon < 1:
            raise HTTPException(status_code=400, detail="horizon must be >= 1")
        if payload.horizon > payload.forecast_horizon:
            raise HTTPException(status_code=400, detail="horizon must be <= forecast_horizon")
        if payload.sequence_length < 1:
            raise HTTPException(status_code=400, detail="sequence_length must be >= 1")
        if payload.forecast_horizon < 1:
            raise HTTPException(status_code=400, detail="forecast_horizon must be >= 1")
        if payload.retrain_every < 1:
            raise HTTPException(status_code=400, detail="retrain_every must be >= 1")
        if payload.retrain_window < 1:
            raise HTTPException(status_code=400, detail="retrain_window must be >= 1")
        if payload.model_type not in ("auto", "lstm", "linear", "ensemble"):
            raise HTTPException(status_code=400, detail="model_type must be auto, lstm, linear, or ensemble")
        if payload.scaler_type not in ("standard", "minmax"):
            raise HTTPException(status_code=400, detail="scaler_type must be standard or minmax")

        model = forecast_registry.get_or_create(
            stream_id=payload.stream_id,
            end_use_cols=payload.end_use_cols,
            sequence_length=payload.sequence_length,
            forecast_horizon=payload.forecast_horizon,
            model_type=payload.model_type,
            scaler_type=payload.scaler_type,
        )
        if payload.bootstrap_rows and model.model_backend is None:
            try:
                import pandas as pd

                bootstrap_df = pd.DataFrame(payload.bootstrap_rows)
                if len(bootstrap_df) > payload.sequence_length:
                    # Gunakan subprocess untuk LSTM agar tidak terkena macOS threading deadlock
                    if payload.model_type in ("lstm", "auto"):
                        _train_via_subprocess(
                            model=model,
                            bootstrap_rows=payload.bootstrap_rows,
                            end_use_cols=payload.end_use_cols,
                            sequence_length=payload.sequence_length,
                            forecast_horizon=payload.forecast_horizon,
                            model_type=payload.model_type,
                            scaler_type=payload.scaler_type,
                            epochs=payload.epochs,
                            batch_size=payload.batch_size,
                            verbose=payload.verbose,
                            validation_split=payload.validation_split,
                            patience=payload.patience,
                        )
                    else:
                        model.train(
                            bootstrap_df,
                            epochs=payload.epochs,
                            batch_size=payload.batch_size,
                            verbose=payload.verbose,
                            validation_split=payload.validation_split,
                            patience=payload.patience,
                        )
            except Exception as e:
                raise HTTPException(status_code=400, detail=f"invalid bootstrap_rows: {e}")

        try:
            result = model.update_stream(
                sensor_row=payload.sensor_row,
                retrain_every=payload.retrain_every,
                retrain_window=payload.retrain_window,
                epochs=payload.epochs,
                batch_size=payload.batch_size,
                verbose=payload.verbose,
                validation_split=payload.validation_split,
            )
        except Exception as e:
            raise HTTPException(status_code=400, detail=str(e))

        multi_values: list[dict[str, float]] = []
        multi_start: str | None = None
        try:
            multi = model.forecast_multi_step(model.history_df, horizon=payload.horizon)
            multi_values = multi.values
            multi_start = multi.start_timestamp.isoformat() if multi.start_timestamp is not None else None
        except Exception:
            multi_values = []
            multi_start = None
        dashboard_service.update_forecast(
            stream_id=payload.stream_id,
            actual_row=payload.sensor_row,
            forecast_row=result.get("forecast"),
        )
        warning = _build_fallback_warning(payload.model_type, model.model_backend)
        return {
            "contract_manifest_id": "forecast_multi_end_use_multi_step_contract",
            "contract_manifest_version": contract_version,
            "contract_manifest_hash": contract_hash,
            "stream_id": payload.stream_id,
            "backend": model.model_backend,
            "history_size": int(len(model.history_df)),
            "horizon": payload.horizon,
            "forecast_multi_step": multi_values,
            "forecast_start_timestamp": multi_start,
            "train_update": result.get("train_update"),
        } | ({"warning": warning} if warning else {})

    @app.post("/ai/forecast/multi-end-use/reset")
    def reset_multi_end_use_stream(payload: StreamResetPayload):
        existed = forecast_registry.reset(payload.stream_id)
        return {
            "contract_manifest_id": "forecast_multi_end_use_reset_contract",
            "contract_manifest_version": contract_version,
            "contract_manifest_hash": contract_hash,
            "stream_id": payload.stream_id,
            "reset": True,
            "stream_existed": existed,
        }

    @app.get("/dashboard/forecast")
    def dashboard_forecast(stream_id: str = Query(default="default")):
        logger.info("api_request endpoint=/dashboard/forecast stream_id=%s", stream_id)
        data = dashboard_service.get_forecast_payload(stream_id=stream_id)
        logger.info("api_response endpoint=/dashboard/forecast stream_id=%s history_size=%s", stream_id, data.get("history_size"))
        data = {"contract_manifest_id": "dashboard_forecast_contract", "contract_manifest_version": contract_version, "contract_manifest_hash": contract_hash, **data}
        return JSONResponse(content=data)
