"""
Supply Forecasting Leaderboard Loader — Load and normalize model leaderboard data.
================================================================================
This module provides functions to load the supply forecasting model leaderboard
from CSV and JSON artifacts, with support for:
  - Baseline models from CSV (Ridge, RF, XGB, DLinear)
  - Candidate models from JSON metrics files
  - Production ensemble model (EnsembleWeightedAverage)
  - Status normalization (production, available, removed/archived)
  - Metrics normalization (nested vs flat structure)

CRITICAL FIX APPLIED (2026-05-24):
  - Added _flatten_ensemble_metrics() to convert nested JSON metrics
    {pv: {rmse: 0.012}} → flat format {pv_test_rmse: 0.012}
  - Ensures compatibility with benchmarking_processor.py _build_table_row()
  - Resolves "-" display issue for EnsembleWeightedAverage in leaderboard

Endpoints using this loader:
  GET /api/v1/forecast/supply/leaderboard
  GET /api/reports/benchmarking-tables
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

import pandas as pd

from supply_forecasting.config import DEFAULT_CONFIG
import pathlib

logger = logging.getLogger(__name__)

# ── Paths ──────────────────────────────────────────────────────────────────
_DEFAULT_LEADERBOARD_PATH = pathlib.Path(__file__).resolve().parent / "artifacts" / "supply_model_leaderboard.csv"
_FALLBACK_PATH = _DEFAULT_LEADERBOARD_PATH

_ENSEMBLE_METRICS_PATH = DEFAULT_CONFIG.output_path.parent / "ensemble_metrics.json"
_ENSEMBLE_FALLBACK = DEFAULT_CONFIG.output_path / "ensemble_metrics.json"

# ── Name Normalization Map ─────────────────────────────────────────────────
# Map raw model names from artifacts to standardized display names
_MODEL_NAME_MAP: Dict[str, str] = {
    # Ensemble
    "ensemble": "EnsembleWeightedAverage",
    "ensembleweightedaverage": "EnsembleWeightedAverage",
    
    # Sequential models
    "bilstm": "Bi-LSTM",
    "bi-lstm": "Bi-LSTM",
    "lstm": "LSTM",
    "gru": "GRU",
    "tcn": "TCN",
    "transformer": "Transformer",
    "transformerhistorical": "Transformer-Historical",
    
    # Hybrid models
    "cnn lstm": "CNN-LSTM",
    "cnn-lstm": "CNN-LSTM",
    "cnnlstm": "CNN-LSTM",
    
    # Baseline models (already standardized, but ensure consistency)
    "ridge": "Ridge",
    "randomforest": "RandomForestRegressor",
    "randomforestregressor": "RandomForestRegressor",
    "xgb": "XGBRegressor",
    "xgboost": "XGBRegressor",
    "xgbregressor": "XGBRegressor",
    "dlinear": "DLinear",
}

# ── Status Normalization ──────────────────────────────────────────────────
def _normalize_status(raw_status: Optional[str], model_name: str) -> str:
    """
    Normalize model status to one of: production, available, removed, archived.
    
    Rules:
    - If raw_status is explicitly set, use it (lowercased)
    - If model_name contains "ensemble", default to "production"
    - If model_name is "DLinear", default to "removed" (archived for comparison)
    - Otherwise default to "available"
    
    Args:
        raw_status: Raw status string from artifact
        model_name: Normalized model name for fallback logic
        
    Returns:
        Normalized status string
    """
    if raw_status:
        status = raw_status.lower().strip()
        if status in ["production", "available", "removed", "archived"]:
            return status
        # Map aliases
        if status in ["active", "prod"]:
            return "production"
        if status in ["candidate", "experimental", "candidate_comparison"]:
            return "available"
        if status in ["deprecated", "retired"]:
            return "removed"
        return "available"  # fallback for unknown status
    
    # Default status based on model name
    name_lower = model_name.lower()
    if "ensemble" in name_lower:
        return "production"
    if name_lower == "dlinear":
        return "removed"
    return "available"


def _normalize_model_name(raw_name: str) -> str:
    """
    Normalize raw model name to standardized display name.
    
    Args:
        raw_name: Raw model name from artifact
        
    Returns:
        Standardized display name
    """
    key = raw_name.lower().replace("_", "").replace("-", "").replace(" ", "")
    return _MODEL_NAME_MAP.get(key, raw_name)


def _extract_metrics(source: Dict[str, Any]) -> Dict[str, Any]:
    """
    Extract metrics from source dict, handling both nested and flat structures.
    
    Supports:
    - Nested: {"metrics": {"pv_test_rmse": ..., "wt_test_r2": ...}}
    - Flat: {"pv_test_rmse": ..., "wt_test_r2": ...}
    - Legacy: {"pv_rmse": ..., "wt_r2": ...} (fallback)
    
    Args:
        source: Source dictionary containing metrics
        
    Returns:
        Dictionary containing extracted metrics
    """
    # If nested metrics key exists, use that
    if "metrics" in source and isinstance(source["metrics"], dict):
        return source["metrics"]
    
    # Otherwise return the source dict itself (flat structure)
    return source


def _flatten_ensemble_metrics(nested_metrics: Dict[str, Any]) -> Dict[str, float]:
    """
    Flatten nested ensemble metrics structure to match CSV/leaderboard flat format.
    
    Converts:
        {"pv": {"rmse": 0.01, "r2": 1.0, "smape": 0.005, "bias": -0.001},
         "wt": {"rmse": 0.295, "r2": 0.997, "smape": 162.27, "bias": 2.98},
         "total": {"rmse": 0.295, "r2": 0.9999, "smape": 0.0877, "bias": 0.035}}
    
    To:
        {"pv_test_rmse": 0.01, "pv_test_r2": 1.0, "pv_test_smape": 0.005, "pv_test_bias": -0.001,
         "wt_test_rmse": 0.295, "wt_test_r2": 0.997, "wt_test_smape": 162.27, "wt_test_bias": 2.98,
         "total_test_rmse": 0.295, "total_test_r2": 0.9999, "total_test_smape": 0.0877, "total_test_bias": 0.035}
    
    This resolves the "-" display issue by ensuring consistent key naming across all models,
    enabling benchmarking_processor.py _build_table_row() to access metrics correctly.
    
    Args:
        nested_metrics: Dictionary with nested structure {target: {metric: value}}
        
    Returns:
        Dictionary with flat structure {target_test_metric: value}
    """
    flat_metrics: Dict[str, float] = {}
    valid_targets = {"pv", "wt", "total"}
    
    if not isinstance(nested_metrics, dict):
        logger.debug("nested_metrics is not a dict, returning empty flat_metrics")
        return flat_metrics

    for target, target_data in nested_metrics.items():
        if target in valid_targets and isinstance(target_data, dict):
            for metric_name, value in target_data.items():
                if value is not None:
                    try:
                        # Standardize key format: {target}_test_{metric}
                        flat_key = f"{target}_test_{metric_name}"
                        flat_metrics[flat_key] = round(float(value), 4)
                        logger.debug(f"Flattened metric: {flat_key} = {flat_metrics[flat_key]}")
                    except (ValueError, TypeError) as e:
                        logger.warning(f"Could not convert metric {target}.{metric_name}={value} to float: {e}")
                        continue
                    
    logger.info(f"Flattened {len(flat_metrics)} ensemble metrics: {list(flat_metrics.keys())}")
    return flat_metrics


def _load_csv_models(csv_path: Path) -> List[Dict[str, Any]]:
    """
    Load baseline models from CSV leaderboard file.
    
    Args:
        csv_path: Path to CSV file
        
    Returns:
        List of normalized model dictionaries
    """
    if not csv_path.is_file():
        logger.warning("Leaderboard CSV not found: %s", csv_path)
        return []
    
    try:
        df = pd.read_csv(csv_path, index_col=False)
        logger.info(f"Loaded {len(df)} rows from leaderboard CSV: {csv_path}")
    except Exception as exc:
        logger.error("Failed to read leaderboard CSV %s: %s", csv_path, exc)
        return []
    
    models = []
    for idx, row in df.iterrows():
        try:
            model_name = _normalize_model_name(str(row.get("model", row.get("model_name", "Unknown"))))
            raw_status = row.get("status", None)
            
            # Extract metrics with fallback for different column naming conventions
            metrics = {}
            for prefix in ["pv", "wt", "total"]:
                for suffix in ["rmse", "r2", "smape", "bias"]:
                    # Try test suffix first (production naming)
                    key_test = f"{prefix}_test_{suffix}"
                    key_legacy = f"{prefix}_{suffix}"
                    
                    if key_test in row and pd.notna(row[key_test]):
                        metrics[key_test] = float(row[key_test])
                    elif key_legacy in row and pd.notna(row[key_legacy]):
                        metrics[key_legacy] = float(row[key_legacy])
            
            models.append({
                "model_name": model_name,
                "target_source": str(row.get("target_source", "physical_estimate")),
                "status": _normalize_status(raw_status, model_name),
                "status_original": str(raw_status) if raw_status else None,
                "metrics": metrics,
                "source_file": csv_path.name,
            })
        except Exception as e:
            logger.warning(f"Error processing row {idx} in CSV: {e}")
            continue
    
    logger.info(f"Successfully loaded {len(models)} models from CSV")
    return models


def _load_json_candidates(folder: Path) -> List[Dict[str, Any]]:
    """
    Load candidate models from JSON metrics files in folder.
    
    Args:
        folder: Path to folder containing JSON metrics files
        
    Returns:
        List of candidate model dictionaries
    """
    candidates = []
    
    if not folder.is_dir():
        logger.debug(f"Metrics folder not found: {folder}")
        return candidates
    
    for f in folder.glob("*metrics*.json"):
        # Skip ensemble metrics (handled separately)
        if "ensemble" in f.name.lower():
            continue
        
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception as exc:
            logger.warning("Failed to read candidate metrics %s: %s", f, exc)
            continue
        
        # Extract model name from filename or data
        raw_name = data.get("model_name", data.get("model", f.name.replace("_metrics.json", "")))
        model_name = _normalize_model_name(raw_name)
        
        # Skip if already in baseline (avoid duplicates)
        if model_name in ["Ridge", "RandomForestRegressor", "XGBRegressor", "DLinear"]:
            logger.debug(f"Skipping duplicate baseline model: {model_name}")
            continue
        
        raw_status = data.get("status", data.get("model_status"))
        metrics = _extract_metrics(data)
        
        # Promosikan model_notes ke top-level (bukan dalam metrics)
        model_notes = (
            data.get("model_notes")
            or metrics.pop("model_notes", None)
            or f"Candidate model: {model_name}"
        )

        candidates.append({
            "model_name": model_name,
            "target_source": data.get("target_source", "physical_estimate"),
            "status": _normalize_status(raw_status, model_name),
            "status_original": str(raw_status) if raw_status else None,
            "metrics": metrics,
            "model_notes": model_notes,
            "source_file": f.name,
        })
    
    logger.info(f"Loaded {len(candidates)} candidate models from JSON files")
    return candidates


def _load_ensemble_production() -> Optional[Dict[str, Any]]:
    """
    Load production ensemble model from ensemble_metrics.json.
    
    CRITICAL FIX APPLIED:
    - Normalizes nested metrics structure to flat {target}_test_{metric} format
    - Ensures compatibility with _build_table_row() in benchmarking_processor.py
    - Adds fallback logic for varying JSON schemas
    - Implements defensive programming with comprehensive error handling
    
    Returns:
        Dictionary containing ensemble model data, or None if loading fails
    """
    logger.info(f"Attempting to load ensemble metrics from: {_ENSEMBLE_METRICS_PATH}")
    
    for path in [_ENSEMBLE_METRICS_PATH, _ENSEMBLE_FALLBACK]:
        if path.is_file():
            logger.info(f"Found ensemble metrics file: {path}")
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                logger.debug(f"Raw ensemble data keys: {list(data.keys())}")
                
                model_name = "EnsembleWeightedAverage"
                
                # Extract raw metrics (handle both {"metrics": {...}} and top-level structure)
                raw_metrics = data.get("metrics", data)
                logger.debug(f"Raw metrics structure type: {type(raw_metrics)}")
                
                # PRIMARY FIX: Flatten nested metrics to match leaderboard CSV structure
                normalized_metrics = _flatten_ensemble_metrics(raw_metrics)
                
                # FALLBACK: If flattening yields empty dict (e.g., already flat or missing),
                # use standard extraction to maintain backward compatibility
                if not normalized_metrics:
                    logger.warning("Flattening produced empty metrics, attempting fallback extraction")
                    normalized_metrics = _extract_metrics(data)
                
                # Validation: Log final metrics keys for debugging
                logger.info(
                    f"Ensemble metrics loaded successfully. "
                    f"Flattened keys ({len(normalized_metrics)}): {sorted(normalized_metrics.keys())}"
                )
                
                return {
                    "model_name": model_name,
                    "target_source": data.get("target_source", "physical_estimate"),
                    "status": "production",
        "status_original": "production",
                    "metrics": normalized_metrics,
                    "source_file": path.name,
                    "method": data.get("method", data.get("production_method", "inverse_rmse_weighted_average")),
                    "base_models": data.get("base_models", ["Ridge", "RandomForestRegressor", "XGBRegressor"]),
                    "weights": data.get("weights"),
                }
            except json.JSONDecodeError as e:
                logger.error(f"Invalid JSON format in ensemble metrics {path}: {e}")
            except Exception as exc:
                logger.exception(f"Unexpected error loading ensemble metrics {path}: {exc}")
                continue
    
    logger.warning("Ensemble metrics file not found at any configured path")
    return None


def load_supply_leaderboard() -> Dict[str, Any]:
    """
    Load and normalize the supply forecasting model leaderboard.
    
    Returns a dict with:
    - "models": List of normalized model dicts (key for production endpoint compatibility)
    - "all_models": Alias for "models" (for baseline endpoint compatibility)
    - "count": Number of models
    - "source": Path to primary CSV file
    
    Model dict structure:
    {
        "model_name": str,           # Standardized name
        "target_source": str,        # e.g., "physical_estimate"
        "status": str,               # "production" | "available" | "removed" | "archived"
        "metrics": {                 # Normalized metrics dict (FLAT STRUCTURE)
            "pv_test_rmse": float,
            "pv_test_r2": float,
            "pv_test_smape": float,
            "pv_test_bias": float,
            "wt_test_rmse": float,
            "wt_test_r2": float,
            "wt_test_smape": float,
            "wt_test_bias": float,
        },
        "source_file": str,          # Origin file name
        # Optional ensemble fields:
        "method": str,
        "base_models": List[str],
        "weights": Dict[str, float],
    }
    
    Returns:
        Dictionary containing leaderboard data
    """
    logger.info("Starting supply leaderboard load process")
    
    models: List[Dict[str, Any]] = []
    seen_names: Set[str] = set()
    
    # 1. Load baseline models from CSV
    logger.info(f"Loading baseline models from CSV: {_DEFAULT_LEADERBOARD_PATH}")
    csv_models = _load_csv_models(_DEFAULT_LEADERBOARD_PATH)
    if not csv_models:
        logger.info(f"Trying fallback CSV path: {_FALLBACK_PATH}")
        csv_models = _load_csv_models(_FALLBACK_PATH)
    
    for m in csv_models:
        name = m["model_name"]
        if name not in seen_names:
            seen_names.add(name)
            models.append(m)
            logger.debug(f"Added baseline model: {name}")
    
    # 2. Load candidate models from JSON metrics
    metrics_folder = DEFAULT_CONFIG.output_path.parent / "artifacts"
    logger.info(f"Loading candidate models from JSON folder: {metrics_folder}")
    json_candidates = _load_json_candidates(metrics_folder)
    
    for m in json_candidates:
        name = m["model_name"]
        if name not in seen_names:
            seen_names.add(name)
            models.append(m)
            logger.debug(f"Added candidate model: {name}")
    
    # 3. Load production ensemble (always included if available)
    logger.info("Loading production ensemble model")
    ensemble = _load_ensemble_production()
    if ensemble:
        # Ensure ensemble is first in list (production priority)
        models = [ensemble] + [m for m in models if m["model_name"] != "EnsembleWeightedAverage"]
        logger.info("Ensemble model added to leaderboard with production priority")
    else:
        logger.warning("Ensemble model not available, proceeding without it")
    
    # 4. Sort: production first, then by name
    def _sort_key(m: Dict) -> tuple:
        status = m.get("status", "available")
        if status == "production":
            return (0, 0, m["model_name"])
        if status == "available":
            return (1, 0, m["model_name"])
        return (2, 0, m["model_name"])  # removed/archived last
    
    models.sort(key=_sort_key)
    
    logger.info(f"Leaderboard load complete: {len(models)} models total")
    
    return {
        "models": models,              # Production endpoint key
        "all_models": models,          # Baseline endpoint key (alias)
        "count": len(models),
        "source": str(_DEFAULT_LEADERBOARD_PATH),
    }


# ── Debug/Testing Entry Point ──────────────────────────────────────────────
if __name__ == "__main__":
    # Configure logging for standalone execution
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    )
    
    print("=== Testing load_supply_leaderboard() ===")
    result = load_supply_leaderboard()
    
    print(f"\nTotal models: {result['count']}")
    print(f"Source: {result['source']}")
    
    # Find and display ensemble model details
    ensemble = next((m for m in result["models"] if m["model_name"] == "EnsembleWeightedAverage"), None)
    
    if ensemble:
        print(f"\n✅ EnsembleWeightedAverage found:")
        print(f"   Status: {ensemble['status']}")
        print(f"   Metrics keys: {sorted(ensemble['metrics'].keys())}")
        print(f"   Sample metrics:")
        for key in ["pv_test_rmse", "pv_test_r2", "wt_test_rmse", "total_test_r2"]:
            if key in ensemble["metrics"]:
                print(f"     {key}: {ensemble['metrics'][key]}")
    else:
        print("\n❌ EnsembleWeightedAverage NOT found in leaderboard")
    
    # Display first 3 models for quick inspection
    print(f"\nFirst {min(3, len(result['models']))} models:")
    for i, m in enumerate(result["models"][:3], 1):
        print(f"  {i}. {m['model_name']} [{m['status']}] - {len(m['metrics'])} metrics")