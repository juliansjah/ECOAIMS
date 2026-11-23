from __future__ import annotations

from dataclasses import dataclass

from precooling.psychrometrics import dew_point_c


@dataclass
class LatentState:
    zone_rh_pct: float
    dew_point_c: float


def init_latent_state(zone_temp_c: float, zone_rh_pct: float) -> LatentState:
    return LatentState(zone_rh_pct=zone_rh_pct, dew_point_c=dew_point_c(zone_temp_c, zone_rh_pct))


def step_latent_simple(
    zone_temp_c: float,
    state: LatentState,
    outdoor_rh_pct: float,
    ventilation_factor: float,
    dehumidification_strength: float,
    target_rh_pct: float,
    dt_hours: float,
) -> LatentState:
    rh = state.zone_rh_pct
    rh_to_outdoor = rh + ventilation_factor * (outdoor_rh_pct - rh)
    rh_to_target = rh_to_outdoor - dehumidification_strength * max(0.0, rh_to_outdoor - target_rh_pct)
    alpha = min(1.0, dt_hours / 1.0)
    new_rh = rh + alpha * (rh_to_target - rh)
    new_rh = max(0.0, min(100.0, new_rh))
    return LatentState(zone_rh_pct=new_rh, dew_point_c=dew_point_c(zone_temp_c, new_rh))

