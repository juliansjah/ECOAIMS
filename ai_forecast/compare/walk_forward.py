"""
ai_forecast/compare/walk_forward.py
===================================
Validasi rolling-origin (walk-forward) untuk ramalan suhu luar dan beban listrik.

Pemilihan model utama memakai satu pembagian kronologis (latih 2006-2021, validasi 2022, uji 2023-2024).
Skrip ini menguji apakah urutan model tetap sama bila titik asal ramalan digeser maju. Setiap fold memakai
jendela latih yang membesar (expanding window):

    fold k   latih  = semua data sebelum tahun validasi (dibuang embargo = horizon maksimum)
             valid  = satu periode sesudah latih, HANYA untuk henti-dini (early stopping)
             uji    = satu periode sesudah valid, tersegel (tidak dipakai untuk memilih apa pun)

Hiperparameter tidak disetel ulang per fold (sama dengan pelatihan utama), sehingga data uji tidak pernah
ikut memilih model. Pembanding yang dipakai adalah jam yang sama kemarin (seasonal naive) dan persistensi.

Suhu (NASA 2006-2024): uji per tahun, bawaan 2020, 2021, 2022, 2023, 2024.
Beban (HIOKI, sekitar 69 hari): fold berbasis fraksi rentang waktu, bawaan 3 fold dengan uji 10 % rentang.

Contoh (dari folder BE):
    python -m ai_forecast.compare.walk_forward --variable temp --task nowcast --models lightgbm,mlp
    python -m ai_forecast.compare.walk_forward --variable temp --task dayahead --models lightgbm
    python -m ai_forecast.compare.walk_forward --variable load --task nowcast --models lightgbm,mlp
Keluaran: results/walk_forward/<variable>_<task>.json dan ringkasan.md (ditambahkan per pemanggilan).
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from ai_forecast.features.datasets import DatasetSplits, load_source
from ai_forecast.features.forecast_schema import HORIZONS, feature_columns, target_columns
from ai_forecast.features.split import SplitBounds, split_data
from ai_forecast.features.targets import build_dataset
from ai_forecast.models.evaluation import evaluate_with_baselines

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results" / "walk_forward"
TEMP_TEST_YEARS = (2020, 2021, 2022, 2023, 2024)


def _trainer(name: str):
    if name == "lightgbm":
        from ai_forecast.models.model2_lightgbm import predict, train_lightgbm as train
    elif name == "xgboost":
        from ai_forecast.models.model1_xgboost import predict, train_xgboost as train
    elif name == "mlp":
        from ai_forecast.models.model5_mlp import predict, train_mlp as train
    else:
        raise ValueError(f"model tidak didukung untuk walk-forward: {name}")
    return train, predict


def folds_temp(data: pd.DataFrame, task: str, test_years=TEMP_TEST_YEARS):
    emb = max(HORIZONS[task])
    for y in test_years:
        b = SplitBounds(pd.Timestamp(f"{y - 2}-12-31 23:00"), pd.Timestamp(f"{y - 1}-12-31 23:00"), emb)
        tr, va, te = split_data(data, task, bounds=b)
        te = te[te.index <= pd.Timestamp(f"{y}-12-31 23:00")]
        yield f"uji {y}", tr, va, te


def folds_load(data: pd.DataFrame, task: str, n_folds: int = 3, test_frac: float = 0.10, val_frac: float = 0.10):
    emb = max(HORIZONS[task])
    start, span = data.index.min(), data.index.max() - data.index.min()
    for k in range(n_folds):
        test_end = 1.0 - (n_folds - 1 - k) * test_frac
        val_end = test_end - test_frac
        train_end = val_end - val_frac
        b = SplitBounds((start + span * train_end).floor("h"), (start + span * val_end).floor("h"), emb)
        tr, va, te = split_data(data, task, bounds=b)
        te = te[te.index <= (start + span * test_end).floor("h")]
        yield f"fold {k + 1}", tr, va, te


def run(variable: str, task: str, models: list[str], test_years=None) -> dict:
    src, path = load_source(variable)
    holidays = None
    if variable == "load":
        from ai_forecast.features.calendar_id import holiday_dates_2026
        holidays = holiday_dates_2026()
    data = build_dataset(src, task, variable, holiday_dates=holidays)
    series = src.iloc[:, 0] if src.shape[1] == 1 else src[src.columns[0]]
    folds = folds_temp(data, task, test_years or TEMP_TEST_YEARS) if variable == "temp" else folds_load(data, task)
    fc, tc = feature_columns(task, variable), target_columns(task, variable)
    rows = []
    for name, tr, va, te in folds:
        ds = DatasetSplits(task, variable, path, fc, tc, tr, va, te)
        for m in models:
            train, predict = _trainer(m)
            t0 = time.time()
            bundle = train(ds)
            pred = predict(bundle, te[fc])
            res = evaluate_with_baselines(te[tc], pred, series, task, variable)
            row = {"fold": name, "model": m, "test": f"{te.index.min()} -> {te.index.max()}",
                   "train_end": str(tr.index.max()), "val": f"{va.index.min()} -> {va.index.max()}",
                   "mae": res["pooled"]["mae"], "rmse": res["pooled"]["rmse"], "n": res["pooled"]["n"],
                   "seconds": round(time.time() - t0, 1)}
            for bn, bv in res["baselines"].items():
                row[f"mae_{bn}"] = bv["baseline"]["mae"]
                row[f"mae_model_vs_{bn}"] = bv["model_on_same_pairs"]["mae"]
            rows.append(row)
            print(f"  {name:10s} {m:9s} MAE {row['mae']:.3f}  jam sama kemarin {row.get('mae_seasonal_naive', float('nan')):.3f}"
                  f"  persistensi {row.get('mae_persistence', float('nan')):.3f}  ({row['seconds']} s)", flush=True)
    df = pd.DataFrame(rows)
    summary = {}
    for m, g in df.groupby("model"):
        beat = int((g["mae_model_vs_seasonal_naive"] < g["mae_seasonal_naive"]).sum())
        summary[m] = {"mae_mean": float(g["mae"].mean()), "mae_std": float(g["mae"].std(ddof=0)),
                      "seasonal_naive_mean": float(g["mae_seasonal_naive"].mean()),
                      "persistence_mean": float(g["mae_persistence"].mean()),
                      "folds": int(len(g)), "folds_beat_seasonal_naive": beat}
    out = {"variable": variable, "task": task, "source": path, "created": datetime.now().isoformat(timespec="seconds"),
           "scheme": "rolling-origin, jendela latih membesar, embargo = horizon maksimum, valid hanya henti-dini, "
                     "uji tersegel, hiperparameter tetap",
           "folds": rows, "summary": summary}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{variable}_{task}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    with open(OUT / "ringkasan.md", "a", encoding="utf-8") as f:
        f.write(f"\n## {variable} {task} ({out['created']})\n\n| Model | Fold | MAE rata-rata | Simpangan | "
                f"Jam sama kemarin | Persistensi | Fold menang |\n|---|---|---|---|---|---|---|\n")
        for m, s in summary.items():
            f.write(f"| {m} | {s['folds']} | {s['mae_mean']:.3f} | {s['mae_std']:.3f} | {s['seasonal_naive_mean']:.3f} | "
                    f"{s['persistence_mean']:.3f} | {s['folds_beat_seasonal_naive']}/{s['folds']} |\n")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--variable", choices=["temp", "load"], default="temp")
    ap.add_argument("--task", choices=["nowcast", "dayahead"], default="nowcast")
    ap.add_argument("--models", default="lightgbm,mlp", help="pisahkan dengan koma: lightgbm, xgboost, mlp")
    ap.add_argument("--years", default=None, help="tahun uji untuk suhu, misalnya 2022,2023,2024")
    a = ap.parse_args(argv)
    years = tuple(int(y) for y in a.years.split(",")) if a.years else None
    out = run(a.variable, a.task, [m.strip() for m in a.models.split(",") if m.strip()], years)
    for m, s in out["summary"].items():
        print(f"{m}: MAE {s['mae_mean']:.3f} ± {s['mae_std']:.3f}, jam sama kemarin {s['seasonal_naive_mean']:.3f}, "
              f"menang {s['folds_beat_seasonal_naive']}/{s['folds']} fold")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
