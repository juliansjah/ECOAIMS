"""Core Physical Supply Estimator — pure computation for PV & WT daily energy.

Rumus PV:
    estimated_pv_kWh_day =
        (ghi_daily_kWh_m2 × capacity_kwp × performance_ratio
         × inverter_efficiency × loss_factor)

Rumus WT:
    1. wind_speed_hub = wind_speed_mean × (hub / ref)^alpha
    2. Power curve (piecewise):
        - v < cut_in              → 0
        - cut_in ≤ v < rated      → capacity × (v³ - cut_in³) / (rated³ - cut_in³)
        - rated ≤ v < cut_out     → capacity × 1
        - v ≥ cut_out             → 0
    3. estimated_wt_kWh_day = power_kw × 24
"""

from typing import Optional

from supply_estimator.config import SupplyPhysicalConfig


def estimate_pv_daily(
    ghi_daily_kWh_m2: float,
    config: SupplyPhysicalConfig,
) -> float:
    """Estimate daily PV energy yield (kWh).

    Args:
        ghi_daily_kWh_m2: Daily GHI irradiance in kWh/m².
        config: SupplyPhysicalConfig with PV parameters.

    Returns:
        Estimated PV energy in kWh.

    Raises:
        ValueError: If ghi_daily_kWh_m2 is negative.
    """
    if ghi_daily_kWh_m2 < 0:
        raise ValueError("ghi_daily_kWh_m2 must be non-negative")

    pv = config.pv
    result = (
        ghi_daily_kWh_m2
        * pv.capacity_kwp
        * pv.performance_ratio
        * pv.inverter_efficiency
        * pv.loss_factor
    )
    return max(result, 0.0)


def _wind_speed_to_hub_height(
    wind_speed_mean: float,
    config: SupplyPhysicalConfig,
) -> float:
    """Extrapolate wind speed from reference height to hub height.

    Uses the power-law wind shear profile:
        v_hub = v_ref × (h_hub / h_ref)^α
    """
    wt = config.wt
    return wind_speed_mean * (
        wt.hub_height_m / wt.wind_reference_height_m
    ) ** wt.alpha


def _wind_power_kw(wind_speed_hub: float, config: SupplyPhysicalConfig) -> float:
    """Compute instantaneous wind power (kW) using piecewise power curve."""
    wt = config.wt
    if wind_speed_hub < wt.cut_in_speed:
        return 0.0
    if wind_speed_hub >= wt.cut_out_speed:
        return 0.0
    if wind_speed_hub >= wt.rated_speed:
        return wt.capacity_kw
    # Between cut_in and rated → cubic interpolation
    v_cubed = wind_speed_hub ** 3
    ci_cubed = wt.cut_in_speed ** 3
    r_cubed = wt.rated_speed ** 3
    fraction = (v_cubed - ci_cubed) / (r_cubed - ci_cubed)
    return wt.capacity_kw * fraction


def estimate_wt_daily(
    wind_speed_mean: float,
    config: SupplyPhysicalConfig,
) -> float:
    """Estimate daily wind turbine energy yield (kWh).

    Args:
        wind_speed_mean: Mean wind speed in m/s (at reference height).
        config: SupplyPhysicalConfig with WT parameters.

    Returns:
        Estimated WT energy in kWh.

    Raises:
        ValueError: If wind_speed_mean is negative.
    """
    if wind_speed_mean < 0:
        raise ValueError("wind_speed_mean must be non-negative")

    wind_speed_hub = _wind_speed_to_hub_height(wind_speed_mean, config)
    power_kw = _wind_power_kw(wind_speed_hub, config)
    return max(power_kw * 24.0, 0.0)


def infer_confidence(day_status: Optional[str]) -> str:
    """Map a day-status string to a confidence label.

    Mapping:
        complete_day → normal
        partial_day  → low
        no_data      → none
        None / other → unknown
    """
    if day_status is None:
        return "unknown"
    mapping = {
        "complete_day": "normal",
        "partial_day": "low",
        "no_data": "none",
    }
    return mapping.get(day_status, "unknown")


def estimate_total_supply_daily(
    ghi_daily_kWh_m2: float,
    wind_speed_mean: float,
    config: Optional[SupplyPhysicalConfig] = None,
    day_status: Optional[str] = None,
) -> dict:
    """Compute the full daily physical supply estimate.

    Args:
        ghi_daily_kWh_m2: Daily GHI irradiance in kWh/m².
        wind_speed_mean: Mean wind speed in m/s.
        config: SupplyPhysicalConfig (defaults to standard config if None).
        day_status: Optional status for confidence inference.

    Returns:
        dict with keys:
            estimated_pv_kWh_day
            estimated_wt_kWh_day
            estimated_total_supply_kWh_day
            confidence
    """
    if config is None:
        config = SupplyPhysicalConfig()

    pv_kwh = estimate_pv_daily(ghi_daily_kWh_m2, config)
    wt_kwh = estimate_wt_daily(wind_speed_mean, config)
    total_kwh = pv_kwh + wt_kwh
    confidence = infer_confidence(day_status)

    return {
        "estimated_pv_kWh_day": round(pv_kwh, 4),
        "estimated_wt_kWh_day": round(wt_kwh, 4),
        "estimated_total_supply_kWh_day": round(total_kwh, 4),
        "confidence": confidence,
    }