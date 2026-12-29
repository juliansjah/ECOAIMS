"""
ai_forecast/compare/hybrid_load.py -- gerbang (b2): ramalan beban hibrida per horizon.

Arahan pembimbing 24 Nov 2026: ramalan beban dipakai operator (perencanaan, audit Green Building) dan
optimizer (jadwal baterai, peak shaving, swasembada PV), jadi gerbang (b) tetap berlaku untuk beban.

Cara yang sama dengan ramalan suhu AWS (ai_forecast/finetune/aws_finetune.py):
  - untuk tiap jam ke depan (h01..hH) dipilih model ATAU pembanding jam-sama-kemarin;
  - pilihan dibuat HANYA dari fold VALIDASI (data uji tidak disentuh saat memilih);
  - model terbaik antar-model juga dipilih dari MAE hibrida di fold VALIDASI (revisi Des 2026), bukan di UJI;
  - hasil dinilai di fold UJI pada pasangan yang sama dengan pembanding (target dan pembanding ada).

Keluaran: ai_forecast/artifacts/compare/hybrid_load.json (dibaca gerbang b2 di tab L0 Shadow).

    python -m ai_forecast.compare.hybrid_load
"""
from __future__ import annotations

try:  # Windows: torch sebelum numpy/pandas (sama seperti modul lain)
    import torch  # noqa: F401
except Exception:
    pass

import argparse
import importlib
import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ai_forecast.models.evaluation import ARTIFACTS_DIR, baseline_predictions  # noqa: E402

MODELS = ("model1_xgboost", "model2_lightgbm", "model3_lstm", "model4_prophet", "model5_mlp")
TASKS = ("nowcast", "dayahead")
VARIABLE = "load"
OUT_PATH = ARTIFACTS_DIR / "compare" / "hybrid_load.json"


def _mae(y: np.ndarray, p: np.ndarray) -> float:
    return float(np.mean(np.abs(y - p))) if len(y) else float("nan")


def choose_per_horizon(Y_val: pd.DataFrame, P_val: pd.DataFrame, B_val: pd.DataFrame) -> dict:
    """Untuk tiap kolom horizon: 'model' bila MAE model < MAE pembanding di VALIDASI, selain itu 'baseline'."""
    choice = {}
    for c in Y_val.columns:
        ok = Y_val[c].notna() & P_val[c].notna() & B_val[c].notna()
        if ok.sum() == 0:
            choice[c] = "baseline"
            continue
        m = _mae(Y_val.loc[ok, c].to_numpy(float), P_val.loc[ok, c].to_numpy(float))
        b = _mae(Y_val.loc[ok, c].to_numpy(float), B_val.loc[ok, c].to_numpy(float))
        choice[c] = "model" if m < b else "baseline"
    return choice


def evaluate_hybrid(Y: pd.DataFrame, P: pd.DataFrame, B: pd.DataFrame, choice: dict) -> dict:
    """MAE model, pembanding, dan hibrida di pasangan UJI yang sama (target dan pembanding ada)."""
    H = pd.DataFrame({c: (P[c] if choice.get(c) == "model" else B[c]) for c in Y.columns}, index=Y.index)
    mask = Y.notna() & B.notna() & P.notna()
    y = Y.where(mask).to_numpy(float).ravel()
    ok = np.isfinite(y)
    y = y[ok]
    p = P.where(mask).to_numpy(float).ravel()[ok]
    b = B.where(mask).to_numpy(float).ravel()[ok]
    h = H.where(mask).to_numpy(float).ravel()[ok]
    res = {"n_pairs": int(ok.sum()), "model_mae": _mae(y, p), "baseline_mae": _mae(y, b), "hybrid_mae": _mae(y, h),
           "choice": choice, "horizons_model": sorted(c[-3:] for c, v in choice.items() if v == "model")}
    res["model_beats_baseline"] = res["model_mae"] < res["baseline_mae"]
    res["hybrid_beats_baseline"] = res["hybrid_mae"] < res["baseline_mae"]
    return res


def _predict(mod, bundle, frame: pd.DataFrame, history: pd.DataFrame) -> pd.DataFrame:
    if getattr(mod, "USES_HISTORY", False):
        return mod.predict(bundle, frame, history=history)
    return mod.predict(bundle, frame)


def run(models=MODELS, tasks=TASKS, holidays=None, out_path: Path = OUT_PATH) -> dict:
    import joblib

    from ai_forecast.features.datasets import load_source, prepare_splits
    from ai_forecast.features.forecast_schema import TARGETS

    src_df, src_path = load_source(VARIABLE)
    series = src_df[TARGETS[VARIABLE].column]
    out = {"generated_at": datetime.now().isoformat(timespec="seconds"), "variable": VARIABLE,
           "source": str(src_path), "selection_fold": "validasi", "evaluation_fold": "uji", "models": {}}
    for name in models:
        try:
            mod = importlib.import_module(f"ai_forecast.models.{name}")
        except ImportError as e:
            out["models"][name] = {t: {"error": f"modul tidak bisa dimuat ({e})"} for t in tasks}
            continue
        ext = getattr(mod, "BUNDLE_EXT", ".joblib")
        load = getattr(mod, "load_bundle", joblib.load)
        for task in tasks:
            path = Path(mod.ARTIFACT_DIR) / f"{task}_{VARIABLE}{ext}"
            if not path.exists():
                out["models"].setdefault(name, {})[task] = {"error": f"bundle {path.name} belum ada"}
                continue
            try:
                bundle = load(path)
                ds = prepare_splits(task, VARIABLE, holiday_dates=holidays, source_df=src_df)
                if bundle["feature_cols"] != ds.feature_cols:
                    raise ValueError("kolom fitur bundle beda dengan skema sekarang, latih ulang")
                tc = ds.target_cols
                P_val = _predict(mod, bundle, ds.val, ds.train)[tc]
                P_te = _predict(mod, bundle, ds.test, pd.concat([ds.train, ds.val]))[tc]
            except Exception as e:  # noqa: BLE001 -- satu model gagal tidak menghentikan yang lain
                out["models"].setdefault(name, {})[task] = {"error": f"{type(e).__name__}: {e}"}
                continue
            B_val = baseline_predictions(series, ds.val.index, task, VARIABLE)["seasonal_naive"][tc]
            B_te = baseline_predictions(series, ds.test.index, task, VARIABLE)["seasonal_naive"][tc]
            choice = choose_per_horizon(ds.val[tc], P_val, B_val)
            res = evaluate_hybrid(ds.test[tc], P_te, B_te, choice)
            rv = evaluate_hybrid(ds.val[tc], P_val, B_val, choice)
            res.update(val_period=ds.period("val"), test_period=ds.period("test"),
                       val_hybrid_mae=rv["hybrid_mae"], val_baseline_mae=rv["baseline_mae"], val_model_mae=rv["model_mae"])
            out["models"].setdefault(name, {})[task] = res
    out["best"] = best_per_task(out)
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    Path(out_path).write_text(json.dumps(out, indent=2, default=str), encoding="utf-8")
    return out


def best_per_task(result: dict) -> dict:
    """Model terbaik per task dipilih dari MAE hibrida VALIDASI; angka UJI hanya dilaporkan."""
    best = {}
    for name, tasks in (result.get("models") or {}).items():
        for task, r in tasks.items():
            key = "val_hybrid_mae" if "val_hybrid_mae" in r else "hybrid_mae"
            if key not in r or not np.isfinite(r[key]):
                continue
            if task not in best or r[key] < best[task]["selection_mae"]:
                best[task] = {"model": name, "selection_mae": r[key], "selection_fold": key.split("_")[0] if key != "hybrid_mae" else "uji",
                              "hybrid_mae": r["hybrid_mae"], "baseline_mae": r["baseline_mae"],
                              "model_mae": r["model_mae"], "hybrid_beats_baseline": r["hybrid_beats_baseline"],
                              "horizons_model": r["horizons_model"], "n_pairs": r["n_pairs"]}
    return best


def to_markdown(result: dict) -> str:
    lines = [f"# Ramalan beban hibrida per horizon -- {result.get('generated_at')}", "",
             "Pilihan per horizon dari fold validasi, nilai di fold uji pada pasangan yang sama dengan pembanding. "
             "MAE dalam kW.", ""]
    for task in TASKS:
        lines += [f"## {task}", "", "| Model | Model saja | Hibrida | Pembanding | Hibrida menang | Horizon pakai model |",
                  "|---|---:|---:|---:|---|---|"]
        for name, tasks in result["models"].items():
            r = tasks.get(task) or {}
            if "hybrid_mae" not in r:
                lines.append(f"| {name} | - | - | - | {r.get('error', '-')} | - |")
                continue
            lines.append(f"| {name} | {r['model_mae']:.3f} | {r['hybrid_mae']:.3f} | {r['baseline_mae']:.3f} | "
                         f"{'ya' if r['hybrid_beats_baseline'] else 'tidak'} | {', '.join(r['horizons_model']) or '-'} |")
        lines.append("")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--models", nargs="*", default=list(MODELS))
    ap.add_argument("--task", nargs="*", default=list(TASKS), choices=TASKS)
    ap.add_argument("--holidays", help="file teks tanggal libur (sama dengan saat training)")
    a = ap.parse_args(argv)
    hol = None
    if a.holidays:
        hol = [ln.strip() for ln in Path(a.holidays).read_text().splitlines() if ln.strip()]
    res = run(a.models, a.task, hol)
    md = to_markdown(res)
    OUT_PATH.with_suffix(".md").write_text(md, encoding="utf-8")
    print(md)
    print(f"\nTersimpan: {OUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
