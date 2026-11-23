# Physical Supply Estimator
#
# Pure-computation module for estimating daily PV and wind turbine
# energy supply from weather inputs (GHI, wind speed).
#
# This module has NO dependency on:
#   - supply_forecasting.config (to avoid circular import)
#   - Database / ORM models
#   - FastAPI / web framework
#   - ML models

from supply_estimator.config import PVPhysicalConfig, WTPhysicalConfig, SupplyPhysicalConfig
from supply_estimator.estimator import (
    estimate_pv_daily,
    estimate_wt_daily,
    estimate_total_supply_daily,
    infer_confidence,
)

__all__ = [
    "PVPhysicalConfig",
    "WTPhysicalConfig",
    "SupplyPhysicalConfig",
    "estimate_pv_daily",
    "estimate_wt_daily",
    "estimate_total_supply_daily",
    "infer_confidence",
]