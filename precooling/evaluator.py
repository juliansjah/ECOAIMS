from __future__ import annotations

from precooling.contracts import PrecoolingKPI, ScenarioResult


def compute_delta_kpi(baseline: ScenarioResult, other: ScenarioResult) -> PrecoolingKPI:
    k_base = baseline.kpi
    k_other = other.kpi

    out = PrecoolingKPI(
        energy_saving_kwh=max(0.0, k_base.energy_saving_kwh - k_other.energy_saving_kwh),
        peak_reduction_kw=max(0.0, k_base.peak_reduction_kw - k_other.peak_reduction_kw),
        cost_saving_rp=max(0.0, k_base.cost_saving_rp - k_other.cost_saving_rp),
        co2_reduction_kg=max(0.0, k_base.co2_reduction_kg - k_other.co2_reduction_kg),
        comfort_compliance_pct=k_other.comfort_compliance_pct,
        latent_load_kwh=k_other.latent_load_kwh,
        shr_avg=k_other.shr_avg,
        exergy_efficiency=k_other.exergy_efficiency,
        ipei=k_other.ipei,
    )
    return out


def attach_absolute_kpi(result: ScenarioResult) -> ScenarioResult:
    series = result.series
    timestamps = result.timestamps

    hvac_kw = series.get("hvac_electrical_kw", [])
    grid_kw = series.get("grid_import_kw", [])

    if len(timestamps) >= 2:
        dt_h = (timestamps[1] - timestamps[0]).total_seconds() / 3600.0
    else:
        dt_h = 0.25

    energy_kwh = sum(hvac_kw) * dt_h
    peak_kw = max(hvac_kw) if hvac_kw else 0.0
    grid_kwh = sum(grid_kw) * dt_h

    result.kpi.energy_saving_kwh = float(energy_kwh)
    result.kpi.peak_reduction_kw = float(peak_kw)
    result.kpi.cost_saving_rp = float(grid_kwh * 1600.0)
    result.kpi.co2_reduction_kg = float(grid_kwh * 0.68)
    return result

