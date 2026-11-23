"""
ai_forecast/models/model1_xgboost.py
====================================
Item 2.9 tracker: "MODEL #1 (XGBoost) -- latih forecast regressor".

- XGBRegressor (BUKAN classifier lagi). Target = suhu luar & beban (2.7), fitur = 2.6,
  data = fold TRAIN dari split 2.8 (lewat ai_forecast.features.datasets.prepare_splits).
- Strategi "direct": SATU regressor per horizon h (nowcast h=1..6, dayahead h=1..24) dan per
  variabel (temp / load). Target NaN di-mask per horizon (TARGET_NAN_POLICY), fitur NaN
  dibiarkan karena XGBoost menanganinya sendiri.
- Fold VAL hanya dipakai untuk early stopping (memilih jumlah pohon), BUKAN untuk dilatih.
- Fold TEST TIDAK disentuh di sini. Evaluasi test + metrics_model1_xgboost.json = item 2.10.

Keluaran (ai_forecast/artifacts/model1_xgboost/):
    <task>_<variable>.joblib         dict berisi model per horizon + metadata
    train_summary.json               metrik VAL per horizon (MAE/RMSE/R2), jumlah baris, waktu

Cara pakai (dari folder root backend, .venv aktif):
    python -m ai_forecast.models.model1_xgboost                       # semua (4 kombinasi)
    python -m ai_forecast.models.model1_xgboost --task nowcast --variable load
    python -m ai_forecast.models.model1_xgboost --holidays libur_2026.txt   # opsional, 1 tanggal/baris
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import warnings
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

os.environ.setdefault("KMP_WARNINGS", "0")
warnings.filterwarnings("ignore", category=UserWarning, module="xgboost")

import joblib  # noqa: E402
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score  # noqa: E402
from xgboost import XGBRegressor  # noqa: E402

from ai_forecast.features.datasets import DatasetSplits, prepare_splits  # noqa: E402
from ai_forecast.features.forecast_schema import (  # noqa: E402
    HORIZONS,
    SCHEMA_VERSION,
    TASKS,
    VARIABLES,
    target_col,
)

MODEL_NAME = "model1_xgboost"
ARTIFACT_DIR = Path(__file__).resolve().parents[1] / "artifacts" / MODEL_NAME
SEED = 42

# Hiperparameter awal (belum di-tuning). Beban lt2 jauh lebih sedikit datanya (~1 ribu baris
# train) sehingga pohon dibuat lebih dangkal & lebih teregularisasi supaya tidak overfit.
PARAMS = {
    "temp": dict(n_estimators=800, learning_rate=0.05, max_depth=6, min_child_weight=5,
                 subsample=0.8, colsample_bytree=0.8, reg_lambda=1.0),
    "load": dict(n_estimators=600, learning_rate=0.03, max_depth=4, min_child_weight=10,
                 subsample=0.8, colsample_bytree=0.8, reg_lambda=5.0),
}
EARLY_STOPPING_ROUNDS = 50


def _metrics(y_true, y_pred) -> dict:
    return {
        "mae": float(mean_absolute_error(y_true, y_pred)),
        "rmse": float(np.sqrt(mean_squared_error(y_true, y_pred))),
        "r2": float(r2_score(y_true, y_pred)) if len(y_true) > 1 else float("nan"),
        "n": int(len(y_true)),
    }


def train_xgboost(ds: DatasetSplits, params: dict | None = None, n_jobs: int = -1,
                  verbose: bool = True) -> dict:
    """Latih satu XGBRegressor per horizon. Kembalian: bundle (models + metadata + metrik val)."""
    params = {**PARAMS[ds.variable], **(params or {})}
    X_tr, X_va = ds.train[ds.feature_cols], ds.val[ds.feature_cols]
    models, val_metrics = {}, {}
    t_start = time.time()
    for h in HORIZONS[ds.task]:
        col = target_col(ds.variable, h)
        m_tr, m_va = ds.train[col].notna(), ds.val[col].notna()
        model = XGBRegressor(
            objective="reg:squarederror", tree_method="hist", random_state=SEED, n_jobs=n_jobs,
            early_stopping_rounds=EARLY_STOPPING_ROUNDS, eval_metric="mae", **params,
        )
        model.fit(X_tr[m_tr], ds.train.loc[m_tr, col],
                  eval_set=[(X_va[m_va], ds.val.loc[m_va, col])], verbose=False)
        models[h] = model
        val_metrics[h] = {**_metrics(ds.val.loc[m_va, col], model.predict(X_va[m_va])),
                          "n_train": int(m_tr.sum()), "best_iteration": int(model.best_iteration)}
        if verbose:
            v = val_metrics[h]
            print(f"    h={h:02d}  train={v['n_train']:>7,}  val MAE={v['mae']:.3f}  "
                  f"RMSE={v['rmse']:.3f}  R2={v['r2']:.3f}  pohon={v['best_iteration'] + 1}")
    return {
        "model_name": MODEL_NAME,
        "task": ds.task,
        "variable": ds.variable,
        "schema_version": SCHEMA_VERSION,
        "feature_cols": ds.feature_cols,
        "horizons": list(HORIZONS[ds.task]),
        "models": models,
        "params": params,
        "source": ds.source,
        "train_period": ds.period("train"),
        "val_period": ds.period("val"),
        "test_period": ds.period("test"),
        "val_metrics": val_metrics,
        "notes": ds.notes,
        "trained_at": datetime.now().isoformat(timespec="seconds"),
        "train_seconds": round(time.time() - t_start, 1),
    }


def predict(bundle: dict, features: pd.DataFrame) -> pd.DataFrame:
    """Prediksi semua horizon dari bundle -> DataFrame kolom y_<var>_hHH (index = t0)."""
    X = features[bundle["feature_cols"]]
    return pd.DataFrame({target_col(bundle["variable"], h): bundle["models"][h].predict(X)
                         for h in bundle["horizons"]}, index=features.index)


def _summary_row(bundle: dict) -> dict:
    vm = bundle["val_metrics"]
    agg = {k: float(np.mean([v[k] for v in vm.values()])) for k in ("mae", "rmse", "r2")}
    return {
        "task": bundle["task"], "variable": bundle["variable"],
        "val_mean_over_horizons": agg,
        "val_per_horizon": {f"h{h:02d}": v for h, v in vm.items()},
        "train_period": bundle["train_period"], "val_period": bundle["val_period"],
        "train_seconds": bundle["train_seconds"], "params": bundle["params"], "notes": bundle["notes"],
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Item 2.9 -- latih Model #1 XGBoost")
    ap.add_argument("--task", choices=TASKS, nargs="*", default=list(TASKS))
    ap.add_argument("--variable", choices=VARIABLES, nargs="*", default=list(VARIABLES))
    ap.add_argument("--holidays", help="file teks berisi tanggal libur 2026 (YYYY-MM-DD per baris)")
    ap.add_argument("--out", default=str(ARTIFACT_DIR))
    ap.add_argument("--n-jobs", type=int, default=-1)
    args = ap.parse_args(argv)

    holidays = None
    if args.holidays:
        holidays = [ln.strip() for ln in Path(args.holidays).read_text().splitlines() if ln.strip()]

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    summary_path = out / "train_summary.json"
    summary = json.loads(summary_path.read_text()) if summary_path.exists() else {}

    for variable in args.variable:
        for task in args.task:
            print(f"\n=== Model #1 XGBoost | {task} | {variable} ===")
            ds = prepare_splits(task, variable, holiday_dates=holidays)
            print(f"  train: {ds.period('train')}\n  val  : {ds.period('val')}\n"
                  f"  test : {ds.period('test')}  (TIDAK dipakai di 2.9)")
            bundle = train_xgboost(ds, n_jobs=args.n_jobs)
            path = out / f"{task}_{variable}.joblib"
            joblib.dump(bundle, path)
            row = _summary_row(bundle)
            summary[f"{task}_{variable}"] = row
            a = row["val_mean_over_horizons"]
            print(f"  -> rata-rata VAL: MAE={a['mae']:.3f}  RMSE={a['rmse']:.3f}  R2={a['r2']:.3f}"
                  f"  ({bundle['train_seconds']} detik)  disimpan: {path}")

    summary_path.write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    print(f"\nRingkasan training: {summary_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
