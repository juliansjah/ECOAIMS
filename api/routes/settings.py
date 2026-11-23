"""
Minimal Settings Router — ECOAIMS Backend
"""
from fastapi import APIRouter

router = APIRouter(tags=["Settings"])


@router.get("/settings")
def get_settings():
    return {"status": "ok", "message": "Settings endpoint ready"}


@router.get("/settings/feature-flags")
def get_feature_flags():
    return {
        "precooling_ai": True,
        "optimization_advisory": True,
        "supply_forecasting": True,
        "demand_forecasting": True,
    }


@router.get("/settings/config")
def get_config():
    return {"timezone": "Asia/Jakarta", "version": "1.0.0"}