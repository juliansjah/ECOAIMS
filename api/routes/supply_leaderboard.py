from fastapi import APIRouter
from supply_forecasting.loader_leaderboard import load_supply_leaderboard
from supply_forecasting.benchmarking_processor import get_benchmarking_tables
from .supply_diagnostics import get_supply_diagnostics

# Router untuk Supply Forecasting endpoints (prefix /api/v1)
router = APIRouter(prefix="/api/v1", tags=["supply"])

@router.get("/forecast/supply/leaderboard")
async def get_leaderboard():
    """Endpoint untuk Leaderboard di tab Supply Forecasting"""
    data = load_supply_leaderboard()

    # ── Methodology notes (academic context) ──────────────────────────
    # This field documents the causal framework of the supply forecasting
    # pipeline for auditability and academic reproducibility. It does NOT
    # modify any existing metrics or model data.
    data["methodology_notes"] = {
        "target_type": "physical_estimate",
        "target_description": (
            "All model targets are physical estimates (pv_physical_kWh_day, "
            "wt_physical_kWh_day), NOT actual production data. These estimates "
            "are computed deterministically from weather inputs via "
            "supply_forecasting/physics.py."
        ),
        "chronological_split": {
            "train": "2006-01-01 to 2018-12-31",
            "validation": "2019-01-01 to 2021-12-31",
            "test": "2022-01-01 to 2024-12-31",
            "method": "strictly chronological, inclusive boundaries, no overlap",
        },
        "feature_leakage_guard": (
            "Active: FORBIDDEN_FEATURE_COLS and _build_leakage_forbidden_cols() "
            "exclude all physical target columns and their rolling features "
            "from model inputs."
        ),
        "scaling_note": (
            "Baseline models (Ridge, RandomForest, XGBoost) train on raw "
            "physical-unit features/targets — no scaling applied to targets. "
            "Ridge applies StandardScaler to features only. Candidate deep "
            "learning models (GRU, LSTM, Bi-LSTM, TCN, CNN-LSTM, Transformer) "
            "use StandardScaler for both X and y with inverse_transform before "
            "metric computation. DLinear uses custom min/max scalers."
        ),
        "metrics_source": (
            "All regression metrics computed via supply_forecasting/metrics.py "
            "function regression_metrics() on raw (already-inverse-transformed) "
            "values. No inverse_transform is called inside the metrics function."
        ),
        "audit_version": "v1.0",
        "audit_date": "2026-05-26",
    }

    return data

@router.get("/forecast/supply/status")
async def get_supply_status():
    """Endpoint status untuk Supply Forecasting — model count & artifact availability.
    
    Returns operational status with enriched diagnostics block containing:
    - Artifact availability and inventory
    - Manifest status
    - Leakage guard configuration
    """
    data = load_supply_leaderboard()
    
    # Build base response (preserve existing fields)
    response = {
        "status": "operational",
        "model_count": data["count"],
        "production_model_available": any(m.get("status") == "production" for m in data["models"]),
        "artifacts_available": True,
    }
    
    # Add diagnostics block with graceful degradation
    try:
        diagnostics = get_supply_diagnostics()
        response["diagnostics"] = diagnostics.model_dump()
    except Exception as exc:
        # Graceful degradation: inject fallback diagnostics on any error
        import logging
        logger = logging.getLogger(__name__)
        logger.exception(f"Failed to get supply diagnostics: {exc}")
        
        response["diagnostics"] = {
            "artifacts_available": False,
            "total_artifacts": 0,
            "missing_artifacts": ["diagnostics_error"],
            "artifact_directory": "unavailable",
            "target_type": "supply",
            "manifest_available": False,
            "leakage_guard": "unknown"
        }
    
    return response

# Router untuk Reports endpoints (prefix /api)
reports_router = APIRouter(prefix="/api", tags=["reports"])

@reports_router.get("/reports/benchmarking-tables")
async def get_benchmarking_tables_endpoint():
    """Endpoint khusus untuk 4 tabel di tab Reports"""
    return get_benchmarking_tables()


# Untuk testing langsung
if __name__ == "__main__":
    import asyncio
    from fastapi.testclient import TestClient
    # ... (bisa diabaikan)