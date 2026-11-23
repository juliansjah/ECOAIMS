"""
api/routes/precooling_ai_api.py — Precooling AI Decision Endpoint

GET  /api/v5/precooling/ai-decision/status  → model load status
POST /api/v5/precooling/ai-decision         → AI advisory recommendation

Rules:
- Models loaded lazily from precooling/ai_artifacts/
- If model files missing → rule-based fallback (no crash)
- Engine files (service.py, optimizer.py, contracts.py) are NOT touched.
"""

from __future__ import annotations

import json
import logging
import math
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any

import numpy as np
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

logger = logging.getLogger("api.precooling_ai_api")

# ---------------------------------------------------------------------------
# Paths to trained artifacts
# ---------------------------------------------------------------------------
_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_ARTIFACTS_DIR = _PROJECT_ROOT / "precooling" / "ai_artifacts"
_TRIGGER_PATH  = _ARTIFACTS_DIR / "precooling_trigger_model.joblib"
_SETPOINT_PATH = _ARTIFACTS_DIR / "precooling_setpoint_model.joblib"
_METRICS_PATH  = _ARTIFACTS_DIR / "precooling_ai_metrics.json"

# ---------------------------------------------------------------------------
# Constants (must match training script)
# ---------------------------------------------------------------------------
_PRECOOL_START_HR = 6
_PRECOOL_END_HR   = 8  # exclusive
_OCCUPANCY_HR     = 8
_TEMP_THRESHOLD_C = 27.0


# ═══════════════════════════════════════════════════════════════════════════
# Pydantic Schemas
# ═══════════════════════════════════════════════════════════════════════════

class PrecoolingAIInput(BaseModel):
    """Input contract for the Precooling AI decision endpoint."""
    timestamp: str = Field(..., description="ISO-8601 datetime string")
    suhu_jam: float = Field(..., ge=-10, le=60, description="Hourly outdoor temperature in °C")
    kWh_per_jam: float = Field(..., ge=0, description="Hourly energy consumption in kWh")
    tipe_hari: str = Field(..., description="Day type: weekday, friday, saturday, sunday, holiday")
    musim: str = Field(default="", description="Season: kemarau, hujan, etc.")
    tft_p50: float | None = Field(default=None, ge=0, description="TFT forecast P50 (optional)")
    tft_p10: float | None = Field(default=None, ge=0, description="TFT forecast P10 (optional)")
    tft_p90: float | None = Field(default=None, ge=0, description="TFT forecast P90 (optional)")
    daily_load_mean: float | None = Field(default=None, ge=0, description="Daily mean load (optional)")


class PrecoolingAIOutput(BaseModel):
    """Output contract — advisory only, NOT a control command."""
    should_precool: bool
    confidence: float = Field(..., ge=0, le=1)
    target_setpoint_c: float | None = Field(default=None, description="Advised setpoint °C (if should_precool)")
    is_precooling_window: bool
    mode: str = Field(default="pre_occupancy", description="Mode: pre_occupancy or idle")
    thermal_comfort_standard: str = Field(default="not_applied", description="PMV/PPD is not enforced in Mode 1")
    advisory_note: str = ""
    fallback_used: bool = False
    model_version: str = "phase1"


class AIStatusResponse(BaseModel):
    """Response for the /status endpoint."""
    status: str = "ok"
    model_loaded: bool = False
    trigger_model_path: str = ""
    setpoint_model_path: str = ""
    training_date: str | None = None
    last_prediction_at: str | None = None
    fallback_active: bool = False


# ═══════════════════════════════════════════════════════════════════════════
# Lazy-loaded model container (thread-safe)
# ═══════════════════════════════════════════════════════════════════════════

class _ModelContainer:
    """
    Thread-safe lazy loader for XGBoost models.
    Falls back gracefully if artifact files are missing/corrupt.
    """

    def __init__(self):
        self._lock = Lock()
        self._trigger_model: Any = None
        self._setpoint_model: Any = None
        self._metrics: dict[str, Any] = {}
        self._loaded = False
        self._fallback_active = False
        self._last_prediction_at: str | None = None

    # ------------------------------------------------------------------
    # Feature engineering (mirrors train_precooling_ai.py logic)
    # ------------------------------------------------------------------
    @staticmethod
    def _compute_features(inp: PrecoolingAIInput) -> np.ndarray:
        """Build same 21-feature vector used during training."""
        ts = datetime.fromisoformat(inp.timestamp)
        hour = ts.hour
        dow  = ts.weekday()  # Mon=0, Sun=6
        month = ts.month

        # Calendar flags
        tipe = inp.tipe_hari.strip().lower()
        is_holiday = 1.0 if tipe == "holiday" else 0.0
        is_workday = 1.0 if tipe in ("weekday", "friday") else 0.0

        # Precooling window
        is_precooling_window = 1.0 if (_PRECOOL_START_HR <= hour < _PRECOOL_END_HR) else 0.0
        hours_to_occupancy = float(_OCCUPANCY_HR - hour)

        # Cyclic encoding
        hour_sin = math.sin(2 * math.pi * hour / 24)
        hour_cos = math.cos(2 * math.pi * hour / 24)
        dow_sin  = math.sin(2 * math.pi * dow / 7)
        dow_cos  = math.cos(2 * math.pi * dow / 7)
        month_sin = math.sin(2 * math.pi * month / 12)
        month_cos = math.cos(2 * math.pi * month / 12)

        # Load — use TFT P50 if available, fallback to kWh_per_jam
        load = inp.tft_p50 if inp.tft_p50 is not None else inp.kWh_per_jam

        # Load uncertainty — use TFT range if available
        if inp.tft_p10 is not None and inp.tft_p90 is not None:
            load_uncertainty = inp.tft_p90 - inp.tft_p10
        else:
            load_uncertainty = 0.0

        suhu = inp.suhu_jam

        # Lags (online inference: no history — use current as best estimate)
        suhu_lag_1h = suhu
        suhu_lag_3h = suhu
        delta_suhu_3h = 0.0

        # Daily aggregates
        daily_load_mean = inp.daily_load_mean if inp.daily_load_mean is not None else load
        daily_load_max  = max(load, daily_load_mean) if inp.daily_load_mean else load

        # Interaction
        load_temp_interact = load * suhu

        # Build feature array (must match _FEATURE_COLS order from training)
        features = [
            float(hour), float(dow), float(month),
            hour_sin, hour_cos, dow_sin, dow_cos, month_sin, month_cos,
            is_holiday, is_workday, is_precooling_window, hours_to_occupancy,
            load, load_uncertainty,
            suhu, suhu_lag_1h, suhu_lag_3h, delta_suhu_3h,
            daily_load_mean, daily_load_max,
            load_temp_interact,
        ]
        return np.array([features], dtype=np.float32)

    # ------------------------------------------------------------------
    # Load models from disk (lazy, thread-safe)
    # ------------------------------------------------------------------
    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        with self._lock:
            if self._loaded:
                return
            self._do_load()

    def _do_load(self) -> None:
        """Attempt to load XGBoost model artifacts."""
        trigger_ok = _TRIGGER_PATH.exists()
        setpoint_ok = _SETPOINT_PATH.exists()
        metrics_ok = _METRICS_PATH.exists()

        if not trigger_ok:
            logger.warning("Trigger model not found at %s — fallback active", _TRIGGER_PATH)
            self._fallback_active = True
            self._loaded = True
            return

        try:
            import xgboost as xgb  # noqa: F401 — lazy import
            import joblib
            self._trigger_model = joblib.load(str(_TRIGGER_PATH))
            if setpoint_ok:
                self._setpoint_model = joblib.load(str(_SETPOINT_PATH))
            if metrics_ok:
                self._metrics = json.loads(_METRICS_PATH.read_text(encoding="utf-8"))
            self._loaded = True
            logger.info("Precooling AI models loaded successfully")
        except Exception as exc:
            logger.error("Failed to load Precooling AI models: %s", exc)
            self._fallback_active = True
            self._loaded = True

    # ------------------------------------------------------------------
    # Rule-based fallback (no model files needed)
    # ------------------------------------------------------------------
    @staticmethod
    def _rule_based_decision(inp: PrecoolingAIInput) -> dict[str, Any]:
        """Simple rule-based precooling recommendation."""
        ts = datetime.fromisoformat(inp.timestamp)
        hour = ts.hour
        tipe = inp.tipe_hari.strip().lower()
        is_workday = tipe in ("weekday", "friday")
        is_precooling_window = _PRECOOL_START_HR <= hour < _PRECOOL_END_HR
        hot_enough = inp.suhu_jam > _TEMP_THRESHOLD_C

        should = is_precooling_window and is_workday and hot_enough

        if should:
            # Coarse setpoint based on load tercile
            if inp.kWh_per_jam > 1345.0:  # P70 from training data
                setpoint = 22.0
            elif inp.kWh_per_jam >= 287.0:  # P30
                setpoint = 23.0
            else:
                setpoint = 24.0
        else:
            setpoint = None

        return {
            "should_precool": should,
            "confidence": 0.85 if should else 0.95,
            "target_setpoint_c": setpoint,
            "is_precooling_window": is_precooling_window,
            "mode": "pre_occupancy" if is_precooling_window else "idle",
            "thermal_comfort_standard": "not_applied",
            "advisory_note": "Rule-based fallback (model unavailable)." if should
                            else ("Outside precooling window or not a workday." if not is_precooling_window
                                  else "Temperature below threshold."),
            "fallback_used": True,
            "model_version": "fallback",
        }

    # ------------------------------------------------------------------
    # Main prediction method
    # ------------------------------------------------------------------
    def predict(self, inp: PrecoolingAIInput) -> dict[str, Any]:
        self._ensure_loaded()

        # Update last prediction timestamp
        self._last_prediction_at = datetime.now(timezone.utc).isoformat()

        # Fallback if model not available
        if self._fallback_active or self._trigger_model is None:
            return self._rule_based_decision(inp)

        try:
            features = self._compute_features(inp)

            # Trigger prediction
            trig_pred = int(self._trigger_model.predict(features)[0])
            trig_proba = float(self._trigger_model.predict_proba(features)[0, 1])

            should_precool = bool(trig_pred == 1)
            ts = datetime.fromisoformat(inp.timestamp)
            is_precooling_window = _PRECOOL_START_HR <= ts.hour < _PRECOOL_END_HR

            # Setpoint prediction
            setpoint = None
            if should_precool and self._setpoint_model is not None:
                setpoint = float(self._setpoint_model.predict(features)[0])
                # Clamp to safe range
                setpoint = max(18.0, min(28.0, round(setpoint, 1)))

            # Advisory note
            if should_precool:
                if trig_proba > 0.95:
                    note = "High confidence. Aggressive precooling recommended."
                elif trig_proba > 0.8:
                    note = "Moderate confidence. Precooling advised."
                else:
                    note = "Low confidence. Consider manual override."
            else:
                if is_precooling_window:
                    note = "Thermal conditions do not warrant precooling at this time."
                else:
                    note = "Outside precooling window (06:00–07:59)."

            return {
                "should_precool": should_precool,
                "confidence": round(trig_proba, 4),
                "target_setpoint_c": setpoint,
                "is_precooling_window": is_precooling_window,
                "mode": "pre_occupancy" if is_precooling_window else "idle",
                "thermal_comfort_standard": "not_applied",
                "advisory_note": note,
                "fallback_used": False,
                "model_version": "phase1",
            }

        except Exception as exc:
            logger.error("Precooling AI prediction error: %s — falling back to rule", exc)
            return self._rule_based_decision(inp)

    # ------------------------------------------------------------------
    # Status
    # ------------------------------------------------------------------
    def get_status(self) -> dict[str, Any]:
        self._ensure_loaded()
        training_date = self._metrics.get("test_year_range", "unknown")

        return {
            "status": "ok",
            "model_loaded": not self._fallback_active and self._trigger_model is not None,
            "trigger_model_path": str(_TRIGGER_PATH) if _TRIGGER_PATH.exists() else "not_found",
            "setpoint_model_path": str(_SETPOINT_PATH) if _SETPOINT_PATH.exists() else "not_found",
            "training_date": training_date,
            "last_prediction_at": self._last_prediction_at,
            "fallback_active": self._fallback_active,
        }


# ═══════════════════════════════════════════════════════════════════════════
# Global singleton
# ═══════════════════════════════════════════════════════════════════════════
_model_container = _ModelContainer()


# ═══════════════════════════════════════════════════════════════════════════
# Router definition
# ═══════════════════════════════════════════════════════════════════════════
router = APIRouter(prefix="/api/v5/precooling/ai-decision", tags=["precooling-ai"])


@router.get("/status", response_model=AIStatusResponse)
async def get_ai_status():
    """Check whether the Precooling AI models are loaded and ready."""
    return _model_container.get_status()


@router.post("", response_model=PrecoolingAIOutput)
async def post_ai_decision(payload: PrecoolingAIInput):
    """
    Get Precooling AI advisory recommendation.

    Accepts weather, load, and calendar context. Returns:
    - whether precooling is recommended (should_precool)
    - confidence score
    - target setpoint (if precooling is recommended)
    - advisory note

    This is an ADVISORY-ONLY endpoint. It does NOT control any HVAC equipment.
    """
    try:
        result = _model_container.predict(payload)
        # Ensure boolean for pydantic
        result["should_precool"] = bool(result["should_precool"])
        return result
    except Exception as exc:
        logger.error("Unhandled error in ai-decision: %s", exc)
        raise HTTPException(status_code=500, detail=f"AI decision error: {exc}")
