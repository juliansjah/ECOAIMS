"""
ai_forecast/compare/compare_forecast_models.py
==============================================
Item 2.20 tracker: "Bangun script pembanding 5 model".

Membaca SEMUA ai_forecast/artifacts/metrics_model*.json (hasil 2.10, 2.12, 2.15, 2.17, 2.19 --
semuanya dihitung di fold TEST yang sama dengan evaluation.py yang sama), lalu mencetak SATU tabel:
    baris  = nama model (5 model berdampingan -- permintaan eksplisit pembimbing),
    kolom  = MAE / RMSE / R2 untuk SUHU dan untuk BEBAN.
Tabel utama = task dayahead (H+1..H+24, ramalan yang disuapkan ke MPC), tabel kedua = nowcast
(H+1..H+6). Ditambah baris baseline tanpa ML (persistence, seasonal-naive = jam yang sama kemarin)
di pasangan test yang sama, subset terbit 20:00 (jadwal operasional MPC), dan MAE per horizon.
Nilai terbaik tiap kolom ditandai '*'. Tidak ada angka yang dihitung ulang di sini: semua dibaca
apa adanya dari file metrics (sumber kebenaran tunggal), supaya tabel ini bisa diaudit.

Keluaran (ai_forecast/artifacts/compare/):
    compare_forecast_models.md        semua tabel (Markdown, siap ditempel ke laporan/tracker)
    compare_dayahead.csv, compare_nowcast.csv   tabel utama per task
    per_horizon_<task>_<variable>.csv           MAE per horizon x model
    compare_forecast_models.json      ringkasan terstruktur (dipakai 2.21 & frontend)

Cara pakai (dari folder root backend):
    python -m ai_forecast.compare.compare_forecast_models            # cetak + simpan
    python -m ai_forecast.compare.compare_forecast_models --strict   # gagal bila belum 5 model
"""

from __future__ import annotations

import argparse
import json
import sys
import warnings
from datetime import datetime
from pathlib import Path

import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ai_forecast.features.forecast_schema import HORIZONS, TARGETS, TASKS, VARIABLES  # noqa: E402

ARTIFACTS_DIR = Path(__file__).resolve().parents[1] / "artifacts"
OUT_SUBDIR = "compare"
EXPECTED_MODELS = 5
METRIC_COLS = ("mae", "rmse", "r2")
BETTER = {"mae": "min", "rmse": "min", "r2": "max"}
LABELS = {"mae": "MAE", "rmse": "RMSE", "r2": "R2"}
BASELINES = ("persistence", "seasonal_naive")
BASELINE_LABEL = {"persistence": "baseline persistence (y(t0))",
                  "seasonal_naive": "baseline seasonal-naive (jam sama kemarin)"}


# ---------------------------------------------------------------------------
# Muat file metrics
# ---------------------------------------------------------------------------
def load_metrics(metrics_dir: str | Path | None = None) -> list[dict]:
    """Semua metrics_model*.json, urut model_number. Kembalian list dict apa adanya."""
    d = Path(metrics_dir) if metrics_dir else ARTIFACTS_DIR
    found = []
    for p in sorted(d.glob("metrics_model*.json")):
        try:
            m = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            warnings.warn(f"{p.name} tidak bisa dibaca: {e}")
            continue
        if "results" not in m or "model_name" not in m:
            warnings.warn(f"{p.name} bukan file metrics ai_forecast (tidak ada 'results'), dilewati")
            continue
        m["_file"] = p.name
        m["_dir"] = str(d)
        found.append(m)
    found.sort(key=lambda m: (int(m.get("model_number", 99)), m["model_name"]))
    return found


def check_complete(metrics: list[dict], expected: int = EXPECTED_MODELS) -> list[int]:
    """Nomor model yang belum ada (tracker: WAJIB 5 model berdampingan)."""
    have = {int(m.get("model_number", -1)) for m in metrics}
    return [n for n in range(1, expected + 1) if n not in have]


def _label(m: dict) -> str:
    return f"#{m.get('model_number', '?')} {m['model_name']}"


# ---------------------------------------------------------------------------
# Tabel
# ---------------------------------------------------------------------------
def comparison_table(metrics: list[dict], task: str = "dayahead", pooled_key: str = "pooled") -> pd.DataFrame:
    """Baris = model, kolom = <var>_MAE/RMSE/R2 (+ n) untuk suhu dan beban, dari results[task][var][pooled_key].
    pooled_key 'pooled' = semua t0; 'issue_20_00' = subset terbit 20:00 (hanya dayahead)."""
    rows = []
    for m in metrics:
        row = {"model": _label(m), "algorithm": m.get("algorithm", "")}
        for v in VARIABLES:
            r = m.get("results", {}).get(task, {}).get(v)
            blk = None
            if r is not None:
                blk = r.get(pooled_key) if pooled_key == "pooled" else (r.get(pooled_key) or {}).get("pooled")
            for k in METRIC_COLS:
                row[f"{v}_{LABELS[k]}"] = None if blk is None else blk.get(k)
            row[f"{v}_n"] = None if blk is None else blk.get("n")
        rows.append(row)
    return pd.DataFrame(rows).set_index("model")


def baseline_table(metrics: list[dict], task: str) -> pd.DataFrame:
    """Baseline tanpa ML di pasangan test yang sama (diambil dari file metrics pertama yang punya;
    nilainya identik di semua model karena fold test & cara hitung sama)."""
    rows = []
    for name in BASELINES:
        row = {"model": BASELINE_LABEL[name]}
        for v in VARIABLES:
            blk = None
            for m in metrics:
                b = m.get("results", {}).get(task, {}).get(v, {}).get("baselines", {}).get(name)
                if b:
                    blk = b["baseline"]
                    break
            for k in METRIC_COLS:
                row[f"{v}_{LABELS[k]}"] = None if blk is None else blk.get(k)
            row[f"{v}_n"] = None if blk is None else blk.get("n")
        rows.append(row)
    return pd.DataFrame(rows).set_index("model")


def per_horizon_table(metrics: list[dict], task: str, variable: str, metric: str = "mae") -> pd.DataFrame:
    """Baris = horizon hHH, kolom = model; nilai = metrik per horizon."""
    data = {}
    for m in metrics:
        ph = m.get("results", {}).get(task, {}).get(variable, {}).get("per_horizon", {})
        data[_label(m)] = {h: (ph.get(h) or {}).get(metric) for h in (f"h{x:02d}" for x in HORIZONS[task])}
    return pd.DataFrame(data)


def best_per_column(table: pd.DataFrame) -> dict[str, str]:
    """Nama model terbaik untuk tiap kolom metrik (min MAE/RMSE, max R2)."""
    best = {}
    for col in table.columns:
        suffix = col.rsplit("_", 1)[-1]
        k = {v: k for k, v in LABELS.items()}.get(suffix)
        if k is None:
            continue
        s = pd.to_numeric(table[col], errors="coerce").dropna()
        if s.empty:
            continue
        best[col] = s.idxmin() if BETTER[k] == "min" else s.idxmax()
    return best


def ranking(table: pd.DataFrame, variable: str, by: str = "MAE") -> list[str]:
    s = pd.to_numeric(table[f"{variable}_{by}"], errors="coerce").dropna()
    return list(s.sort_values(ascending=(by != "R2")).index)


# ---------------------------------------------------------------------------
# Format
# ---------------------------------------------------------------------------
def _fmt(v, k: str) -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return "-"
    return f"{v:.3f}"


def format_table(table: pd.DataFrame, baselines: pd.DataFrame | None = None, mark_best: bool = True) -> str:
    """Tabel teks Markdown: model | suhu MAE RMSE R2 | beban MAE RMSE R2 (terbaik ditandai *)."""
    best = best_per_column(table) if mark_best else {}
    cols = [f"{v}_{LABELS[k]}" for v in VARIABLES for k in METRIC_COLS]
    head = ["Model"] + [f"{'SUHU' if v == 'temp' else 'BEBAN'} {LABELS[k]}" + ("" if k == "r2" else f" [{TARGETS[v].unit}]")
                        for v in VARIABLES for k in METRIC_COLS]
    lines = ["| " + " | ".join(head) + " |", "|" + "|".join(["---"] + ["---:"] * len(cols)) + "|"]
    for name, row in table.iterrows():
        cells = []
        for c in cols:
            k = c.rsplit("_", 1)[-1].lower()
            txt = _fmt(row[c], k)
            if best.get(c) == name:
                txt += " *"
            cells.append(txt)
        lines.append("| " + " | ".join([str(name)] + cells) + " |")
    if baselines is not None:
        for name, row in baselines.iterrows():
            lines.append("| " + " | ".join([f"_{name}_"] + [_fmt(row[c], "x") for c in cols]) + " |")
    return "\n".join(lines)


def format_per_horizon(ph: pd.DataFrame, unit: str) -> str:
    lines = ["| h | " + " | ".join(ph.columns) + " |", "|---|" + "---:|" * len(ph.columns)]
    for h, row in ph.iterrows():
        vals = [_fmt(x, "mae") for x in row]
        s = pd.to_numeric(row, errors="coerce")
        if s.notna().any():
            i = list(ph.columns).index(s.idxmin())
            vals[i] += " *"
        lines.append(f"| {h} | " + " | ".join(vals) + " |")
    return "\n".join(lines)


def build_report(metrics: list[dict]) -> tuple[str, dict]:
    """Markdown lengkap + ringkasan JSON (dipakai main() dan 2.21)."""
    missing = check_complete(metrics)
    now = datetime.now().isoformat(timespec="seconds")
    md = [f"# Perbandingan 5 model forecast (item 2.20) -- {now}", "",
          f"Sumber: {len(metrics)} file metrics_model*.json (fold TEST yang sama, evaluation.py yang sama). "
          "`*` = terbaik di kolom itu. Baris _baseline_ = tanpa ML, di pasangan test yang sama.", ""]
    if missing:
        md.append(f"**PERINGATAN: belum lengkap 5 model -- model nomor {missing} belum ada. "
                  "Jalankan evaluasi model tersebut dulu.**\n")
    summary = {"generated_at": now, "n_models": len(metrics), "missing_model_numbers": missing,
               "models": [{"model_number": m.get("model_number"), "model_name": m["model_name"],
                           "algorithm": m.get("algorithm"), "evaluated_at": m.get("evaluated_at"),
                           "file": m["_file"]} for m in metrics],
               "tables": {}, "ranking": {}, "best": {}}
    for task in sorted(TASKS, key=lambda t: t != "dayahead"):   # tabel utama (dayahead) dulu
        title = "DAY-AHEAD H+1..H+24 (tabel utama -- ramalan untuk MPC)" if task == "dayahead" else "NOWCAST H+1..H+6"
        t = comparison_table(metrics, task)
        b = baseline_table(metrics, task)
        md += [f"## {title}", "", format_table(t, b), ""]
        summary["tables"][task] = json.loads(t.to_json(orient="index"))
        summary["tables"][f"{task}_baselines"] = json.loads(b.to_json(orient="index"))
        summary["best"][task] = best_per_column(t)
        summary["ranking"][task] = {v: ranking(t, v) for v in VARIABLES}
        if task == "dayahead":
            t20 = comparison_table(metrics, task, pooled_key="issue_20_00")
            md += ["### Subset terbit 20:00 (jadwal operasional ramalan H+24 untuk MPC)", "", format_table(t20), ""]
            summary["tables"]["dayahead_issue_20_00"] = json.loads(t20.to_json(orient="index"))
        for v in VARIABLES:
            ph = per_horizon_table(metrics, task, v)
            md += [f"### MAE per horizon -- {'suhu' if v == 'temp' else 'beban'} [{TARGETS[v].unit}], {task}", "",
                   format_per_horizon(ph, TARGETS[v].unit), ""]
    md += ["## Peringkat (dayahead, MAE terkecil -> terbesar)", ""]
    for v in VARIABLES:
        md.append(f"- {'Suhu' if v == 'temp' else 'Beban'}: " + " > ".join(summary["ranking"]["dayahead"][v]))
    md.append("")
    return "\n".join(md), summary


def write_outputs(metrics: list[dict], md: str, summary: dict, out_dir: str | Path | None = None) -> Path:
    out = Path(out_dir) if out_dir else ARTIFACTS_DIR / OUT_SUBDIR
    out.mkdir(parents=True, exist_ok=True)
    (out / "compare_forecast_models.md").write_text(md, encoding="utf-8")
    (out / "compare_forecast_models.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    for task in TASKS:
        t = comparison_table(metrics, task)
        b = baseline_table(metrics, task)
        pd.concat([t, b]).to_csv(out / f"compare_{task}.csv", float_format="%.4f")
        for v in VARIABLES:
            per_horizon_table(metrics, task, v).to_csv(out / f"per_horizon_{task}_{v}.csv", float_format="%.4f")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Item 2.20 -- tabel pembanding 5 model forecast")
    ap.add_argument("--metrics-dir", default=str(ARTIFACTS_DIR), help="folder metrics_model*.json")
    ap.add_argument("--out", default=None, help="folder keluaran (default artifacts/compare)")
    ap.add_argument("--strict", action="store_true", help="exit code 2 bila belum 5 model")
    args = ap.parse_args(argv)

    metrics = load_metrics(args.metrics_dir)
    if not metrics:
        print(f"Tidak ada metrics_model*.json di {args.metrics_dir}. Jalankan evaluasi model dulu.")
        return 1
    md, summary = build_report(metrics)
    print(md)
    out = write_outputs(metrics, md, summary, args.out)
    print(f"Disimpan ke: {out}  (compare_forecast_models.md/.json, compare_<task>.csv, per_horizon_*.csv)")
    missing = summary["missing_model_numbers"]
    if missing:
        print(f"PERINGATAN: model nomor {missing} belum ada -- tabel belum lengkap 5 model.")
        if args.strict:
            return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
