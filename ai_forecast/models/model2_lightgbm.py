"""
ai_forecast/models/model2_lightgbm.py
=====================================
Item 2.11 tracker: "MODEL #2 (LightGBM atau Random Forest) -- latih forecast regressor".

Dipilih LightGBM (LGBMRegressor), karena:
    - sudah ada di requirements.txt utama backend (lightgbm>=4.5.0), tidak perlu install baru;
    - menangani fitur NaN sendiri (sama seperti XGBoost), RandomForest scikit-learn tidak bisa
      tanpa imputasi; jadi fitur yang dipakai benar-benar IDENTIK dengan Model #1.

Persis seperti 2.9, hanya algoritmanya diganti:
    - data dari ai_forecast.features.datasets.prepare_splits (fitur 2.6, target 2.7, split 2.8);
    - strategi direct: satu LGBMRegressor per horizon dan per variabel (60 model);
    - target NaN di-mask per horizon; fold VAL hanya untuk early stopping; fold TEST tidak
      disentuh (evaluasi test + metrics_model2_lightgbm.json = item 2.12).

Keluaran (ai_forecast/artifacts/model2_lightgbm/):
    <task>_<variable>.joblib    dict berisi model per horizon + metadata (format sama dgn Model #1)
    train_summary.json          metrik VAL per horizon

Cara pakai (dari folder root backend, .venv aktif):
    python -m ai_forecast.models.model2_lightgbm                       # semua (4 kombinasi)
    python -m ai_forecast.models.model2_lightgbm --task nowcast --variable load
    python -m ai_forecast.models.model2_lightgbm --holidays libur_2026.txt   # opsional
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


import joblib  # noqa: E402
import lightgbm as lgb  # noqa: E402

from ai_forecast.features.datasets import DatasetSplits, prepare_splits  # noqa: E402
from ai_forecast.features.forecast_schema import (  # noqa: E402
    HORIZONS,
    SCHEMA_VERSION,
    TASKS,
    VARIABLES,
    target_col,
)
from ai_forecast.models.evaluation import metrics  # noqa: E402

MODEL_NAME = "model2_lightgbm"
ARTIFACT_DIR = Path(__file__).resolve().parents[1] / "artifacts" / MODEL_NAME
SEED = 42

# Hiperparameter awal (belum di-tuning), setara dengan Model #1: beban (±1 ribu baris train)
# dibuat lebih kecil & lebih teregularisasi supaya tidak overfit.
PARAMS = {
    "temp": dict(n_estimators=1500, learning_rate=0.05, num_leaves=63, min_child_samples=20,
                 subsample=0.8, subsample_freq=1, colsample_bytree=0.8, reg_lambda=1.0),
    "load": dict(n_estimators=1000, learning_rate=0.03, num_leaves=15, max_depth=4,
                 min_child_samples=20, subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
                 reg_lambda=5.0),
}
EARLY_STOPPING_ROUNDS = 50

# lightgbm 4.7.x crash di Windows ("Windows fatal exception: access violation" di set_label,
# ditemukan 12 Okt 2026 di laptop Windows / Python 3.11). Versi yang teruji: 4.6.0
# (sama dengan FINAL_DELIVERABLES/requirements_BE.txt). Lihat ai_forecast/requirements.txt.
TESTED_LIGHTGBM = "4.6.0"


def check_lightgbm_version() -> None:
    """Hentikan dengan pesan jelas (bukan crash Python) bila versi lightgbm diketahui bermasalah."""
    major_minor = tuple(int(x) for x in lgb.__version__.split(".")[:2])
    if sys.platform == "win32" and major_minor >= (4, 7) and not os.environ.get("ECOAIMS_ALLOW_LGBM47"):
        raise RuntimeError(
            f"lightgbm {lgb.__version__} crash di Windows (access violation). Pasang versi teruji:\n"
            f"    pip install lightgbm=={TESTED_LIGHTGBM}\n"
            "Atau set ECOAIMS_ALLOW_LGBM47=1 untuk tetap mencoba.")


def _predict(model, X: np.ndarray) -> np.ndarray:
    # LGBMRegressor 4.6 + scikit-learn >= 1.6 memberi peringatan "X does not have valid feature
    # names" untuk input numpy (nama kolom otomatis Column_0..). Tidak berpengaruh; dibungkam.
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message=".*does not have valid feature names.*")
        return model.predict(X)


def _np(x) -> np.ndarray:
    """Array numpy float64 contiguous (tidak meneruskan view pandas ke library C LightGBM)."""
    return np.ascontiguousarray(np.asarray(x, dtype=np.float64))


def train_lightgbm(ds: DatasetSplits, params: dict | None = None, n_jobs: int = -1,
                   verbose: bool = True) -> dict:
    """Latih satu LGBMRegressor per horizon. Kembalian: bundle (models + metadata + metrik val)."""
    check_lightgbm_version()
    params = {**PARAMS[ds.variable], **(params or {})}
    X_tr, X_va = ds.train[ds.feature_cols], ds.val[ds.feature_cols]
    models, val_metrics = {}, {}
    t_start = time.time()
    for h in HORIZONS[ds.task]:
        col = target_col(ds.variable, h)
        m_tr, m_va = ds.train[col].notna(), ds.val[col].notna()
        model = lgb.LGBMRegressor(objective="regression", random_state=SEED, n_jobs=n_jobs,
                                  verbose=-1, **params)
        x_va, y_va = _np(X_va[m_va]), _np(ds.val.loc[m_va, col])
        model.fit(_np(X_tr[m_tr]), _np(ds.train.loc[m_tr, col]),
                  eval_set=[(x_va, y_va)], eval_metric="l1",
                  callbacks=[lgb.early_stopping(EARLY_STOPPING_ROUNDS, verbose=False)])
        models[h] = model
        val_metrics[h] = {**metrics(y_va, _predict(model, x_va)),
                          "n_train": int(m_tr.sum()), "best_iteration": int(model.best_iteration_ or 0)}
        if verbose:
            v = val_metrics[h]
            print(f"    h={h:02d}  train={v['n_train']:>7,}  val MAE={v['mae']:.3f}  "
                  f"RMSE={v['rmse']:.3f}  R2={v['r2']:.3f}  pohon={v['best_iteration']}")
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
    X = _np(features[bundle["feature_cols"]])
    return pd.DataFrame({target_col(bundle["variable"], h): _predict(bundle["models"][h], X)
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
    ap = argparse.ArgumentParser(description="Item 2.11 -- latih Model #2 LightGBM")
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
            print(f"\n=== Model #2 LightGBM | {task} | {variable} ===")
            ds = prepare_splits(task, variable, holiday_dates=holidays)
            print(f"  train: {ds.period('train')}\n  val  : {ds.period('val')}\n"
                  f"  test : {ds.period('test')}  (TIDAK dipakai di 2.11)")
            bundle = train_lightgbm(ds, n_jobs=args.n_jobs)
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
