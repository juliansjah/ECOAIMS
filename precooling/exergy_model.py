from __future__ import annotations

import math


def cooling_exergy_kw(cooling_kw: float, t_zone_c: float, t_supply_c: float, t0_c: float = 25.0) -> float:
    if cooling_kw <= 0:
        return 0.0
    t0_k = t0_c + 273.15
    tc_k = max(1.0, t_supply_c + 273.15)
    return cooling_kw * max(0.0, (t0_k / tc_k) - 1.0)


def exergy_efficiency(cooling_kw: float, electrical_kw: float, t_zone_c: float, t_supply_c: float) -> float:
    if electrical_kw <= 1e-6:
        return 0.0
    ex_kw = cooling_exergy_kw(cooling_kw, t_zone_c=t_zone_c, t_supply_c=t_supply_c)
    return max(0.0, min(1.0, ex_kw / electrical_kw))


def exergy_loss_penalty(ex_eff: float) -> float:
    return 1.0 - max(0.0, min(1.0, ex_eff))

