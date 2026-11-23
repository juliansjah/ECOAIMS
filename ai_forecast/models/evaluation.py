"""
ai_forecast/models/evaluation.py
================================
Evaluasi BERSAMA untuk kelima model (item 2.10, 2.12, 2.15, 2.17, 2.19) supaya angka
MAE / RMSE / R2 dihitung dengan cara yang IDENTIK dan bisa dibandingkan head-to-head (2.20).

Aturan:
    - Dihitung HANYA di fold TEST hasil split_data (2.8).
    - Pasangan (t0, h) yang targetnya NaN dibuang (mask per horizon, sama seperti training).
    - "pooled" = semua pasangan (t0, h) valid dari semua horizon digabung jadi satu, lalu
      MAE/RMSE/R2 dihitung sekali. Ini angka utama per (task, variabel).
    - "per_horizon" = metrik terpisah tiap h (untuk melihat penurunan akurasi vs horizon).
    - Baseline pembanding (tanpa ML), dihitung di pasangan test yang sama:
        persistence    : y(t0+h) = y(t0)
        seasonal_naive : y(t0+h) = y(t0+h-24)  (jam yang sama kemarin)

File keluaran:
    ai_forecast/artifacts/metrics_model<N>_<nama>.json          metrik (dibaca compare di 2.20)
    ai_forecast/artifacts/predictions/predictions_<model>.csv.gz prediksi TEST format bersama
        (untuk grafik/tabel ramalan vs aktual di frontend). Kolom PREDICTION_COLUMNS, satu baris
        per (t0, horizon) yang targetnya valid.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from ai_forecast.features.forecast_schema import HORIZONS, SCHEMA_VERSION, TARGETS, Task, Variable, target_col

ARTIFACTS_DIR = Path(__file__).resolve().parents[1] / "artifacts"
PREDICTIONS_SUBDIR = "predictions"
PREDICTION_COLUMNS = ["model_name", "task", "variable", "unit", "t0", "target_time",
                      "horizon", "actual", "predicted"]


def metrics(y_true, y_pred) -> dict:
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    ok = np.isfinite(y_true) & np.isfinite(y_pred)
    y_true, y_pred = y_true[ok], y_pred[ok]
    if len(y_true) == 0:
        return {"mae": None, "rmse": None, "r2": None, "n": 0}
    return {
        "mae": float(mean_absolute_error(y_true, y_pred)),
        "rmse": float(np.sqrt(mean_squared_error(y_true, y_pred))),
        "r2": float(r2_score(y_true, y_pred)) if len(y_true) > 1 else None,
        "n": int(len(y_true)),
    }


def _pooled(Y: pd.DataFrame, variable: Variable, task: Task) -> np.ndarray:
    """Gabungkan semua kolom horizon (urutan h01..hNN) jadi satu vektor panjang."""
    return np.concatenate([Y[target_col(variable, h)].to_numpy(dtype=float) for h in HORIZONS[task]])


def evaluate_forecast(Y_true: pd.DataFrame, Y_pred: pd.DataFrame, task: Task, variable: Variable) -> dict:
    """Metrik pooled + per horizon. Y_true / Y_pred: kolom y_<var>_hHH, index t0 sama."""
    if not Y_true.index.equals(Y_pred.index):
        raise ValueError("index Y_true dan Y_pred harus sama")
    per_h = {}
    for h in HORIZONS[task]:
        c = target_col(variable, h)
        m = Y_true[c].notna()
        per_h[f"h{h:02d}"] = metrics(Y_true.loc[m, c], Y_pred.loc[m, c])
    t, p = _pooled(Y_true, variable, task), _pooled(Y_pred, variable, task)
    m = np.isfinite(t)
    return {"pooled": metrics(t[m], p[m]), "per_horizon": per_h}


def baseline_predictions(series: pd.Series, index: pd.DatetimeIndex, task: Task, variable: Variable) -> dict:
    """Prediksi baseline untuk t0 di `index`, dari seri aktual jam-an kontinu."""
    s = series.asfreq("1h")
    out = {}
    persistence = s.reindex(index)
    out["persistence"] = pd.DataFrame({target_col(variable, h): persistence.to_numpy()
                                       for h in HORIZONS[task]}, index=index)
    out["seasonal_naive"] = pd.DataFrame({target_col(variable, h): s.shift(24 - h).reindex(index).to_numpy()
                                          for h in HORIZONS[task]}, index=index)
    return out


def evaluate_with_baselines(Y_true: pd.DataFrame, Y_pred: pd.DataFrame, series: pd.Series,
                            task: Task, variable: Variable) -> dict:
    res = evaluate_forecast(Y_true, Y_pred, task, variable)
    res["baselines"] = {}
    for name, B in baseline_predictions(series, Y_true.index, task, variable).items():
        # bandingkan di pasangan yang SAMA: target valid & baseline tersedia
        mask = Y_true.notna() & B.notna()
        model_same = evaluate_forecast(Y_true.where(mask), Y_pred.where(mask), task, variable)["pooled"]
        base = evaluate_forecast(Y_true.where(mask), B, task, variable)["pooled"]
        res["baselines"][name] = {"baseline": base, "model_on_same_pairs": model_same}
    return res


def write_metrics_json(model_number: int, model_name: str, algorithm: str, results: dict,
                       extra: dict | None = None, out_dir: str | Path | None = None) -> Path:
    """Simpan metrik ke artifacts/metrics_model<N>_<nama>.json dengan struktur baku.

    results: {task: {variable: hasil evaluate_with_baselines(...) + info periode}}
    headline (6 angka tracker 2.10): MAE/RMSE/R2 pooled untuk suhu & beban pada task 'dayahead'
    (ramalan H+24 yang disuapkan ke MPC); nowcast tetap tersimpan lengkap di 'results'.
    """
    out_dir = Path(out_dir) if out_dir else ARTIFACTS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    headline = {}
    for v in TARGETS:
        r = results.get("dayahead", {}).get(v)
        if r:
            headline[v] = {k: r["pooled"][k] for k in ("mae", "rmse", "r2")}
            headline[v]["unit"] = TARGETS[v].unit
    payload = {
        "model_number": model_number,
        "model_name": model_name,
        "algorithm": algorithm,
        "schema_version": SCHEMA_VERSION,
        "evaluated_on": "test",
        "evaluated_at": datetime.now().isoformat(timespec="seconds"),
        "headline_task": "dayahead",
        "headline": headline,
        "results": results,
        **(extra or {}),
    }
    path = out_dir / f"metrics_model{model_number}_{model_name.split('_', 1)[-1]}.json"
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    return path


def predictions_long(Y_true: pd.DataFrame, Y_pred: pd.DataFrame, task: Task, variable: Variable,
                     model_name: str) -> pd.DataFrame:
    """Wide (kolom per h) -> tabel panjang PREDICTION_COLUMNS, hanya target yang valid.

    t0 = jam ramalan dibuat; target_time = t0 + horizon jam (jam yang diramal).
    """
    if not Y_true.index.equals(Y_pred.index):
        raise ValueError("index Y_true dan Y_pred harus sama")
    parts = []
    t0 = pd.DatetimeIndex(Y_true.index)
    for h in HORIZONS[task]:
        c = target_col(variable, h)
        m = Y_true[c].notna().to_numpy()
        parts.append(pd.DataFrame({
            "t0": t0[m], "target_time": t0[m] + pd.Timedelta(hours=h), "horizon": h,
            "actual": Y_true[c].to_numpy(dtype=float)[m], "predicted": Y_pred[c].to_numpy(dtype=float)[m],
        }))
    out = pd.concat(parts, ignore_index=True)
    out.insert(0, "unit", TARGETS[variable].unit)
    out.insert(0, "variable", variable)
    out.insert(0, "task", task)
    out.insert(0, "model_name", model_name)
    return out[PREDICTION_COLUMNS]


def write_predictions(model_name: str, frames: list[pd.DataFrame],
                      out_dir: str | Path | None = None) -> Path:
    """Simpan prediksi TEST semua (task, variabel) satu model ke predictions/predictions_<model>.csv.gz."""
    out_dir = (Path(out_dir) if out_dir else ARTIFACTS_DIR) / PREDICTIONS_SUBDIR
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"predictions_{model_name}.csv.gz"
    df = pd.concat(frames, ignore_index=True)
    df.to_csv(path, index=False, float_format="%.4f", date_format="%Y-%m-%d %H:%M:%S")
    return path


def read_predictions(path: str | Path) -> pd.DataFrame:
    """Baca file prediksi format bersama (dipakai pembanding 2.20 / endpoint frontend nanti)."""
    return pd.read_csv(path, parse_dates=["t0", "target_time"])
