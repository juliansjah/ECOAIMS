"""
Kalibrasi otomatis model termal dua simpul dari data logger terbaru (Kontrol Adaptif).

Mode kalibrasi
  manual   : parameter tetap dari precooling/krke_params.py.
  otomatis : sebelum tiap hari dihitung, parameter disetel ulang dari jendela data terakhir (hanya data
             sebelum hari itu). Parameter baru hanya dipakai bila lolos pengaman:
               - data cukup (>= min_days hari dengan pembacaan),
               - galat (RMSE) di 2 hari terakhir jendela, yang TIDAK ikut disetel, turun minimal min_gain_k,
               - perubahan tiap parameter dibatasi 20 % per kalibrasi dan ditarik ke nilai lama (regularisasi),
               - RMSE <= max_rmse_k dan parameter di dalam batas fisik.
             Bila tidak lolos, parameter lama dipertahankan. Semua keputusan dicatat.

Kalibrasi hanya mengubah parameter model untuk REKOMENDASI. Tidak ada perintah ke AC (L2 di luar lingkup).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

PARAM_NAMES = ("thermal_tau_h", "mass_capacity_kwh_per_k", "mass_r_out_k_per_kw", "air_gain_fraction")
LOWER = (0.3, 0.5, 0.1, 0.0)
UPPER = (6.0, 200.0, 50.0, 1.0)


@dataclass
class CalibrationResult:
    until: str
    accepted: bool
    reason: str
    params_old: dict
    params_new: dict
    rmse_old_k: float
    rmse_new_k: float
    n_samples: int
    history: list = field(default_factory=list)

    def as_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items() if k != "history"}


def _gains_kw(index: pd.DatetimeIndex, weather: pd.DataFrame, building: dict, non_working: tuple[int, ...]) -> np.ndarray:
    from precooling.contracts import BuildingParams, WeatherPoint
    from precooling.heat_gains import zone_heat_gains_kw

    b = BuildingParams(**{k: v for k, v in building.items() if k in BuildingParams.model_fields})
    ghi = weather.get("ghi_w_m2")
    valid = ghi[ghi > 0] if ghi is not None else pd.Series(dtype=float)
    clim = valid.groupby(valid.index.hour).mean() if len(valid) else pd.Series(0.0, index=range(24))
    hourly = ghi.reindex(index.floor("h")) if ghi is not None else pd.Series(np.nan, index=index)
    valid_days = set(valid.index.normalize()) if len(valid) else set()
    out = np.empty(len(index))
    for i, t in enumerate(index):
        g = hourly.iloc[i] if i < len(hourly) else np.nan
        day_valid = t.normalize() in valid_days
        if not np.isfinite(g) or not day_valid:      # GHI tidak valid (mis. NASA setelah Agu 2026) -> iklim per jam
            g = float(clim.get(t.hour, 0.0))
        h = t.hour + t.minute / 60
        working = t.dayofweek not in non_working and 7.5 <= h < 16
        w = WeatherPoint(timestamp=t.to_pydatetime(), outdoor_temp_c=27.0, outdoor_rh_pct=70.0, ghi_w_m2=max(0.0, g))
        out[i] = zone_heat_gains_kw(b, w, None, working)["total_kw"]
    return out


def simulate(params, t_in: np.ndarray, t_out: np.ndarray, gains: np.ndarray, ac_on: np.ndarray,
             dt_h: float = 0.25, r_am: float = 1.2, setpoint_c: float = 26.0, capacity_kw: float = 21.1) -> np.ndarray:
    tau_a, c_m, r_mo, fa = params
    c_a = tau_a / r_am
    ta = tm = float(t_in[0])
    out = np.empty(len(t_in))
    for i in range(len(t_in)):
        qa, qm = fa * gains[i], (1 - fa) * gains[i]
        need = c_a / dt_h * (ta - setpoint_c) + (tm - ta) / r_am + qa
        qc = min(capacity_kw, max(0.0, need)) * ac_on[i]
        ta_n = ta + dt_h / c_a * ((tm - ta) / r_am + qa - qc)
        tm = tm + dt_h / c_m * ((ta - tm) / r_am + (t_out[i] - tm) / r_mo + qm)
        ta = ta_n
        out[i] = ta
    return out


def prepare_window(indoor_temp: pd.Series, weather: pd.DataFrame, until: pd.Timestamp, window_days: float,
                   building: dict, non_working=(4, 5, 6), ac_hours=(6.0, 16.0)):
    until = pd.Timestamp(until)
    t = indoor_temp[(indoor_temp.index < until) & (indoor_temp.index >= until - pd.Timedelta(days=window_days))]
    t = t.resample("15min").mean().interpolate(limit=4)
    to = weather["outdoor_temp_c"].sort_index()
    to = to[to.index < until].resample("15min").interpolate()
    d = pd.concat([t.rename("ti"), to.rename("to")], axis=1, sort=True).dropna()
    h = d.index.hour + d.index.minute / 60
    ac = ((~d.index.dayofweek.isin(list(non_working))) & (h >= ac_hours[0]) & (h < ac_hours[1])).astype(float)
    gains = _gains_kw(d.index, weather, building, tuple(non_working)) if len(d) else np.array([])
    return d, np.asarray(ac), gains


def calibrate(indoor_temp: pd.Series, weather: pd.DataFrame, until, current: dict, window_days: float = 14,
              min_days: float = 5, max_rmse_k: float = 1.0, non_working=(4, 5, 6), capacity_kw: float = 21.1,
              setpoint_c: float = 26.0, max_rel_change: float = 0.2, prior_weight: float = 0.5,
              min_gain_k: float = 0.01) -> CalibrationResult:
    """Setel ulang parameter dua simpul dari data sebelum `until`. `current` = setelan bangunan saat ini."""
    old = {k: float(current[k]) for k in PARAM_NAMES}
    d, ac, gains = prepare_window(indoor_temp, weather, until, window_days, current, non_working)
    n = len(d)
    if n < min_days * 96 * 0.8:
        return CalibrationResult(str(until), False, f"data kurang ({n} sampel 15 menit)", old, old,
                                 float("nan"), float("nan"), n)
    ti, to = d["ti"].to_numpy(), d["to"].to_numpy()
    sim = lambda p: simulate(p, ti, to, gains, ac, setpoint_c=setpoint_c, capacity_kw=capacity_kw)  # noqa: E731
    # Validasi tertahan: setel pada jendela kecuali 2 hari terakhir, terima hanya bila galat di 2 hari
    # terakhir (tidak ikut disetel) ikut turun. Ini mencegah parameter "hanyut" mengejar galat latih.
    n_hold = min(len(ti) // 4, 2 * 96)
    fit_m = np.arange(len(ti)) < len(ti) - n_hold
    hold_m = ~fit_m
    x0 = np.clip([old[k] for k in PARAM_NAMES], LOWER, UPPER)
    rmse = lambda p, m: float(np.sqrt(np.mean((sim(p)[m] - ti[m]) ** 2)))  # noqa: E731
    lo = np.maximum(LOWER, x0 * (1 - max_rel_change))
    hi = np.minimum(UPPER, x0 * (1 + max_rel_change))
    hi = np.where(hi <= lo, lo + 1e-6, hi)
    w = prior_weight * np.sqrt(fit_m.sum()) * 0.1
    fit = least_squares(lambda p: np.concatenate([(sim(p) - ti)[fit_m], w * (p - x0) / np.maximum(x0, 1e-3)]),
                        np.clip(x0, lo, hi), bounds=(lo, hi), max_nfev=200)
    new = dict(zip(PARAM_NAMES, map(float, fit.x)))
    rmse_old, rmse_new = rmse(x0, hold_m), rmse(fit.x, hold_m)   # dinilai di data tertahan
    if not np.isfinite(rmse_new):
        ok, why = False, "hasil kalibrasi tidak berhingga"
    elif rmse_new > max_rmse_k:
        ok, why = False, f"RMSE {rmse_new:.2f} K > batas {max_rmse_k} K"
    elif rmse_new >= rmse_old - min_gain_k:
        ok, why = False, f"tidak lebih baik (lama {rmse_old:.3f} K, baru {rmse_new:.3f} K)"
    else:
        ok, why = True, f"lebih baik: {rmse_old:.3f} -> {rmse_new:.3f} K"
    return CalibrationResult(str(until), ok, why, old, new if ok else old, rmse_old, rmse_new, n)
