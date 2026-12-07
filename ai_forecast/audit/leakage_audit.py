"""
ai_forecast/audit/leakage_audit.py
==================================
Audit kebocoran data berlapis (arahan pembimbing 24 Nov 2026: "pastikan tidak ada kebocoran data,
validasi dan verifikasi secara ketat dan berlapis").

Kebocoran = informasi dari masa depan (atau dari fold uji) ikut dipakai saat melatih atau saat membuat
ramalan, sehingga hasil uji tampak lebih baik daripada kenyataan. Audit ini MEMERIKSA ULANG dari data dan
artefak yang ada, tidak percaya pada kode pelatihan.

Lapisan
    L1  Pembagian kronologis + embargo   train < val < test, target terjauh train tidak masuk val/test
    L2  Kesesuaian target                y_hHH(t0) sama persis dengan nilai sumber di t0+HH
    L3  Kausalitas fitur (uji gangguan)  data sesudah T diacak -> fitur di t0 <= T tidak berubah
    L4  Statistik hanya dari train       periode latih di bundle model + scaler/imputer = hasil fit ulang dari train
    L5  Ramalan model (uji gangguan)     prediksi model untuk t0 <= T tidak berubah walau data sesudah T diacak;
                                         berkas prediksi hanya berisi t0 di fold uji
    L6  Fine-tuning AWS                  fold 2025 (latih/henti-dini/pilih) terpisah dengan embargo dari uji 2026,
                                         offset tekanan hanya dari 2025, pilihan hibrida tersimpan
    L7  Replay L0                        setiap baris memakai pembacaan logger <= t; ramalan AWS per t0 tidak
                                         berubah walau data AWS sesudah t0 diacak
    L8  Kalibrasi otomatis               parameter untuk hari D tidak berubah walau data sesudah D diacak

Jalankan (dari folder BE):
    python -m ai_forecast.audit.leakage_audit --aws dataset\\aws_serpong_hourly.csv --nasa dataset\\S_2025_2026_ekstensi.csv \\
        --logger "dataset\\CHA01001_bagian 4.XLS"
Keluaran: ai_forecast/artifacts/audit/leakage_audit.md dan .json. Kode keluar 1 bila ada yang GAGAL.
"""

from __future__ import annotations

import argparse
import importlib
import json
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

try:  # Windows: torch harus diimpor sebelum numpy/pandas (WinError 1114 c10.dll), sama seperti aws_finetune
    import torch  # noqa: F401
except Exception:  # noqa: BLE001
    pass
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "ai_forecast" / "artifacts"
MODELS = ("model1_xgboost", "model2_lightgbm", "model3_lstm", "model4_prophet", "model5_mlp")
TASKS = ("nowcast", "dayahead")
VARIABLES = ("temp", "load")
LULUS, GAGAL, LEWAT = "LULUS", "GAGAL", "LEWAT"


@dataclass
class Check:
    layer: str
    name: str
    status: str
    detail: str = ""
    data: dict = field(default_factory=dict)


class Audit:
    def __init__(self):
        self.checks: list[Check] = []

    def add(self, layer, name, ok, detail="", **data):
        st = ok if isinstance(ok, str) else (LULUS if ok else GAGAL)
        self.checks.append(Check(layer, name, st, detail, data))
        return st

    def run(self, layer, name, fn):
        """Jalankan fn(); kegagalan tak terduga dicatat GAGAL (bukan dilewati diam-diam)."""
        try:
            return fn()
        except FileNotFoundError as e:
            return self.add(layer, name, LEWAT, f"berkas tidak ada: {e}")
        except Exception as e:  # noqa: BLE001
            return self.add(layer, name, GAGAL, f"error saat memeriksa: {type(e).__name__}: {e}")

    @property
    def failed(self):
        return [c for c in self.checks if c.status == GAGAL]


# ------------------------------------------------------------------ utilitas
def _perturb_after(df: pd.DataFrame, T: pd.Timestamp, seed: int = 0) -> pd.DataFrame:
    """Salinan df dengan SEMUA kolom numerik sesudah T diganti nilai acak (urutan diacak + noise besar)."""
    rng = np.random.default_rng(seed)
    out = df.copy()
    m = out.index > T
    for c in out.columns:
        if pd.api.types.is_numeric_dtype(out[c]) and m.any():
            v = out.loc[m, c].to_numpy(dtype=float, copy=True)
            rng.shuffle(v)
            out.loc[m, c] = v + rng.normal(0, max(1.0, np.nanstd(v)), size=len(v))
    return out


def _cuts(index: pd.DatetimeIndex, n: int, seed: int, lo: float = 0.2, hi: float = 0.95) -> list[pd.Timestamp]:
    rng = np.random.default_rng(seed)
    pos = sorted(rng.uniform(lo, hi, size=n))
    return [index[int(p * (len(index) - 1))] for p in pos]


def _same(a: pd.DataFrame, b: pd.DataFrame, tol: float = 1e-9) -> tuple[bool, float]:
    a, b = a.astype(float), b.astype(float)
    both_nan = a.isna() & b.isna()
    diff = (a - b).abs().where(~both_nan, 0.0)
    nan_mismatch = (a.isna() ^ b.isna()).to_numpy().sum()
    mx = float(np.nanmax(diff.to_numpy())) if diff.size else 0.0
    return (nan_mismatch == 0 and mx <= tol), (mx if nan_mismatch == 0 else float("inf"))


# ------------------------------------------------------------------ L1-L3: dataset
def audit_dataset(au: Audit, task: str, variable: str, source_df: pd.DataFrame | None = None,
                  n_cuts: int = 4, seed: int = 0) -> None:
    from ai_forecast.features.datasets import load_source, prepare_splits
    from ai_forecast.features.forecast_schema import HORIZONS, TARGETS, target_col
    from ai_forecast.features.targets import build_dataset

    tag = f"{variable}/{task}"
    if source_df is None:
        source_df, _ = load_source(variable)
    ds = prepare_splits(task, variable, source_df=source_df)
    hmax = max(HORIZONS[task])
    H = pd.Timedelta(hours=hmax)

    # L1
    tr, va, te = ds.train.index, ds.val.index, ds.test.index
    ok_order = tr.max() < va.min() and va.max() < te.min()
    ok_tr = tr.max() + H < va.min()          # target terjauh train jatuh sebelum t0 pertama val
    ok_va = va.max() + H < te.min()
    au.add("L1", f"Urutan dan embargo {tag}", ok_order and ok_tr and ok_va,
           f"train {tr.min():%Y-%m-%d %H}..{tr.max():%Y-%m-%d %H}, val {va.min():%Y-%m-%d %H}..{va.max():%Y-%m-%d %H}, "
           f"test {te.min():%Y-%m-%d %H}..{te.max():%Y-%m-%d %H}; target terjauh train {tr.max() + H:%Y-%m-%d %H}, "
           f"target terjauh val {va.max() + H:%Y-%m-%d %H}",
           n_train=len(tr), n_val=len(va), n_test=len(te))
    inter = len(tr.intersection(va)) + len(va.intersection(te)) + len(tr.intersection(te))
    au.add("L1", f"Tidak ada t0 ganda antar fold {tag}", inter == 0, f"{inter} t0 dipakai di lebih dari satu fold")

    # L2
    col = TARGETS[variable].column
    src = source_df[col].astype(float)
    src = src[~src.index.duplicated()].sort_index()
    worst, n_cmp = 0.0, 0
    for fold in (ds.train, ds.val, ds.test):
        for h in HORIZONS[task]:
            y = fold[target_col(variable, h)]
            ref = src.reindex(fold.index + pd.Timedelta(hours=h)).to_numpy()
            m = np.isfinite(y.to_numpy()) | np.isfinite(ref)
            d = np.abs(np.nan_to_num(y.to_numpy()[m], nan=1e9) - np.nan_to_num(ref[m], nan=1e9))
            if d.size:
                worst = max(worst, float(d.max()))
                n_cmp += int(d.size)
    au.add("L2", f"Target = nilai sumber di t0+h {tag}", worst <= 1e-9,
           f"{n_cmp:,} pasangan dibandingkan, selisih terbesar {worst:g}")

    # L3
    full = build_dataset(source_df, task, variable)
    fcols = ds.feature_cols
    bad = []
    for i, T in enumerate(_cuts(full.index, n_cuts, seed) + [ds.train.index.max(), ds.val.index.max()]):
        pert = build_dataset(_perturb_after(source_df, T, seed + i), task, variable)
        rows = full.index[full.index <= T][-500:]
        ok, mx = _same(full.loc[rows, fcols], pert.reindex(rows)[fcols])
        if not ok:
            bad.append(f"{T:%Y-%m-%d %H} (selisih {mx:g})")
    au.add("L3", f"Fitur hanya dari data <= t0 {tag}", not bad,
           "fitur 500 baris terakhir sebelum tiap titik potong identik" if not bad else "berubah pada " + ", ".join(bad),
           n_cuts=n_cuts + 2)
    return ds


# ------------------------------------------------------------------ L4-L5: model
def _load_bundle(name: str, path: Path):
    mod = importlib.import_module(f"ai_forecast.models.{name}")
    loader = getattr(mod, "load_bundle", None)
    if loader is None:
        import joblib
        loader = joblib.load
    return mod, loader(path)


def _parse_period(s: str):
    a, b = str(s).split("->")
    return pd.Timestamp(a.strip()), pd.Timestamp(b.split("(")[0].strip())


def audit_models(au: Audit, ds, source_df: pd.DataFrame, models=MODELS, art: Path = ART, seed: int = 0,
                 n_rows: int = 48) -> None:
    from ai_forecast.features.scaling import FeatureScaler
    from ai_forecast.features.targets import build_dataset

    tag = f"{ds.variable}/{ds.task}"
    for name in models:
        try:
            mod = importlib.import_module(f"ai_forecast.models.{name}")
        except Exception as e:  # noqa: BLE001
            au.add("L4", f"{name} {tag}", LEWAT, f"modul model tidak bisa diimpor: {type(e).__name__}: {e}")
            continue
        path = art / name / f"{ds.task}_{ds.variable}{getattr(mod, 'BUNDLE_EXT', '.joblib')}"
        if not path.exists():
            au.add("L4", f"{name} {tag}", LEWAT, f"bundle tidak ada ({path.name})")
            continue

        def _l4(name=name, path=path):
            mod, b = _load_bundle(name, path)
            msgs, ok = [], True
            if b.get("train_period"):
                a, z = _parse_period(b["train_period"])
                ok &= z <= ds.train.index.max() and a >= ds.train.index.min() - pd.Timedelta(hours=1)
                msgs.append(f"periode latih bundle {a:%Y-%m-%d}..{z:%Y-%m-%d %H}")
            if b.get("val_period"):
                a, z = _parse_period(b["val_period"])
                ok &= a > ds.train.index.max() and z < ds.test.index.min()
            if b.get("test_period"):
                a, _ = _parse_period(b["test_period"])
                ok &= a >= ds.test.index.min() - pd.Timedelta(hours=1)
            sc = b.get("scaler")
            if isinstance(sc, FeatureScaler):
                ref = FeatureScaler(b["feature_cols"]).fit(ds.train)
                same = np.allclose(sc.mean, ref.mean, equal_nan=True) and np.allclose(sc.std, ref.std, equal_nan=True)
                ok &= bool(same)
                msgs.append("scaler/imputer = hasil fit ulang dari train" if same else "scaler BEDA dari fit train")
            if b.get("feature_cols") != ds.feature_cols:
                ok = False
                msgs.append("kolom fitur bundle beda dari skema")
            return au.add("L4", f"Fit hanya dari train {name} {tag}", ok, "; ".join(msgs) or "tidak ada statistik tersimpan")
        au.run("L4", f"Fit hanya dari train {name} {tag}", _l4)

        def _l5(name=name, path=path):
            mod, b = _load_bundle(name, path)
            full = build_dataset(source_df, ds.task, ds.variable)
            T = ds.test.index[min(len(ds.test) // 2, len(ds.test) - 1)]
            pert = build_dataset(_perturb_after(source_df, T, seed + 7), ds.task, ds.variable)
            rows = ds.test.index[ds.test.index <= T][-n_rows:]

            def pred(data):
                if getattr(mod, "USES_HISTORY", False):
                    return mod.predict(b, data.loc[rows], history=data[data.index < rows.min()])
                return mod.predict(b, data.loc[rows])
            ok, mx = _same(pred(full), pred(pert), tol=1e-6)
            return au.add("L5", f"Ramalan tidak memakai masa depan {name} {tag}", ok,
                          f"{len(rows)} ramalan sebelum {T:%Y-%m-%d %H} identik" if ok else f"berubah (selisih {mx:g})")
        au.run("L5", f"Ramalan tidak memakai masa depan {name} {tag}", _l5)

        pf = art / "predictions" / f"predictions_{name}.csv.gz"

        def _l5b(name=name, pf=pf):
            p = pd.read_csv(pf, usecols=lambda c: c in ("t0", "task", "variable"))
            p = p[(p.get("task", ds.task) == ds.task) & (p.get("variable", ds.variable) == ds.variable)]
            t0 = pd.to_datetime(p["t0"]).dt.tz_localize(None) if len(p) else pd.Series([], dtype="datetime64[ns]")
            outside = int((t0 <= ds.val.index.max()).sum())
            return au.add("L5", f"Berkas prediksi hanya fold uji {name} {tag}", outside == 0,
                          f"{len(t0):,} baris, {outside} baris t0 di periode latih/validasi")
        if pf.exists():
            au.run("L5", f"Berkas prediksi hanya fold uji {name} {tag}", _l5b)


# ------------------------------------------------------------------ L6: fine-tuning AWS
def audit_finetune(au: Audit, aws_csv, nasa_csv=None, ft_dir: Path = ART / "finetune_aws") -> None:
    from ai_forecast.finetune import aws_finetune as af
    from ai_forecast.features.targets import build_dataset

    src, info = af.load_aws_source(aws_csv, nasa_csv)
    for task in TASKS:
        data = build_dataset(src, task, "temp")
        folds = af.finetune_folds(data, task)
        H = pd.Timedelta(hours=folds["hmax"])
        parts = [(k, folds[k]) for k in ("train", "val", "select", "test")]
        ok, msg = True, []
        for (k1, a), (k2, b) in zip(parts, parts[1:]):
            if len(a) and len(b):
                good = a.index.max() + H < b.index.min()
                ok &= good
                msg.append(f"{k1} s.d. {a.index.max():%Y-%m-%d %H} -> {k2} mulai {b.index.min():%Y-%m-%d %H}"
                           + ("" if good else " (TUMPANG TINDIH)"))
        ok &= folds["test"].index.min().year == af.TEST_YEAR and folds["train"].index.max().year == af.FT_YEAR
        au.add("L6", f"Fold fine-tuning AWS {task}", ok, "; ".join(msg),
               **{k: int(len(v)) for k, v in parts})
    # offset tekanan hanya dari tahun fine-tuning
    if nasa_csv:
        aws_only, _ = af.load_aws_source(aws_csv, None)
        n = pd.read_csv(nasa_csv, usecols=["YEAR", "MO", "DY", "HR", "PS"])
        n.index = pd.to_datetime(dict(year=n.YEAR, month=n.MO, day=n.DY, hour=n.HR))
        j = pd.concat([aws_only["PS"], n["PS"]], axis=1, keys=["aws", "nasa"]).dropna()
        ref = float((j[j.index.year == af.FT_YEAR]["nasa"] - j[j.index.year == af.FT_YEAR]["aws"]).median())
        au.add("L6", "Offset tekanan NASA-AWS hanya dari 2025", abs(ref - info["ps_offset_kpa"]) < 1e-9,
               f"offset dipakai {info['ps_offset_kpa']:.3f} kPa, hitung ulang 2025 {ref:.3f} kPa")
    res_json = ft_dir / "finetune_results.json"
    if res_json.exists():
        r = json.loads(res_json.read_text(encoding="utf-8"))
        ok = r.get("fine_tune_year") == af.FT_YEAR and r.get("test_year") == af.TEST_YEAR
        miss = [f"{m}/{t}" for m, ts in r.get("models", {}).items() for t, x in ts.items()
                if isinstance(x, dict) and "raw" in x and "hybrid_choice" not in x]
        au.add("L6", "Hasil fine-tuning tersimpan dengan tahun yang benar", ok and not miss,
               f"tahun fine-tuning {r.get('fine_tune_year')}, uji {r.get('test_year')}"
               + (f"; tanpa hybrid_choice: {', '.join(miss)}" if miss else ""))
        emb = r.get("fold_embargo_h")
        au.add("L6", "Hasil fine-tuning dibuat dengan embargo antar fold", LULUS if emb else GAGAL,
               f"embargo = {emb} (nowcast 6 jam, day-ahead 24 jam)" if emb else "hasil lama tanpa embargo antar fold, jalankan ulang aws_finetune")
    else:
        au.add("L6", "Hasil fine-tuning tersimpan", LEWAT, "finetune_results.json tidak ada")


# ------------------------------------------------------------------ L7: replay L0
def audit_l0(au: Audit, results_dir: Path = ROOT / "results", aws_csv=None, nasa_csv=None,
             ft_model: str = "model5_mlp", seed: int = 0) -> None:
    runs = sorted(p for pat in ("*/l0_replay.csv", "*/l0_live.csv") for p in Path(results_dir).glob(pat))
    if not runs:
        au.add("L7", "Replay L0", LEWAT, f"tidak ada {results_dir}/*/l0_replay.csv atau l0_live.csv")
    for p in runs:
        df = pd.read_csv(p, parse_dates=["t", "last_obs_time"])
        late = df["last_obs_time"].notna() & (df["last_obs_time"] > df["t"])
        au.add("L7", f"Pembacaan logger <= t ({p.parent.name}/{p.stem})", int(late.sum()) == 0,
               f"{len(df)} baris, {int(late.sum())} baris memakai pembacaan sesudah t")
    if aws_csv:
        def _l7():
            from ai_forecast.finetune.aws_forecaster import AWSFineTunedForecaster
            src = pd.read_csv(aws_csv)
            t_all = pd.to_datetime(dict(year=src.YEAR, month=src.MO, day=src.DY, hour=src.HR))
            T = t_all[(t_all.dt.year == 2026)].iloc[len(t_all[t_all.dt.year == 2026]) // 2]
            tmp = Path(results_dir) / "_audit_aws_perturbed.csv"
            pert = src.copy()
            m = (t_all > T).to_numpy()
            rng = np.random.default_rng(seed)
            for c in ("T2M", "RH2M", "WS10M", "ALLSKY_SFC_SW_DWN", "PS", "T2MDEW", "PRECTOTCORR"):
                if c in pert:
                    v = pert.loc[m, c].to_numpy(float, copy=True); rng.shuffle(v); pert.loc[m, c] = v + 3.0
            tmp.parent.mkdir(parents=True, exist_ok=True)
            pert.to_csv(tmp, index=False)
            try:
                f1 = AWSFineTunedForecaster(aws_csv, nasa_csv, model_name=ft_model)
                f2 = AWSFineTunedForecaster(tmp, nasa_csv, model_name=ft_model)
                ok, mx = _same(f1.forecast_from(T).to_frame(), f2.forecast_from(T).to_frame(), tol=1e-6)
            finally:
                tmp.unlink(missing_ok=True)
            return au.add("L7", f"Ramalan AWS di t0 tidak memakai data sesudah t0 ({ft_model})", ok,
                          f"t0 {T:%Y-%m-%d %H}, ramalan 24 jam identik" if ok else f"berubah (selisih {mx:g})")
        au.run("L7", f"Ramalan AWS di t0 tidak memakai data sesudah t0 ({ft_model})", _l7)


# ------------------------------------------------------------------ L8: kalibrasi otomatis
def audit_calibration(au: Audit, logger_file, weather_csv, seed: int = 0) -> None:
    def _l8():
        from control import auto_calibration as ac
        from precooling.krke_params import KRKE_BUILDING
        from shadow import indoor_logger as il
        from ai_forecast.mpc_adapter import _load_nasa
        temp = il.read_logger(logger_file)["temp_c"]
        w = _load_nasa(str(weather_csv))
        days = pd.DatetimeIndex(sorted(set(temp.index.normalize())))
        D = days[len(days) // 2]
        r1 = ac.calibrate(temp, w, D, dict(KRKE_BUILDING), max_rmse_k=99.0, min_gain_k=-99.0)
        t2 = temp.copy()
        m = t2.index >= D
        rng = np.random.default_rng(seed)
        v = t2[m].to_numpy(float, copy=True); rng.shuffle(v); t2[m] = v + 2.0
        w2 = _perturb_after(w, D - pd.Timedelta(hours=1), seed)
        r2 = ac.calibrate(t2, w2, D, dict(KRKE_BUILDING), max_rmse_k=99.0, min_gain_k=-99.0)
        a, b = r1.params_new, r2.params_new
        ok, mx = _same(pd.DataFrame([a]).select_dtypes("number"), pd.DataFrame([b]).select_dtypes("number"), tol=1e-9)
        return au.add("L8", "Kalibrasi hari D hanya dari data sebelum D", ok,
                      f"hari {D:%Y-%m-%d}: parameter identik" if ok else f"parameter berubah (selisih {mx:g})")
    au.run("L8", "Kalibrasi hari D hanya dari data sebelum D", _l8)


# ------------------------------------------------------------------ L9: L0/L1 live dengan NASA
def _nasa_times(raw: pd.DataFrame) -> pd.Series:
    return pd.to_datetime(dict(year=raw["YEAR"], month=raw["MO"], day=raw["DY"], hour=raw["HR"]))


def audit_l0_live(au: Audit, nasa_live_csv, results_dir: Path = ROOT / "results", run: str = "l0_live_krke",
                  ft_model: str = "model5_mlp", logger_file=None, weather_delay_h: float = 1.0,
                  n_t0: int = 3, seed: int = 0) -> None:
    """Jalur L0 live: model NASA + berkas NASA khusus L0 + logger. Semua uji memakai berkas nyata."""
    import joblib

    from ai_forecast.nasa_forecaster import ARTIFACTS, NASAForecaster

    nasa_live_csv = Path(nasa_live_csv)
    bundle_path = ARTIFACTS / ft_model / "dayahead_temp.joblib"
    meta = {}

    def _periods():
        b = joblib.load(bundle_path)
        meta["train_src"] = str(b.get("source") or "")
        ends = [pd.Timestamp(str(b.get(k, "")).split("->")[-1].split("(")[0].strip())
                for k in ("train_period", "val_period", "test_period") if b.get(k)]
        meta["model_end"] = max(ends)
        meta["train_period"] = b.get("train_period")
        return au.add("L9", f"Periode data model {ft_model} terbaca", bool(ends),
                      f"latih {b.get('train_period')}; validasi {b.get('val_period')}; uji {b.get('test_period')}")
    au.run("L9", f"Periode data model {ft_model} terbaca", _periods)
    if "model_end" not in meta:
        return

    def _file():
        raw = pd.read_csv(nasa_live_csv, usecols=["YEAR", "MO", "DY", "HR"])
        t = _nasa_times(raw)
        meta["live_raw_min"] = t.min()
        train_name = Path(meta["train_src"].replace("\\", "/")).name
        same_file = nasa_live_csv.name == train_name
        overlap = int((t <= meta["model_end"]).sum())
        ok = (not same_file) and overlap == 0
        return au.add("L9", "Berkas NASA L0 terpisah dari data latih, validasi, dan uji model", ok,
                      f"{nasa_live_csv.name} ({t.min():%Y-%m-%d} s.d. {t.max():%Y-%m-%d %H}); data model {train_name} "
                      f"s.d. {meta['model_end']:%Y-%m-%d}; {overlap} jam tumpang tindih")
    au.run("L9", "Berkas NASA L0 terpisah dari data latih, validasi, dan uji model", _file)

    p = Path(results_dir) / run / "l0_live.csv"
    if not p.exists():
        au.add("L9", f"Run {run}", LEWAT, f"{p} tidak ada")
        return
    df = pd.read_csv(p, parse_dates=["t", "last_obs_time"])
    rec_t = df.loc[df["setpoint_rekomendasi"].notna(), "t"]
    au.add("L9", f"Periode rekomendasi {run} sesudah semua data model", bool(len(rec_t)) and rec_t.min() > meta["model_end"],
           f"rekomendasi {rec_t.min():%Y-%m-%d} s.d. {rec_t.max():%Y-%m-%d}; data model berakhir {meta['model_end']:%Y-%m-%d}")
    note = df["catatan"].astype(str)
    used_nasa = note.str.contains("NASA").sum()
    au.add("L9", f"Peramal suhu luar yang dipakai {run}", LULUS if used_nasa else LEWAT,
           f"{used_nasa} dari {len(df)} langkah memakai model NASA" + ("" if used_nasa else " (run lama: persistensi 24 jam, data <= t0)"))
    summ = Path(results_dir) / run / "summary_live.json"
    if summ.exists():
        delay = json.loads(summ.read_text(encoding="utf-8")).get("weather_delay_h", 0.0)
        au.add("L9", f"Jeda ketersediaan cuaca NASA pada {run}", LULUS if float(delay or 0) >= 1.0 else GAGAL,
               f"weather_delay_h = {delay} (minimal 1 jam karena nilai NASA per jam adalah rata-rata jam itu)")

    rng = np.random.default_rng(seed)
    picks = sorted(rng.choice(rec_t.to_numpy(), size=min(n_t0, len(rec_t)), replace=False)) if len(rec_t) else []

    def _fc():
        raw = pd.read_csv(nasa_live_csv)
        t_all = _nasa_times(raw)
        f1 = NASAForecaster(nasa_live_csv, model_name=ft_model)
        worst, msgs = 0.0, []
        for T in picks:
            T = pd.Timestamp(T)
            avail = (T - pd.Timedelta(hours=weather_delay_h)).floor("h")
            pert = raw.copy()
            m = (t_all > avail).to_numpy()
            num = [c for c in pert.columns if c not in ("YEAR", "MO", "DY", "HR") and pd.api.types.is_numeric_dtype(pert[c])]
            for c in num:
                v = pert.loc[m, c].to_numpy(float, copy=True); rng.shuffle(v); pert.loc[m, c] = v + 5.0
            tmp = Path(results_dir) / "_audit_nasa_live_perturbed.csv"
            pert.to_csv(tmp, index=False)
            try:
                f2 = NASAForecaster(tmp, model_name=ft_model)
                ok, mx = _same(f1.forecast_from(avail).to_frame(), f2.forecast_from(avail).to_frame(), tol=1e-6)
            finally:
                tmp.unlink(missing_ok=True)
            worst = max(worst, mx)
            msgs.append(f"{T:%d %b %H:%M}")
        return au.add("L9", "Ramalan model NASA tidak memakai data sesudah t0 - jeda", worst <= 1e-6,
                      f"{len(picks)} titik ({', '.join(msgs)}), data sesudah batas diacak +5: ramalan identik"
                      if worst <= 1e-6 else f"ramalan berubah (selisih {worst:g})")
    au.run("L9", "Ramalan model NASA tidak memakai data sesudah t0 - jeda", _fc)

    if logger_file:
        def _e2e():
            import tempfile

            import precooling.config_service as cs
            from ai_forecast.mpc_adapter import _load_nasa, isolated_precooling_config
            from precooling.krke_params import apply_krke
            from precooling.service import PrecoolingEngineService
            from shadow import indoor_logger as il
            from shadow import l0_dataset as l0
            from shadow.l0_dataset import observations_until

            indoor = il.read_logger(logger_file)
            w = _load_nasa(str(nasa_live_csv))
            fc = NASAForecaster(nasa_live_csv, model_name=ft_model)
            worst, n = 0.0, 0
            with tempfile.TemporaryDirectory() as tmp, isolated_precooling_config(tmp):
                apply_krke(cs._CONFIG_SERVICE, "floor2_a", weather_source="nasa")
                svc = PrecoolingEngineService(output_dir=str(Path(tmp) / "engine"))
                for T in picks:
                    T = pd.Timestamp(T)
                    avail = T - pd.Timedelta(hours=weather_delay_h)
                    r1 = l0.make_mpc_recommender(w, service=svc, temp_forecaster=fc, weather_delay_h=weather_delay_h)(
                        T, observations_until(indoor, T))
                    w2 = _perturb_after(w, avail, seed)
                    ind2 = indoor.copy()
                    mm = ind2.index > T
                    for c in ind2.select_dtypes("number").columns:
                        ind2.loc[mm, c] = ind2.loc[mm, c] + 5.0
                    r2 = l0.make_mpc_recommender(w2, service=svc, temp_forecaster=fc, weather_delay_h=weather_delay_h)(
                        T, observations_until(ind2, T))
                    keys = ("setpoint_rekomendasi", "prediksi_energi_kwh", "prediksi_suhu_ruang_c")
                    a = pd.DataFrame([{k: r1[k] for k in keys}]); b = pd.DataFrame([{k: r2[k] for k in keys}])
                    ok, mx = _same(a, b, tol=1e-6)
                    worst, n = max(worst, mx), n + 1
            return au.add("L9", "Rekomendasi setpoint di t0 tidak memakai logger sesudah t0 dan cuaca sesudah t0 - jeda",
                          worst <= 1e-6, f"{n} titik, cuaca dan logger masa depan diacak: setpoint, energi, dan suhu prediksi identik"
                          if worst <= 1e-6 else f"hasil berubah (selisih {worst:g})")
        au.run("L9", "Rekomendasi setpoint di t0 tidak memakai logger sesudah t0 dan cuaca sesudah t0 - jeda", _e2e)

        def _room():
            from ai_forecast.mpc_adapter import _load_nasa
            from shadow import indoor_logger as il
            from shadow.room_forecast import RoomCO2Forecaster, RoomRHForecaster, RoomTempForecaster

            ind = il.read_logger(logger_file)
            w = _load_nasa(str(nasa_live_csv))
            kw = {"weather_delay_h": weather_delay_h}

            def make(i, ww):
                out = {"suhu": RoomTempForecaster(i["temp_c"], ww["outdoor_temp_c"], **kw)}
                if "rh_pct" in i:
                    out["RH"] = RoomRHForecaster(i["rh_pct"], ww["outdoor_temp_c"], ww["outdoor_rh_pct"], **kw)
                if "co2_ppm" in i:
                    out["CO2"] = RoomCO2Forecaster(i["co2_ppm"], **kw)
                return out
            worst, n, names = 0.0, 0, []
            for T in picks:
                T = pd.Timestamp(T)
                ind2 = ind.copy()
                m = ind2.index > T
                for c in ind2.select_dtypes("number").columns:
                    v = ind2.loc[m, c].to_numpy(float, copy=True); rng.shuffle(v)
                    ind2.loc[m, c] = v + 5.0
                w2 = _perturb_after(w, T - pd.Timedelta(hours=weather_delay_h), seed)
                f1, f2 = make(ind, w), make(ind2, w2)
                names = list(f1)
                for k in f1:
                    a, b = f1[k].predict(T), f2[k].predict(T)
                    d = abs(a - b) if np.isfinite(a) and np.isfinite(b) else (0.0 if np.isnan(a) and np.isnan(b) else np.inf)
                    worst, n = max(worst, d), n + 1
            label = ", ".join(names)
            return au.add("L9", "Prediksi kondisi nyata (suhu, RH, CO2) tidak memakai data sesudah t0", worst <= 1e-9,
                          f"{n} prediksi ({label}) pada {len(picks)} titik, logger dan cuaca masa depan diacak: identik"
                          if worst <= 1e-9 else f"prediksi berubah (selisih {worst:g})")
        au.run("L9", "Prediksi kondisi nyata (suhu, RH, CO2) tidak memakai data sesudah t0", _room)

    def _ob():
        from shadow import l0_dataset as l0
        seen = []

        def fake(t0, obs):
            seen.append(sorted(obs.columns))
            return {"setpoint_rekomendasi": 25.0 + float(obs["temp_c"].iloc[-1]) / 100.0, "prediksi_energi_kwh": 1.0,
                    "prediksi_suhu_ruang_c": float(obs["temp_c"].iloc[-1]), "catatan": "uji"}
        idx = pd.date_range("2026-11-10 00:00", "2026-11-10 12:00", freq="1min")
        ind = pd.DataFrame({"temp_c": 26 + np.sin(np.arange(len(idx)) / 50), "rh_pct": 60.0, "co2_ppm": 500.0}, index=idx)
        times = list(pd.date_range("2026-11-10 06:00", "2026-11-10 11:00", freq="1h"))
        import tempfile

        from shadow.ac_event_log import read_events
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "ob.csv"
            pd.DataFrame({"tanggal": ["2026-11-10"], "jam": ["06:05"], "zona": ["floor2_a"], "aksi": ["nyala"],
                          "setpoint_c": [20.0], "mode": ["cool"]}).to_csv(f, index=False)
            ev = read_events(f)
        a = l0.build_l0_dataset(times, ind, fake, zone="floor2_a", mode="live")
        try:
            b = l0.build_l0_dataset(times, ind, fake, events=ev, zone="floor2_a", mode="live")
        except Exception as e:  # format kejadian berbeda: cukup bandingkan tanpa kejadian
            return au.add("L9", "Formulir OB tidak menjadi masukan rekomendasi", LEWAT, f"tidak bisa diuji: {type(e).__name__}")
        ok = a["setpoint_rekomendasi"].equals(b["setpoint_rekomendasi"]) and \
            not any("setpoint" in c for cols in seen for c in cols)
        return au.add("L9", "Formulir OB tidak menjadi masukan rekomendasi", ok,
                      "setpoint OB hanya disimpan di kolom setpoint_aktual sebagai pembanding" if ok
                      else "rekomendasi berubah saat formulir OB diberikan")
    au.run("L9", "Formulir OB tidak menjadi masukan rekomendasi", _ob)


# ------------------------------------------------------------------ laporan
def to_markdown(au: Audit) -> str:
    n = {s: sum(c.status == s for c in au.checks) for s in (LULUS, GAGAL, LEWAT)}
    lines = [f"# Audit kebocoran data -- {datetime.now():%Y-%m-%d %H:%M}", "",
             f"Hasil: **{n[LULUS]} lulus, {n[GAGAL]} gagal, {n[LEWAT]} dilewati** (berkas tidak ada).", "",
             "| Lapisan | Pemeriksaan | Status | Rincian |", "|---|---|---|---|"]
    for c in au.checks:
        lines.append(f"| {c.layer} | {c.name} | {c.status} | {c.detail.replace('|', '/')} |")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--aws", help="CSV AWS format NASA (weather.aws_hourly_export)")
    ap.add_argument("--nasa", help="CSV NASA 2025-2026 (penyelarasan tekanan)")
    ap.add_argument("--logger", help="berkas logger CHA01001 untuk L8")
    ap.add_argument("--weather-l8", help="CSV cuaca untuk L8 (bawaan = --nasa)")
    ap.add_argument("--nasa-live", help="CSV NASA khusus L0 live (dataset/nasa_l0_live/...) untuk L9")
    ap.add_argument("--logger-live", help="berkas logger yang dipakai L0 live, untuk uji ujung-ke-ujung L9")
    ap.add_argument("--results", default=str(ROOT / "results"), help="folder results/ berisi run L0")
    ap.add_argument("--only-l0-live", action="store_true", help="hanya jalankan L7 dan L9 (cepat)")
    ap.add_argument("--variables", default="temp,load")
    ap.add_argument("--skip-models", action="store_true", help="lewati L4-L5 (lebih cepat)")
    ap.add_argument("--out", default=str(ART / "audit"))
    a = ap.parse_args(argv)

    au = Audit()
    for var in ([] if a.only_l0_live else a.variables.split(",")):
        for task in TASKS:
            holder = {}

            def _ds(var=var, task=task, holder=holder):
                from ai_forecast.features.datasets import load_source
                src, _ = load_source(var)
                holder["src"] = src
                holder["ds"] = audit_dataset(au, task, var, source_df=src)
            au.run("L1-L3", f"Dataset {var}/{task}", _ds)
            if not a.skip_models and "ds" in holder:
                audit_models(au, holder["ds"], holder["src"])
    if a.aws and not a.only_l0_live:
        au.run("L6", "Fine-tuning AWS", lambda: audit_finetune(au, a.aws, a.nasa))
    au.run("L7", "Replay L0", lambda: audit_l0(au, Path(a.results), aws_csv=None if a.only_l0_live else a.aws, nasa_csv=a.nasa))
    if a.nasa_live:
        audit_l0_live(au, a.nasa_live, Path(a.results), logger_file=a.logger_live)
    if a.logger and (a.weather_l8 or a.nasa) and not a.only_l0_live:
        audit_calibration(au, a.logger, a.weather_l8 or a.nasa)

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "leakage_audit.md").write_text(to_markdown(au), encoding="utf-8")
    (out / "leakage_audit.json").write_text(json.dumps([asdict(c) for c in au.checks], indent=2, default=str),
                                            encoding="utf-8")
    print(to_markdown(au))
    print(f"Disimpan di {out}")
    return 1 if au.failed else 0


if __name__ == "__main__":
    sys.exit(main())
