"""
shadow/evaluasi_model_ruang.py
==============================
Validasi model ruang AOE-Genesys secara open-loop dan closed-loop, serta analisis residual
(revisi reviewer Des 2026).

1. Model dua simpul (parameter tetap krke_params, cuaca NASA) pada periode yang tidak dipakai kalibrasi:
   - open-loop  : satu kali simulasi sepanjang periode dari suhu terukur awal, tanpa koreksi pengukuran;
   - closed-loop: setiap awal jam keadaan model di-reset ke suhu terukur (seperti MPC memakai logger
                  terakhir), lalu disimulasikan 1 sampai 8 jam ke depan.
   Dilaporkan RMSE, MAE, bias per horizon, autokorelasi residual (ACF) dan uji Ljung-Box.
2. Prediksi kondisi nyata satu jam (Ridge/ARX, kolom prediksi_*_c di l0_live.csv) terhadap persistensi:
   RMSE, MAE, bias, ACF lag 1, Ljung-Box, uji Diebold-Mariano, dan selang kepercayaan 95 % selisih MAE
   (bootstrap per hari).

    python -m shadow.evaluasi_model_ruang --logger <logger csv/XLS> --weather <NASA csv> --l0 results\\l0_live_krke\\l0_live.csv
Keluaran: results/evaluasi/model_ruang.json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from ai_forecast import stats_eval as se

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "evaluasi"
STEPS_PER_H = 4      # langkah 15 menit


def _read_indoor(path: str) -> pd.Series:
    p = Path(path)
    if p.suffix.lower() == ".csv":
        d = pd.read_csv(p, parse_dates=[0]).set_index(pd.read_csv(p, nrows=0).columns[0])
        col = "temp_c" if "temp_c" in d else "temp"
        return d[col].astype(float).sort_index()
    from shadow import indoor_logger as il
    return il.read_logger(p)["temp_c"].astype(float)


def _resid_stats(r: np.ndarray, lags: int = 10) -> dict:
    a = se.acf(r, 24)
    lb = se.ljung_box(r, lags)
    return {"acf_lag1": float(a[1]), "acf_lag24": float(a[24]), "ljung_box_q": lb["q"], "ljung_box_p": lb["p_value"],
            "lags": lags}


def two_node(indoor_temp: pd.Series, weather: pd.DataFrame, start: str, end: str, max_h: int = 8) -> dict:
    from control.auto_calibration import PARAM_NAMES, prepare_window, simulate
    from precooling.krke_params import KRKE_BUILDING

    start, end = pd.Timestamp(start), pd.Timestamp(end)
    days = (end - start) / pd.Timedelta(days=1)
    d, ac, gains = prepare_window(indoor_temp, weather, end, days, KRKE_BUILDING)
    d = d[d.index >= start]
    ac, gains = ac[-len(d):], gains[-len(d):]
    ti, to = d["ti"].to_numpy(), d["to"].to_numpy()
    p = [KRKE_BUILDING[k] for k in PARAM_NAMES]
    ol = simulate(p, ti, to, gains, ac)
    e_ol = ol - ti
    hourly = pd.Series(e_ol, index=d.index).resample("1h").mean().dropna()
    res = {"periode": f"{d.index.min()} -> {d.index.max()}", "n_15min": int(len(d)),
           "open_loop": {**se.metrics_ext(ti, ol), **_resid_stats(hourly.to_numpy())}}
    # closed-loop: reset tiap awal jam (keadaan udara dan massa = suhu terukur), horizon 1..max_h jam
    errs = {h: [] for h in range(1, max_h + 1)}
    days_of = {h: [] for h in range(1, max_h + 1)}
    starts = [i for i, t in enumerate(d.index) if t.minute == 0 and i + max_h * STEPS_PER_H < len(d)
              and (d.index[i + max_h * STEPS_PER_H] - t) == pd.Timedelta(hours=max_h)]
    for i in starts:
        sl = slice(i, i + max_h * STEPS_PER_H + 1)
        sim = simulate(p, ti[sl], to[sl], gains[sl], ac[sl])
        for h in range(1, max_h + 1):
            k = h * STEPS_PER_H
            errs[h].append(sim[k] - ti[i + k])
            days_of[h].append(d.index[i].normalize())
    cl = {}
    for h in (1, 2, 4, 8):
        e = np.asarray(errs[h])
        cl[f"h{h}"] = {"rmse": float(np.sqrt(np.mean(e ** 2))), "mae": float(np.mean(np.abs(e))), "bias": float(np.mean(e)),
                       "n": int(len(e))}
    e1 = np.asarray(errs[1])
    # persistensi pada titik yang sama (suhu 1 jam lagi = suhu sekarang)
    pers1 = np.asarray([ti[i] - ti[i + STEPS_PER_H] for i in starts])
    dm = se.dm_test(e1, pers1, h=1)
    lo, hi = se.cluster_bootstrap_ci(np.abs(e1) - np.abs(pers1), np.asarray(days_of[1]))
    res["closed_loop"] = {**cl, "h1_residual": _resid_stats(e1), "persistensi_h1_mae": float(np.mean(np.abs(pers1))),
                          "dm_h1_vs_persistensi_p": dm["p_value"], "dmae_h1": float(np.mean(np.abs(e1) - np.abs(pers1))),
                          "dmae_h1_ci95": [lo, hi]}
    return res


def room_forecast_l0(l0_csv: str) -> dict:
    d = pd.read_csv(l0_csv, parse_dates=["t"]).sort_values("t").set_index("t")
    out = {}
    for name, pc, mc in (("suhu_c", "prediksi_suhu_c", "suhu_ruang_terukur_c"), ("rh_pct", "prediksi_rh_pct", "rh_terukur_pct"),
                         ("co2_ppm", "prediksi_co2_ppm", "co2_terukur_ppm")):
        if pc not in d or mc not in d:
            continue
        nxt = d[mc].reindex(d.index + pd.Timedelta(hours=1)).to_numpy()
        pred, now = d[pc].to_numpy(float), d[mc].to_numpy(float)
        ok = np.isfinite(nxt) & np.isfinite(pred) & np.isfinite(now)
        e, ep = (pred - nxt)[ok], (now - nxt)[ok]
        days = d.index.normalize()[ok]
        lo, hi = se.cluster_bootstrap_ci(np.abs(e) - np.abs(ep), days)
        dm = se.dm_test(e, ep, h=1)
        # ACF dihitung per hari lalu dirata-rata berbobot (deret tidak menyambung antarhari)
        out[name] = {"model": se.metrics_ext(nxt[ok], pred[ok]), "persistensi": se.metrics_ext(nxt[ok], now[ok]),
                     "acf_lag1": float(se.acf(e, 1)[1]), **{k: v for k, v in se.ljung_box(e, 10).items() if k != "n"},
                     "dm_p": dm["p_value"], "dmae": float(np.mean(np.abs(e) - np.abs(ep))), "dmae_ci95": [lo, hi],
                     "n_pasangan": int(ok.sum()), "n_hari": int(len(np.unique(days)))}
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--logger", required=True, help="berkas logger (XLS asli atau CSV t,temp)")
    ap.add_argument("--weather", required=True, help="CSV NASA POWER 2025-2026")
    ap.add_argument("--l0", required=True, help="l0_live.csv hasil uji L0 lanjutan")
    ap.add_argument("--start", default="2026-11-10")
    ap.add_argument("--end", default="2026-11-20")
    a = ap.parse_args(argv)
    from ai_forecast.mpc_adapter import load_measured_weather

    res = {"dua_simpul": two_node(_read_indoor(a.logger), load_measured_weather(a.weather), a.start, a.end),
           "prediksi_kondisi_nyata": room_forecast_l0(a.l0)}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "model_ruang.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    print(json.dumps(res, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
