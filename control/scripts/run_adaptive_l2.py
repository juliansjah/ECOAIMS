"""
Simulasi L2 kontrol adaptif (tugas tambahan Kontrol Adaptif): MPC parameter tetap vs MPC adaptif (RLS).

    python -m control.scripts.run_adaptive_l2 --weather "D:\\BRIN ECOAIMS\\dataset\\S_2025_2026_ekstensi.csv"

Skenario (cuaca NASA POWER terukur, ramalan cuaca dianggap sempurna agar perbedaan hanya dari model):
  12-18 Okt 2026 : identifikasi, setpoint acak 21-25 °C tiap jam (eksitasi), plant nominal
  19-25 Okt 2026 : periode 1, plant nominal
  26 Okt-1 Nov    : periode 2, beban panas nyata 1,5 kali nominal dan efektivitas AC turun ke 0,7
Pengendali yang dibandingkan: setpoint OB tetap 22 °C, MPC tetap (ARX batch), MPC adaptif (ARX + RLS),
MPC oracle (memakai plant sebenarnya, batas atas kinerja).

Keluaran di results/adaptive_l2/: summary.json, timeseries_*.csv, theta_adaptif.csv, dan gambar PNG.
Tidak ada perintah yang dikirim ke AC.
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from control.mrac import MRAC  # noqa: E402
from control.adaptive_mpc import (DT_H, MPCConfig, Plant, RLS, THETA_NAMES, ac_law, batch_ls,  # noqa: E402
                                  build_regression, dc_gains, mpc_choose, poles, predict_arx, regressor)

NOISE_C = 0.05
CHANGE_AT = pd.Timestamp("2026-10-26")
P_ID = (pd.Timestamp("2026-10-12"), pd.Timestamp("2026-10-19"))
P_WARM = pd.Timestamp("2026-10-05")
P_CL = (pd.Timestamp("2026-10-19"), pd.Timestamp("2026-11-02"))


def load_inputs(weather_csv: str):
    from ai_forecast.mpc_adapter import _load_nasa
    from control.auto_calibration import _gains_kw
    from precooling.krke_params import KRKE_BUILDING

    w = _load_nasa(weather_csv)
    idx = pd.date_range(P_WARM, P_CL[1], freq="15min", inclusive="left")
    to = w["outdoor_temp_c"].sort_index().reindex(w.index.union(idx)).interpolate().reindex(idx)
    g = pd.Series(_gains_kw(idx, w, dict(KRKE_BUILDING), (4, 5, 6)), index=idx)
    h = idx.hour + idx.minute / 60
    wd = idx.dayofweek < 4                                    # Senin-Kamis (Jumat WFA, AC tidak dinyalakan)
    ac_on = pd.Series(wd & (h >= 6.0) & (h < 16.5), index=idx)
    occ = pd.Series(wd & (h >= 7.5) & (h < 16.0), index=idx)
    return pd.DataFrame({"to": to, "g": g, "ac": ac_on, "occ": occ})


def run_open(plant: Plant, d: pd.DataFrame, sp_fn, rng) -> pd.DataFrame:
    rows = []
    for t, r in d.iterrows():
        sp = sp_fn(t)
        q, ta = plant.step(sp, bool(r.ac), r.to, r.g)
        rows.append((t, sp, q, ta, ta + rng.normal(0, NOISE_C)))
    return pd.DataFrame(rows, columns=["t", "sp", "q", "t_true", "t_meas"]).set_index("t")


def excitation_schedule(seed=7):
    rng = np.random.default_rng(seed)
    cache = {}

    def f(t):
        key = t.floor("h")
        if key not in cache:
            cache[key] = float(rng.choice([21.0, 22.0, 23.0, 24.0, 25.0]))
        return cache[key]
    return f


def validate(theta, val: pd.DataFrame, d: pd.DataFrame) -> dict:
    """Validasi model: galat satu langkah, simulasi bebas (output error), dan uji keputihan residual."""
    T, Q = val.t_meas.to_numpy(), val.q.to_numpy()
    To, G = d.loc[val.index, "to"].to_numpy(), d.loc[val.index, "g"].to_numpy()
    Phi, Y = build_regression(T, Q, To, G)
    e1 = Y - Phi @ theta
    sim = np.empty(len(T)); sim[:2] = T[:2]
    for k in range(1, len(T) - 1):     # konvensi build_regression: T[k+1] dipengaruhi Q[k+1] dan Q[k]
        sim[k + 1] = regressor(sim[k], sim[k - 1], Q[k + 1], Q[k], To[k + 1], To[k], G[k + 1], G[k]) @ theta
    es = sim[2:] - T[2:]
    fit = 100 * (1 - np.linalg.norm(es) / np.linalg.norm(T[2:] - T[2:].mean()))
    r = e1 - e1.mean()
    ac = np.array([r[:-L] @ r[L:] / (r @ r) for L in range(1, 41)])
    bound = 1.96 / np.sqrt(len(r))
    return {"rmse_1step_k": float(np.sqrt(np.mean(e1 ** 2))), "rmse_sim_k": float(np.sqrt(np.mean(es ** 2))),
            "fit_sim_pct": float(fit), "resid_mean_k": float(e1.mean()),
            "acf_within_bound_pct": float(100 * np.mean(np.abs(ac) < bound)), "acf_bound": float(bound),
            "acf_lag1": float(ac[0]), "acf": ac.tolist(), "sim": sim.tolist()}


def closed_loop(kind: str, plant0: Plant, d: pd.DataFrame, theta0, hist0: pd.DataFrame, cfg: MPCConfig,
                lam: float = 0.99, seed: int = 11, change: bool = True, cond_forget: bool = False):
    rng = np.random.default_rng(seed)
    plant = copy.deepcopy(plant0)
    dd = d.loc[P_CL[0]:P_CL[1] - pd.Timedelta(minutes=15)]
    est = RLS(theta0, lam=lam) if kind == "adaptif" else None
    theta = np.asarray(theta0, float).copy() if theta0 is not None else None
    Tm = list(hist0.t_meas.iloc[-2:]); Qh = list(hist0.q.iloc[-2:])
    sp = 22.0 if kind == "ob" else float(hist0.sp.iloc[-1])
    to_all, g_all = d.to.to_numpy(), d.g.to_numpy()
    pos0 = d.index.get_loc(dd.index[0])
    rows, thetas, preds = [], [], []
    changed = False
    for j, (t, r) in enumerate(dd.iterrows()):
        if change and not changed and t >= CHANGE_AT:
            plant.gain_mult, plant.eta, changed = 1.5, 0.7, True
        p = pos0 + j
        if kind != "ob" and t.minute == 0 and bool(r.ac):
            H = cfg.horizon_steps
            on = d.ac.to_numpy()[p:p + H]; occ = d.occ.to_numpy()[p + 1:p + H + 1]
            o_hist = to_all[p - 1:p + H + 1]; g_hist = g_all[p - 1:p + H + 1]
            if kind == "oracle":
                def pf(s, plant=plant):
                    pc = copy.deepcopy(plant); T, Q = [], []
                    for i in range(len(on)):
                        q, ta = pc.step(s, bool(on[i]), o_hist[i + 1], g_hist[i + 1]); T.append(ta); Q.append(q)
                    return np.array(T), np.array(Q)
            else:
                th = est.theta if est is not None else theta
                def pf(s, th=th):
                    return predict_arx(th, Tm[-1], Tm[-2], Qh[-1], o_hist, g_hist, s, on)
            sp, info = mpc_choose(pf, sp, occ, cfg)
            preds.append((t, info["pred"]))
        q, ta = plant.step(sp, bool(r.ac), r.to, r.g)
        tmeas = ta + rng.normal(0, NOISE_C)
        th_used = est.theta.copy() if est is not None else theta
        e1 = np.nan
        if th_used is not None:
            phi = regressor(Tm[-1], Tm[-2], q, Qh[-1], to_all[p], to_all[p - 1], g_all[p], g_all[p - 1])
            e1 = tmeas - phi @ th_used
            if est is not None:
                # faktor lupa bersyarat: lupa hanya saat AC menyala (ada eksitasi pada Q);
                # saat AC mati lambda = 1 agar informasi lama tidak terbuang dan P tidak membesar
                est.update(phi, tmeas, lam if (bool(r.ac) or not cond_forget) else 1.0)
                thetas.append((t, *est.theta, *np.abs(poles(est.theta))))
        Tm.append(tmeas); Qh.append(q)
        occ_end = bool(d.occ.iloc[p + 1]) if p + 1 < len(d) else bool(r.occ)   # suhu ta berlaku di akhir langkah
        rows.append((t, sp, q, ta, tmeas, e1, occ_end, bool(r.ac)))
    ts = pd.DataFrame(rows, columns=["t", "sp", "q", "t_true", "t_meas", "e1", "occ", "ac"]).set_index("t")
    th = (pd.DataFrame(thetas, columns=["t", *THETA_NAMES, "abs_z1", "abs_z2"]).set_index("t") if thetas else None)
    extra = {"n_update": est.n_update, "n_reject": est.n_reject} if est else {}
    return ts, th, preds, extra


def horizon_error(ts: pd.DataFrame, preds) -> float:
    errs = []
    for t, P in preds:
        idx = pd.date_range(t + pd.Timedelta(minutes=15), periods=len(P), freq="15min")
        act = ts.t_true.reindex(idx)
        m = act.notna().to_numpy()
        if m.any():
            errs.append(np.abs(P[m] - act.to_numpy()[m]))
    return float(np.mean(np.concatenate(errs))) if errs else float("nan")


def metrics(ts: pd.DataFrame, cfg: MPCConfig, preds=None) -> dict:
    occ = ts.occ.to_numpy()
    T = ts.t_true.to_numpy()
    viol = np.maximum(0, T - cfg.comfort_hi) + np.maximum(0, cfg.comfort_lo - T)
    dsp = ts.sp.diff().abs().to_numpy()[1:]
    acs = ts[ts.ac]
    out = {"komfort_kh": float(np.sum(viol[occ]) * DT_H),
           "dalam_rentang_pct": float(100 * np.mean(viol[occ] < 1e-9)) if occ.any() else float("nan"),
           "suhu_maks_c": float(T[occ].max()) if occ.any() else float("nan"),
           "energi_kwh": float(ts.q.sum() * DT_H / cfg.cop),
           "sp_rata_c": float(acs.sp.mean()) if len(acs) else float("nan"),
           "pelanggaran_batas": int(np.sum((ts.sp < 18) | (ts.sp > 28))),
           "pelanggaran_laju": int(np.sum(dsp > cfg.rate_c_per_h * 1 + 1e-9)),
           "rmse_1langkah_k": float(np.sqrt(np.nanmean(ts.e1.to_numpy() ** 2))) if ts.e1.notna().any() else float("nan")}
    if preds is not None:
        out["mae_horison_k"] = horizon_error(ts, preds)
    return out


def periods(ts, preds, cfg):
    sl = {"periode_1": (P_CL[0], CHANGE_AT), "periode_2": (CHANGE_AT, P_CL[1]),
          "p2_hari_1_2": (CHANGE_AT, CHANGE_AT + pd.Timedelta(days=2)),
          "p2_hari_3_7": (CHANGE_AT + pd.Timedelta(days=2), P_CL[1])}
    out = {}
    for k, (a, b) in sl.items():
        sub = ts.loc[a:b - pd.Timedelta(minutes=15)]
        pp = [(t, P) for t, P in (preds or []) if a <= t < b]
        out[k] = metrics(sub, cfg, pp if preds is not None else None)
    return out


def run_mrac(kind: str, plant0: Plant, d: pd.DataFrame, ref: float = 24.0, gamma: float = 2.0) -> pd.DataFrame:
    """Loop daya AC: pengendali P bawaan (K = 1,6 kW/K) vs MRAC, setpoint tetap `ref`, langkah 1 menit."""
    pl = copy.deepcopy(plant0)
    m = MRAC(gamma=gamma)
    dt = 1 / 60
    rows = []
    occ_next = d.occ.shift(-1, fill_value=False)
    for t, r in d.loc[P_CL[0]:P_CL[1] - pd.Timedelta(minutes=15)].iterrows():
        if t >= CHANGE_AT:
            pl.gain_mult, pl.eta = 1.5, 0.7
        qs, es = 0.0, []
        for _ in range(15):
            if not r.ac:
                q = 0.0
                m.ym = None
            elif kind == "p":
                q = min(pl.cap_kw, max(0.0, pl.k_ac * (pl.ta - ref)))
            else:
                q, e = m.step(pl.ta, ref, dt)
                es.append(e)
            g = pl.gain_mult * r.g
            ta_n = pl.ta + dt / pl.c_a * ((pl.tm - pl.ta) / pl.r_am + pl.f * g - pl.eta * q)
            pl.tm = pl.tm + dt / pl.c_m * ((pl.ta - pl.tm) / pl.r_am + (r.to - pl.tm) / pl.r_mo + (1 - pl.f) * g)
            pl.ta = ta_n
            qs += q
        rows.append((t, pl.ta, qs / 15, bool(occ_next.loc[t]), np.mean(es) if es else np.nan, *m.th))
    return pd.DataFrame(rows, columns=["t", "t_true", "q", "occ", "e_ref", "th_r", "th_y", "th_d"]).set_index("t")


def mrac_metrics(df: pd.DataFrame, ref: float, cop: float = 3.0) -> dict:
    out = {}
    for k, (a, b) in {"periode_1": (P_CL[0], CHANGE_AT), "periode_2": (CHANGE_AT, P_CL[1])}.items():
        s = df.loc[a:b - pd.Timedelta(minutes=15)]
        o = s[s.occ]
        out[k] = {"suhu_rata_c": float(o.t_true.mean()), "rms_galat_setpoint_k": float(np.sqrt(((o.t_true - ref) ** 2).mean())),
                  "suhu_maks_c": float(o.t_true.max()), "energi_kwh": float(s.q.sum() * DT_H / cop),
                  "rms_galat_model_ref_k": float(np.sqrt(np.nanmean(o.e_ref ** 2))) if o.e_ref.notna().any() else None}
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--weather", required=True)
    ap.add_argument("--out", default="results/adaptive_l2")
    ap.add_argument("--lam", type=float, default=0.99)
    a = ap.parse_args(argv)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    cfg = MPCConfig()
    d = load_inputs(a.weather)
    rng = np.random.default_rng(3)

    # pemanasan + identifikasi + validasi (plant nominal, setpoint acak)
    plant = Plant()
    run_open(plant, d.loc[P_WARM:P_ID[0] - pd.Timedelta(minutes=15)], lambda t: 22.0, rng)
    exc = excitation_schedule(7)
    ident = run_open(plant, d.loc[P_ID[0]:P_ID[1] - pd.Timedelta(minutes=15)], exc, rng)
    plant_after_id = copy.deepcopy(plant)
    val_plant = copy.deepcopy(plant)
    val = run_open(val_plant, d.loc[P_CL[0]:CHANGE_AT - pd.Timedelta(minutes=15)], excitation_schedule(19), rng)

    di = d.loc[ident.index]
    theta_b = batch_ls(ident.t_meas.to_numpy(), ident.q.to_numpy(), di.to.to_numpy(), di.g.to_numpy(), ridge=1e-4)
    # RLS dari nol (lambda = 1) pada data identifikasi: harus menuju hasil batch
    rls0 = RLS(np.zeros(9), lam=1.0, p0=1e4, trace_max=1e30, project=False)
    Phi, Y = build_regression(ident.t_meas.to_numpy(), ident.q.to_numpy(), di.to.to_numpy(), di.g.to_numpy())
    conv, traj, eqv = [], [], []
    for i in range(len(Y)):
        rls0.update(Phi[i], Y[i])
        conv.append(np.linalg.norm(rls0.theta - theta_b) / np.linalg.norm(theta_b))
        traj.append((i, dc_gains(rls0.theta)["q"], float(np.max(np.abs(poles(rls0.theta))))))
        if i >= 20 and i % 4 == 0:      # LS nonrekursif pada data sampai langkah i (ridge sama dengan 1/P0)
            A = Phi[:i + 1].T @ Phi[:i + 1] + 1e-4 * np.eye(9)
            th_i = np.linalg.solve(A, Phi[:i + 1].T @ Y[:i + 1])
            eqv.append(np.linalg.norm(rls0.theta - th_i) / np.linalg.norm(th_i))
    pd.DataFrame(traj, columns=["langkah", "dc_q", "abs_z_maks"]).to_csv(out / "rls_identifikasi.csv", index=False)
    valres = validate(theta_b, val, d)
    val_rls = validate(rls0.theta, val, d)
    p_true = Plant()
    summary = {"theta_batch": dict(zip(THETA_NAMES, map(float, theta_b))),
               "poles_batch": [float(abs(z)) for z in poles(theta_b)],
               "tau_batch_h": [float(-DT_H / np.log(abs(z))) for z in poles(theta_b)],
               "dc_batch": dc_gains(theta_b), "dc_true_q_nominal": p_true.true_dc_gain_q(),
               "dc_true_q_after": -0.7 * (p_true.r_am + p_true.r_mo),
               "rls_vs_batch_rel_err_end": float(conv[-1]), "rls_vs_batch_rel_err_1day": float(conv[96]),
               "rls_vs_ls_langkah_sama_maks": float(max(eqv)), "n_data_identifikasi": int(len(Y)),
               "validasi": {k: v for k, v in valres.items() if k not in ("acf", "sim")},
               "validasi_rls_lambda1": {k: v for k, v in val_rls.items() if k not in ("acf", "sim")},
               "theta_rls_lambda1": dict(zip(THETA_NAMES, map(float, rls0.theta)))}
    pd.DataFrame({"rel_err": conv}).to_csv(out / "rls_konvergensi.csv", index_label="langkah")
    pd.DataFrame({"t_meas": val.t_meas, "sim": valres["sim"]}).to_csv(out / "validasi.csv")
    pd.DataFrame({"lag": range(1, 41), "acf": valres["acf"]}).to_csv(out / "validasi_acf.csv", index=False)

    res, series = {}, {}
    for kind, th in (("ob", None), ("tetap", theta_b), ("adaptif", theta_b), ("oracle", None)):
        ts, thh, preds, extra = closed_loop(kind, plant_after_id, d, th, ident, cfg, lam=a.lam)
        res[kind] = {**periods(ts, preds if kind != "ob" else None, cfg), **extra}
        series[kind] = ts
        ts.to_csv(out / f"timeseries_{kind}.csv")
        if thh is not None:
            thh.to_csv(out / "theta_adaptif.csv")
            dc = thh[list(THETA_NAMES)].apply(lambda r: pd.Series(dc_gains(r.to_numpy())), axis=1)
            dc.to_csv(out / "dc_adaptif.csv")
            summary["adaptif_maks_abs_pole"] = float(thh[["abs_z1", "abs_z2"]].max().max())
            summary["adaptif_dc_q_akhir_p1"] = float(dc.loc[:CHANGE_AT].q.iloc[-1])
            summary["adaptif_dc_q_akhir_p2"] = float(dc.q.iloc[-1])
            summary["adaptif_dc_g_akhir_p1"] = float(dc.loc[:CHANGE_AT].g.iloc[-1])
            summary["adaptif_dc_g_akhir_p2"] = float(dc.g.iloc[-1])
    summary["hasil"] = res

    sens = {}
    for lam in (0.98, 0.99, 0.995, 0.999, 1.0):
        ts, thh, preds, extra = closed_loop("adaptif", plant_after_id, d, theta_b, ident, cfg, lam=lam)
        m = periods(ts, preds, cfg)
        dcs = thh[list(THETA_NAMES)].apply(lambda r: pd.Series(dc_gains(r.to_numpy())), axis=1).loc[:CHANGE_AT]
        p1th = thh.loc[:CHANGE_AT]
        sens[str(lam)] = {"std_dc_q_p1": float(dcs.q.std()), "std_bq0_p1": float(p1th.bq0.std()), "memori_jam": (DT_H / (1 - lam)) if lam < 1 else None,
                          "maks_abs_pole": float(thh[["abs_z1", "abs_z2"]].max().max()),"p1_komfort_kh": m["periode_1"]["komfort_kh"], "p2_komfort_kh": m["periode_2"]["komfort_kh"],
                          "p2b_komfort_kh": m["p2_hari_3_7"]["komfort_kh"],
                          "p1_rmse_1langkah_k": m["periode_1"]["rmse_1langkah_k"],
                          "p2_rmse_1langkah_k": m["periode_2"]["rmse_1langkah_k"],
                          "energi_p2_kwh": m["periode_2"]["energi_kwh"], **extra}
    summary["sensitivitas_lambda"] = sens
    ts, thh, preds, extra = closed_loop("adaptif", plant_after_id, d, theta_b, ident, cfg, lam=a.lam, cond_forget=True)
    m = periods(ts, preds, cfg)
    summary["lupa_bersyarat"] = {"p2_komfort_kh": m["periode_2"]["komfort_kh"], "p2b_komfort_kh": m["p2_hari_3_7"]["komfort_kh"],
                                 "p2_mae_horison_k": m["periode_2"]["mae_horison_k"], "energi_p2_kwh": m["periode_2"]["energi_kwh"],
                                 "maks_abs_pole": float(thh[["abs_z1", "abs_z2"]].max().max())}
    summary["mpc"] = {"w_move": cfg.w_move, "w_comfort": cfg.w_comfort, "w_energy": cfg.w_energy, "cop": cfg.cop,
                      "horison_jam": cfg.horizon_steps * DT_H, "lambda": a.lam}
    for kind, tsk in series.items():
        acs = tsk[tsk.ac]
        summary.setdefault("perubahan_setpoint_jam_ac", {})[kind] = int((acs.sp.diff().abs() > 1e-9).sum())
    mr = {}
    for kind in ("p", "mrac"):
        df = run_mrac(kind, plant_after_id, d)
        df.to_csv(out / f"mrac_{kind}.csv")
        mr[kind] = mrac_metrics(df, 24.0)
    summary["mrac"] = mr
    (out / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("dc_batch", "validasi", "rls_vs_batch_rel_err_end")}, indent=1))
    for k, v in res.items():
        print(k, {p: {m: round(x, 3) if isinstance(x, float) else x for m, x in v[p].items()} for p in ("periode_1", "periode_2", "p2_hari_3_7")})
    print(json.dumps(sens, indent=1))
    print(json.dumps(mr, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
