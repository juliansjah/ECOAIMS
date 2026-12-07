"""
shadow/l0_dataset.py -- replay/L0: dataset pembanding setpoint aktual vs rekomendasi (item 3.4/3.30).

Keluaran L0 (pembimbing 22 Okt 2026): t, setpoint_aktual, setpoint_rekomendasi, prediksi_energi,
prediksi_suhu_ruang. TIDAK ada rekomendasi ke operator, tidak ada perintah.

Syarat replay minggu 1-4 (diterima pembimbing):
    (i)   berkas logger disalin apa adanya dan di-hash      -> shadow.hashing; hash dicatat per baris
    (ii)  replay memakai cap waktu asli, tiap langkah HANYA data <= t0
                                                            -> observations_until(); diuji
    (iii) keluaran berlabel mode=replay, tidak tercampur L0 live
                                                            -> kolom mode; save_l0_dataset menolak campur

Titik sambung ke MPC: make_mpc_recommender(). Untuk Okt 2026 belum bisa dijalankan penuh karena
cuaca luar terukur sezaman belum ada (3.21); fungsi itu menolak jalan (WeatherUnavailableError)
alih-alih diam-diam memakai angka placeholder.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Iterable

import numpy as np
import pandas as pd

MODES = ("replay", "live")
SETPOINT_LIMITS = (18.0, 28.0)
L0_COLUMNS = ["t", "mode", "zone", "ac_status", "setpoint_aktual", "setpoint_rekomendasi",
              "prediksi_energi_kwh", "prediksi_suhu_ruang_c", "prediksi_suhu_c", "prediksi_rh_saran_pct", "prediksi_rh_pct",
              "prediksi_co2_ppm", "saran_ventilasi", "suhu_ruang_terukur_c", "rh_terukur_pct",
              "co2_terukur_ppm", "last_obs_time", "n_obs_used", "source_sha256", "catatan"]

Recommender = Callable[[pd.Timestamp, pd.DataFrame], "dict | None"]


class WeatherUnavailableError(RuntimeError):
    """Cuaca luar terukur sezaman tidak tersedia untuk t0."""


class ModeMixError(ValueError):
    """Mencoba mencampur baris replay dan live dalam satu berkas."""


def observations_until(df: pd.DataFrame, t0) -> pd.DataFrame:
    """Salinan data dengan cap waktu <= t0 saja (anti-bocor)."""
    s = df[~df.index.duplicated(keep="first")].sort_index()
    return s.loc[: pd.Timestamp(t0)].copy()


INDOOR_TEMP_PLAUSIBLE_C = (10.0, 45.0)
INDOOR_RH_PLAUSIBLE_PCT = (5.0, 100.0)


def indoor_data_problem(obs: pd.DataFrame, t0, max_age_h: float = 1.0, stuck_h: float = 3.0) -> str:
    """Periksa pembacaan ruang sebelum dipakai MPC (tracker 3.9). Kembalikan "" bila aman.

    - logger mati/terlambat: pembacaan terakhir lebih tua dari max_age_h;
    - nilai tidak masuk akal: suhu di luar 10-45 °C atau RH di luar 5-100 %;
    - sensor macet: suhu DAN RH persis sama selama >= stuck_h jam terakhir.
    """
    if obs is None or not len(obs):
        return "tidak ada pembacaan ruang <= t0"
    t0 = pd.Timestamp(t0)
    age_h = (t0 - obs.index.max()) / pd.Timedelta(hours=1)
    if age_h > max_age_h:
        return f"pembacaan ruang terakhir {age_h:.1f} jam lalu (> {max_age_h} jam): logger diduga mati"
    last = obs.iloc[-1]
    tc = last.get("temp_c", np.nan)
    rh = last.get("rh_pct", np.nan)
    if pd.isna(tc) or not (INDOOR_TEMP_PLAUSIBLE_C[0] <= float(tc) <= INDOOR_TEMP_PLAUSIBLE_C[1]):
        return f"suhu ruang {tc} °C tidak masuk akal"
    if pd.isna(rh) or not (INDOOR_RH_PLAUSIBLE_PCT[0] <= float(rh) <= INDOOR_RH_PLAUSIBLE_PCT[1]):
        return f"RH ruang {rh} % tidak masuk akal"
    win = obs.loc[obs.index >= t0 - pd.Timedelta(hours=stuck_h)]
    span_h = (win.index.max() - win.index.min()) / pd.Timedelta(hours=1) if len(win) else 0
    if len(win) >= 6 and span_h >= stuck_h * 0.9 and win["temp_c"].nunique() == 1 and \
            ("rh_pct" not in win or win["rh_pct"].nunique() == 1):
        return f"suhu dan RH tidak berubah selama {span_h:.1f} jam: sensor diduga macet"
    return ""


def build_l0_dataset(times: Iterable, indoor: pd.DataFrame, recommender: Recommender | None,
                     events: pd.DataFrame | None = None, zone: str = "floor2_a", mode: str = "replay",
                     source_sha256: str | None = None, max_indoor_age_h: float = 1.0,
                     stuck_h: float = 3.0) -> pd.DataFrame:
    if mode not in MODES:
        raise ValueError(f"mode harus salah satu {MODES}")
    from shadow.ac_event_log import ac_state_at

    times = pd.DatetimeIndex(pd.to_datetime(list(times)))
    state = ac_state_at(events, zone, times) if events is not None else None
    rows = []
    for t0 in times:
        obs = observations_until(indoor, t0)
        last = obs.iloc[-1] if len(obs) else None
        rec, note = None, ""
        problem = indoor_data_problem(obs, t0, max_indoor_age_h, stuck_h) if len(obs) else ""
        if problem:
            note = f"tidak ada rekomendasi: {problem}"
        elif recommender is not None and len(obs):
            try:
                rec = recommender(t0, obs)
            except WeatherUnavailableError as e:
                note = f"tidak ada rekomendasi: {e}"
            except Exception as e:  # engine gagal pada satu langkah tidak boleh menghentikan seluruh run
                note = f"tidak ada rekomendasi: engine gagal ({type(e).__name__}: {e})"
            if rec is not None:
                sp = rec.get("setpoint_rekomendasi", np.nan)
                if pd.isna(sp) or not np.isfinite(float(sp)):
                    rec, note = None, "tidak ada rekomendasi: setpoint engine tidak valid"
        if len(obs) and obs.index.max() > t0:  # pragma: no cover - dijaga observations_until
            raise AssertionError("data masa depan bocor ke rekomendasi")
        rows.append({
            "t": t0, "mode": mode, "zone": zone,
            "ac_status": state.at[t0, "ac_status"] if state is not None else "unknown",
            "setpoint_aktual": state.at[t0, "setpoint_aktual"] if state is not None else np.nan,
            "setpoint_rekomendasi": (rec or {}).get("setpoint_rekomendasi", np.nan),
            "prediksi_energi_kwh": (rec or {}).get("prediksi_energi_kwh", np.nan),
            "prediksi_suhu_ruang_c": (rec or {}).get("prediksi_suhu_ruang_c", np.nan),
            "prediksi_rh_saran_pct": (rec or {}).get("prediksi_rh_saran_pct", np.nan),
            "suhu_ruang_terukur_c": float(last["temp_c"]) if last is not None and "temp_c" in last else np.nan,
            "rh_terukur_pct": float(last["rh_pct"]) if last is not None and "rh_pct" in last else np.nan,
            "co2_terukur_ppm": float(last["co2_ppm"]) if last is not None and "co2_ppm" in last else np.nan,
            "last_obs_time": obs.index.max() if len(obs) else pd.NaT,
            "n_obs_used": int(len(obs)),
            "source_sha256": source_sha256,
            "catatan": note or (rec or {}).get("catatan", ""),
        })
    return pd.DataFrame(rows, columns=L0_COLUMNS)


def save_l0_dataset(df: pd.DataFrame, path: str | Path, append: bool = True) -> Path:
    """Simpan CSV. Menolak bila satu berkas berisi lebih dari satu mode (replay vs live)."""
    modes = set(df["mode"].dropna().unique())
    if len(modes) > 1:
        raise ModeMixError(f"satu dataset berisi beberapa mode: {sorted(modes)}")
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if append and p.exists():
        old_modes = set(pd.read_csv(p, usecols=["mode"])["mode"].dropna().unique())
        if old_modes and old_modes != modes:
            raise ModeMixError(f"{p.name} berisi mode {sorted(old_modes)}, data baru {sorted(modes)}; pakai berkas terpisah")
        df.to_csv(p, mode="a", header=False, index=False)
    else:
        df.to_csv(p, index=False)
    return p


def check_safety(df: pd.DataFrame, limits: tuple[float, float] = SETPOINT_LIMITS,
                 max_rate_c_per_h: float | None = None) -> dict:
    """Syarat gerbang (c): 0 pelanggaran batas setpoint & batas laju di seluruh periode bayangan.

    Angka batas laju BELUM ditetapkan pembimbing -> bawaan None = 'tidak_diperiksa' (bukan 'lolos')."""
    rec = df.dropna(subset=["setpoint_rekomendasi"]).sort_values("t")
    lo, hi = limits
    out_range = rec[(rec["setpoint_rekomendasi"] < lo) | (rec["setpoint_rekomendasi"] > hi)]
    result = {"n_recommendations": int(len(rec)), "limits_c": [lo, hi],
              "range_violations": int(len(out_range)),
              "range_violation_times": [str(t) for t in out_range["t"]]}
    if max_rate_c_per_h is None:
        result["rate_check"] = "tidak_diperiksa"
        result["rate_violations"] = None
    else:
        t = pd.to_datetime(rec["t"])
        dh = t.diff().dt.total_seconds().div(3600.0)
        rate = rec["setpoint_rekomendasi"].diff().abs() / dh
        viol = rec[(rate > max_rate_c_per_h + 1e-9).to_numpy()]
        result["rate_check"] = "diperiksa"
        result["max_rate_c_per_h"] = max_rate_c_per_h
        result["rate_violations"] = int(len(viol))
    result["passes"] = (result["range_violations"] == 0 and result["rate_violations"] == 0)
    return result


# ---------------------------------------------------------------------------
# Titik sambung ke MPC
# ---------------------------------------------------------------------------
def make_mpc_recommender(measured_weather: pd.DataFrame, zone: str = "floor2_a", backend: str = "mpc",
                         horizon_h: int = 8, max_weather_age_h: float = 2.0, service=None,
                         holidays=(), temp_forecaster=None, weather_delay_h: float = 0.0) -> Recommender:
    """Rekomendasi per t0 dari engine precooling, hanya dengan data <= t0.

    - kondisi awal ruangan = pembacaan logger terakhir <= t0;
    - cuaca luar: terukur <= t0; jam sesudah t0 = ramalan `temp_forecaster(t0, steps)` bila diberikan
      (mis. model fine-tuning AWS), selain itu placeholder persistensi 24 jam. Bila peramal gagal,
      jatuh ke persistensi dan dicatat;
    - bila pengukuran cuaca terakhir lebih tua dari max_weather_age_h -> WeatherUnavailableError;
    - weather_delay_h: cuaca jam ke-t baru dianggap tersedia pada t + weather_delay_h (NASA POWER per jam
      adalah rata-rata satu jam, jadi untuk jalur NASA dipakai 1 jam agar tidak ada data yang belum lengkap).
    Kembalian: setpoint langkah pertama, energi listrik HVAC terprediksi selama horizon, suhu ruang
    terprediksi pada akhir langkah pertama."""
    from datetime import timedelta, timezone

    from ai_forecast.features import rh_source
    from ai_forecast.mpc_adapter import ZONE_OCCUPANCY, _persistence, is_working_step
    from precooling.contracts import IndoorPoint, OccupancyPoint, PrecoolingEngineInput

    wib = timezone(timedelta(hours=7))
    mw = measured_weather.sort_index()

    def _rec(t0: pd.Timestamp, obs: pd.DataFrame) -> dict | None:
        t0 = pd.Timestamp(t0)
        avail = t0 - pd.Timedelta(hours=weather_delay_h)            # batas data cuaca yang sudah lengkap
        past = mw.loc[:avail]
        if past["outdoor_temp_c"].dropna().empty or \
                (t0 - past["outdoor_temp_c"].dropna().index.max()) > pd.Timedelta(hours=max_weather_age_h):
            raise WeatherUnavailableError(f"cuaca luar terukur <= {avail} tidak tersedia/terlalu lama")
        start = t0.ceil("1h")
        steps = pd.date_range(start, periods=horizon_h, freq="1h")
        temp = _persistence(past["outdoor_temp_c"], steps, avail)
        src_note = "persistensi 24 jam"
        if temp_forecaster is not None:
            try:
                fc = temp_forecaster(avail, steps)
                measured = past["outdoor_temp_c"].reindex(steps)        # jam yang sudah terukur tetap terukur
                fc = measured.where(measured.notna() & (steps <= avail), fc)
                if fc.notna().all():
                    temp, src_note = fc.astype(float), getattr(temp_forecaster, "name", "peramal")
            except Exception as e:  # noqa: BLE001
                src_note = f"persistensi 24 jam (peramal gagal: {type(e).__name__})"
        rh = rh_source.rh_for_timestamps(past["outdoor_rh_pct"], steps, allow_persistence=True)[rh_source.RH_COLUMN]
        if temp.isna().any():
            raise WeatherUnavailableError("placeholder persistensi 24 jam tidak lengkap")
        last = obs.iloc[-1]
        n_occ = ZONE_OCCUPANCY.get(zone, 0)
        payload = PrecoolingEngineInput(
            zone_id=zone, optimizer_backend=backend, scenario="optimized",
            weather=[{"timestamp": s.to_pydatetime().replace(tzinfo=wib), "outdoor_temp_c": float(temp[s]),
                      "outdoor_rh_pct": float(rh[s])} for s in steps],
            indoor=[IndoorPoint(timestamp=steps[0].to_pydatetime().replace(tzinfo=wib),
                                zone_temp_c=float(last["temp_c"]), zone_rh_pct=float(last["rh_pct"]),
                                co2_ppm=float(last["co2_ppm"]) if "co2_ppm" in last and pd.notna(last["co2_ppm"]) else None)],
            occupancy=[OccupancyPoint(timestamp=s.to_pydatetime().replace(tzinfo=wib),
                                      working_hour=is_working_step(s, holidays),
                                      occupancy_level=float(n_occ if is_working_step(s, holidays) else 0))
                       for s in steps],
        )
        svc = service
        if svc is None:
            from precooling.service import PrecoolingEngineService
            svc = PrecoolingEngineService()
        r = svc.run(payload)
        opt = r.comparison.get("optimized")
        elec = opt.series.get("hvac_electrical_kw", []) if opt else []
        zt = opt.series.get("zone_temp_c", []) if opt else []
        zr = opt.series.get("zone_rh_pct", []) if opt else []
        sched = r.schedule.temperature_schedule
        return {"setpoint_rekomendasi": float(sched[0].temp_setpoint_c) if sched else np.nan,
                "prediksi_energi_kwh": float(np.sum(elec)) if elec else np.nan,
                "prediksi_suhu_ruang_c": float(zt[0]) if zt else np.nan,
                "prediksi_rh_saran_pct": float(zr[0]) if zr else np.nan,
                "catatan": f"engine {backend}, status {r.status}, suhu luar: {src_note}"}

    return _rec
