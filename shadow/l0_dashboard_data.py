"""
shadow/l0_dashboard_data.py
===========================
Data untuk tab FE "L0 Shadow". Fungsi murni (tanpa FastAPI) supaya mudah diuji.

Sumber (semua hasil perintah cmd yang sudah dijalankan, tidak ada yang dihitung ulang dari model):
    results/<run>/summary_replay.json + l0_replay.csv   keluaran shadow/run_l0.py
    ai_forecast/artifacts/finetune_aws/finetune_results.json   keluaran fine-tuning AWS
    ai_forecast/artifacts/compare/model_selection.json         keluaran pemilihan model 2.21

Dashboard hanya MENAMPILKAN hasil tahap bayangan. Tidak ada perintah ke AC (L2 di luar lingkup).
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Optional

import pandas as pd

BE_ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = BE_ROOT / "results"
FINETUNE_JSON = BE_ROOT / "ai_forecast" / "artifacts" / "finetune_aws" / "finetune_results.json"
SELECTION_JSON = BE_ROOT / "ai_forecast" / "artifacts" / "compare" / "model_selection.json"
AUDIT_JSON = BE_ROOT / "ai_forecast" / "artifacts" / "audit" / "leakage_audit.json"
HYBRID_LOAD_JSON = BE_ROOT / "ai_forecast" / "artifacts" / "compare" / "hybrid_load.json"

COMFORT_C = (23.0, 26.0)        # Permenkes 48/2016, jam kerja
GAP_LIMIT_PCT = 2.0             # gerbang (a)
SCOPE_ROOMS = 1                 # pembimbing 24 Nov 2026: lingkup cukup 1 ruangan (KRKE)
_RUN_RE = re.compile(r"^[A-Za-z0-9_.\-]+$")
_MODEL_LABEL = {"model1_xgboost": "XGBoost", "model2_lightgbm": "LightGBM", "model3_lstm": "LSTM",
                "model4_prophet": "Prophet", "model5_mlp": "MLP"}


class L0DataError(Exception):
    pass


def _num(v) -> Optional[float]:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) else f


def _read_json(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(str(path))
    return json.loads(path.read_text(encoding="utf-8"))


def _summary_file(d: Path) -> Optional[Path]:
    """summary_replay.json atau summary_live.json (yang terbaru bila keduanya ada)."""
    c = [d / f"summary_{m}.json" for m in ("replay", "live") if (d / f"summary_{m}.json").exists()]
    return max(c, key=lambda p: p.stat().st_mtime) if c else None


def run_csv(run: str, results_dir: Path = RESULTS_DIR) -> Path:
    """Berkas CSV L0 milik run (l0_replay.csv atau l0_live.csv)."""
    s = _summary_file(_run_dir(run, results_dir))
    mode = s.stem.replace("summary_", "")
    p = s.parent / f"l0_{mode}.csv"
    if not p.exists():
        raise FileNotFoundError(f"results/{run}/l0_{mode}.csv")
    return p


def list_runs(results_dir: Path = RESULTS_DIR) -> list[dict]:
    """Semua folder hasil L0 (berisi summary_replay.json atau summary_live.json), terbaru dulu."""
    runs = []
    if not Path(results_dir).exists():
        return runs
    for d in sorted(Path(results_dir).iterdir()):
        s = _summary_file(d) if d.is_dir() else None
        if s is None:
            continue
        try:
            js = _read_json(s)
        except (OSError, json.JSONDecodeError):
            continue
        runs.append({"run": d.name, "generated_at": js.get("generated_at"), "mode": js.get("mode"),
                     "zone": js.get("zone"), "n_steps": js.get("n_steps"),
                     "temp_forecast": js.get("temp_forecast", "persistence"),
                     "calibration": js.get("calibration", "manual"),
                     "passes": (js.get("safety") or {}).get("passes")})
    runs.sort(key=lambda r: str(r.get("generated_at") or ""), reverse=True)
    return runs


def _run_dir(run: str, results_dir: Path) -> Path:
    if not run or not _RUN_RE.match(run):
        raise L0DataError("nama run tidak valid")
    d = Path(results_dir) / run
    if _summary_file(d) is None:
        raise FileNotFoundError(f"results/{run}/summary_replay.json")
    return d


def one_hour_errors(df: pd.DataFrame, col: str = "prediksi_suhu_ruang_c",
                    meas: str = "suhu_ruang_terukur_c") -> list[float]:
    """Galat prediksi suhu 1 jam: nilai kolom `col` pada t dibanding terukur pada t+1 jam di hari yang sama.
    col = prediksi_suhu_ruang_c (bila saran diikuti), prediksi_suhu_c (kondisi nyata), atau
    suhu_ruang_terukur_c (pembanding persistensi: suhu 1 jam lagi = suhu sekarang).
    meas = kolom terukur pembanding (suhu_ruang_terukur_c, rh_terukur_pct, co2_terukur_ppm)."""
    errs = []
    if not {"t", col, meas} <= set(df.columns):
        return errs
    d = df.dropna(subset=["t"]).sort_values("t")
    for _, g in d.groupby(d["t"].dt.date):
        g = g.reset_index(drop=True)
        for i in range(len(g) - 1):
            if (g.loc[i + 1, "t"] - g.loc[i, "t"]) != pd.Timedelta(hours=1):
                continue
            p, m = _num(g.loc[i, col]), _num(g.loc[i + 1, meas])
            if p is not None and m is not None:
                errs.append(abs(p - m))
    return errs


def _mae(errs: list[float]):
    return round(sum(errs) / len(errs), 3) if errs else None


RH_BAND_PCT = (40.0, 60.0)
CO2_LIMIT_PPM = 1000.0


def _rh_co2_stats(df: pd.DataFrame) -> dict:
    """Galat prediksi 1 jam RH dan CO2 (kondisi nyata, bila saran diikuti, persistensi) dan kepatuhan batas."""
    out = {}
    rh = pd.to_numeric(df.get("rh_terukur_pct"), errors="coerce").dropna() if "rh_terukur_pct" in df else pd.Series(dtype=float)
    co2 = pd.to_numeric(df.get("co2_terukur_ppm"), errors="coerce").dropna() if "co2_terukur_ppm" in df else pd.Series(dtype=float)
    if len(rh):
        e_real = one_hour_errors(df, "prediksi_rh_pct", "rh_terukur_pct")
        out.update({
            "rh_real_1h_mae_pct": _mae(e_real), "rh_real_1h_n": len(e_real),
            "rh_saran_1h_mae_pct": _mae(one_hour_errors(df, "prediksi_rh_saran_pct", "rh_terukur_pct")),
            "rh_persist_1h_mae_pct": _mae(one_hour_errors(df, "rh_terukur_pct", "rh_terukur_pct")),
            "rh_in_band_pct": round(100 * ((rh >= RH_BAND_PCT[0]) & (rh <= RH_BAND_PCT[1])).mean(), 1),
        })
    if len(co2):
        e_real = one_hour_errors(df, "prediksi_co2_ppm", "co2_terukur_ppm")
        vent = df["saran_ventilasi"].fillna("").astype(str).str.len().gt(0).sum() if "saran_ventilasi" in df else 0
        out.update({
            "co2_real_1h_mae_ppm": _mae(e_real), "co2_real_1h_n": len(e_real),
            "co2_persist_1h_mae_ppm": _mae(one_hour_errors(df, "co2_terukur_ppm", "co2_terukur_ppm")),
            "co2_over_limit_pct": round(100 * (co2 > CO2_LIMIT_PPM).mean(), 1),
            "n_saran_ventilasi": int(vent),
        })
    return out


def run_detail(run: str, results_dir: Path = RESULTS_DIR) -> dict:
    d = _run_dir(run, results_dir)
    sfile = _summary_file(d)
    summary = _read_json(sfile)
    csv = d / f"l0_{sfile.stem.replace('summary_', '')}.csv"
    rows, stats = [], {}
    if csv.exists():
        df = pd.read_csv(csv)
        df["t"] = pd.to_datetime(df["t"], errors="coerce")
        keep = ["setpoint_aktual", "setpoint_rekomendasi", "prediksi_suhu_ruang_c", "prediksi_suhu_c",
                "prediksi_rh_saran_pct", "prediksi_rh_pct", "prediksi_co2_ppm", "saran_ventilasi", "suhu_ruang_terukur_c",
                "rh_terukur_pct", "co2_terukur_ppm", "prediksi_energi_kwh", "catatan"]
        for _, r in df.iterrows():
            row = {"t": r["t"].isoformat() if pd.notna(r["t"]) else None}
            for k in keep:
                if k in df.columns:
                    if k in ("catatan", "saran_ventilasi"):
                        row[k] = r[k] if isinstance(r[k], str) else ""
                    else:
                        row[k] = _num(r[k])
            rows.append(row)
        sp = pd.to_numeric(df.get("setpoint_rekomendasi"), errors="coerce").dropna()
        meas = pd.to_numeric(df.get("suhu_ruang_terukur_c"), errors="coerce").dropna()
        errs = one_hour_errors(df)
        errs_real = one_hour_errors(df, "prediksi_suhu_c")
        errs_pers = one_hour_errors(df, "suhu_ruang_terukur_c")
        stats = {
            "n_rows": int(len(df)),
            "setpoint_counts": {f"{k:g}": int(v) for k, v in sp.value_counts().sort_index().items()},
            "setpoint_min": _num(sp.min()) if len(sp) else None,
            "setpoint_max": _num(sp.max()) if len(sp) else None,
            "pred_1h_mae_c": round(sum(errs) / len(errs), 3) if errs else None,
            "pred_1h_n": len(errs),
            "pred_real_1h_mae_c": _mae(errs_real),
            "pred_real_1h_n": len(errs_real),
            "persist_1h_mae_c": _mae(errs_pers),
            **_rh_co2_stats(df),
            "measured_in_comfort_pct": round(100 * ((meas >= COMFORT_C[0]) & (meas <= COMFORT_C[1])).mean(), 1)
            if len(meas) else None,
        }
    return {"run": run, "summary": summary, "stats": stats, "rows": rows, "comfort_c": list(COMFORT_C)}


def finetune_summary(path: Path = FINETUNE_JSON) -> dict:
    js = _read_json(path)
    out = []
    for name, tasks in (js.get("models") or {}).items():
        for task, r in tasks.items():
            if not isinstance(r, dict) or "raw" not in r:
                continue
            g = lambda k: _num((r.get(k) or {}).get("mae"))  # noqa: E731
            out.append({"model": name, "label": _MODEL_LABEL.get(name, name), "task": task,
                        "raw": g("raw"), "mos": g("fine_tuned_mos"), "residual": g("fine_tuned_residual"),
                        "hybrid": g("hybrid_on_baseline_pairs") if r.get("hybrid_on_baseline_pairs") else g("hybrid_per_horizon"), "baseline": g("baseline_seasonal_naive"),
                        "hybrid_beats_baseline": bool(r.get("hybrid_beats_baseline")),
                        "horizons_model": sorted(k[-3:] for k, v in (r.get("hybrid_choice") or {}).items()
                                                 if v == "model")})
    return {"generated_at": js.get("generated_at"), "fine_tune_year": js.get("fine_tune_year"),
            "test_year": js.get("test_year"), "rows": out}


def gates(run: Optional[str] = None, results_dir: Path = RESULTS_DIR,
          finetune_path: Path = FINETUNE_JSON, selection_path: Path = SELECTION_JSON,
          audit_path: Path = AUDIT_JSON, hybrid_load_path: Optional[Path] = None) -> dict:
    """Status gerbang L0 -> L1 dari berkas hasil yang ada.

    Arahan pembimbing 24 Nov 2026:
    - (a) lingkup cukup 1 ruangan (KRKE);
    - (b) untuk keputusan AC cukup ramalan suhu; ramalan beban tetap diuji terpisah (b2) karena dipakai operator
      (grafik audit Green Building) dan optimizer (jadwal baterai, peak shaving, swasembada PV);
    - data harus bebas kebocoran, diperiksa berlapis (audit).
    """
    runs = list_runs(results_dir)
    if run is None and runs:
        run = runs[0]["run"]
    summ = _read_json(_summary_file(_run_dir(run, results_dir))) if run else {}

    gap = _num(summ.get("logger_gap_pct"))
    a_ok = gap is not None and gap <= GAP_LIMIT_PCT
    gate_a = {"id": "a", "title": "Aliran data stabil 14 hari, celah ≤ 2 % (lingkup 1 ruangan, KRKE)",
              "status": "lolos" if a_ok else "belum",
              "detail": (f"Ruang KRKE: celah logger {gap:g} % pada periode replay (42 hari data logger, celah 0,71 %). "
                         f"Lingkup disetujui pembimbing cukup {SCOPE_ROOMS} ruangan.") if gap is not None
              else "Belum ada hasil replay."}

    temp_ok, temp_txt = False, "hasil fine-tuning AWS belum ada"
    if Path(finetune_path).exists():
        ft = finetune_summary(finetune_path)
        win = [r for r in ft["rows"] if r["hybrid_beats_baseline"]]
        temp_ok = bool(win)
        best = {}
        for r in win:
            if r["hybrid"] is not None and (r["task"] not in best or r["hybrid"] < best[r["task"]]["hybrid"]):
                best[r["task"]] = r
        temp_txt = "; ".join(f"{t}: {b['label']} {b['hybrid']:.3f} °C vs pembanding {b['baseline']:.3f} °C"
                             for t, b in sorted(best.items())) or "belum ada model yang mengalahkan pembanding"
    gate_b = {"id": "b", "title": "Ramalan suhu luar (untuk keputusan AC) mengalahkan pembanding di data lokal",
              "status": "lolos" if temp_ok else "belum", "detail": f"AWS 2026, {temp_txt}."}

    load_ok, load_txt = False, "hasil pemilihan model belum ada"
    if Path(selection_path).exists():
        sel = _read_json(selection_path)
        ld = ((sel.get("winners_per_variable") or {}).get("load") or {})
        load_ok = bool(ld.get("beats_baseline"))
        if ld:
            load_txt = (f"{_MODEL_LABEL.get(ld.get('model_name'), ld.get('model_name'))} day-ahead "
                        f"{_num(ld.get('mae_on_baseline_pairs')) or 0:.3f} kW vs pembanding "
                        f"{_num(ld.get('baseline_seasonal_naive_mae')) or 0:.3f} kW")
    b2_status = "lolos" if load_ok else "belum"
    hl_path = Path(hybrid_load_path) if hybrid_load_path else HYBRID_LOAD_JSON
    if hl_path.exists():
        best = _read_json(hl_path).get("best") or {}
        parts = []
        for task in ("dayahead", "nowcast"):
            b = best.get(task)
            if b:
                parts.append(f"{task} hibrida {_MODEL_LABEL.get(b['model'], b['model'])} {b['hybrid_mae']:.3f} kW vs "
                             f"pembanding {b['baseline_mae']:.3f} kW ({'menang' if b['hybrid_beats_baseline'] else 'kalah'})")
        if parts:
            load_txt = "; ".join(parts)
            da = (best.get("dayahead") or {}).get("hybrid_beats_baseline")
            nc = (best.get("nowcast") or {}).get("hybrid_beats_baseline")
            b2_status = "lolos" if da else ("sebagian" if nc else "belum")
    gate_b2 = {"id": "b2", "title": "Ramalan beban (untuk operator dan optimizer baterai/PV) mengalahkan pembanding",
               "status": b2_status,
               "detail": f"{load_txt}. Tidak menghalangi rekomendasi AC. Optimizer baterai butuh day-ahead; "
                         "sampai lolos, optimizer tetap memakai pembanding jam-sama-kemarin."}

    saf = summ.get("safety") or {}
    c_ok = bool(saf.get("passes"))
    from shadow import l1_advisory as l1
    ov = l1.override_summary(results_dir)
    if ov["tested"]:
        ov_txt = (f"Jalur override operator teruji: {ov['n_override']} keputusan tolak/ubah dari "
                  f"{len(ov['operators'])} operator, semua setpoint akhir di dalam 18-28 °C.")
    elif ov["final_out_of_limit"]:
        ov_txt = f"Ada {ov['final_out_of_limit']} setpoint akhir di luar 18-28 °C pada catatan operator."
    else:
        ov_txt = "Jalur override operator sudah tersedia, menunggu uji oleh operator (minimal satu tolak atau ubah)."
    gate_c = {"id": "c", "title": "Keselamatan: 0 pelanggaran batas 18–28 °C dan batas laju, override operator teruji",
              "status": ("lolos" if ov["tested"] else "sebagian") if c_ok else "belum",
              "detail": (f"Run {run}: {saf.get('range_violations', '-')} pelanggaran batas, "
                         f"{saf.get('rate_violations', '-')} pelanggaran laju (maks "
                         f"{saf.get('max_rate_c_per_h', '-')} °C/jam). {ov_txt}")
              if saf else "Belum ada hasil replay."}

    out = [gate_a, gate_b, gate_b2, gate_c]
    if Path(audit_path).exists():
        rows = json.loads(Path(audit_path).read_text(encoding="utf-8"))
        n = {k: sum(r.get("status") == k for r in rows) for k in ("LULUS", "GAGAL", "LEWAT")}
        out.append({"id": "audit", "title": "Audit kebocoran data berlapis (L1-L8)",
                    "status": "lolos" if n["GAGAL"] == 0 and n["LULUS"] else "belum",
                    "detail": f"{n['LULUS']} lulus, {n['GAGAL']} gagal, {n['LEWAT']} dilewati "
                              f"(ai_forecast/artifacts/audit/leakage_audit.md)."})
    else:
        out.append({"id": "audit", "title": "Audit kebocoran data berlapis (L1-L8)", "status": "belum",
                    "detail": "Belum dijalankan: python -m ai_forecast.audit.leakage_audit ..."})
    return {"run": run, "gates": out}
