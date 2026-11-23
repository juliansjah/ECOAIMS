"""
ai_forecast/dashboard_data.py
=============================
Penyedia data untuk dashboard "AI Forecast -- 5 Model" (arahan pembimbing 14 Okt 2026: tampilkan
5 model di dashboard, pemilihan model otomatis). Logika murni (pandas), tanpa FastAPI, supaya bisa
diuji sendiri; router tipisnya ada di api/routes/ai_forecast_dashboard.py.

Sumber (semuanya hasil langkah 2.9-2.21, tidak ada angka dihitung ulang):
    artifacts/metrics_model*.json                         metrik TEST tiap model
    artifacts/predictions/predictions_<model>.csv.gz      ramalan vs aktual di fold TEST
    ai_forecast.compare.select_best_model.select()        pemilihan otomatis (dihitung dari metrics)

Fungsi publik (semua mengembalikan dict siap JSON):
    summary()                         5 model x (task, variabel): MAE/RMSE/R2 + baseline
    selection(strategy)               hasil pemilihan otomatis 2.21
    per_horizon(task, variable, metric)
    predictions(task, variable, horizon, models, start, end, max_points)
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from ai_forecast.compare import select_best_model as sb
from ai_forecast.compare.compare_forecast_models import (
    baseline_table,
    comparison_table,
    load_metrics,
    per_horizon_table,
)
from ai_forecast.features.forecast_schema import HORIZONS, TARGETS, TASKS, VARIABLES

ARTIFACTS_DIR = Path(os.environ.get("ECOAIMS_AI_FORECAST_ARTIFACTS",
                                    Path(__file__).resolve().parent / "artifacts"))
PREDICTIONS_SUBDIR = "predictions"
DEFAULT_WINDOW_DAYS = 14
MAX_POINTS = 5000
METRICS = ("mae", "rmse", "r2")


class DashboardDataError(ValueError):
    """Parameter tidak valid (dipetakan ke HTTP 400/404 oleh router)."""


def _check(task: str, variable: str) -> None:
    if task not in TASKS:
        raise DashboardDataError(f"task harus salah satu {TASKS}")
    if variable not in VARIABLES:
        raise DashboardDataError(f"variable harus salah satu {VARIABLES}")


def _clean(x):
    """NaN/inf -> None supaya JSON valid."""
    if x is None:
        return None
    if isinstance(x, (float, np.floating)):
        return float(x) if np.isfinite(x) else None
    if isinstance(x, np.integer):
        return int(x)
    return x


def _metrics(artifacts_dir: Path | None = None) -> list[dict]:
    return load_metrics(artifacts_dir or ARTIFACTS_DIR)


def model_names(artifacts_dir: Path | None = None) -> list[str]:
    return [m["model_name"] for m in _metrics(artifacts_dir)]


# ---------------------------------------------------------------------------
# Ringkasan metrik & pemilihan
# ---------------------------------------------------------------------------
def summary(artifacts_dir: Path | None = None) -> dict:
    ms = _metrics(artifacts_dir)
    out = {"n_models": len(ms), "variables": {v: {"unit": TARGETS[v].unit} for v in VARIABLES},
           "models": [{"model_number": m.get("model_number"), "model_name": m["model_name"],
                       "algorithm": m.get("algorithm"), "evaluated_at": m.get("evaluated_at")} for m in ms],
           "tables": {}}
    for task in TASKS:
        rows = []
        t = comparison_table(ms, task)
        for _, r in t.iterrows():
            m = next(x for x in ms if f"#{x.get('model_number', '?')} {x['model_name']}" == r.name)
            rows.append({"model_name": m["model_name"], "model_number": m.get("model_number"),
                         **{f"{v}_{k}": _clean(r.get(f"{v}_{k.upper() if k != 'r2' else 'R2'}"))
                            for v in VARIABLES for k in METRICS}})
        b = baseline_table(ms, task)
        base = [{"name": name, **{f"{v}_{k}": _clean(r.get(f"{v}_{k.upper() if k != 'r2' else 'R2'}"))
                                  for v in VARIABLES for k in METRICS}} for name, r in b.iterrows()]
        out["tables"][task] = {"models": rows, "baselines": base}
    return out


def selection(strategy: str = sb.DEFAULT_STRATEGY, artifacts_dir: Path | None = None) -> dict:
    ms = _metrics(artifacts_dir)
    if not ms:
        raise DashboardDataError("belum ada metrics_model*.json")
    return sb.select(ms, strategy)


def per_horizon(task: str, variable: str, metric: str = "mae", artifacts_dir: Path | None = None) -> dict:
    _check(task, variable)
    if metric not in METRICS:
        raise DashboardDataError(f"metric harus salah satu {METRICS}")
    ms = _metrics(artifacts_dir)
    t = per_horizon_table(ms, task, variable, metric)
    series = [{"model_name": m["model_name"], "values": [_clean(x) for x in t[f"#{m.get('model_number', '?')} {m['model_name']}"].tolist()]}
              for m in ms]
    b = baseline_table(ms, task)
    key = f"{variable}_{metric.upper() if metric != 'r2' else 'R2'}"
    baselines = [{"name": name, "value": _clean(r.get(key))} for name, r in b.iterrows()]
    return {"task": task, "variable": variable, "metric": metric, "unit": TARGETS[variable].unit,
            "horizons": list(HORIZONS[task]), "series": series, "baselines_pooled": baselines}


# ---------------------------------------------------------------------------
# Ramalan vs aktual
# ---------------------------------------------------------------------------
def _pred_path(model_name: str, artifacts_dir: Path | None = None) -> Path:
    return (artifacts_dir or ARTIFACTS_DIR) / PREDICTIONS_SUBDIR / f"predictions_{model_name}.csv.gz"


@lru_cache(maxsize=8)
def _load_predictions(path: str, mtime: float) -> pd.DataFrame:  # mtime = kunci cache (file diganti -> muat ulang)
    df = pd.read_csv(path, usecols=["task", "variable", "target_time", "horizon", "actual", "predicted"],
                     dtype={"task": "category", "variable": "category", "horizon": "int16",
                            "actual": "float32", "predicted": "float32"},
                     parse_dates=["target_time"])
    return df


def _predictions_df(model_name: str, artifacts_dir: Path | None = None) -> pd.DataFrame | None:
    p = _pred_path(model_name, artifacts_dir)
    if not p.exists():
        return None
    return _load_predictions(str(p), p.stat().st_mtime)


def predictions(task: str, variable: str, horizon: int = 24, models: list[str] | None = None,
                start: str | None = None, end: str | None = None, max_points: int = MAX_POINTS,
                artifacts_dir: Path | None = None) -> dict:
    """Ramalan vs aktual di fold TEST untuk satu horizon, beberapa model, satu jendela waktu.

    Sumbu x = target_time (jam yang diramal). Default jendela = DEFAULT_WINDOW_DAYS hari terakhir
    data test. Titik dipangkas merata bila melebihi max_points (grafik tetap ringan di browser)."""
    _check(task, variable)
    if int(horizon) not in HORIZONS[task]:
        raise DashboardDataError(f"horizon {task} harus {HORIZONS[task][0]}..{HORIZONS[task][-1]}")
    horizon = int(horizon)
    known = model_names(artifacts_dir)
    models = models or known
    unknown = [m for m in models if m not in known]
    if unknown:
        raise DashboardDataError(f"model tidak dikenal: {unknown}")

    frames, missing = {}, []
    for m in models:
        df = _predictions_df(m, artifacts_dir)
        if df is None:
            missing.append(m)
            continue
        sub = df[(df["task"] == task) & (df["variable"] == variable) & (df["horizon"] == horizon)]
        frames[m] = sub.set_index("target_time").sort_index()
    if not frames:
        return {"task": task, "variable": variable, "horizon": horizon, "unit": TARGETS[variable].unit,
                "time": [], "actual": [], "series": [], "missing_models": missing,
                "available_period": None, "window": None}

    lo = min(f.index.min() for f in frames.values())
    hi = max(f.index.max() for f in frames.values())
    t_end = min(pd.Timestamp(end), hi) if end else hi
    t_start = max(pd.Timestamp(start), lo) if start else max(lo, t_end - pd.Timedelta(days=DEFAULT_WINDOW_DAYS))
    if t_start > t_end:
        raise DashboardDataError("start harus <= end (dan di dalam periode test)")

    # sumbu waktu per JAM kontinu: jam tanpa data (gap malam beban lt2) tampil sebagai putus (None)
    idx = pd.date_range(t_start.floor("h"), t_end.floor("h"), freq="1h")
    if len(idx) > max_points:
        idx = idx[np.linspace(0, len(idx) - 1, max_points).round().astype(int)]
    actual = None
    series = []
    for m, f in frames.items():
        w = f.loc[t_start:t_end]
        w = w[~w.index.duplicated()].reindex(idx)
        if actual is None:
            actual = w["actual"]
        else:
            actual = actual.fillna(w["actual"])
        err = (w["predicted"] - w["actual"]).abs()
        series.append({"model_name": m,
                       "predicted": [_clean(float(x)) if pd.notna(x) else None for x in w["predicted"]],
                       "mae_window": _clean(float(err.mean())) if err.notna().any() else None})
    return {
        "task": task, "variable": variable, "horizon": horizon, "unit": TARGETS[variable].unit,
        "time": [t.isoformat() for t in idx],
        "actual": [_clean(float(x)) if pd.notna(x) else None for x in (actual if actual is not None else [])],
        "series": series, "missing_models": missing,
        "available_period": {"start": lo.isoformat(), "end": hi.isoformat()},
        "window": {"start": t_start.isoformat(), "end": t_end.isoformat(), "n_points": len(idx)},
    }
