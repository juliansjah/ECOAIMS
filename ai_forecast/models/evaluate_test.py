"""
ai_forecast/models/evaluate_test.py
===================================
Evaluasi fold TEST yang SAMA untuk Model #2-#5 (item 2.12, 2.15, 2.17, 2.19), mengikuti 2.10:

- muat ai_forecast/artifacts/<model>/<task>_<variable>.joblib (hasil training);
- susun ulang data dengan prepare_splits (fitur/target/split identik), prediksi fold TEST saja
  lewat fungsi predict(bundle, features) milik modul model;
- hitung MAE/RMSE/R2 (pooled, per horizon, terbit 20:00, baseline) dengan ai_forecast.models.evaluation;
- simpan artifacts/metrics_model<N>_<nama>.json dan artifacts/predictions/predictions_<model>.csv.gz.

Setiap model cukup punya script kecil, contoh evaluate_model2_lightgbm.py:
    from ai_forecast.models import model2_lightgbm as m2
    run_evaluation(m2, model_number=2, algorithm="LGBMRegressor ...", train_item="2.11")

Modul model boleh mendeklarasikan (opsional, dipakai Model #3 LSTM sejak 2.15):
    BUNDLE_EXT   = ".joblib"   ekstensi file bundle (default .joblib)
    load_bundle  = fungsi pemuat bundle (default joblib.load)
    USES_HISTORY = True        predict(bundle, test, history=train+val): model jendela/sequence butuh
                               observasi fold sebelumnya untuk sampel-sampel awal test (masa lalu,
                               bukan leakage -- sama seperti fitur lag Model #1/#2).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from types import ModuleType

import joblib
import pandas as pd

from ai_forecast.features.datasets import load_source, prepare_splits
from ai_forecast.features.forecast_schema import (
    DAYAHEAD_OPERATIONAL_ISSUE_HOUR,
    SCHEMA_VERSION,
    TARGETS,
    TASKS,
    VARIABLES,
)
from ai_forecast.models.evaluation import (
    ARTIFACTS_DIR,
    evaluate_forecast,
    evaluate_with_baselines,
    predictions_long,
    write_metrics_json,
    write_predictions,
)


def evaluate_bundle(model: ModuleType, bundle: dict, ds, series, predictions: list | None = None) -> dict:
    """Evaluasi satu bundle di fold TEST ds. Prediksi format bersama ditambahkan ke `predictions`."""
    if bundle["feature_cols"] != ds.feature_cols:
        raise ValueError("kolom fitur bundle != skema sekarang; latih ulang model dulu")
    test = ds.test
    Y_true = test[ds.target_cols]
    if getattr(model, "USES_HISTORY", False):
        Y_pred = model.predict(bundle, test, history=pd.concat([ds.train, ds.val]))
    else:
        Y_pred = model.predict(bundle, test)
    res = evaluate_with_baselines(Y_true, Y_pred, series, ds.task, ds.variable)
    if predictions is not None:
        predictions.append(predictions_long(Y_true, Y_pred, ds.task, ds.variable, model.MODEL_NAME))
    if ds.task == "dayahead":
        m = test.index.hour == DAYAHEAD_OPERATIONAL_ISSUE_HOUR
        sub = evaluate_forecast(Y_true[m], Y_pred[m], ds.task, ds.variable)
        res["issue_20_00"] = {"pooled": sub["pooled"], "n_issues": int(m.sum())}
    res["unit"] = TARGETS[ds.variable].unit
    res["test_period"] = ds.period("test")
    res["train_period"] = bundle["train_period"]
    res["source"] = ds.source
    res["trained_at"] = bundle.get("trained_at")
    res["notes"] = ds.notes
    return res


def _fmt(m: dict) -> str:
    r2 = "-" if m["r2"] is None else f"{m['r2']:.3f}"
    return f"MAE={m['mae']:.3f}  RMSE={m['rmse']:.3f}  R2={r2}  (n={m['n']:,})"


def _earlier_headlines(out_dir: Path, model_number: int) -> dict:
    """Headline model bernomor lebih kecil yang sudah dievaluasi (untuk dicetak berdampingan)."""
    found = {}
    for p in sorted(out_dir.glob("metrics_model*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if d.get("model_number", 99) < model_number and d.get("headline"):
            found[d["model_name"]] = d["headline"]
    return found


def run_evaluation(model: ModuleType, model_number: int, algorithm: str, train_item: str,
                   argv=None) -> int:
    label = f"Model #{model_number} ({model.MODEL_NAME})"
    ap = argparse.ArgumentParser(description=f"Evaluasi {label} di data TEST")
    ap.add_argument("--task", choices=TASKS, nargs="*", default=list(TASKS))
    ap.add_argument("--variable", choices=VARIABLES, nargs="*", default=list(VARIABLES))
    ap.add_argument("--holidays", help="file teks tanggal libur 2026 (sama dengan saat training)")
    ap.add_argument("--models", default=str(model.ARTIFACT_DIR), help=f"folder .joblib hasil {train_item}")
    ap.add_argument("--out", default=str(ARTIFACTS_DIR), help="folder metrics_model*.json")
    args = ap.parse_args(argv)

    holidays = None
    if args.holidays:
        holidays = [ln.strip() for ln in Path(args.holidays).read_text().splitlines() if ln.strip()]

    results: dict = {}
    frames: list = []
    ext = getattr(model, "BUNDLE_EXT", ".joblib")
    load = getattr(model, "load_bundle", joblib.load)
    for variable in args.variable:
        src_df, src_path = load_source(variable)
        series = src_df[TARGETS[variable].column]
        for task in args.task:
            path = Path(args.models) / f"{task}_{variable}{ext}"
            if not path.exists():
                print(f"[LEWATI] {path} belum ada. Latih dulu: python -m ai_forecast.models.{model.MODEL_NAME}")
                continue
            print(f"\n=== Evaluasi TEST {label} | {task} | {variable} ===")
            bundle = load(path)
            ds = prepare_splits(task, variable, holiday_dates=holidays, source_df=src_df)
            ds.source = src_path
            res = evaluate_bundle(model, bundle, ds, series, predictions=frames)
            results.setdefault(task, {})[variable] = res
            print(f"  test : {res['test_period']}")
            print(f"  MODEL (semua horizon digabung): {_fmt(res['pooled'])}")
            ph = res["per_horizon"]
            first, last = next(iter(ph)), next(reversed(ph))
            print(f"    {first}: {_fmt(ph[first])}\n    {last}: {_fmt(ph[last])}")
            if "issue_20_00" in res:
                print(f"  terbit 20:00 saja ({res['issue_20_00']['n_issues']} hari): "
                      f"{_fmt(res['issue_20_00']['pooled'])}")
            for name, b in res["baselines"].items():
                print(f"  baseline {name:<14}: {_fmt(b['baseline'])}  | model di pasangan sama: "
                      f"MAE={b['model_on_same_pairs']['mae']:.3f}")

    if not results:
        print("Tidak ada model yang dievaluasi.")
        return 1
    extra = {"models_dir": str(args.models), "schema_version_models": SCHEMA_VERSION,
             "holidays_file": args.holidays}
    out_dir = Path(args.out)
    path = write_metrics_json(model_number, model.MODEL_NAME, algorithm, results, extra=extra, out_dir=out_dir)
    head = json.loads(path.read_text(encoding="utf-8"))["headline"]
    print("\n=== 6 ANGKA UTAMA (TEST, dayahead H+1..H+24) ===")
    for v, m in head.items():
        print(f"  {v:<5} [{m['unit']}]  MAE={m['mae']:.3f}  RMSE={m['rmse']:.3f}  R2={m['r2']:.3f}")
    for name, h in _earlier_headlines(out_dir, model_number).items():
        txt = "  ".join(f"{v} MAE={m['mae']:.3f} R2={m['r2']:.3f}" for v, m in h.items())
        print(f"  (pembanding {name}: {txt})")
    pred_path = write_predictions(model.MODEL_NAME, frames, out_dir=out_dir)
    print(f"\nMetrik disimpan  : {path}")
    print(f"Prediksi TEST    : {pred_path}  ({sum(len(f) for f in frames):,} baris, untuk grafik FE)")
    return 0
