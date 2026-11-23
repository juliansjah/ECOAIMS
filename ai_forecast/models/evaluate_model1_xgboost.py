"""
ai_forecast/models/evaluate_model1_xgboost.py
=============================================
Item 2.10 tracker: "MODEL #1 (XGBoost) -- evaluasi & simpan hasil".

- Memuat model hasil 2.9 dari ai_forecast/artifacts/model1_xgboost/<task>_<variable>.joblib.
- Menyusun ulang data dengan prepare_splits (sumber, fitur, target, split, embargo IDENTIK
  dengan saat training), lalu memprediksi fold TEST saja. Train/val tidak dinilai di sini.
- Menghitung MAE, RMSE, R2 (lihat ai_forecast/models/evaluation.py):
    pooled per (task, variabel), per horizon, subset jam terbit 20:00 (dayahead operasional),
    dan baseline persistence / seasonal-naive pada pasangan yang sama.
- Menyimpan ai_forecast/artifacts/metrics_model1_xgboost.json
  dan (sejak 2.11) prediksi TEST ai_forecast/artifacts/predictions/predictions_model1_xgboost.csv.gz
  headline = 6 angka (MAE/RMSE/R2 x suhu/beban) untuk task dayahead (ramalan ke MPC).

Cara pakai (dari folder root backend, .venv aktif, SETELAH 2.9 dijalankan):
    python -m ai_forecast.models.evaluate_model1_xgboost
    python -m ai_forecast.models.evaluate_model1_xgboost --holidays libur_2026.txt   # opsional
"""

from __future__ import annotations

import argparse
import json
import sys
import warnings
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

warnings.filterwarnings("ignore", category=UserWarning, module="xgboost")

import joblib  # noqa: E402

from ai_forecast.features.datasets import load_source, prepare_splits  # noqa: E402
from ai_forecast.features.forecast_schema import (  # noqa: E402
    DAYAHEAD_OPERATIONAL_ISSUE_HOUR,
    SCHEMA_VERSION,
    TARGETS,
    TASKS,
    VARIABLES,
)
from ai_forecast.models import model1_xgboost as m1  # noqa: E402
from ai_forecast.models.evaluation import (  # noqa: E402
    ARTIFACTS_DIR,
    evaluate_forecast,
    evaluate_with_baselines,
    predictions_long,
    write_metrics_json,
    write_predictions,
)


def evaluate_bundle(bundle: dict, ds, series, predictions: list | None = None) -> dict:
    """Evaluasi satu bundle di fold TEST ds. `series` = seri aktual jam-an (untuk baseline).

    Jika `predictions` (list) diberikan, prediksi TEST format bersama ditambahkan ke list itu.
    """
    if bundle["feature_cols"] != ds.feature_cols:
        raise ValueError("kolom fitur bundle != skema sekarang; latih ulang 2.9 dulu")
    test = ds.test
    Y_true = test[ds.target_cols]
    Y_pred = m1.predict(bundle, test)
    res = evaluate_with_baselines(Y_true, Y_pred, series, ds.task, ds.variable)
    if predictions is not None:
        predictions.append(predictions_long(Y_true, Y_pred, ds.task, ds.variable, m1.MODEL_NAME))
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


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Item 2.10 -- evaluasi Model #1 XGBoost di data TEST")
    ap.add_argument("--task", choices=TASKS, nargs="*", default=list(TASKS))
    ap.add_argument("--variable", choices=VARIABLES, nargs="*", default=list(VARIABLES))
    ap.add_argument("--holidays", help="file teks tanggal libur 2026 (sama dengan saat training)")
    ap.add_argument("--models", default=str(m1.ARTIFACT_DIR), help="folder .joblib hasil 2.9")
    ap.add_argument("--out", default=str(ARTIFACTS_DIR), help="folder metrics_model1_xgboost.json")
    args = ap.parse_args(argv)

    holidays = None
    if args.holidays:
        holidays = [ln.strip() for ln in Path(args.holidays).read_text().splitlines() if ln.strip()]

    results: dict = {}
    frames: list = []
    for variable in args.variable:
        src_df, src_path = load_source(variable)
        series = src_df[TARGETS[variable].column]
        for task in args.task:
            path = Path(args.models) / f"{task}_{variable}.joblib"
            if not path.exists():
                print(f"[LEWATI] {path} belum ada. Jalankan dulu: python -m ai_forecast.models.model1_xgboost")
                continue
            print(f"\n=== Evaluasi TEST Model #1 XGBoost | {task} | {variable} ===")
            bundle = joblib.load(path)
            ds = prepare_splits(task, variable, holiday_dates=holidays, source_df=src_df)
            ds.source = src_path
            res = evaluate_bundle(bundle, ds, series, predictions=frames)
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
    path = write_metrics_json(1, m1.MODEL_NAME, "XGBRegressor (direct, 1 model per horizon)",
                              results, extra=extra, out_dir=args.out)
    head = json.loads(path.read_text(encoding="utf-8"))["headline"]
    print("\n=== 6 ANGKA UTAMA (TEST, dayahead H+1..H+24) ===")
    for v, m in head.items():
        print(f"  {v:<5} [{m['unit']}]  MAE={m['mae']:.3f}  RMSE={m['rmse']:.3f}  R2={m['r2']:.3f}")
    pred_path = write_predictions(m1.MODEL_NAME, frames, out_dir=args.out)
    print(f"\nMetrik disimpan  : {path}")
    print(f"Prediksi TEST    : {pred_path}  ({sum(len(f) for f in frames):,} baris, untuk grafik FE)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
