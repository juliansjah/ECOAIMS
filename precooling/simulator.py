from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np

# Kompatibilitas fungsi integrasi NumPy lintas versi
# NumPy 2.x mengganti np.trapz -> np.trapezoid
if hasattr(np, "trapezoid"):
    _integrate = np.trapezoid
else:
    _integrate = np.trapz  # fallback untuk NumPy 1.x

from precooling.config_service import get_precooling_config_service
from precooling.contracts import (
    PrecoolingCandidate,
    PrecoolingEngineInput,
    PrecoolingKPI,
    PrecoolingSchedule,
    ScenarioResult,
    SetpointPoint,
)
from precooling.exergy_model import exergy_efficiency
from precooling.latent_model import LatentState, init_latent_state, step_latent_simple
from precooling.psychrometrics import latent_load_kw_from_rh_change, shr
from precooling.thermal_state import ThermalState, step_thermal, thermal_mass_params


@dataclass
class SimulationOutputs:
    timestamps: list[datetime]
    zone_temp_c: list[float]
    zone_rh_pct: list[float]
    hvac_electrical_kw: list[float]
    hvac_cooling_kw: list[float]
    grid_import_kw: list[float]
    battery_discharge_kw: list[float]
    battery_charge_kw: list[float]
    exergy_eff: list[float]
    latent_kw: list[float]
    sensible_kw: list[float]


def _infer_dt_hours(timestamps: list[datetime]) -> float:
    if len(timestamps) < 2:
        return 0.25
    delta = (timestamps[1] - timestamps[0]).total_seconds() / 3600.0
    return max(1.0 / 60.0, min(1.0, float(delta)))


def working_hour_mask(payload: PrecoolingEngineInput) -> list[bool] | None:
    """Langkah mana yang termasuk jam operasional (occupancy[].working_hour).

    Item 3.2/D3-D5 (Permenkes 48/2016): KPI kenyamanan hanya dihitung pada jam operasional
    07.30-16.00. Dicocokkan per timestamp; bila occupancy panjangnya sama dengan weather tetapi
    timestamp berbeda format, dicocokkan per indeks. Kembalian None = tidak ada informasi jam
    operasional (tidak ada titik working_hour=True) -> perilaku lama, semua langkah dihitung.
    """
    occ = payload.occupancy or []
    if not occ or not any(o.working_hour for o in occ):
        return None
    by_ts = {o.timestamp: bool(o.working_hour) for o in occ}
    ts = [w.timestamp for w in payload.weather]
    if all(t in by_ts for t in ts):
        return [by_ts[t] for t in ts]
    if len(occ) == len(ts):
        return [bool(o.working_hour) for o in occ]
    return [by_ts.get(t, False) for t in ts]


def comfort_compliance_pct(payload: PrecoolingEngineInput, zone_temp_c: list[float], zone_rh_pct: list[float]) -> float:
    """Persentase langkah (jam operasional bila diketahui) dengan suhu DAN RH di batas kenyamanan."""
    mask = working_hour_mask(payload)
    idx = [i for i in range(len(zone_temp_c)) if mask is None or (i < len(mask) and mask[i])]
    if not idx:
        return 100.0
    ok = sum(
        1 for i in idx
        if payload.comfort_temp_min_c <= zone_temp_c[i] <= payload.comfort_temp_max_c
        and payload.comfort_rh_min_pct <= zone_rh_pct[i] <= payload.comfort_rh_max_pct
    )
    return 100.0 * ok / len(idx)


def build_schedule(payload: PrecoolingEngineInput, candidate: PrecoolingCandidate) -> PrecoolingSchedule:
    ts = [p.timestamp for p in payload.weather]
    if not ts:
        return PrecoolingSchedule()
    start = ts[0]
    end = ts[-1]

    baseline_temp = payload.comfort_temp_max_c
    baseline_rh = payload.comfort_rh_max_pct

    schedule_points: list[SetpointPoint] = []
    rh_points: list[SetpointPoint] = []

    window_end = candidate.start_time + timedelta(minutes=int(candidate.duration_min)) if candidate.start_time and candidate.duration_min else None

    for t in ts:
        t_sp = baseline_temp
        rh_sp = baseline_rh
        if candidate.scenario in {"rule_based", "optimized"} and candidate.start_time is not None:
            if window_end is not None and candidate.start_time <= t < window_end:
                t_sp = float(candidate.temp_setpoint_c or baseline_temp)
                rh_sp = float(candidate.rh_setpoint_pct or baseline_rh)
        schedule_points.append(SetpointPoint(timestamp=t, temp_setpoint_c=float(t_sp), rh_setpoint_pct=float(rh_sp)))
        rh_points.append(SetpointPoint(timestamp=t, temp_setpoint_c=float(t_sp), rh_setpoint_pct=float(rh_sp)))

    sched = PrecoolingSchedule(
        start_time=candidate.start_time,
        end_time=window_end,
        duration_min=int(candidate.duration_min or 0),
        temperature_schedule=schedule_points,
        rh_schedule=rh_points,
        energy_source_support={},
    )
    return sched


def simulate_candidate(payload: PrecoolingEngineInput, candidate: PrecoolingCandidate) -> ScenarioResult:
    cfg = get_precooling_config_service().get_active(payload.zone_id)
    latent_enabled = bool(cfg.advanced.enable_latent_model)
    exergy_enabled = bool(cfg.advanced.enable_exergy_model)

    ts = [p.timestamp for p in payload.weather]
    dt_h = _infer_dt_hours(ts)

    indoor0 = payload.indoor[0]
    thermal = ThermalState(zone_temp_c=indoor0.zone_temp_c, mass_temp_c=indoor0.zone_temp_c)
    latent = init_latent_state(zone_temp_c=indoor0.zone_temp_c, zone_rh_pct=indoor0.zone_rh_pct)

    r_k_per_kw, c_kwh_per_k = thermal_mass_params(payload.building.thermal_mass_class)
    internal_gain_kw = payload.building.internal_gain_w / 1000.0

    schedule = build_schedule(payload, candidate)

    out = SimulationOutputs(
        timestamps=ts,
        zone_temp_c=[],
        zone_rh_pct=[],
        hvac_electrical_kw=[],
        hvac_cooling_kw=[],
        grid_import_kw=[],
        battery_discharge_kw=[],
        battery_charge_kw=[],
        exergy_eff=[],
        latent_kw=[],
        sensible_kw=[],
    )

    hvac = payload.hvac
    soc = (payload.energy[0].battery_soc if payload.energy else 0.5)
    soc_min = payload.battery_soc_min
    soc_max = payload.battery_soc_max

    for i, w in enumerate(payload.weather):
        setpoint = schedule.temperature_schedule[i]
        t_sp = setpoint.temp_setpoint_c
        rh_sp = setpoint.rh_setpoint_pct

        error = max(0.0, thermal.zone_temp_c - t_sp)
        hvac_cooling_kw = min(hvac.cooling_capacity_kw, error * 8.0)

        electrical_kw = hvac_cooling_kw / max(1e-6, hvac.cop)

        ventilation_factor = min(1.0, payload.building.ach * dt_h)
        dehum_strength = min(1.0, 0.6 * (hvac_cooling_kw / max(1e-6, hvac.cooling_capacity_kw)))
        if latent_enabled:
            latent_next = step_latent_simple(
                zone_temp_c=thermal.zone_temp_c,
                state=latent,
                outdoor_rh_pct=w.outdoor_rh_pct,
                ventilation_factor=ventilation_factor,
                dehumidification_strength=dehum_strength,
                target_rh_pct=rh_sp,
                dt_hours=dt_h,
            )
        else:
            latent_next = latent

        airflow_kgda_s = 0.6
        if latent_enabled:
            latent_kw = latent_load_kw_from_rh_change(
                airflow_kgda_s=airflow_kgda_s,
                temp_c=thermal.zone_temp_c,
                rh_from_pct=latent.zone_rh_pct,
                rh_to_pct=latent_next.zone_rh_pct,
            )
        else:
            latent_kw = 0.0

        sensible_kw = hvac_cooling_kw
        total_kw = sensible_kw + latent_kw
        shr_val = shr(sensible_kw, total_kw)

        thermal = step_thermal(
            state=thermal,
            outdoor_temp_c=w.outdoor_temp_c,
            internal_gain_kw=internal_gain_kw,
            hvac_sensible_kw=hvac_cooling_kw,
            r_k_per_kw=r_k_per_kw,
            c_kwh_per_k=c_kwh_per_k,
            dt_hours=dt_h,
        )
        latent = latent_next

        pv_kw = payload.energy[i].pv_forecast_kw if payload.energy and i < len(payload.energy) else 0.0
        wt_kw = payload.energy[i].wt_forecast_kw if payload.energy and i < len(payload.energy) else 0.0
        re_kw = pv_kw + wt_kw
        load_kw = electrical_kw
        net_kw = load_kw - re_kw

        battery_discharge_kw = 0.0
        battery_charge_kw = 0.0
        grid_import_kw = 0.0

        if net_kw > 0:
            if soc > soc_min:
                battery_discharge_kw = min(net_kw, payload.energy[i].battery_power_limit_kw if payload.energy and i < len(payload.energy) else 0.0)
                soc = max(soc_min, soc - (battery_discharge_kw * dt_h) / 100.0)
                net_kw -= battery_discharge_kw
            grid_import_kw = max(0.0, net_kw)
        else:
            surplus = -net_kw
            if soc < soc_max:
                battery_charge_kw = min(surplus, payload.energy[i].battery_power_limit_kw if payload.energy and i < len(payload.energy) else 0.0)
                soc = min(soc_max, soc + (battery_charge_kw * dt_h) / 100.0)

        if exergy_enabled:
            ex_eff = exergy_efficiency(
                cooling_kw=hvac_cooling_kw,
                electrical_kw=electrical_kw,
                t_zone_c=thermal.zone_temp_c,
                t_supply_c=(indoor0.supply_air_temp_c or 14.0),
            )
        else:
            ex_eff = 0.0

        out.zone_temp_c.append(thermal.zone_temp_c)
        out.zone_rh_pct.append(latent.zone_rh_pct)
        out.hvac_electrical_kw.append(electrical_kw)
        out.hvac_cooling_kw.append(hvac_cooling_kw)
        out.grid_import_kw.append(grid_import_kw)
        out.battery_discharge_kw.append(battery_discharge_kw)
        out.battery_charge_kw.append(battery_charge_kw)
        out.exergy_eff.append(ex_eff)
        out.latent_kw.append(latent_kw)
        out.sensible_kw.append(sensible_kw)

    energy_kwh = float(_integrate(out.hvac_electrical_kw, dx=dt_h))
    peak_kw = float(max(out.hvac_electrical_kw) if out.hvac_electrical_kw else 0.0)
    avg_ex = float(np.mean(out.exergy_eff) if out.exergy_eff else 0.0)
    avg_shr = float(np.mean([shr(out.sensible_kw[i], out.sensible_kw[i] + out.latent_kw[i]) for i in range(len(out.sensible_kw))]) if out.sensible_kw else 0.75)
    latent_kwh = float(_integrate(out.latent_kw, dx=dt_h))

    comfort_pct = comfort_compliance_pct(payload, out.zone_temp_c, out.zone_rh_pct)

    tariff = payload.energy[0].grid_tariff_rp_per_kwh if payload.energy else 1600.0
    ef = payload.energy[0].grid_emission_factor_kg_per_kwh if payload.energy else 0.68
    grid_import_kwh = float(_integrate(out.grid_import_kw, dx=dt_h))
    cost_rp = grid_import_kwh * tariff
    co2_kg = grid_import_kwh * ef

    kpi = PrecoolingKPI(
        energy_saving_kwh=0.0,
        peak_reduction_kw=0.0,
        cost_saving_rp=0.0,
        co2_reduction_kg=0.0,
        comfort_compliance_pct=float(comfort_pct),
        latent_load_kwh=float(latent_kwh),
        shr_avg=float(avg_shr),
        exergy_efficiency=float(avg_ex if exergy_enabled else 0.0),
        ipei=0.0,
    )

    return ScenarioResult(
        schedule=schedule,
        kpi=kpi,
        series={
            "zone_temp_c": out.zone_temp_c,
            "zone_rh_pct": out.zone_rh_pct,
            "hvac_electrical_kw": out.hvac_electrical_kw,
            "grid_import_kw": out.grid_import_kw,
            "battery_discharge_kw": out.battery_discharge_kw,
            "battery_charge_kw": out.battery_charge_kw,
            "exergy_eff": out.exergy_eff,
        },
        timestamps=out.timestamps,
    )


def simulate_setpoint_schedule(
    payload: PrecoolingEngineInput,
    temp_setpoints_c: list[float],
    rh_setpoints_pct: list[float],
) -> ScenarioResult:
    cfg = get_precooling_config_service().get_active(payload.zone_id)
    latent_enabled = bool(cfg.advanced.enable_latent_model)
    exergy_enabled = bool(cfg.advanced.enable_exergy_model)

    ts = [p.timestamp for p in payload.weather]
    dt_h = _infer_dt_hours(ts)

    indoor0 = payload.indoor[0]
    thermal = ThermalState(zone_temp_c=indoor0.zone_temp_c, mass_temp_c=indoor0.zone_temp_c)
    latent = init_latent_state(zone_temp_c=indoor0.zone_temp_c, zone_rh_pct=indoor0.zone_rh_pct)

    r_k_per_kw, c_kwh_per_k = thermal_mass_params(payload.building.thermal_mass_class)
    internal_gain_kw = payload.building.internal_gain_w / 1000.0

    baseline_temp = payload.comfort_temp_max_c
    baseline_rh = payload.comfort_rh_max_pct

    n = len(ts)
    if len(temp_setpoints_c) < n:
        temp_setpoints_c = list(temp_setpoints_c) + [baseline_temp] * (n - len(temp_setpoints_c))
    if len(rh_setpoints_pct) < n:
        rh_setpoints_pct = list(rh_setpoints_pct) + [baseline_rh] * (n - len(rh_setpoints_pct))

    schedule_points: list[SetpointPoint] = []
    for i, t in enumerate(ts):
        schedule_points.append(
            SetpointPoint(timestamp=t, temp_setpoint_c=float(temp_setpoints_c[i]), rh_setpoint_pct=float(rh_setpoints_pct[i]))
        )

    schedule = PrecoolingSchedule(
        start_time=ts[0] if ts else None,
        end_time=ts[-1] if ts else None,
        duration_min=int((n - 1) * dt_h * 60) if n > 1 else 0,
        temperature_schedule=schedule_points,
        rh_schedule=schedule_points,
        energy_source_support={},
    )

    out = SimulationOutputs(
        timestamps=ts,
        zone_temp_c=[],
        zone_rh_pct=[],
        hvac_electrical_kw=[],
        hvac_cooling_kw=[],
        grid_import_kw=[],
        battery_discharge_kw=[],
        battery_charge_kw=[],
        exergy_eff=[],
        latent_kw=[],
        sensible_kw=[],
    )

    hvac = payload.hvac
    soc = (payload.energy[0].battery_soc if payload.energy else 0.5)
    soc_min = payload.battery_soc_min
    soc_max = payload.battery_soc_max

    for i, w in enumerate(payload.weather):
        t_sp = float(temp_setpoints_c[i])
        rh_sp = float(rh_setpoints_pct[i])

        error = max(0.0, thermal.zone_temp_c - t_sp)
        hvac_cooling_kw = min(hvac.cooling_capacity_kw, error * 8.0)
        electrical_kw = hvac_cooling_kw / max(1e-6, hvac.cop)

        ventilation_factor = min(1.0, payload.building.ach * dt_h)
        dehum_strength = min(1.0, 0.6 * (hvac_cooling_kw / max(1e-6, hvac.cooling_capacity_kw)))
        if latent_enabled:
            latent_next = step_latent_simple(
                zone_temp_c=thermal.zone_temp_c,
                state=latent,
                outdoor_rh_pct=w.outdoor_rh_pct,
                ventilation_factor=ventilation_factor,
                dehumidification_strength=dehum_strength,
                target_rh_pct=rh_sp,
                dt_hours=dt_h,
            )
        else:
            latent_next = latent

        airflow_kgda_s = 0.6
        if latent_enabled:
            latent_kw = latent_load_kw_from_rh_change(
                airflow_kgda_s=airflow_kgda_s,
                temp_c=thermal.zone_temp_c,
                rh_from_pct=latent.zone_rh_pct,
                rh_to_pct=latent_next.zone_rh_pct,
            )
        else:
            latent_kw = 0.0

        sensible_kw = hvac_cooling_kw

        thermal = step_thermal(
            state=thermal,
            outdoor_temp_c=w.outdoor_temp_c,
            internal_gain_kw=internal_gain_kw,
            hvac_sensible_kw=hvac_cooling_kw,
            r_k_per_kw=r_k_per_kw,
            c_kwh_per_k=c_kwh_per_k,
            dt_hours=dt_h,
        )
        latent = latent_next

        pv_kw = payload.energy[i].pv_forecast_kw if payload.energy and i < len(payload.energy) else 0.0
        wt_kw = payload.energy[i].wt_forecast_kw if payload.energy and i < len(payload.energy) else 0.0
        re_kw = pv_kw + wt_kw
        load_kw = electrical_kw
        net_kw = load_kw - re_kw

        battery_discharge_kw = 0.0
        battery_charge_kw = 0.0
        grid_import_kw = 0.0

        if net_kw > 0:
            if soc > soc_min:
                limit_kw = payload.energy[i].battery_power_limit_kw if payload.energy and i < len(payload.energy) else 0.0
                battery_discharge_kw = min(net_kw, limit_kw)
                soc = max(soc_min, soc - (battery_discharge_kw * dt_h) / 100.0)
                net_kw -= battery_discharge_kw
            grid_import_kw = max(0.0, net_kw)
        else:
            surplus = -net_kw
            if soc < soc_max:
                limit_kw = payload.energy[i].battery_power_limit_kw if payload.energy and i < len(payload.energy) else 0.0
                battery_charge_kw = min(surplus, limit_kw)
                soc = min(soc_max, soc + (battery_charge_kw * dt_h) / 100.0)

        if exergy_enabled:
            ex_eff = exergy_efficiency(
                cooling_kw=hvac_cooling_kw,
                electrical_kw=electrical_kw,
                t_zone_c=thermal.zone_temp_c,
                t_supply_c=(indoor0.supply_air_temp_c or 14.0),
            )
        else:
            ex_eff = 0.0

        out.zone_temp_c.append(thermal.zone_temp_c)
        out.zone_rh_pct.append(latent.zone_rh_pct)
        out.hvac_electrical_kw.append(electrical_kw)
        out.hvac_cooling_kw.append(hvac_cooling_kw)
        out.grid_import_kw.append(grid_import_kw)
        out.battery_discharge_kw.append(battery_discharge_kw)
        out.battery_charge_kw.append(battery_charge_kw)
        out.exergy_eff.append(ex_eff)
        out.latent_kw.append(latent_kw)
        out.sensible_kw.append(sensible_kw)

    avg_ex = float(np.mean(out.exergy_eff) if out.exergy_eff else 0.0)
    avg_shr = float(
        np.mean([shr(out.sensible_kw[i], out.sensible_kw[i] + out.latent_kw[i]) for i in range(len(out.sensible_kw))])
        if out.sensible_kw
        else 0.75
    )
    latent_kwh = float(_integrate(out.latent_kw, dx=dt_h))

    comfort_pct = comfort_compliance_pct(payload, out.zone_temp_c, out.zone_rh_pct)

    kpi = PrecoolingKPI(
        energy_saving_kwh=0.0,
        peak_reduction_kw=0.0,
        cost_saving_rp=0.0,
        co2_reduction_kg=0.0,
        comfort_compliance_pct=float(comfort_pct),
        latent_load_kwh=float(latent_kwh),
        shr_avg=float(avg_shr),
        exergy_efficiency=float(avg_ex if exergy_enabled else 0.0),
        ipei=0.0,
    )

    return ScenarioResult(
        schedule=schedule,
        kpi=kpi,
        series={
            "zone_temp_c": out.zone_temp_c,
            "zone_rh_pct": out.zone_rh_pct,
            "hvac_electrical_kw": out.hvac_electrical_kw,
            "grid_import_kw": out.grid_import_kw,
            "battery_discharge_kw": out.battery_discharge_kw,
            "battery_charge_kw": out.battery_charge_kw,
            "exergy_eff": out.exergy_eff,
        },
        timestamps=out.timestamps,
    )
