"""
ai_forecast/models/model4_prophet.py
====================================
Item 2.16 tracker: "MODEL #4 (Prophet/ARIMA) -- latih forecast suhu & beban H+24 jam".

Dipilih PROPHET (keputusan di ai_forecast/requirements.txt): natural untuk data per-jam dengan
multi-seasonality (pola harian + mingguan + tahunan) tanpa differencing manual seperti ARIMA/SARIMAX.
Model ini SEDERHANA: cukup sampai angka forecast mentah (tidak diteruskan ke generate_labels()).

Cara kerja (satu model per task x variabel = 4 model, supaya head-to-head dgn Model #1-#3):
    1. Prophet di-fit HANYA pada seri aktual jam-an fold TRAIN (ds = timestamp, y = suhu/beban),
       komponen: tren + musiman harian (+ mingguan utk beban, + tahunan utk suhu NASA 13 tahun).
    2. Ramalan bergulir TANPA refit: untuk setiap t0 di fold, ramalan h jam ke depan =
           yhat_prophet(t0 + h)  +  r(t0) * phi^h
       r(t0) = y(t0) - yhat_prophet(t0) = residual terakhir yang teramati (dari kolom lag0 fitur 2.6),
       phi   = autokorelasi lag-1 residual Prophet di fold TRAIN (koreksi AR(1) yang meluruh).
       Tanpa koreksi ini (residual_ar=False) Prophet murni = "fit sekali, ramal musiman", tidak
       memakai observasi terbaru sama sekali -- metrik versi murni tetap disimpan utk perbandingan.
       Bila y(t0) tidak terukur (lt2 jam 04-05) -> koreksi 0 (ramalan = Prophet murni).
    3. Hanya data <= t0 yang dipakai (anti-leakage): yhat(t0+h) adalah ekstrapolasi tren+musiman
       dari model yang di-fit di train; r(t0) hanya dari observasi t0.

Data & aturan sama dgn Model #1-#3: prepare_splits (fitur 2.6 utk lag0, target 2.7, split 2.8),
fold VAL hanya dilaporkan (Prophet tidak punya early stopping), fold TEST tidak disentuh
(evaluasi test + metrics_model4_prophet.json = item 2.17).

Keluaran (ai_forecast/artifacts/model4_prophet/):
    <task>_<variable>.joblib          bundle (model Prophet dalam JSON + phi + metadata + metrik val)
    <task>_<variable>_prophet.json    model Prophet (prophet.serialize.model_to_json, portabel)
    train_summary.json                metrik VAL per horizon (format sama dgn Model #1-#3)

Cara pakai (dari folder root backend, .venv aktif; pip install prophet dulu bila belum):
    python -m ai_forecast.models.model4_prophet                         # semua (4 kombinasi)
    python -m ai_forecast.models.model4_prophet --task dayahead --variable load
    python -m ai_forecast.models.model4_prophet --no-residual-ar       # Prophet murni
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import joblib  # noqa: E402

from ai_forecast.features.datasets import DatasetSplits, load_source, prepare_splits  # noqa: E402
from ai_forecast.features.forecast_schema import (  # noqa: E402
    FREQ,
    HORIZONS,
    SCHEMA_VERSION,
    TARGETS,
    TASKS,
    VARIABLES,
    target_col,
)
from ai_forecast.models.evaluation import metrics  # noqa: E402

MODEL_NAME = "model4_prophet"
ARTIFACT_DIR = Path(__file__).resolve().parents[1] / "artifacts" / MODEL_NAME
BUNDLE_EXT = ".joblib"

# Hiperparameter awal (belum di-tuning). Angka = orde Fourier musiman Prophet.
PARAMS = {
    "temp": dict(yearly_seasonality=10, weekly_seasonality=False, daily_seasonality=6,
                 changepoint_prior_scale=0.05, seasonality_mode="additive", residual_ar=True),
    # beban lt2 hanya ~7 minggu: tanpa musiman tahunan; mingguan (hari kerja vs akhir pekan) penting
    "load": dict(yearly_seasonality=False, weekly_seasonality=3, daily_seasonality=6,
                 changepoint_prior_scale=0.05, seasonality_mode="additive", residual_ar=True),
}
PROPHET_KEYS = ("yearly_seasonality", "weekly_seasonality", "daily_seasonality",
                "changepoint_prior_scale", "seasonality_mode")


def _prophet():
    """Import prophet malas: modul tetap bisa di-import (baca bundle/metadata) tanpa prophet."""
    try:
        from prophet import Prophet  # noqa: WPS433
        from prophet.serialize import model_from_json, model_to_json  # noqa: WPS433
    except ImportError as e:  # pragma: no cover
        raise ImportError("Model #4 butuh prophet (ai_forecast/requirements.txt). Pasang: pip install prophet") from e
    for name in ("cmdstanpy", "prophet"):
        logging.getLogger(name).setLevel(logging.WARNING)
    return Prophet, model_to_json, model_from_json


def _lag0_col(variable: str) -> str:
    return f"{TARGETS[variable].column}_lag0"


def _train_series(series: pd.Series, train_end: pd.Timestamp) -> pd.Series:
    """Seri aktual jam-an kontinu, hanya <= akhir fold train, NaN dibuang (Prophet mengabaikan NaN)."""
    s = series.sort_index().asfreq(FREQ)
    s = s[s.index <= train_end].dropna()
    if len(s) < 48:
        raise ValueError(f"data train terlalu pendek untuk Prophet ({len(s)} jam)")
    return s.astype(float)


def _fit_prophet(y: pd.Series, params: dict):
    Prophet, _, _ = _prophet()
    kwargs = {k: params[k] for k in PROPHET_KEYS if k in params}
    m = Prophet(**kwargs)
    m.fit(pd.DataFrame({"ds": y.index, "y": y.to_numpy()}))
    return m


def _yhat(model, times: pd.DatetimeIndex) -> pd.Series:
    """Komponen Prophet (tren + musiman) pada jam-jam `times` -> Series index=times."""
    times = pd.DatetimeIndex(times).unique().sort_values()
    fc = model.predict(pd.DataFrame({"ds": times}))
    return pd.Series(fc["yhat"].to_numpy(dtype=float), index=times)


def _residual_phi(y: pd.Series, yhat: pd.Series) -> float:
    """Autokorelasi lag-1 residual (y - yhat) pada pasangan jam berurutan di train, dipotong ke [0, 0.999]."""
    r = (y - yhat.reindex(y.index)).dropna()
    r_full = r.asfreq(FREQ)                      # jam hilang -> NaN -> pasangan terputus
    a, b = r_full.to_numpy()[1:], r_full.to_numpy()[:-1]
    ok = np.isfinite(a) & np.isfinite(b)
    if ok.sum() < 10 or np.std(a[ok]) == 0 or np.std(b[ok]) == 0:
        return 0.0
    phi = float(np.corrcoef(a[ok], b[ok])[0, 1])
    return float(np.clip(phi, 0.0, 0.999))


def _forecast_matrix(model, features: pd.DataFrame, variable: str, horizons, phi: float,
                     residual_ar: bool) -> np.ndarray:
    """Matriks (n_t0, n_horizon): yhat(t0+h) [+ r(t0) * phi^h]."""
    t0 = pd.DatetimeIndex(features.index)
    hs = np.asarray(list(horizons), dtype=int)
    need = t0.union(pd.DatetimeIndex(np.concatenate([(t0 + pd.Timedelta(hours=int(h))).to_numpy() for h in hs])))
    base = _yhat(model, need)
    Y = np.column_stack([base.reindex(t0 + pd.Timedelta(hours=int(h))).to_numpy() for h in hs])
    if residual_ar:
        col = _lag0_col(variable)
        if col not in features.columns:
            raise KeyError(f"kolom {col!r} (observasi t0) tidak ada di fitur; dibutuhkan koreksi residual")
        r = features[col].to_numpy(dtype=float) - base.reindex(t0).to_numpy()
        r = np.where(np.isfinite(r), r, 0.0)            # y(t0) tidak terukur -> tanpa koreksi
        Y = Y + r[:, None] * (phi ** hs)[None, :]
    return Y


def _val_metrics(Y_true: pd.DataFrame, Y_pred: np.ndarray, variable: str, horizons, n_train: int) -> dict:
    out = {}
    for j, h in enumerate(horizons):
        c = target_col(variable, h)
        m = Y_true[c].notna().to_numpy()
        out[h] = {**metrics(Y_true[c].to_numpy()[m], Y_pred[m, j]), "n_train": int(n_train)}
    return out


def train_prophet(ds: DatasetSplits, series: pd.Series, params: dict | None = None,
                  verbose: bool = True) -> dict:
    """Latih Prophet di fold TRAIN (seri aktual `series` dipotong <= akhir train). Kembalian: bundle."""
    _, model_to_json, _ = _prophet()
    params = {**PARAMS[ds.variable], **(params or {})}
    horizons = list(HORIZONS[ds.task])
    t_start = time.time()

    y_tr = _train_series(series, ds.train.index.max())
    model = _fit_prophet(y_tr, params)
    yhat_tr = _yhat(model, y_tr.index)
    phi = _residual_phi(y_tr, yhat_tr)
    in_sample = metrics(y_tr.to_numpy(), yhat_tr.to_numpy())

    Y_val = ds.val[ds.target_cols]
    pred_ar = _forecast_matrix(model, ds.val, ds.variable, horizons, phi, residual_ar=True)
    pred_pure = _forecast_matrix(model, ds.val, ds.variable, horizons, phi, residual_ar=False)
    vm_ar = _val_metrics(Y_val, pred_ar, ds.variable, horizons, len(y_tr))
    vm_pure = _val_metrics(Y_val, pred_pure, ds.variable, horizons, len(y_tr))
    val_metrics = vm_ar if params["residual_ar"] else vm_pure
    if verbose:
        print(f"    train Prophet: {len(y_tr):,} jam ({y_tr.index.min()} -> {y_tr.index.max()}), "
              f"in-sample MAE={in_sample['mae']:.3f}, phi residual AR(1)={phi:.3f}")
        for h in horizons:
            a, p = vm_ar[h], vm_pure[h]
            print(f"    h={h:02d}  val MAE={a['mae']:.3f} (Prophet murni {p['mae']:.3f})  "
                  f"RMSE={a['rmse']:.3f}  R2={a['r2']:.3f}")
    return {
        "model_name": MODEL_NAME,
        "task": ds.task,
        "variable": ds.variable,
        "schema_version": SCHEMA_VERSION,
        "feature_cols": ds.feature_cols,
        "target_cols": ds.target_cols,
        "horizons": horizons,
        "params": params,
        "prophet_json": model_to_json(model),
        "phi": phi,
        "residual_ar": bool(params["residual_ar"]),
        "n_train_points": int(len(y_tr)),
        "in_sample_train": in_sample,
        "source": ds.source,
        "train_period": ds.period("train"),
        "val_period": ds.period("val"),
        "test_period": ds.period("test"),
        "val_metrics": val_metrics,
        "val_metrics_pure_prophet": vm_pure,
        "val_metrics_residual_ar": vm_ar,
        "notes": list(ds.notes),
        "trained_at": datetime.now().isoformat(timespec="seconds"),
        "train_seconds": round(time.time() - t_start, 1),
    }


def model_from_bundle(bundle: dict):
    _, _, model_from_json = _prophet()
    return model_from_json(bundle["prophet_json"])


def predict(bundle: dict, features: pd.DataFrame) -> pd.DataFrame:
    """Prediksi semua horizon -> DataFrame kolom y_<var>_hHH (satuan asli), index = features.index.
    `features` = DataFrame fold (butuh kolom <var>_lag0 bila residual_ar)."""
    model = model_from_bundle(bundle)
    Y = _forecast_matrix(model, features, bundle["variable"], bundle["horizons"], bundle["phi"],
                         bundle["residual_ar"])
    return pd.DataFrame(Y, index=features.index, columns=bundle["target_cols"])


def save_bundle(bundle: dict, out_dir: Path) -> tuple[Path, Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{bundle['task']}_{bundle['variable']}"
    jpath = out_dir / f"{stem}{BUNDLE_EXT}"
    joblib.dump(bundle, jpath)
    ppath = out_dir / f"{stem}_prophet.json"
    ppath.write_text(bundle["prophet_json"], encoding="utf-8")
    return jpath, ppath


def load_bundle(path: str | Path) -> dict:
    return joblib.load(path)


def _summary_row(bundle: dict) -> dict:
    def agg(vm):
        return {k: float(np.mean([v[k] for v in vm.values()])) for k in ("mae", "rmse", "r2")}
    return {
        "task": bundle["task"], "variable": bundle["variable"],
        "val_mean_over_horizons": agg(bundle["val_metrics"]),
        "val_mean_over_horizons_pure_prophet": agg(bundle["val_metrics_pure_prophet"]),
        "val_per_horizon": {f"h{h:02d}": v for h, v in bundle["val_metrics"].items()},
        "train_period": bundle["train_period"], "val_period": bundle["val_period"],
        "train_seconds": bundle["train_seconds"], "params": bundle["params"],
        "phi_residual_ar1": bundle["phi"], "n_train_points": bundle["n_train_points"],
        "in_sample_train": bundle["in_sample_train"], "notes": bundle["notes"],
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Item 2.16 -- latih Model #4 Prophet")
    ap.add_argument("--task", choices=TASKS, nargs="*", default=list(TASKS))
    ap.add_argument("--variable", choices=VARIABLES, nargs="*", default=list(VARIABLES))
    ap.add_argument("--holidays", help="file teks berisi tanggal libur 2026 (YYYY-MM-DD per baris)")
    ap.add_argument("--out", default=str(ARTIFACT_DIR))
    ap.add_argument("--no-residual-ar", action="store_true", help="Prophet murni tanpa koreksi residual AR(1)")
    args = ap.parse_args(argv)

    holidays = None
    if args.holidays:
        holidays = [ln.strip() for ln in Path(args.holidays).read_text().splitlines() if ln.strip()]
    override = {"residual_ar": False} if args.no_residual_ar else {}

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    summary_path = out / "train_summary.json"
    summary = json.loads(summary_path.read_text()) if summary_path.exists() else {}

    for variable in args.variable:
        src_df, _ = load_source(variable)
        series = src_df[TARGETS[variable].column]
        for task in args.task:
            print(f"\n=== Model #4 Prophet | {task} | {variable} ===")
            ds = prepare_splits(task, variable, holiday_dates=holidays, source_df=src_df)
            print(f"  train: {ds.period('train')}\n  val  : {ds.period('val')}\n"
                  f"  test : {ds.period('test')}  (TIDAK dipakai di 2.16)")
            bundle = train_prophet(ds, series, params=override)
            jpath, ppath = save_bundle(bundle, out)
            row = _summary_row(bundle)
            summary[f"{task}_{variable}"] = row
            a, p = row["val_mean_over_horizons"], row["val_mean_over_horizons_pure_prophet"]
            print(f"  -> rata-rata VAL: MAE={a['mae']:.3f}  RMSE={a['rmse']:.3f}  R2={a['r2']:.3f}"
                  f"  (Prophet murni MAE={p['mae']:.3f})  ({bundle['train_seconds']} detik)"
                  f"  disimpan: {jpath} + {ppath.name}")

    summary_path.write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    print(f"\nRingkasan training: {summary_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
