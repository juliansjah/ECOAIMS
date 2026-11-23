from __future__ import annotations

from dataclasses import dataclass

from precooling.contracts import ObjectiveWeights, PrecoolingKPI


@dataclass
class ObjectiveScore:
    total: float
    components: dict[str, float]


def _safe_norm(value: float, ref: float) -> float:
    if ref <= 1e-6:
        return 0.0
    return max(-5.0, min(5.0, value / ref))


def compute_ipei(kpi: PrecoolingKPI) -> float:
    comfort = max(0.0, min(1.0, kpi.comfort_compliance_pct / 100.0))
    eff = max(0.0, min(1.0, kpi.exergy_efficiency))
    energy = max(0.0, min(1.0, kpi.energy_saving_kwh / max(1.0, kpi.energy_saving_kwh + 10.0)))
    return max(0.0, min(1.0, 0.45 * comfort + 0.35 * eff + 0.20 * energy))


def score_kpi(kpi: PrecoolingKPI, weights: ObjectiveWeights) -> ObjectiveScore:
    kpi.ipei = compute_ipei(kpi)

    cost_gain = max(0.0, kpi.cost_saving_rp)
    co2_gain = max(0.0, kpi.co2_reduction_kg)
    peak_gain = max(0.0, kpi.peak_reduction_kw)
    comfort_gain = max(0.0, kpi.comfort_compliance_pct)
    battery_penalty = max(0.0, (85.0 - kpi.comfort_compliance_pct))
    exergy_gain = max(0.0, kpi.exergy_efficiency)

    comp = {
        "cost": weights.cost * _safe_norm(cost_gain, 20000.0),
        "co2": weights.co2 * _safe_norm(co2_gain, 10.0),
        "peak": weights.peak * _safe_norm(peak_gain, 10.0),
        "comfort": weights.comfort * _safe_norm(comfort_gain, 100.0),
        "battery_health": -weights.battery_health * _safe_norm(battery_penalty, 20.0),
        "exergy": weights.exergy * _safe_norm(exergy_gain, 1.0),
        "ipei": 0.5 * _safe_norm(kpi.ipei, 1.0),
    }
    return ObjectiveScore(total=sum(comp.values()), components=comp)

