"""
Loader Manifest Supply — Lightweight artifact existence checker
===============================================================

Loader ringan untuk mengecek keberadaan artifacts model supply
(Ridge, RandomForestRegressor, XGBRegressor) tanpa memuat file .joblib.
Endpoint manifest membaca root ``supply_forecasting/artifacts/`` dan
melaporkan status setiap artifact.

Loader ini independen dari ``supply_forecasting/loader.py`` dan
``supply_forecasting/loader_leaderboard.py``.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

from supply_forecasting.config import DEFAULT_CONFIG

logger = logging.getLogger(__name__)

# ── Konfigurasi artifacts ────────────────────────────────────────────────
ARTIFACTS_ROOT: Path = DEFAULT_CONFIG.output_path  # supply_forecasting/artifacts

AVAILABLE_MODELS = ["Ridge", "RandomForestRegressor", "XGBRegressor", "DLinear"]

# ── Ensemble metadata ─────────────────────────────────────────────────────
_ENSEMBLE_METRICS_FILENAME = "ensemble_metrics.json"
_ENSEMBLE_PREDICTIONS_FILENAME = "ensemble_test_predictions.csv"
_ENSEMBLE_CONFIG_FILENAME = "ensemble_config.json"
_ENSEMBLE_DEFAULT_METHOD = "inverse_rmse_weighted_average"
_ENSEMBLE_DEFAULT_BASE_MODELS = ["Ridge", "RandomForestRegressor", "XGBRegressor"]
_ENSEMBLE_MODEL_NAME = "EnsembleWeightedAverage"

MODEL_NAME_MAP: dict[str, str] = {
    "ridge": "Ridge",
    "random_forest": "RandomForestRegressor",
    "xgboost": "XGBRegressor",
    "dlinear": "DLinear",
}

# ── Daftar artifacts yang akan diperiksa ──────────────────────────────────

# Leaderboard
LEADERBOARD_ARTIFACTS: list[dict[str, Any]] = [
    {
        "role": "leaderboard",
        "relative_path": "supply_model_leaderboard.csv",
    },
]

# Metrics per model
METRICS_ARTIFACTS: list[dict[str, Any]] = [
    {
        "model_name": "Ridge",
        "relative_path": "ridge_metrics.json",
    },
    {
        "model_name": "RandomForestRegressor",
        "relative_path": "random_forest_metrics.json",
    },
    {
        "model_name": "XGBRegressor",
        "relative_path": "xgboost_metrics.json",
    },
    {
        "model_name": "DLinear",
        "relative_path": "dlinear_metrics.json",
    },
]

# Predictions per model + best model
PREDICTION_ARTIFACTS: list[dict[str, Any]] = [
    {
        "model_name": "Ridge",
        "relative_path": "ridge_test_predictions.csv",
    },
    {
        "model_name": "RandomForestRegressor",
        "relative_path": "random_forest_test_predictions.csv",
    },
    {
        "model_name": "XGBRegressor",
        "relative_path": "xgboost_test_predictions.csv",
    },
    {
        "model_name": "DLinear",
        "relative_path": "dlinear_test_predictions.csv",
    },
    {
        "model_name": "BestModel",
        "relative_path": "best_model_test_predictions.csv",
    },
]

# Ensemble artifacts
ENSEMBLE_ARTIFACTS: list[dict[str, Any]] = [
    {
        "role": "ensemble_predictions",
        "relative_path": "ensemble_test_predictions.csv",
    },
    {
        "role": "ensemble_metrics",
        "relative_path": "ensemble_metrics.json",
    },
    {
        "role": "ensemble_config",
        "target": "pv",
        "relative_path": "model_artifacts/pv/ensemble_config.json",
    },
    {
        "role": "ensemble_config",
        "target": "wt",
        "relative_path": "model_artifacts/wt/ensemble_config.json",
    },
]

# Scaler artifacts (.joblib) — nested by target
SCALER_ARTIFACTS: list[dict[str, Any]] = [
    {
        "model_name": "DLinear",
        "target": "pv",
        "relative_path": "model_artifacts/pv/dlinear_x_scaler.joblib",
    },
    {
        "model_name": "DLinear",
        "target": "pv",
        "relative_path": "model_artifacts/pv/dlinear_y_scaler.joblib",
    },
    {
        "model_name": "DLinear",
        "target": "wt",
        "relative_path": "model_artifacts/wt/dlinear_x_scaler.joblib",
    },
    {
        "model_name": "DLinear",
        "target": "wt",
        "relative_path": "model_artifacts/wt/dlinear_y_scaler.joblib",
    },
]

# Model artifacts (.joblib) — nested by target
MODEL_ARTIFACTS: list[dict[str, Any]] = [
    {
        "model_name": "Ridge",
        "target": "pv",
        "relative_path": "model_artifacts/pv/ridge.joblib",
    },
    {
        "model_name": "Ridge",
        "target": "wt",
        "relative_path": "model_artifacts/wt/ridge.joblib",
    },
    {
        "model_name": "RandomForestRegressor",
        "target": "pv",
        "relative_path": "model_artifacts/pv/random_forest.joblib",
    },
    {
        "model_name": "RandomForestRegressor",
        "target": "wt",
        "relative_path": "model_artifacts/wt/random_forest.joblib",
    },
    {
        "model_name": "XGBRegressor",
        "target": "pv",
        "relative_path": "model_artifacts/pv/xgboost.joblib",
    },
    {
        "model_name": "XGBRegressor",
        "target": "wt",
        "relative_path": "model_artifacts/wt/xgboost.joblib",
    },
    {
        "model_name": "DLinear",
        "target": "pv",
        "relative_path": "model_artifacts/pv/dlinear.pt",
    },
    {
        "model_name": "DLinear",
        "target": "wt",
        "relative_path": "model_artifacts/wt/dlinear.pt",
    },
]


def _check_artifact(path: Path, meta: dict[str, Any]) -> dict[str, Any]:
    """Cek keberadaan satu artifact dan kembalikan dict info.

    Parameters
    ----------
    path : Path
        Path absolut ke file artifact.
    meta : dict
        Metadata artifact (role, model_name, relative_path, dll).

    Returns
    -------
    dict
        Informasi artifact: exists, size_bytes, dan metadata lain.
    """
    result = dict(meta)  # salin semua field meta
    result["exists"] = path.is_file()
    result["size_bytes"] = path.stat().st_size if result["exists"] else 0
    return result


def load_supply_manifest() -> dict[str, Any]:
    """Load supply manifest dengan mengecek seluruh artifacts.

    Returns
    -------
    dict[str, Any]
        Dictionary dengan struktur:
        - status: "ok" atau "error"
        - artifacts_root: path root artifacts
        - target_source: sumber target
        - available_models: daftar model
        - artifacts: dict of artifact lists
        - error: detail error (jika ada)
    """
    artifacts_root = ARTIFACTS_ROOT.resolve()

    # ── Root tidak ada → error ────────────────────────────────────────
    if not artifacts_root.is_dir():
        logger.error("Artifacts root not found: %s", artifacts_root)
        return {
            "status": "error",
            "code": "ROOT_NOT_FOUND",
            "message": (
                f"Artifacts root tidak ditemukan: {artifacts_root}. "
                "Jalankan training terlebih dahulu."
            ),
            "details": {
                "artifacts_root": str(artifacts_root),
            },
        }

    # ── Cek keberadaan ensemble_metrics.json ──────────────────────────
    ensemble_metrics_path = artifacts_root / _ENSEMBLE_METRICS_FILENAME
    ensemble_available = ensemble_metrics_path.is_file()

    # ── Bangun response ────────────────────────────────────────────────
    artifacts_root_rel = str(
        Path("supply_forecasting") / "artifacts"
    )
    response: dict[str, Any] = {
        "status": "ok",
        "artifacts_root": artifacts_root_rel,
        "target_source": "physical_estimate",
        "generated_from": "non-baseline",
        "available_models": list(AVAILABLE_MODELS),
        # ── Field additive ensemble ────────────────────────────────────
        "production_model": _ENSEMBLE_MODEL_NAME if ensemble_available else None,
        "production_method": _ENSEMBLE_DEFAULT_METHOD if ensemble_available else None,
        "ensemble_available": ensemble_available,
        "dlinear_status": "removed",
        "base_models_for_ensemble": list(_ENSEMBLE_DEFAULT_BASE_MODELS),
        "model_status": {
            "Ridge": "production_base_model",
            "RandomForestRegressor": "production_base_model",
            "XGBRegressor": "production_base_model",
            "DLinear": "removed",
            "EnsembleWeightedAverage": "production" if ensemble_available else "not_available",
        },
        "ensemble_artifacts_available": False,
        "artifacts": {
            "leaderboard": [],
            "metrics": [],
            "predictions": [],
            "scalers": [],
            "models": [],
            "ensemble": [],
        },
    }

    # ── Leaderboard ───────────────────────────────────────────────────
    for meta in LEADERBOARD_ARTIFACTS:
        path = artifacts_root / meta["relative_path"]
        entry = _check_artifact(path, meta)
        response["artifacts"]["leaderboard"].append(entry)

    # ── Metrics ───────────────────────────────────────────────────────
    for meta in METRICS_ARTIFACTS:
        path = artifacts_root / meta["relative_path"]
        entry = _check_artifact(path, meta)
        response["artifacts"]["metrics"].append(entry)

    # ── Predictions ───────────────────────────────────────────────────
    for meta in PREDICTION_ARTIFACTS:
        path = artifacts_root / meta["relative_path"]
        entry = _check_artifact(path, meta)
        response["artifacts"]["predictions"].append(entry)

    # ── Scaler artifacts (.joblib) ─────────────────────────────────────
    for meta in SCALER_ARTIFACTS:
        path = artifacts_root / meta["relative_path"]
        entry = _check_artifact(path, meta)
        response["artifacts"]["scalers"].append(entry)

    # ── Model artifacts (.joblib) ──────────────────────────────────────
    for meta in MODEL_ARTIFACTS:
        path = artifacts_root / meta["relative_path"]
        entry = _check_artifact(path, meta)
        response["artifacts"]["models"].append(entry)

    # ── Ensemble artifacts ─────────────────────────────────────────────
    for meta in ENSEMBLE_ARTIFACTS:
        path = artifacts_root / meta["relative_path"]
        entry = _check_artifact(path, meta)
        response["artifacts"]["ensemble"].append(entry)

    # ── ensemble_artifacts_available = true hanya jika keempat file ada ─
    all_ensemble_exist = all(
        e["exists"] for e in response["artifacts"]["ensemble"]
    )
    response["ensemble_artifacts_available"] = all_ensemble_exist

    logger.info(
        "Supply manifest: leaderboard=%d metrics=%d predictions=%d scalers=%d models=%d ensemble=%d ensemble_artifacts_available=%s",
        len(response["artifacts"]["leaderboard"]),
        len(response["artifacts"]["metrics"]),
        len(response["artifacts"]["predictions"]),
        len(response["artifacts"]["scalers"]),
        len(response["artifacts"]["models"]),
        len(response["artifacts"]["ensemble"]),
        response["ensemble_artifacts_available"],
    )

    return response