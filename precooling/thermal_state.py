from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ThermalState:
    zone_temp_c: float
    mass_temp_c: float


def thermal_mass_params(thermal_mass_class: str) -> tuple[float, float]:
    base_r_k_per_kw = 1.2
    if thermal_mass_class == "light":
        c_kwh_per_k = 2.5
    elif thermal_mass_class == "heavy":
        c_kwh_per_k = 8.0
    else:
        c_kwh_per_k = 5.0
    return base_r_k_per_kw, c_kwh_per_k


def step_thermal(
    state: ThermalState,
    outdoor_temp_c: float,
    internal_gain_kw: float,
    hvac_sensible_kw: float,
    r_k_per_kw: float,
    c_kwh_per_k: float,
    dt_hours: float,
) -> ThermalState:
    t_zone = state.zone_temp_c
    q_env_kw = (outdoor_temp_c - t_zone) / max(1e-6, r_k_per_kw)
    q_net_kw = q_env_kw + internal_gain_kw - hvac_sensible_kw
    dT = (q_net_kw * dt_hours) / max(1e-6, c_kwh_per_k)

    new_zone = t_zone + dT
    alpha = min(1.0, dt_hours / 2.0)
    new_mass = state.mass_temp_c + alpha * (new_zone - state.mass_temp_c)
    return ThermalState(zone_temp_c=new_zone, mass_temp_c=new_mass)

