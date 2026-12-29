"""
ai_forecast/compare/select_best_model.py
========================================
Item 2.21 tracker: "Pilih 1 model forecast produksi terbaik" -- OTOMATIS (arahan pembimbing
14 Okt 2026: "hasil pemilihan keputusan itu otomatis lihat mana yang paling bagus", grafiknya
ditampilkan di halaman frontend).

Membaca kelima artifacts/metrics_model*.json (fold TEST yang sama, evaluation.py yang sama) dan
memilih model dengan ATURAN TETAP yang bisa diaudit -- tidak ada angka yang dihitung ulang:

0. Fold pemilihan (revisi reviewer Des 2026): bawaan VALIDASI. Peringkat dihitung dari
   val_mean_over_horizons di <model>/train_summary.json, sehingga fold TEST tetap tersegel dan hanya
   dipakai untuk MELAPORKAN kinerja pemenang. Opsi --fold test hanya untuk membandingkan dengan cara lama.
1. Pemenang per variabel (suhu, beban) -- dipakai MPC (strategi default "per_variable"):
   - task acuan = dayahead (ramalan H+1..H+24 yang disuapkan ke MPC), metrik pada fold pemilihan;
   - tiap model diberi peringkat untuk MAE (kecil = baik), RMSE (kecil = baik), R2 (besar = baik);
   - skor = rata-rata ketiga peringkat; skor terkecil menang; seri -> MAE terkecil, lalu nomor model.
2. Peramal tunggal (bila hanya boleh satu model untuk dua variabel, strategi "single"):
   - skill relatif tiap variabel = MAE model / MAE baseline seasonal-naive (jam yang sama kemarin)
     di pasangan test yang sama (unit-free, jadi suhu dan beban bisa dirata-rata);
   - model dengan rata-rata skill relatif terkecil menang.
3. Kelayakan: pemenang dinyatakan "mengalahkan baseline" hanya bila MAE-nya < MAE seasonal-naive di
   pasangan yang sama. Bila tidak, tetap dipilih (terbaik dari 5 model) tetapi diberi peringatan
   supaya keputusan memakai ramalan itu di MPC dibuat dengan sadar.

Keluaran: artifacts/compare/model_selection.json (dibaca endpoint dashboard & frontend).

Cara pakai (dari folder root backend):
    python -m ai_forecast.compare.select_best_model            # cetak + simpan
    python -m ai_forecast.compare.select_best_model --strict   # gagal bila belum 5 model
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ai_forecast.compare.compare_forecast_models import (  # noqa: E402
    ARTIFACTS_DIR,
    EXPECTED_MODELS,
    check_complete,
    load_metrics,
)
from ai_forecast.features.forecast_schema import TARGETS, VARIABLES  # noqa: E402

SELECTION_TASK = "dayahead"
RANK_METRICS = (("mae", "asc"), ("rmse", "asc"), ("r2", "desc"))
STRATEGIES = ("per_variable", "single")
DEFAULT_STRATEGY = "per_variable"
VAR_LABEL = {"temp": "suhu luar", "load": "beban listrik"}
OUT_NAME = "model_selection.json"
FOLDS = ("val", "test")
DEFAULT_FOLD = "val"


def _val_metrics(m: dict, task: str, variable: str) -> dict | None:
    """Metrik VALIDASI (rata-rata horizon) dari <metrics_dir>/<model>/train_summary.json."""
    if not m.get("_dir"):
        return None
    p = Path(m["_dir"]) / m["model_name"] / "train_summary.json"
    if not p.exists():
        return None
    try:
        s = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return (s.get(f"{task}_{variable}") or {}).get("val_mean_over_horizons")


def _pooled(m: dict, task: str, variable: str) -> dict | None:
    return (m.get("results", {}).get(task, {}).get(variable) or {}).get("pooled")


def _seasonal(m: dict, task: str, variable: str) -> tuple[float | None, float | None]:
    """(MAE model, MAE baseline seasonal-naive) di pasangan test yang sama."""
    b = ((m.get("results", {}).get(task, {}).get(variable) or {}).get("baselines") or {}).get("seasonal_naive")
    if not b:
        return None, None
    return b["model_on_same_pairs"].get("mae"), b["baseline"].get("mae")


def _ranks(values: dict[str, float], order: str) -> dict[str, float]:
    """Peringkat 1..n (seri -> rata-rata peringkat), order 'asc' = kecil lebih baik."""
    items = sorted(values.items(), key=lambda kv: kv[1], reverse=(order == "desc"))
    ranks: dict[str, float] = {}
    i = 0
    while i < len(items):
        j = i
        while j + 1 < len(items) and items[j + 1][1] == items[i][1]:
            j += 1
        r = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[items[k][0]] = r
        i = j + 1
    return ranks


def rank_variable(metrics: list[dict], variable: str, task: str = SELECTION_TASK,
                  fold: str = DEFAULT_FOLD) -> list[dict]:
    """Tabel peringkat satu variabel: satu baris per model, urut dari yang terbaik.
    fold='val': peringkat dari metrik validasi; kolom test_* dan beats_baseline hanya laporan."""
    if fold not in FOLDS:
        raise ValueError(f"fold harus salah satu {FOLDS}")
    rows = {}
    for m in metrics:
        pt = _pooled(m, task, variable)
        p = _val_metrics(m, task, variable) if fold == "val" else pt
        if not p or any(p.get(k) is None for k, _ in RANK_METRICS):
            continue
        mae_same, base = _seasonal(m, task, variable)
        rows[m["model_name"]] = {
            "model_number": m.get("model_number"),
            "model_name": m["model_name"],
            "algorithm": m.get("algorithm"),
            "mae": p["mae"], "rmse": p["rmse"], "r2": p["r2"], "n": p.get("n"), "fold": fold,
            "test_mae": (pt or {}).get("mae"), "test_rmse": (pt or {}).get("rmse"), "test_r2": (pt or {}).get("r2"),
            "mae_on_baseline_pairs": mae_same,
            "baseline_seasonal_naive_mae": base,
            "beats_baseline": (mae_same is not None and base is not None and mae_same < base),
            "relative_skill": (mae_same / base) if (mae_same is not None and base) else None,
        }
    if not rows:
        return []
    for k, order in RANK_METRICS:
        for name, r in _ranks({n: v[k] for n, v in rows.items()}, order).items():
            rows[name][f"rank_{k}"] = r
    for v in rows.values():
        v["score"] = sum(v[f"rank_{k}"] for k, _ in RANK_METRICS) / len(RANK_METRICS)
    ordered = sorted(rows.values(), key=lambda r: (r["score"], r["mae"], r["model_number"] or 99))
    for i, r in enumerate(ordered, 1):
        r["position"] = i
    return ordered


def single_forecaster(tables: dict[str, list[dict]]) -> list[dict]:
    """Peringkat peramal tunggal: rata-rata skill relatif (MAE/MAE seasonal-naive) atas semua variabel."""
    by_model: dict[str, dict] = {}
    for v, rows in tables.items():
        for r in rows:
            if r["relative_skill"] is None:
                continue
            d = by_model.setdefault(r["model_name"], {"model_name": r["model_name"],
                                                      "model_number": r["model_number"], "per_variable": {}})
            d["per_variable"][v] = r["relative_skill"]
    full = [d for d in by_model.values() if set(d["per_variable"]) == set(tables)]
    for d in full:
        d["mean_relative_skill"] = sum(d["per_variable"].values()) / len(d["per_variable"])
    return sorted(full, key=lambda d: (d["mean_relative_skill"], d["model_number"] or 99))


def select(metrics: list[dict], strategy: str = DEFAULT_STRATEGY, fold: str = DEFAULT_FOLD) -> dict:
    """Hasil pemilihan otomatis lengkap (dict siap JSON)."""
    if strategy not in STRATEGIES:
        raise ValueError(f"strategy harus salah satu {STRATEGIES}")
    tables = {v: rank_variable(metrics, v, fold=fold) for v in VARIABLES}
    single = single_forecaster(tables)
    winners = {}
    warnings = []
    for v, rows in tables.items():
        if not rows:
            warnings.append(f"Tidak ada metrik {v} untuk dipilih.")
            continue
        w = rows[0]
        unit = TARGETS[v].unit
        winners[v] = {k: w[k] for k in ("model_name", "model_number", "algorithm", "mae", "rmse", "r2",
                                        "test_mae", "test_rmse", "test_r2", "fold",
                                        "beats_baseline", "mae_on_baseline_pairs", "baseline_seasonal_naive_mae")}
        winners[v]["unit"] = unit
        if not w["beats_baseline"] and w["mae_on_baseline_pairs"] is not None:
            warnings.append(
                f"Ramalan {VAR_LABEL[v]}: model terpilih ({w['model_name']}, MAE uji {w['mae_on_baseline_pairs']:.3f} {unit}) "
                f"BELUM mengalahkan baseline jam-yang-sama-kemarin ({w['baseline_seasonal_naive_mae']:.3f} {unit}) "
                "di pasangan test yang sama.")
    if strategy == "single" and single:
        use = {v: single[0]["model_name"] for v in tables}
    else:
        use = {v: winners[v]["model_name"] for v in winners}
    missing = check_complete(metrics)
    if missing:
        warnings.insert(0, f"Belum lengkap {EXPECTED_MODELS} model: model nomor {missing} belum dievaluasi.")
    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "item": "2.21",
        "task_reference": SELECTION_TASK,
        "selection_fold": fold,
        "rule": {
            "per_variable": f"rata-rata peringkat MAE (asc), RMSE (asc), R2 (desc) pada fold {fold.upper()} dayahead; "
                            "seri -> MAE terkecil; fold TEST hanya untuk laporan" if fold == "val" else
                            "rata-rata peringkat MAE, RMSE, R2 pada TEST dayahead pooled (cara lama, hanya pembanding)",
            "single": "rata-rata skill relatif MAE/MAE seasonal-naive (pasangan sama) atas suhu & beban",
            "baseline_check": "pemenang dinyatakan layak bila MAE < MAE seasonal-naive di pasangan sama",
        },
        "strategy": strategy,
        "models_for_mpc": use,
        "winners_per_variable": winners,
        "single_forecaster": single[0]["model_name"] if single else None,
        "ranking": tables,
        "ranking_single": single,
        "warnings": warnings,
        "missing_model_numbers": missing,
        "sources": [m.get("_file") for m in metrics],
    }


def format_summary(sel: dict) -> str:
    fold = sel.get("selection_fold", "test").upper()
    lines = [f"Pemilihan model otomatis (item 2.21) -- strategi '{sel['strategy']}', dipilih di {fold} {sel['task_reference']}"]
    for v, w in sel["winners_per_variable"].items():
        mark = "mengalahkan baseline di uji" if w["beats_baseline"] else "BELUM mengalahkan baseline di uji"
        lines.append(f"  {VAR_LABEL[v]:<14}: {w['model_name']:<16} {fold} MAE {w['mae']:.3f} {w['unit']}, "
                     f"uji MAE {w['test_mae']:.3f}, R2 uji {w['test_r2']:.3f}  ({mark})")
    lines.append(f"  peramal tunggal : {sel['single_forecaster']}")
    lines.append("  dipakai MPC     : " + ", ".join(f"{VAR_LABEL[v]} = {m}" for v, m in sel["models_for_mpc"].items()))
    for v, rows in sel["ranking"].items():
        lines.append(f"  peringkat {VAR_LABEL[v]}: " + " > ".join(
            f"{r['model_name']} (skor {r['score']:.2f})" for r in rows))
    for w in sel["warnings"]:
        lines.append(f"  PERINGATAN: {w}")
    return "\n".join(lines)


def write_selection(sel: dict, out_dir: str | Path | None = None) -> Path:
    out = Path(out_dir) if out_dir else ARTIFACTS_DIR / "compare"
    out.mkdir(parents=True, exist_ok=True)
    path = out / OUT_NAME
    path.write_text(json.dumps(sel, indent=2, default=str), encoding="utf-8")
    return path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Item 2.21 -- pemilihan model forecast otomatis")
    ap.add_argument("--metrics-dir", default=str(ARTIFACTS_DIR))
    ap.add_argument("--out", default=None, help="folder keluaran (default artifacts/compare)")
    ap.add_argument("--strategy", choices=STRATEGIES, default=DEFAULT_STRATEGY)
    ap.add_argument("--strict", action="store_true", help="exit code 2 bila belum 5 model")
    ap.add_argument("--fold", choices=FOLDS, default=DEFAULT_FOLD,
                    help="fold untuk memilih model (bawaan val; test hanya pembanding cara lama)")
    args = ap.parse_args(argv)
    metrics = load_metrics(args.metrics_dir)
    if not metrics:
        print(f"Tidak ada metrics_model*.json di {args.metrics_dir}.")
        return 1
    sel = select(metrics, args.strategy, args.fold)
    print(format_summary(sel))
    print(f"Disimpan: {write_selection(sel, args.out)}")
    if sel["missing_model_numbers"] and args.strict:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
