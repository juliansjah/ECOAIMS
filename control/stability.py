"""
Analisis kestabilan dan tanggapan undak model termal RC ruang (Sistem Kontrol).

Model kontinu:  C dT/dt = (T_out - T)/R + Q_in - Q_ac     ->  pole s = -1/(R*C) = -1/tau
Diskrit (Euler maju, seperti precooling.thermal_state.step_thermal):
    T[k+1] = (1 - dt/tau) T[k] + ...   -> pole z = 1 - dt/tau, stabil bila |z| < 1, yaitu dt < 2*tau.
Loop tertutup dengan kendali proporsional AC  Q_ac = Kp (T - T_sp):
    pole s = -(1 + Kp*R)/tau  (selalu stabil untuk Kp >= 0, makin cepat bila Kp naik);
    galat tunak terhadap gangguan = 1/(1 + Kp*R) dari galat loop terbuka.
"""
from __future__ import annotations

import math

import numpy as np


def open_loop(r_k_per_kw: float, c_kwh_per_k: float) -> dict:
    tau = r_k_per_kw * c_kwh_per_k
    return {"tau_h": tau, "pole_per_h": -1.0 / tau, "rise_63_h": tau, "settling_2pct_h": 4.0 * tau,
            "stable": tau > 0}


def euler_discrete(r_k_per_kw: float, c_kwh_per_k: float, dt_h: float) -> dict:
    tau = r_k_per_kw * c_kwh_per_k
    z = 1.0 - dt_h / tau
    z_exact = math.exp(-dt_h / tau)
    return {"pole_z": z, "pole_z_exact": z_exact, "stable": abs(z) < 1, "max_stable_dt_h": 2 * tau,
            "oscillates": z < 0, "rel_error_pole": abs(z - z_exact) / z_exact}


def closed_loop_p(r_k_per_kw: float, c_kwh_per_k: float, kp_kw_per_k: float) -> dict:
    tau = r_k_per_kw * c_kwh_per_k
    tau_cl = tau / (1 + kp_kw_per_k * r_k_per_kw)
    return {"tau_cl_h": tau_cl, "pole_per_h": -1.0 / tau_cl, "steady_state_error_factor": 1 / (1 + kp_kw_per_k * r_k_per_kw),
            "stable": tau_cl > 0}


def step_response(tau_h: float, t0: float, t_final: float, hours: float = 8.0, dt_h: float = 1 / 6) -> tuple[np.ndarray, np.ndarray]:
    t = np.arange(0, hours + 1e-9, dt_h)
    return t, t_final + (t0 - t_final) * np.exp(-t / tau_h)


def check_engine_classes(dt_h: float = 0.25) -> list[dict]:
    """Kestabilan diskrit untuk kelas massa termal engine (R=1,2 K/kW; C 2,5/5,0/8,0 kWh/K)."""
    out = []
    for name, c in (("light", 2.5), ("medium", 5.0), ("heavy", 8.0)):
        d = euler_discrete(1.2, c, dt_h)
        d.update(open_loop(1.2, c))
        d["class"] = name
        out.append(d)
    return out
