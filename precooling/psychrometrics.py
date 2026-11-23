from __future__ import annotations

import math


def saturation_vapor_pressure_kpa(temp_c: float) -> float:
    return 0.61078 * math.exp((17.2694 * temp_c) / (temp_c + 237.3))


def dew_point_c(temp_c: float, rh_pct: float) -> float:
    rh = max(1e-6, min(100.0, rh_pct)) / 100.0
    a = 17.27
    b = 237.7
    alpha = (a * temp_c) / (b + temp_c) + math.log(rh)
    return (b * alpha) / (a - alpha)


def humidity_ratio_kg_per_kgda(temp_c: float, rh_pct: float, p_atm_kpa: float = 101.325) -> float:
    rh = max(0.0, min(100.0, rh_pct)) / 100.0
    p_ws = saturation_vapor_pressure_kpa(temp_c)
    p_w = rh * p_ws
    return 0.62198 * p_w / max(1e-6, (p_atm_kpa - p_w))


def moist_air_enthalpy_kj_per_kgda(temp_c: float, w: float) -> float:
    return 1.006 * temp_c + w * (2501.0 + 1.86 * temp_c)


def latent_load_kw_from_rh_change(
    airflow_kgda_s: float,
    temp_c: float,
    rh_from_pct: float,
    rh_to_pct: float,
    p_atm_kpa: float = 101.325,
) -> float:
    w1 = humidity_ratio_kg_per_kgda(temp_c, rh_from_pct, p_atm_kpa=p_atm_kpa)
    w2 = humidity_ratio_kg_per_kgda(temp_c, rh_to_pct, p_atm_kpa=p_atm_kpa)
    dw = max(0.0, w1 - w2)
    h_fg_kj_per_kg = 2501.0
    return airflow_kgda_s * dw * h_fg_kj_per_kg


def shr(sensible_kw: float, total_kw: float) -> float:
    if total_kw <= 1e-6:
        return 1.0
    return max(0.0, min(1.0, sensible_kw / total_kw))

