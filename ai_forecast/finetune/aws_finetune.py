"""
Fine-tuning model suhu luar ke data AWS terukur lokal (arahan pembimbing 24 Nov 2026).

Pembagian data
  NASA 2006-2021 latih, 2022 validasi, 2023-2024 uji     (sudah, item 2.x)
  AWS BTN-2 BRIN Puspiptek 2025 -> fine-tuning           (di sini)
  AWS 2026                       -> uji akhir             (di sini, tidak dipakai menyetel apa pun)

Dua metode fine-tuning, keduanya disetel HANYA pada AWS 2025 (Nov-Des 2025 sebagai validasi internal):
  1. residual (utama): per horizon, LightGBM kecil belajar SISA (y_aws - ramalan model dasar) dari fitur
     yang sama + ramalan model dasar. Model dasar NASA tidak diubah; pengetahuan 16 tahun NASA dipertahankan,
     pola lokal stasiun dipelajari dari 2025. Berlaku sama untuk kelima model.
  2. MOS: y_aws = a + b*ramalan + c*sin(jam) + d*cos(jam) (pembanding sederhana).
Uji coba LightGBM di sandbox (AWS 2026): nowcast tanpa fine-tuning 1,29 °C, MOS 1,18, residual 1,01,
baseline jam-sama-kemarin 1,13; dayahead 1,30 / 1,20 / 1,15 / 1,13. Model latih dari nol hanya dengan AWS
2025 lebih buruk (1,47 / 1,41): pelatihan awal NASA tetap berguna.
Hibrida per horizon: untuk tiap horizon dipilih model fine-tuning ATAU baseline jam-sama-kemarin, berdasarkan
galat Des 2025 saja (tidak melihat data uji 2026). Sisa dilatih Jan-Okt 2025, henti-dini Nov 2025.

Penyelarasan masukan (juga hanya dari AWS 2025):
  - PRECTOTCORR: AWS mm/jam x 24 (skala file latih NASA);
  - PS: AWS dikurangi selisih median terhadap NASA (elevasi sel NASA berbeda);
  - CLRSKY_SFC_SW_DWN: model langit cerah Haurwitz dari posisi matahari (AWS tidak mengukurnya);
  - tipe_hari / musim dari kalender (SKB 2026, Jumat dicatat 'friday' seperti file NASA).

    python -m ai_forecast.finetune.aws_finetune --aws aws_serpong_hourly.csv --nasa S_2025_2026_ekstensi.csv
Hasil: ai_forecast/artifacts/finetune_aws/{finetune_results.json, finetune_results.md, mos_coefficients.json}
"""
from __future__ import annotations

# Windows: torch (LSTM) harus dimuat SEBELUM numpy/pandas/scikit-learn, kalau tidak c10.dll gagal
# (WinError 1114). Sama dengan tests/conftest.py.
try:  # pragma: no cover
    import torch  # noqa: F401
except Exception:  # torch tidak terpasang: model3_lstm akan dilewati
    pass

import argparse
import warnings
import importlib
import json
import math
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from ai_forecast.features.engineer_features import RAINY_MONTHS
from ai_forecast.features.forecast_schema import TARGETS

ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS = ROOT / "ai_forecast" / "artifacts"
MODELS = ["model1_xgboost", "model2_lightgbm", "model3_lstm", "model4_prophet", "model5_mlp"]
FT_YEAR, TEST_YEAR = 2025, 2026


# ---------------------------------------------------------------- masukan
def _clear_sky_ghi(index: pd.DatetimeIndex) -> np.ndarray:
    from precooling.heat_gains import _solar_geometry
    out = np.empty(len(index))
    for i, t in enumerate(index):
        cosz, _, _ = _solar_geometry((t + pd.Timedelta(minutes=30)).to_pydatetime(), -6.36, 106.67)
        out[i] = 1098.0 * cosz * math.exp(-0.057 / cosz) if cosz > 0.01 else 0.0     # Haurwitz
    return out


def load_aws_source(aws_csv, nasa_csv=None) -> tuple[pd.DataFrame, dict]:
    """CSV AWS (format NASA dari weather.aws_hourly_export) -> sumber fitur seperti load_temp_series_nasa."""
    from ai_forecast.features.calendar_id import holiday_dates_2026

    raw = pd.read_csv(aws_csv)
    idx = pd.DatetimeIndex(pd.to_datetime(dict(year=raw["YEAR"], month=raw["MO"], day=raw["DY"], hour=raw["HR"])),
                           name="timestamp")
    df = pd.DataFrame(index=idx)
    df[TARGETS["temp"].column] = raw["T2M"].astype(float).to_numpy()
    for c in ("ALLSKY_SFC_SW_DWN", "RH2M", "T2MDEW", "WS10M"):
        df[c] = raw[c].astype(float).to_numpy() if c in raw else np.nan
    df["PRECTOTCORR"] = raw["PRECTOTCORR"].astype(float).to_numpy() * 24.0
    df["PS"] = raw["PS"].astype(float).to_numpy()
    info = {"ps_offset_kpa": 0.0}
    if nasa_csv:
        n = pd.read_csv(nasa_csv, usecols=["YEAR", "MO", "DY", "HR", "PS"])
        n.index = pd.to_datetime(dict(year=n.YEAR, month=n.MO, day=n.DY, hour=n.HR))
        j = pd.concat([df["PS"], n["PS"]], axis=1, keys=["aws", "nasa"]).dropna()
        j = j[j.index.year == FT_YEAR]
        if len(j):
            info["ps_offset_kpa"] = float((j["nasa"] - j["aws"]).median())
    df["PS"] = df["PS"] + info["ps_offset_kpa"]
    df["CLRSKY_SFC_SW_DWN"] = _clear_sky_ghi(df.index)
    hol = set(pd.DatetimeIndex(holiday_dates_2026()).normalize())
    day = df.index.normalize()
    names = np.array(["weekday"] * 4 + ["friday", "saturday", "sunday"])
    tipe = names[df.index.dayofweek]
    tipe[np.asarray(pd.Index(day).isin(list(hol)))] = "holiday"
    df["tipe_hari"] = tipe
    df["musim"] = np.where(df.index.month.isin(RAINY_MONTHS), "hujan", "kemarau")
    return df.sort_index(), info


# ---------------------------------------------------------------- fold
def finetune_folds(data: pd.DataFrame, task: str) -> dict:
    """Fold fine-tuning dengan embargo = horizon maksimum di setiap batas (anti-bocor).

    train   Jan-Okt 2025      melatih model sisa
    val     Nov 2025          henti-dini model sisa
    select  Des 2025          memilih model atau baseline per horizon
    test    2026              uji, tidak pernah dilihat sebelumnya
    Baris t0 yang targetnya (t0 + hmax) melewati batas fold berikutnya dibuang.
    """
    from ai_forecast.features.forecast_schema import HORIZONS
    hmax = max(HORIZONS[task])
    H = pd.Timedelta(hours=hmax)
    b_val, b_sel = pd.Timestamp(f"{FT_YEAR}-11-01"), pd.Timestamp(f"{FT_YEAR}-12-01")
    b_test = pd.Timestamp(f"{TEST_YEAR}-01-01")
    idx = data.index
    train = data[(idx.year == FT_YEAR) & (idx < b_val - H)]
    val = data[(idx >= b_val) & (idx < b_sel - H)]
    select = data[(idx >= b_sel) & (idx < b_test - H)]
    test = data[idx.year == TEST_YEAR]
    fine_tune = data[idx.isin(train.index.append(val.index).append(select.index))]
    return {"train": train, "val": val, "select": select, "test": test, "fine_tune": fine_tune, "hmax": hmax}


# ---------------------------------------------------------------- MOS
def _design(pred: np.ndarray, hours: np.ndarray) -> np.ndarray:
    return np.column_stack([np.ones_like(pred), pred, np.sin(2 * np.pi * hours / 24), np.cos(2 * np.pi * hours / 24)])


def fit_mos(pred, y, hours, ridge: float = 1e-3) -> np.ndarray:
    m = np.isfinite(pred) & np.isfinite(y)
    X, yy = _design(pred[m], hours[m]), y[m]
    return np.linalg.solve(X.T @ X + ridge * np.eye(X.shape[1]), X.T @ yy)


def apply_mos(coef, pred, hours) -> np.ndarray:
    return _design(pred, hours) @ coef


def _metrics(y, p) -> dict:
    m = np.isfinite(y) & np.isfinite(p)
    e = p[m] - y[m]
    ss = ((y[m] - y[m].mean()) ** 2).sum()
    return {"mae": float(np.abs(e).mean()), "rmse": float(np.sqrt((e ** 2).mean())),
            "r2": float(1 - (e ** 2).sum() / ss) if ss > 0 else None, "n": int(m.sum())}


def fit_residual(X_ft: np.ndarray, resid: np.ndarray, is_val: np.ndarray):
    """LightGBM sisa dengan henti-dini pada validasi internal (akhir 2025)."""
    import warnings

    import lightgbm as lgb
    ok = np.isfinite(resid)
    tr, va = ok & ~is_val, ok & is_val
    model = lgb.LGBMRegressor(n_estimators=2000, learning_rate=0.03, num_leaves=31, min_child_samples=40,
                              subsample=0.8, subsample_freq=1, colsample_bytree=0.8, random_state=42, verbose=-1)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        model.fit(X_ft[tr], resid[tr], eval_set=[(X_ft[va], resid[va])], eval_metric="l1",
                  callbacks=[lgb.early_stopping(100, verbose=False)])
    return model


# ---------------------------------------------------------------- inti
def _predict(model, bundle, data: pd.DataFrame, history: pd.DataFrame) -> pd.DataFrame:
    if getattr(model, "USES_HISTORY", False):
        return model.predict(bundle, data, history=history)
    return model.predict(bundle, data)


def run(aws_csv, nasa_csv=None, models=MODELS, tasks=("nowcast", "dayahead"), models_root=ARTIFACTS,
        out_dir=ARTIFACTS / "finetune_aws", model_modules: dict | None = None) -> dict:
    from ai_forecast.features.targets import build_dataset
    from ai_forecast.features.forecast_schema import feature_columns, target_columns

    src, info = load_aws_source(aws_csv, nasa_csv)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    results, coefs = {"generated_at": datetime.now().isoformat(timespec="seconds"), "input_alignment": info,
                      "fine_tune_year": FT_YEAR, "test_year": TEST_YEAR, "fold_embargo_h": "horizon maksimum task",
                      "models": {}}, {}
    series = src[TARGETS["temp"].column]
    for task in tasks:
        data = build_dataset(src, task, "temp")
        fcols, tcols = feature_columns(task, "temp"), target_columns(task, "temp")
        hmax = len(tcols)
        folds = finetune_folds(data, task)
        ft, te = folds["fine_tune"], folds["test"]
        # baseline jam-yang-sama-kemarin di AWS (pasangan sama)
        for name in models:
            mod = (model_modules or {}).get(name) or importlib.import_module(f"ai_forecast.models.{name}")
            ext = getattr(mod, "BUNDLE_EXT", ".joblib")
            path = Path(models_root) / name / f"{task}_temp{ext}"
            if not path.exists():
                results["models"].setdefault(name, {})[task] = {"skipped": f"{path} tidak ada"}
                continue
            loader = getattr(mod, "load_bundle", None)
            if loader is None:
                import joblib
                loader = joblib.load
            bundle = loader(path)
            if bundle["feature_cols"] != fcols:
                raise ValueError(f"{name}: kolom fitur bundle != skema sekarang")
            P_ft = _predict(mod, bundle, ft, data[data.index < ft.index.min()])
            P_te = _predict(mod, bundle, te, data[data.index < te.index.min()])
            raw_y, raw_p, mos_p, res_p, base_p, h_coef, h_res = [], [], [], [], [], {}, {}
            # Jan-Okt 2025 = latih sisa, Nov 2025 = henti-dini, Des 2025 = pilih sumber per horizon.
            is_sel = np.asarray(ft.index.isin(folds["select"].index))
            is_val = np.asarray(ft.index.isin(folds["val"].index))
            is_tr = np.asarray(ft.index.isin(folds["train"].index))
            hyb_p, choice = [], {}
            for k, col in enumerate(tcols, start=1):
                tgt_ft = ft.index + pd.Timedelta(hours=k)
                tgt_te = te.index + pd.Timedelta(hours=k)
                c = fit_mos(P_ft[col].to_numpy(), ft[col].to_numpy(), tgt_ft.hour.to_numpy().astype(float))
                h_coef[col] = c.tolist()
                raw_y.append(te[col].to_numpy())
                raw_p.append(P_te[col].to_numpy())
                mos_p.append(apply_mos(c, P_te[col].to_numpy(), tgt_te.hour.to_numpy().astype(float)))
                Xf = np.column_stack([ft[fcols].to_numpy(float), P_ft[col].to_numpy(float)])
                Xt = np.column_stack([te[fcols].to_numpy(float), P_te[col].to_numpy(float)])
                resid_ft = ft[col].to_numpy(float) - P_ft[col].to_numpy(float)
                resid_ft[~(is_tr | is_val)] = np.nan          # Des 2025 dan jam embargo tidak dipakai melatih sisa
                rm = fit_residual(Xf, resid_ft, is_val)
                h_res[col] = rm
                res_p.append(P_te[col].to_numpy(float) + rm.predict(Xt))
                base_p.append(series.reindex(tgt_te - pd.Timedelta(hours=24)).to_numpy())
                # Pilih per horizon (hanya dari Des 2025): model fine-tuning atau baseline jam-sama-kemarin.
                ysel = ft[col].to_numpy(float)[is_sel]
                m_sel = (P_ft[col].to_numpy(float) + rm.predict(Xf))[is_sel]
                b_sel = series.reindex(tgt_ft - pd.Timedelta(hours=24)).to_numpy()[is_sel]
                ok = np.isfinite(ysel) & np.isfinite(m_sel) & np.isfinite(b_sel)
                use_model = bool(ok.any() and np.abs(m_sel - ysel)[ok].mean() <= np.abs(b_sel - ysel)[ok].mean())
                choice[col] = "model" if use_model else "baseline"
                hyb = res_p[-1] if use_model else np.where(np.isfinite(base_p[-1]), base_p[-1], res_p[-1])
                hyb_p.append(hyb)
            y, pr, pm, prs, pb, ph = (np.concatenate(v) for v in (raw_y, raw_p, mos_p, res_p, base_p, hyb_p))
            both = np.isfinite(pb)
            res = {"raw": _metrics(y, pr), "fine_tuned_mos": _metrics(y, pm), "fine_tuned_residual": _metrics(y, prs),
                   "baseline_seasonal_naive": _metrics(y[both], pb[both]),
                   "fine_tuned_on_baseline_pairs": _metrics(y[both], prs[both]),
                   "per_horizon_residual_mae": {c: _metrics(a, b)["mae"] for c, a, b in zip(tcols, raw_y, res_p)},
                   "hybrid_per_horizon": _metrics(y, ph), "hybrid_on_baseline_pairs": _metrics(y[both], ph[both]),
                   "hybrid_choice": choice,
                   "n_fine_tune_issues": int(len(ft)), "n_test_issues": int(len(te))}
            res["beats_baseline"] = res["fine_tuned_on_baseline_pairs"]["mae"] < res["baseline_seasonal_naive"]["mae"]
            res["hybrid_beats_baseline"] = res["hybrid_on_baseline_pairs"]["mae"] < res["baseline_seasonal_naive"]["mae"]
            results["models"].setdefault(name, {})[task] = res
            coefs.setdefault(name, {})[task] = h_coef
            import joblib
            joblib.dump({"base_model": name, "task": task, "feature_cols": fcols, "residual_models": h_res,
                         "hybrid_choice": choice,
                         "fine_tune_year": FT_YEAR, "input_alignment": info},
                        out_dir / f"{name}_{task}_temp_residual.joblib")
    (out_dir / "finetune_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    (out_dir / "mos_coefficients.json").write_text(json.dumps(coefs, indent=2), encoding="utf-8")
    (out_dir / "finetune_results.md").write_text(_markdown(results), encoding="utf-8")
    return results


def _markdown(r: dict) -> str:
    lines = [f"# Fine-tuning suhu luar ke AWS lokal -- {r['generated_at']}", "",
             f"Fine-tuning AWS {r['fine_tune_year']}, uji AWS {r['test_year']}. MAE dalam °C.", ""]
    for task in ("dayahead", "nowcast"):
        lines += [f"## {task}", "", "| Model | Tanpa fine-tuning | MOS | Residual | Hibrida per horizon | Baseline jam-sama-kemarin | Residual menang | Hibrida menang | Horizon pakai model |",
                  "|---|---:|---:|---:|---:|---:|---|---|---|"]
        for name, per in r["models"].items():
            x = per.get(task)
            if not x or "skipped" in x:
                continue
            used = [c[-3:] for c, v in x["hybrid_choice"].items() if v == "model"]
            lines.append(f"| {name} | {x['raw']['mae']:.3f} | {x['fine_tuned_mos']['mae']:.3f} | "
                         f"{x['fine_tuned_residual']['mae']:.3f} | {x['hybrid_on_baseline_pairs']['mae']:.3f} | "
                         f"{x['baseline_seasonal_naive']['mae']:.3f} | {'ya' if x['beats_baseline'] else 'tidak'} | "
                         f"{'ya' if x['hybrid_beats_baseline'] else 'tidak'} | {', '.join(used) or '-'} |")
        lines.append("")
    return "\n".join(lines)


def main(argv=None) -> int:
    warnings.filterwarnings("ignore", message="X does not have valid feature names")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--aws", required=True, help="CSV dari python -m weather.aws_hourly_export")
    ap.add_argument("--nasa", help="CSV NASA 2025-2026 untuk menyelaraskan tekanan udara")
    ap.add_argument("--models", nargs="*", default=MODELS)
    ap.add_argument("--task", nargs="*", default=["nowcast", "dayahead"])
    a = ap.parse_args(argv)
    r = run(a.aws, a.nasa, a.models, a.task)
    print(_markdown(r))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
