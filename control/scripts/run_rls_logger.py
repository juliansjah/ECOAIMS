"""
Estimasi parameter nonrekursif (LS) dan rekursif (RLS) pada data logger ruang KRKE (tugas tambahan Kontrol Adaptif).

    python -m control.scripts.run_rls_logger --logger "D:\\BRIN ECOAIMS\\dataset\\logger_all.csv"

Model parametrik ARX orde satu, langkah 15 menit:
    T[k+1] = a T[k] + b u[k] + c,   u = 1 saat AC menyala (Senin-Kamis 06.00-16.30), 0 saat mati.
LS memakai 14 hari pertama sebagai model tetap. RLS (faktor lupa lambda) berjalan pada seluruh data.
Keduanya dinilai dengan galat prediksi satu langkah a priori pada data sesudah 14 hari pertama.
Keluaran di results/adaptive_logger/: rls_logger.csv dan summary.json.
"""
from __future__ import annotations

import argparse, json, sys
from pathlib import Path

import numpy as np
import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

DT_H = 0.25


def load(path: str) -> pd.DataFrame:
    d = pd.read_csv(path, parse_dates=["t"]).set_index("t").sort_index()
    T = d["temp"].resample("15min").mean().interpolate(limit=4)
    h = T.index.hour + T.index.minute / 60
    u = ((T.index.dayofweek < 4) & (h >= 6.0) & (h < 16.5)).astype(float)
    return pd.DataFrame({"T": T, "u": u}).dropna()


def run(df: pd.DataFrame, lam: float, train_days: float = 14, cond: bool = False):
    T, u = df["T"].to_numpy(), df["u"].to_numpy()
    t = df.index
    cut = t[0] + pd.Timedelta(days=train_days)
    Phi = np.column_stack([T[:-1], u[:-1], np.ones(len(T) - 1)])
    Y = T[1:]
    ok = np.diff(t.values).astype("timedelta64[m]").astype(int) == 15
    tr = ok & (t[:-1] < cut)
    th_ls = np.linalg.lstsq(Phi[tr], Y[tr], rcond=None)[0]
    th = th_ls.copy()                      # RLS dimulai dari hasil LS agar perbandingan adil
    P = np.linalg.inv(Phi[tr].T @ Phi[tr])  # kovarians awal = lanjutan tepat dari LS 14 hari
    rows = []
    for k in range(len(Y)):
        if not ok[k]:
            continue
        x = Phi[k]
        e_rls = Y[k] - x @ th
        e_ls = Y[k] - x @ th_ls
        if t[k] >= cut and (x[1] > 0 or not cond):   # lupa bersyarat: perbarui hanya saat AC menyala
            Px = P @ x
            g = Px / (lam + x @ Px)
            th = th + g * e_rls
            P = (P - np.outer(g, Px)) / lam
        a = th[0]
        rows.append((t[k + 1], Y[k], e_ls, e_rls, a, th[1], th[2],
                     -DT_H / np.log(a) if 0 < a < 1 else np.nan,
                     th[2] / (1 - a), (th[1] + th[2]) / (1 - a)))
    out = pd.DataFrame(rows, columns=["t", "T", "e_ls", "e_rls", "a", "b", "c", "tau_h", "t_bebas_c", "t_ac_c"]).set_index("t")
    return th_ls, out, cut


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--logger", required=True)
    ap.add_argument("--out", default="results/adaptive_logger")
    a = ap.parse_args(argv)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    df = load(a.logger)
    summ = {"n_langkah": int(len(df)), "mulai": str(df.index[0]), "akhir": str(df.index[-1])}
    for lam in (0.99, 0.995, 0.999, 1.0):
        th_ls, res, cut = run(df, lam)
        _, res_c, _ = run(df, lam, cond=True)
        vc = res_c[res_c.index > cut]
        v = res[res.index > cut]
        aa = th_ls[0]
        summ[str(lam)] = {"rmse_ls_k": float(np.sqrt(np.mean(v.e_ls ** 2))), "rmse_rls_k": float(np.sqrt(np.mean(v.e_rls ** 2))),
                          "bias_ls_k": float(v.e_ls.mean()), "bias_rls_k": float(v.e_rls.mean()),
                          "memori_jam": DT_H / (1 - lam) if lam < 1 else None,
                          "tau_akhir_h": float(res.tau_h.iloc[-1]), "t_bebas_akhir_c": float(res.t_bebas_c.iloc[-1]),
                          "t_ac_akhir_c": float(res.t_ac_c.iloc[-1]),
                          "tau_min_h": float(v.tau_h.min()), "tau_maks_h": float(v.tau_h.max()),
                          "bersyarat_rmse_rls_k": float(np.sqrt(np.mean(vc.e_rls ** 2))),
                          "bersyarat_tau_min_h": float(vc.tau_h.min()), "bersyarat_tau_maks_h": float(vc.tau_h.max())}
        if lam == 0.995:
            res.to_csv(out / "rls_logger.csv")
            summ["ls"] = {"a": float(aa), "b": float(th_ls[1]), "c": float(th_ls[2]), "tau_h": float(-DT_H / np.log(aa)),
                          "t_bebas_c": float(th_ls[2] / (1 - aa)), "t_ac_c": float((th_ls[1] + th_ls[2]) / (1 - aa)),
                          "akhir_latih": str(cut)}
    (out / "summary.json").write_text(json.dumps(summ, indent=1), encoding="utf-8")
    print(json.dumps(summ, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
