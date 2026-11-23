"""
Supply Model Manifest Endpoint — FastAPI router for artifact inventory.
======================================================================

Read-only API for enumerating supply forecasting artifacts (Ridge,
Random Forest, XGBoost) without loading .joblib files.

Endpoint
--------
GET  /api/v1/forecast/supply/manifest
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException

from supply_forecasting.loader_manifest import load_supply_manifest

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/v1/forecast/supply",
    tags=["forecast-supply"],
)


@router.get(
    "/manifest",
    summary="Return supply model artifact manifest (Ridge, RF, XGBoost)",
    description=(
        "Returns an inventory of all supply forecasting artifacts: leaderboard, "
        "metrics, test predictions, and .joblib model files. Only checks file "
        "existence and size — does NOT load .joblib files. Includes Ridge, "
        "RandomForestRegressor, and XGBRegressor models for both PV and WT targets."
    ),
)
def get_supply_manifest() -> dict[str, Any]:
    """Return supply artifact manifest.

    Returns
    -------
    dict
        - status: "ok" or "error"
        - artifacts_root: root path for artifacts
        - target_source: "physical_estimate"
        - available_models: ["Ridge", "RandomForestRegressor", "XGBRegressor"]
        - artifacts: dict of artifact lists (leaderboard, metrics, predictions, models)
        - error: error detail if status is "error"

    Raises
    ------
    HTTPException 404
        If the artifacts root directory does not exist.
    """
    result = load_supply_manifest()

    if result["status"] == "error":
        code = result.get("code", "UNKNOWN_ERROR")
        status_code = 404 if code == "ROOT_NOT_FOUND" else 500
        raise HTTPException(
            status_code=status_code,
            detail={
                "code": code,
                "message": result.get("message", "Unknown error"),
                "details": result.get("details", {}),
            },
        )

    return result