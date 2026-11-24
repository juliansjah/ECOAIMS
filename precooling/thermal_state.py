from __future__ import annotations

import math

from dataclasses import dataclass


@dataclass
class ThermalState:
    zone_temp_c: float
    mass_temp_c: float


def building_thermal_params(building) -> tuple[float, float]:
    """R dan C zona: nilai empiris bila diisi di setelan zona, selain itu dari kelas massa termal."""
    r, c = thermal_mass_params(building.thermal_mass_class)
    tau = getattr(building, "thermal_tau_h", None)
    r_set = getattr(building, "thermal_r_k_per_kw", None)
    if r_set:
        r = float(r_set)
    if tau:
        c = float(tau) / r          # yang teridentifikasi dari logger hanya tau = R*C (tracker 3.40)
    return r, c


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



def step_thermal_2node(state: ThermalState, outdoor_temp_c: float, gain_kw: float, hvac_sensible_kw: float,
                       r_am: float, c_air: float, r_mo: float, c_mass: float, air_gain_fraction: float,
                       dt_hours: float) -> ThermalState:
    """Model dua simpul (udara + massa bangunan), tracker 3.22/3.45.

    C_a dTa/dt = (Tm - Ta)/R_am + f*Q_gain - Q_ac
    C_m dTm/dt = (Ta - Tm)/R_am + (T_out - Tm)/R_mo + (1-f)*Q_gain
    Euler dengan sub-langkah agar stabil (dt_sub <= 0,5 * R_am*C_a).
    """
    n = max(1, int(math.ceil(dt_hours / max(1e-6, 0.5 * r_am * c_air))))
    h = dt_hours / n
    ta, tm = state.zone_temp_c, state.mass_temp_c
    for _ in range(n):
        q_am = (tm - ta) / r_am
        ta_n = ta + h / c_air * (q_am + air_gain_fraction * gain_kw - hvac_sensible_kw)
        tm = tm + h / c_mass * (-q_am + (outdoor_temp_c - tm) / r_mo + (1 - air_gain_fraction) * gain_kw)
        ta = ta_n
    return ThermalState(zone_temp_c=ta, mass_temp_c=tm)


def hvac_cooling_2node(state: ThermalState, gain_kw: float, setpoint_c: float, capacity_kw: float,
                       r_am: float, c_air: float, air_gain_fraction: float, dt_hours: float) -> float:
    """Termostat ideal dibatasi kapasitas: daya yang membawa udara ke setpoint dalam satu langkah."""
    need = c_air / dt_hours * (state.zone_temp_c - setpoint_c) + (state.mass_temp_c - state.zone_temp_c) / r_am \
        + air_gain_fraction * gain_kw
    return min(capacity_kw, max(0.0, need))
