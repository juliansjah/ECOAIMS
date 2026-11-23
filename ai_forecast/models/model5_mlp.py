"""
ai_forecast/models/model5_mlp.py
================================
Item 2.18 tracker: "MODEL #5 (MLP / Neural Network sederhana) -- latih forecast regressor".

Dipilih MLPRegressor scikit-learn (paling simpel, tanpa framework tambahan) sebagai pembanding
neural network paling sederhana/baseline. Fitur & target SAMA PERSIS dengan Model #1/#2:
    - data dari prepare_splits (fitur 2.6, target 2.7, split 2.8);
    - strategi direct seperti XGBoost/LightGBM: satu MLPRegressor per horizon per variabel
      (60 model), target NaN di-mask per horizon (MLP tidak bisa menerima NaN di y, dan
      beban lt2 tidak punya t0 dengan 24 target lengkap -> multi-output akan kehilangan semua data);
    - MLP tidak menerima NaN di fitur: imputer 2.6 (median per jam) + z-score (features/scaling.py
      FeatureScaler) di-fit HANYA dari fold train; target juga di-z-score dari train supaya optimasi stabil;
    - early stopping manual pada fold VAL (partial_fit per epoch, simpan bobot terbaik, patience),
      bukan validation_fraction acak bawaan sklearn, supaya VAL kronologis dipakai persis seperti
      Model #1-#3; fold TEST tidak disentuh (evaluasi test = item 2.19).

Keluaran (ai_forecast/artifacts/model5_mlp/):
    <task>_<variable>.joblib    dict berisi model per horizon + imputer/scaler + metadata + metrik val
    train_summary.json          metrik VAL per horizon (format sama dgn Model #1-#4)

Cara pakai (dari folder root backend, .venv aktif):
    python -m ai_forecast.models.model5_mlp                        # semua (4 kombinasi)
    python -m ai_forecast.models.model5_mlp --task nowcast --variable load
    python -m ai_forecast.models.model5_mlp --epochs 5             # coba cepat
"""

from __future__ import annotations

import argparse
import copy
import json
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
from sklearn.exceptions import ConvergenceWarning  # noqa: E402
from sklearn.neural_network import MLPRegressor  # noqa: E402

from ai_forecast.features.datasets import DatasetSplits, prepare_splits  # noqa: E402
from ai_forecast.features.scaling import FeatureScaler  # noqa: E402,F401  (di modul sendiri agar bisa di-pickle)
from ai_forecast.features.forecast_schema import (  # noqa: E402
    HORIZONS,
    SCHEMA_VERSION,
    TARGETS,
    TASKS,
    VARIABLES,
    target_col,
)
from ai_forecast.models.evaluation import metrics  # noqa: E402

MODEL_NAME = "model5_mlp"
ARTIFACT_DIR = Path(__file__).resolve().parents[1] / "artifacts" / MODEL_NAME
SEED = 42

# Hiperparameter awal (belum di-tuning). Beban lt2 (±1 ribu baris) dibuat lebih kecil &
# lebih teregularisasi (alpha = L2) supaya tidak overfit.
PARAMS = {
    "temp": dict(hidden_layer_sizes=(64, 32), alpha=1e-4, learning_rate_init=1e-3, batch_size=256,
                 max_epochs=60, patience=8),
    "load": dict(hidden_layer_sizes=(32, 16), alpha=1e-2, learning_rate_init=1e-3, batch_size=32,
                 max_epochs=300, patience=25),
}
MLP_KEYS = ("hidden_layer_sizes", "alpha", "learning_rate_init", "batch_size")




def _fit_one(X_tr: np.ndarray, y_tr: np.ndarray, X_va: np.ndarray, y_va: np.ndarray,
             params: dict, seed: int) -> tuple[MLPRegressor, dict, list]:
    """Satu MLPRegressor (target 1 horizon, ter-z-score) dgn early stopping manual di VAL.
    Kembalian: model terbaik, info (best_epoch, epochs_run), riwayat MAE val (skala z)."""
    kw = {k: params[k] for k in MLP_KEYS if k in params}
    model = MLPRegressor(solver="adam", shuffle=True, random_state=seed, max_iter=1, **kw)
    rng = np.random.default_rng(seed)
    best_mae, best_state, best_epoch, bad, history = np.inf, None, 0, 0, []
    for epoch in range(1, int(params["max_epochs"]) + 1):
        perm = rng.permutation(len(X_tr))
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", ConvergenceWarning)
            model.partial_fit(X_tr[perm], y_tr[perm])
        mae = float(np.mean(np.abs(model.predict(X_va) - y_va))) if len(X_va) else float("nan")
        history.append(mae)
        if mae < best_mae - 1e-6:
            best_mae, best_epoch, bad = mae, epoch, 0
            best_state = (copy.deepcopy(model.coefs_), copy.deepcopy(model.intercepts_))
        else:
            bad += 1
        if bad >= int(params["patience"]):
            break
    if best_state is not None:
        model.coefs_, model.intercepts_ = best_state
    return model, {"best_epoch": best_epoch, "epochs_run": len(history)}, history


def train_mlp(ds: DatasetSplits, params: dict | None = None, seed: int = SEED,
              verbose: bool = True) -> dict:
    """Latih satu MLPRegressor per horizon. Kembalian: bundle (models + scaler + metadata + metrik val)."""
    params = {**PARAMS[ds.variable], **(params or {})}
    t_start = time.time()
    scaler = FeatureScaler(ds.feature_cols).fit(ds.train)
    X_tr, X_va = scaler.transform(ds.train), scaler.transform(ds.val)
    y_all = ds.train[ds.target_cols].to_numpy(dtype=float)
    y_mean, y_std = float(np.nanmean(y_all)), float(np.nanstd(y_all)) or 1.0

    models, val_metrics, fit_info = {}, {}, {}
    for h in HORIZONS[ds.task]:
        col = target_col(ds.variable, h)
        m_tr, m_va = ds.train[col].notna().to_numpy(), ds.val[col].notna().to_numpy()
        y_tr = (ds.train.loc[m_tr, col].to_numpy(dtype=float) - y_mean) / y_std
        y_va = (ds.val.loc[m_va, col].to_numpy(dtype=float) - y_mean) / y_std
        model, info, _ = _fit_one(X_tr[m_tr], y_tr, X_va[m_va], y_va, params, seed)
        models[h] = model
        fit_info[h] = info
        pred_va = model.predict(X_va[m_va]) * y_std + y_mean
        val_metrics[h] = {**metrics(ds.val.loc[m_va, col].to_numpy(dtype=float), pred_va),
                          "n_train": int(m_tr.sum()), **info}
        if verbose:
            v = val_metrics[h]
            print(f"    h={h:02d}  train={v['n_train']:>7,}  val MAE={v['mae']:.3f}  RMSE={v['rmse']:.3f}  "
                  f"R2={v['r2']:.3f}  epoch terbaik {v['best_epoch']}/{v['epochs_run']}")
    return {
        "model_name": MODEL_NAME,
        "task": ds.task,
        "variable": ds.variable,
        "schema_version": SCHEMA_VERSION,
        "feature_cols": ds.feature_cols,
        "target_cols": ds.target_cols,
        "horizons": list(HORIZONS[ds.task]),
        "models": models,
        "scaler": scaler,
        "y_mean": y_mean,
        "y_std": y_std,
        "params": params,
        "n_parameters": int(sum(sum(c.size for c in m.coefs_) + sum(b.size for b in m.intercepts_)
                                for m in models.values())),
        "source": ds.source,
        "train_period": ds.period("train"),
        "val_period": ds.period("val"),
        "test_period": ds.period("test"),
        "val_metrics": val_metrics,
        "notes": list(ds.notes),
        "trained_at": datetime.now().isoformat(timespec="seconds"),
        "train_seconds": round(time.time() - t_start, 1),
    }


def predict(bundle: dict, features: pd.DataFrame) -> pd.DataFrame:
    """Prediksi semua horizon dari bundle -> DataFrame kolom y_<var>_hHH (satuan asli), index = t0."""
    X = bundle["scaler"].transform(features)
    out = {target_col(bundle["variable"], h): bundle["models"][h].predict(X) * bundle["y_std"] + bundle["y_mean"]
           for h in bundle["horizons"]}
    return pd.DataFrame(out, index=features.index)


def _summary_row(bundle: dict) -> dict:
    vm = bundle["val_metrics"]
    agg = {k: float(np.mean([v[k] for v in vm.values()])) for k in ("mae", "rmse", "r2")}
    return {
        "task": bundle["task"], "variable": bundle["variable"],
        "val_mean_over_horizons": agg,
        "val_per_horizon": {f"h{h:02d}": v for h, v in vm.items()},
        "train_period": bundle["train_period"], "val_period": bundle["val_period"],
        "train_seconds": bundle["train_seconds"], "params": bundle["params"],
        "n_parameters": bundle["n_parameters"], "notes": bundle["notes"],
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Item 2.18 -- latih Model #5 MLP (scikit-learn)")
    ap.add_argument("--task", choices=TASKS, nargs="*", default=list(TASKS))
    ap.add_argument("--variable", choices=VARIABLES, nargs="*", default=list(VARIABLES))
    ap.add_argument("--holidays", help="file teks berisi tanggal libur 2026 (YYYY-MM-DD per baris)")
    ap.add_argument("--out", default=str(ARTIFACT_DIR))
    ap.add_argument("--epochs", type=int, help="batas epoch (override max_epochs)")
    ap.add_argument("--seed", type=int, default=SEED)
    args = ap.parse_args(argv)

    holidays = None
    if args.holidays:
        holidays = [ln.strip() for ln in Path(args.holidays).read_text().splitlines() if ln.strip()]
    override = {"max_epochs": args.epochs} if args.epochs else {}

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    summary_path = out / "train_summary.json"
    summary = json.loads(summary_path.read_text()) if summary_path.exists() else {}

    for variable in args.variable:
        for task in args.task:
            print(f"\n=== Model #5 MLP | {task} | {variable} ===")
            ds = prepare_splits(task, variable, holiday_dates=holidays)
            print(f"  train: {ds.period('train')}\n  val  : {ds.period('val')}\n"
                  f"  test : {ds.period('test')}  (TIDAK dipakai di 2.18)")
            bundle = train_mlp(ds, params=override, seed=args.seed)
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
