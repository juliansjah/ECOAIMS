"""
precooling/scripts/backtest_common.py
=====================================
Bagian bersama skrip validate_adapter_3_2.py dan verify_constraints_3_3.py.

Pemilihan hari uji (tetap, supaya bisa direproduksi): 3 hari kerja pertama (Senin-Jumat) tiap bulan
pada tahun uji (bawaan 2024 = fold TEST suhu). Libur nasional TIDAK dikeluarkan (daftar libur 2024
belum ada di repo); ini keterbatasan yang ditulis di keluaran.
"""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd

from precooling.contracts import PrecoolingEngineInput, PrecoolingResult
from precooling.simulator import simulate_setpoint_schedule, working_hour_mask

BACKENDS = ("grid", "mpc", "cem", "ga")


def pick_test_days(year: int = 2024, per_month: int = 3) -> list[date]:
    days = []
    for m in range(1, 13):
        d = date(year, m, 1)
        picked = 0
        while d.month == m and picked < per_month:
            if d.weekday() < 5:
                days.append(d)
                picked += 1
            d += timedelta(days=1)
    return days


def energy_kwh(series_kw: list[float], dt_h: float = 1.0) -> float:
    return float(np.trapezoid(series_kw, dx=dt_h)) if hasattr(np, "trapezoid") else float(np.trapz(series_kw, dx=dt_h))


def schedule_of(result: PrecoolingResult) -> tuple[list[float], list[float]]:
    t = [float(p.temp_setpoint_c) for p in result.schedule.temperature_schedule]
    rh = [float(p.rh_setpoint_pct) for p in result.schedule.rh_schedule]
    return t, rh


def hard_constraints(payload: PrecoolingEngineInput, result: PrecoolingResult) -> dict:
    """Pemeriksaan INDEPENDEN atas jadwal keluaran (tidak memercayai constraint_check engine;
    _mpc_select mengembalikan ConstraintCheck() kosong)."""
    hv = payload.hvac
    t, rh = schedule_of(result)
    elec = result.comparison["optimized"].series.get("hvac_electrical_kw", []) if "optimized" in result.comparison else []
    p_max = hv.cooling_capacity_kw / hv.cop + 1e-9
    checks = {
        "setpoint_temp_in_range": bool(t) and all(hv.temp_setpoint_min_c - 1e-9 <= x <= hv.temp_setpoint_max_c + 1e-9 for x in t),
        "setpoint_rh_in_range": bool(rh) and all(hv.rh_min_pct - 1e-9 <= x <= hv.rh_max_pct + 1e-9 for x in rh),
        "hvac_power_within_capacity": all(x <= p_max for x in elec),
        "not_fallback": result.status != "fallback" and not result.explainability.fallback_used,
    }
    checks["all_pass"] = all(checks.values())
    return checks


def comfort_under_actual(actual_payload: PrecoolingEngineInput, result: PrecoolingResult) -> dict:
    """Simulasikan ulang jadwal terpilih pada cuaca AKTUAL; persen jam operasional dengan suhu
    23-26 °C, RH 40-60 %, dan RH <= 65 % (dihitung terpisah)."""
    t, rh = schedule_of(result)
    sim = simulate_setpoint_schedule(actual_payload, t, rh)
    zt = sim.series["zone_temp_c"]
    zr = sim.series["zone_rh_pct"]
    mask = working_hour_mask(actual_payload) or [True] * len(zt)
    idx = [i for i, m in enumerate(mask) if m and i < len(zt)]
    p = actual_payload
    n = max(1, len(idx))
    return {
        "temp_ok_pct": 100.0 * sum(p.comfort_temp_min_c <= zt[i] <= p.comfort_temp_max_c for i in idx) / n,
        "rh_ok_pct": 100.0 * sum(p.comfort_rh_min_pct <= zr[i] <= p.comfort_rh_max_pct for i in idx) / n,
        "rh_le_65_pct": 100.0 * sum(zr[i] <= 65.0 for i in idx) / n,
        "energy_kwh": energy_kwh(sim.series["hvac_electrical_kw"]),
        "n_working_steps": len(idx),
    }


def summarize(values: list[float]) -> dict:
    a = np.asarray([v for v in values if v is not None and np.isfinite(v)], dtype=float)
    if not len(a):
        return {"n": 0}
    return {"n": int(len(a)), "mean": float(a.mean()), "min": float(a.min()), "max": float(a.max())}


def mae(a: list[float], b: list[float]) -> float:
    x = pd.Series(a, dtype=float) - pd.Series(b, dtype=float)
    return float(x.abs().mean())
