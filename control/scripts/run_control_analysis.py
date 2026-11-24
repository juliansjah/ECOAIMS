"""
Jalankan analisis kendali dan simpan hasil ke results/control/ (untuk laporan dan konversi SKS).

    python -m control.scripts.run_control_analysis --logger "ai_forecast/data/raw/indoor_logger/CHA01001_bagian 4.XLS"

Keluaran
  stability.json        : pole, konstanta waktu, batas kestabilan diskrit per kelas massa engine dan KRKE
  step_response.csv     : tanggapan undak model KRKE (AC hidup dan AC mati)
  rls_tau.csv           : riwayat estimasi RLS (tau, suhu kesetimbangan) per langkah
  rls_summary.json      : estimasi akhir RLS
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from control.adaptive_rls import fit_series  # noqa: E402
from control.stability import check_engine_classes, closed_loop_p, open_loop, step_response  # noqa: E402

TAU_KRKE_H = 1.7          # tracker 3.40 (transisi pagi/sore)
T_FREE, T_AC = 27.6, 26.2


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--logger", required=True)
    ap.add_argument("--out", default="results/control")
    ap.add_argument("--no-ac-days", default="2026-10-16,2026-10-23,2026-10-30,2026-11-20")
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    from shadow import indoor_logger as il
    temp = il.read_logger(a.logger)["temp_c"].resample("30min").mean().interpolate(limit=2).dropna()

    stab = {"engine_classes_dt_15min": check_engine_classes(0.25),
            "krke_open_loop": open_loop(1.0, TAU_KRKE_H),
            "krke_closed_loop_kp": {str(k): closed_loop_p(1.0, TAU_KRKE_H, k) for k in (0.5, 1, 2, 5)}}
    (out / "stability.json").write_text(json.dumps(stab, indent=2), encoding="utf-8")

    t, on = step_response(TAU_KRKE_H, T_FREE, T_AC)
    _, off = step_response(TAU_KRKE_H, T_AC, T_FREE)
    pd.DataFrame({"jam": t, "ac_hidup_c": on, "ac_mati_c": off}).to_csv(out / "step_response.csv", index=False)

    h = temp.index.hour + temp.index.minute / 60
    no_ac = pd.Series(temp.index.date.astype(str), index=temp.index).isin(a.no_ac_days.split(","))
    ac = ((temp.index.dayofweek < 5) & (h >= 6) & (h < 16) & ~no_ac).astype(float)
    est, hist = fit_series(temp.values, ac.values, dt_h=0.5, lam=1.0)
    pd.DataFrame({"t": temp.index[1:], "tau_h": hist}).to_csv(out / "rls_tau.csv", index=False)
    summ = {"tau_h": est.tau_h, "t_free_c": est.t_free_c, "t_ac_c": est.t_ac_c, "n": est.n,
            "catatan": "tau RLS orde satu jauh lebih besar dari tau transisi (±1,7 jam): tanda dinamika dua skala waktu (udara cepat, massa lambat)."}
    (out / "rls_summary.json").write_text(json.dumps(summ, indent=2), encoding="utf-8")

    print(json.dumps({"rls": summ, "krke_open_loop": stab["krke_open_loop"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
