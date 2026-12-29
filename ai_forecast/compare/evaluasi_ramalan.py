"""
ai_forecast/compare/evaluasi_ramalan.py
=======================================
Evaluasi ramalan yang lebih lengkap untuk model terpilih (revisi reviewer Des 2026).

Untuk setiap variabel (suhu: MLP, beban: LightGBM) dan tugas (nowcast h1-h6, day-ahead h1-h8 yang dipakai
horizon MPC, serta gabungan h1-h24):
  - MAE, RMSE, bias, MAPE model dan pembanding (jam yang sama kemarin, persistensi) di data UJI;
  - interval prediksi 90 % split-conformal: lebar dari |residual| data VALIDASI per horizon, lalu
    cakupan (coverage) diukur di data UJI (data uji tidak dipakai untuk membuat interval);
  - uji Diebold-Mariano (HLN) model terhadap jam yang sama kemarin dan selang kepercayaan 95 % selisih MAE
    (moving block bootstrap, blok 48 jam).

Keluaran: results/evaluasi/ramalan_per_horizon.csv dan ramalan_ringkasan.json

    python -m ai_forecast.compare.evaluasi_ramalan
"""
from __future__ import annotations

try:  # Windows: torch sebelum numpy/pandas (sama seperti modul lain)
    import torch  # noqa: F401
except Exception:
    pass

import json
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from ai_forecast import stats_eval as se
from ai_forecast.features.forecast_schema import HORIZONS, TARGETS, target_col
from ai_forecast.models.evaluation import ARTIFACTS_DIR, baseline_predictions

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results" / "evaluasi"
SELECTED = {"temp": "model5_mlp", "load": "model2_lightgbm"}
LEVEL = 0.9
DA_MPC_H = 8          # horizon MPC 8 jam


def _wide(pred: pd.DataFrame, task: str, variable: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    p = pred[(pred.task == task) & (pred.variable == variable)].copy()
    p["t0"] = pd.to_datetime(p["t0"])
    P = p.pivot_table(index="t0", columns="horizon", values="predicted")
    Y = p.pivot_table(index="t0", columns="horizon", values="actual")
    P.columns = Y.columns = [target_col(variable, int(h)) for h in P.columns]
    return Y.sort_index(), P.sort_index()


def _val_test_temp(task: str, model: str):
    pred = pd.read_csv(ARTIFACTS_DIR / "predictions" / f"predictions_{model}.csv.gz")
    Y, P = _wide(pred, task, "temp")
    val = Y.index.year == 2022
    test = Y.index.year >= 2023
    return (Y[val], P[val]), (Y[test], P[test])


def _val_test_bundle(task: str, model: str, variable: str):
    """Prediksi VALIDASI dan UJI dihitung ulang dari bundle model (dipakai bila berkas prediksi tidak memuat
    fold validasi, misalnya prediksi suhu yang hanya berisi 2023-2024)."""
    import importlib

    import joblib

    from ai_forecast.compare.hybrid_load import _predict
    from ai_forecast.features.datasets import load_source, prepare_splits

    src, _ = load_source(variable)
    hol = None
    if variable == "load":
        from ai_forecast.features.calendar_id import holiday_dates_2026
        hol = holiday_dates_2026()
    ds = prepare_splits(task, variable, holiday_dates=hol, source_df=src)
    mod = importlib.import_module(f"ai_forecast.models.{model}")
    bundle = joblib.load(Path(mod.ARTIFACT_DIR) / f"{task}_{variable}{getattr(mod, 'BUNDLE_EXT', '.joblib')}")
    tc = ds.target_cols
    Pv = _predict(mod, bundle, ds.val, ds.train)[tc]
    Pt = _predict(mod, bundle, ds.test, pd.concat([ds.train, ds.val]))[tc]
    if variable == "load":
        Pv, Pt = Pv.clip(lower=0), Pt.clip(lower=0)
    return (ds.val[tc], Pv), (ds.test[tc], Pt)


def _val_test_load(task: str, model: str):
    import importlib

    import joblib

    from ai_forecast.compare.hybrid_load import _predict
    from ai_forecast.features.calendar_id import holiday_dates_2026
    from ai_forecast.features.datasets import load_source, prepare_splits

    src, _ = load_source("load")
    ds = prepare_splits(task, "load", holiday_dates=holiday_dates_2026(), source_df=src)
    mod = importlib.import_module(f"ai_forecast.models.{model}")
    bundle = joblib.load(Path(mod.ARTIFACT_DIR) / f"{task}_load{getattr(mod, 'BUNDLE_EXT', '.joblib')}")
    tc = ds.target_cols
    Pv = _predict(mod, bundle, ds.val, ds.train)[tc].clip(lower=0)
    Pt = _predict(mod, bundle, ds.test, pd.concat([ds.train, ds.val]))[tc].clip(lower=0)
    return (ds.val[tc], Pv), (ds.test[tc], Pt)


def evaluate(variable: str, task: str) -> tuple[list[dict], dict]:
    from ai_forecast.features.datasets import load_source

    model = SELECTED[variable]
    if variable == "temp":
        (Yv, Pv), (Yt, Pt) = _val_test_temp(task, model)
        if len(Yv) == 0:   # berkas prediksi tanpa fold validasi 2022 -> hitung ulang dari bundle
            (Yv, Pv), (Yt, Pt) = _val_test_bundle(task, model, "temp")
    else:
        (Yv, Pv), (Yt, Pt) = _val_test_load(task, model)
    if len(Yv) == 0:
        raise RuntimeError(f"fold validasi kosong untuk {variable} {task}; interval prediksi tidak bisa dibuat")
    src, _ = load_source(variable)
    series = src[TARGETS[variable].column]
    B = baseline_predictions(series, Yt.index, task, variable)
    mape_min = 1.0
    rows = []
    hs = HORIZONS[task]
    for h in hs:
        c = target_col(variable, h)
        y, p = Yt[c], Pt[c]
        sn, pe = B["seasonal_naive"][c], B["persistence"][c]
        ok = y.notna() & p.notna() & sn.notna()
        hw = se.conformal_halfwidth((Yv[c] - Pv[c]).abs(), LEVEL)
        m = se.metrics_ext(y[ok], p[ok], mape_min)
        dm = se.dm_test((p - y)[ok], (sn - y)[ok], h=h)
        d = ((p - y).abs() - (sn - y).abs())[ok]
        lo, hi = se.block_bootstrap_ci(d.to_numpy(), block=48)
        rows.append({"variable": variable, "task": task, "model": model, "horizon": h,
                     **{f"model_{k}": v for k, v in m.items()},
                     **{f"sn_{k}": v for k, v in se.metrics_ext(y[ok], sn[ok], mape_min).items() if k != "n"},
                     "persist_mae": se.metrics_ext(y[ok], pe[ok])["mae"],
                     "pi90_halfwidth": hw, "pi90_coverage": se.coverage(y[ok], p[ok], hw),
                     "dm_stat": dm["dm"], "dm_p": dm["p_value"], "dmae": float(d.mean()),
                     "dmae_ci_lo": lo, "dmae_ci_hi": hi})
    # gabungan horizon: semua dan (untuk day-ahead) 1..8 jam
    summ = {}
    sets = {"semua": hs} if task == "nowcast" else {"semua": hs, f"h1-{DA_MPC_H}": [h for h in hs if h <= DA_MPC_H]}
    for name, hh in sets.items():
        cols = [target_col(variable, h) for h in hh]
        y = Yt[cols].to_numpy().ravel()
        p = Pt[cols].to_numpy().ravel()
        sn = B["seasonal_naive"][cols].to_numpy().ravel()
        ok = np.isfinite(y) & np.isfinite(p) & np.isfinite(sn)
        hws = np.repeat([se.conformal_halfwidth((Yv[c] - Pv[c]).abs(), LEVEL) for c in cols], len(Yt))
        hws = hws.reshape(len(cols), len(Yt)).T.ravel()
        cover = float(np.mean(np.abs(y[ok] - p[ok]) <= hws[ok]))
        # selisih |galat| per waktu asal (rata-rata atas horizon) -> deret per t0 untuk bootstrap & DM
        E_m = np.abs(Pt[cols].to_numpy() - Yt[cols].to_numpy())
        E_b = np.abs(B["seasonal_naive"][cols].to_numpy() - Yt[cols].to_numpy())
        okm = np.isfinite(E_m) & np.isfinite(E_b)
        dsum = np.where(okm, E_m - E_b, 0.0).sum(axis=1)
        cnt = okm.sum(axis=1).astype(float)
        dmae = float(dsum.sum() / cnt.sum())
        lo, hi = se.block_bootstrap_ratio_ci(dsum, cnt, block=48)
        has = cnt > 0
        dm = se.dm_test((np.where(okm, E_m, 0).sum(axis=1) / np.maximum(cnt, 1))[has],
                        (np.where(okm, E_b, 0).sum(axis=1) / np.maximum(cnt, 1))[has], h=max(hh))
        summ[name] = {"model": se.metrics_ext(y[ok], p[ok], mape_min), "seasonal_naive": se.metrics_ext(y[ok], sn[ok], mape_min),
                      "pi90_coverage": cover, "pi90_halfwidth_mean": float(np.mean(hws)),
                      "dmae": dmae, "dmae_ci95": [lo, hi], "dm_stat": dm["dm"], "dm_p": dm["p_value"],
                      "test_period": f"{Yt.index.min()} -> {Yt.index.max()}", "val_period": f"{Yv.index.min()} -> {Yv.index.max()}"}
    return rows, summ


def main(argv=None) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    allrows, summary = [], {"generated_at": datetime.now().isoformat(timespec="seconds"), "level": LEVEL,
                            "selected": SELECTED, "results": {}}
    for v in ("temp", "load"):
        for t in ("nowcast", "dayahead"):
            rows, s = evaluate(v, t)
            allrows += rows
            summary["results"][f"{v}_{t}"] = s
            for name, r in s.items():
                print(f"{v:4s} {t:8s} {name:6s} MAE {r['model']['mae']:.3f} (SN {r['seasonal_naive']['mae']:.3f}) "
                      f"bias {r['model']['bias']:+.3f} MAPE {r['model']['mape_pct']:.1f}% cakupan PI90 {100*r['pi90_coverage']:.1f}% "
                      f"dMAE {r['dmae']:+.3f} [{r['dmae_ci95'][0]:+.3f}, {r['dmae_ci95'][1]:+.3f}] DM p={r['dm_p']:.2g}")
    pd.DataFrame(allrows).to_csv(OUT / "ramalan_per_horizon.csv", index=False)
    (OUT / "ramalan_ringkasan.json").write_text(json.dumps(summary, indent=1, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
