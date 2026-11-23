"""
Physical Supply Estimate Endpoint — FastAPI router for deterministic PV & WT estimation.

Computes daily PV and wind turbine energy yield from weather inputs
using pure-physical models (no ML, no database).

Endpoints
---------
POST /api/v1/forecast/supply/physical/estimate
    — Estimate daily PV & WT energy from GHI and wind speed.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from supply_estimator import (
    SupplyPhysicalConfig,
    estimate_total_supply_daily,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/v1/forecast/supply",
    tags=["forecast-supply"],
)


# ── Request & Response Schemas ──────────────────────────────────────────────


class SupplyPhysicalEstimateRequest(BaseModel):
    """Request body for physical supply estimation.

    Attributes:
        ghi_daily_kWh_m2: Daily Global Horizontal Irradiance in kWh/m².
        wind_speed_mean: Mean wind speed at reference height (m/s).
        day_status: Optional status hint ('complete_day', 'partial_day',
            'no_data', or None) used to infer output confidence.
    """

    ghi_daily_kWh_m2: float = Field(
        ..., ge=0.0, description="Daily GHI irradiance in kWh/m² (non-negative)"
    )
    wind_speed_mean: float = Field(
        ..., ge=0.0, description="Mean wind speed in m/s at reference height (non-negative)"
    )
    day_status: Optional[str] = Field(
        None, description="Optional day-status for confidence inference"
    )


class SupplyPhysicalEstimateResponse(BaseModel):
    """Response body for physical supply estimation."""

    estimated_pv_kWh_day: float = Field(
        ..., description="Estimated daily PV energy yield (kWh)"
    )
    estimated_wt_kWh_day: float = Field(
        ..., description="Estimated daily wind turbine energy yield (kWh)"
    )
    estimated_total_supply_kWh_day: float = Field(
        ..., description="Total estimated daily supply (PV + WT) in kWh"
    )
    confidence: str = Field(
        ..., description="Confidence label: normal, low, none, or unknown"
    )


# ── POST /estimate ─────────────────────────────────────────────────────────


@router.post(
    "/physical/estimate",
    summary="Estimate daily PV & WT energy from weather inputs",
    description=(
        "Computes the daily physical supply estimate using GHI and wind speed. "
        "Returns estimated PV energy, wind turbine energy, total supply, and a "
        "confidence label. No database access; pure computation only."
    ),
    response_model=SupplyPhysicalEstimateResponse,
)
def estimate_physical_supply(
    payload: SupplyPhysicalEstimateRequest,
) -> dict[str, Any]:
    """Estimate daily physical supply from weather inputs.

    Delegates to supply_estimator.estimate_total_supply_daily() for
    the actual computation.
    """
    try:
        result = estimate_total_supply_daily(
            ghi_daily_kWh_m2=payload.ghi_daily_kWh_m2,
            wind_speed_mean=payload.wind_speed_mean,
            config=SupplyPhysicalConfig(),
            day_status=payload.day_status,
        )
        logger.info(
            "physical_estimate ghi=%.2f wind=%.2f status=%s -> total=%.2f conf=%s",
            payload.ghi_daily_kWh_m2,
            payload.wind_speed_mean,
            payload.day_status,
            result["estimated_total_supply_kWh_day"],
            result["confidence"],
        )
        return result
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "INVALID_INPUT",
                "message": str(exc),
                "details": {},
            },
        ) from exc