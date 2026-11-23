#!/usr/bin/env python3
"""
Tahap 3C-2 — Validasi CSV dan JSON Artifacts
Fokus: Baca CSV & JSON, catat metadata, tanpa training/refactor.
"""

import json
import os
import sys
from pathlib import Path

import pandas as pd

ARTIFACTS_DIR = Path(__file__).resolve().parent.parent / "supply_forecasting" / "artifacts"
REPORT_FILE  = Path(__file__).resolve().parent.parent / "docs" / "report_cek_path_artifacts.md"


# ── helpers ──────────────────────────────────────────────────────────

def banner(title: str, char: str = "=") -> str:
    return f"\n{char * 60}\n{title}\n{char * 60}"


def csv_info(rel_path: str) -> dict:
    """Return metadata dict for a CSV file without loading everything."""
    full = ARTIFACTS_DIR / rel_path
    info = {
        "file": rel_path,
        "exists": full.exists(),
        "readable": False,
        "rows": None,
        "columns": None,
        "col_names": None,
        "first_row": None,
        "has_timestamp": None,
        "has_actual_target_pred": None,
    }
    if not full.exists():
        return info

    try:
        # 1) quick peek
        head = pd.read_csv(full, nrows=5)
        info["readable"] = True
        info["columns"]  = len(head.columns)
        info["col_names"] = list(head.columns)
        info["first_row"] = head.iloc[0].to_dict() if len(head) > 0 else {}

        # 2) count rows efficiently — use wc for large files
        if full.stat().st_size > 1_000_000:  # >1 MB
            import subprocess
            result = subprocess.run(["wc", "-l", str(full)],
                                    capture_output=True, text=True, timeout=30)
            raw_count = int(result.stdout.strip().split()[0])
            info["rows"] = raw_count - 1  # subtract header
        else:
            # count via pandas with usecols=[0] to minimise memory
            first_col = pd.read_csv(full, usecols=[0], nrows=None)
            info["rows"] = len(first_col)

        # 3) timestamp column detection
        ts_kw = ["timestamp", "time", "date", "datetime", "waktu"]
        tc = [c for c in info["col_names"] if any(k in c.lower() for k in ts_kw)]
        info["has_timestamp"] = bool(tc)

        # 4) actual / target / prediction columns
        atp_kw = ["actual", "target", "prediction", "y_true", "y_pred",
                  "true", "pred"]
        atp = [c for c in info["col_names"] if any(k in c.lower() for k in atp_kw)]
        info["has_actual_target_pred"] = bool(atp)

    except Exception as exc:
        info["readable"] = False
        info["_error"] = str(exc)

    return info


def json_info(rel_path: str) -> dict:
    """Return metadata dict for a JSON file."""
    full = ARTIFACTS_DIR / rel_path
    info = {
        "file": rel_path,
        "exists": full.exists(),
        "valid_json": False,
        "top_level_type": None,
        "top_level_keys": None,
        "metrics_available": None,
        "paths_referenced": None,
    }
    if not full.exists():
        return info

    try:
        with open(full, "r") as f:
            data = json.load(f)
        info["valid_json"] = True
        info["top_level_type"] = type(data).__name__

        if isinstance(data, dict):
            info["top_level_keys"] = list(data.keys())

            # metrics files
            if "metrics" in data:
                m = data["metrics"]
                if isinstance(m, dict):
                    info["metrics_available"] = list(m.keys())
                elif isinstance(m, (int, float)):
                    info["metrics_available"] = [str(m)]
            # flat metrics (MAE, RMSE etc at top level)
            metric_keys = [k for k in data if any(k.lower().endswith(sfx)
                           for sfx in ("_mae", "_rmse", "_nrmse", "_r2",
                                       "_mape_safe", "_smape", "_bias",
                                       "_mse")) or
                           k.upper() in ("MAE", "RMSE", "R2", "R2_SCORE",
                                         "MSE", "RMSE_WEIGHTED", "SMAPE",
                                         "BIAS", "MAX_ERROR")]
            if metric_keys:
                info["metrics_available"] = metric_keys

            # paths referenced
            path_keys = [k for k in data if any(p in k.lower()
                         for p in ("path", "file", "csv", "parquet"))
                         and k.lower() != "target_source"]
            paths = []
            for pk in path_keys:
                v = data[pk]
                if isinstance(v, str):
                    paths.append(f"{pk}: {v}")
                elif isinstance(v, list):
                    paths.append(f"{pk}: {v}")
            if paths:
                info["paths_referenced"] = paths

        elif isinstance(data, list):
            info["top_level_keys"] = None
            info["metrics_available"] = None
            info["paths_referenced"] = None

    except Exception as exc:
        info["valid_json"] = False
        info["_error"] = str(exc)

    return info


# ── report builder ──────────────────────────────────────────────────

def build_report(csv_files: list, json_files: list) -> str:
    lines = []
    lines.append("# Report Cek Path Artifacts — Tahap 3C-2")
    lines.append(f"**Generated:** {pd.Timestamp.now('Asia/Jakarta').strftime('%Y-%m-%d %H:%M:%S')} WIB\n")

    # ── CSV section ──
    lines.append(banner("CSV VALIDATION"))
    for cf in csv_files:
        ci = csv_info(cf)
        lines.append(f"\n### 📄 `{ci['file']}`")
        lines.append(f"- **Exists:** {ci['exists']}")
        lines.append(f"- **Readable:** {ci['readable']}")
        if ci.get("_error"):
            lines.append(f"- **Error:** {ci['_error']}")
        if ci["readable"]:
            lines.append(f"- **Rows:** {ci['rows']:,}")
            lines.append(f"- **Columns:** {ci['columns']}")
            lines.append(f"- **Col names:** `{ci['col_names']}`")
            lines.append(f"- **First row (sample):** `{ci['first_row']}`")
            lines.append(f"- **Has timestamp col:** {ci['has_timestamp']}")
            lines.append(f"- **Has actual/target/pred col:** {ci['has_actual_target_pred']}")

    # ── JSON section ──
    lines.append(banner("JSON VALIDATION"))
    for jf in json_files:
        ji = json_info(jf)
        lines.append(f"\n### 📄 `{ji['file']}`")
        lines.append(f"- **Exists:** {ji['exists']}")
        lines.append(f"- **Valid JSON:** {ji['valid_json']}")
        if ji.get("_error"):
            lines.append(f"- **Error:** {ji['_error']}")
        if ji["valid_json"]:
            lines.append(f"- **Top-level type:** `{ji['top_level_type']}`")
            if ji["top_level_keys"]:
                lines.append(f"- **Top-level keys:** `{ji['top_level_keys']}`")
            if ji["metrics_available"]:
                lines.append(f"- **Metrics available:** `{ji['metrics_available']}`")
            if ji["paths_referenced"]:
                lines.append(f"- **Paths referenced:**")
                for p in ji["paths_referenced"]:
                    lines.append(f"  - `{p}`")

    # ── Summary ──
    lines.append(banner("SUMMARY / DECISION"))

    # metrics table
    lines.append("\n### Metrics per Model")
    lines.append("| Model | Available Metrics |")
    lines.append("|-------|-------------------|")
    for mj in ["ridge_metrics.json", "random_forest_metrics.json", "xgboost_metrics.json"]:
        ji = json_info(mj)
        if ji["valid_json"] and ji["metrics_available"]:
            lines.append(f"| {mj.replace('_metrics.json','').title()} | `{ji['metrics_available']}` |")
        else:
            lines.append(f"| {mj.replace('_metrics.json','').title()} | ❌ Not found / invalid |")

    # prediction columns
    lines.append("\n### Prediction Columns Available")
    pred_csvs = [
        "ridge_test_predictions.csv",
        "random_forest_test_predictions.csv",
        "xgboost_test_predictions.csv",
        "best_model_test_predictions.csv",
        "test_predictions_baseline.csv",
    ]
    for pc in pred_csvs:
        ci = csv_info(pc)
        if ci["readable"]:
            lines.append(f"- **{pc}:** cols=`{ci['col_names']}`")

    # path mismatch check
    lines.append("\n### Path Mismatch Check (Manifest/Config)")
    mismatch_found = False
    for mf in ["baseline_training_manifest.json", "supply_data_manifest.json",
               "training_data_manifest.json", "best_model_config.json"]:
        ji = json_info(mf)
        if ji["valid_json"] and ji["paths_referenced"]:
            for p in ji["paths_referenced"]:
                # extract actual file path from string
                if ":" in p:
                    val = p.split(":", 1)[1].strip()
                    # check if referenced path exists relative to artifacts dir or project root
                    p_check = ARTIFACTS_DIR / val
                    p_root = Path(__file__).resolve().parent.parent / val
                    if not p_check.exists() and not p_root.exists():
                        lines.append(f"- ⚠️  {mf}: referenced path `{val}` NOT FOUND on disk")
                        mismatch_found = True
                    else:
                        lines.append(f"- ✅ {mf}: referenced path `{val}` OK")
        else:
            lines.append(f"- ⏭️  {mf}: no paths referenced or invalid")

    if not mismatch_found:
        lines.append("- ✅ **No path mismatch detected** — all referenced paths exist.")

    # Final verdict
    lines.append("\n### 🔎 Final Verdict — Aman lanjut Smoke Test?")
    all_csv_ok = all(csv_info(cf)["readable"] for cf in csv_files)
    all_json_ok = all(json_info(jf)["valid_json"] for jf in json_files)
    if all_csv_ok and all_json_ok:
        lines.append("✅ **YES — Semua CSV readable dan JSON valid. Aman lanjut ke smoke test endpoint.**")
    else:
        failed = []
        for cf in csv_files:
            if not csv_info(cf)["readable"]:
                failed.append(cf)
        for jf in json_files:
            if not json_info(jf)["valid_json"]:
                failed.append(jf)
        lines.append(f"❌ **NO — {len(failed)} artifact(s) bermasalah: `{failed}`. Perbaiki sebelum lanjut.**")

    lines.append("\n---\n*Report generated by `validate_artifacts.py`*")
    return "\n".join(lines)


# ── main ─────────────────────────────────────────────────────────────

def main():
    CSV_FILES = [
        "baseline_model_leaderboard.csv",
        "supply_model_leaderboard.csv",
        "ridge_test_predictions.csv",
        "random_forest_test_predictions.csv",
        "xgboost_test_predictions.csv",
        "best_model_test_predictions.csv",
        "test_predictions_baseline.csv",
    ]
    JSON_FILES = [
        "ridge_metrics.json",
        "random_forest_metrics.json",
        "xgboost_metrics.json",
        "baseline_training_manifest.json",
        "supply_data_manifest.json",
        "training_data_manifest.json",
        "best_model_config.json",
    ]

    print("=" * 60)
    print("Tahap 3C-2 — Validasi CSV & JSON Artifacts")
    print("=" * 60)

    # ── 1. CSV Validation ──
    print(banner("VALIDASI CSV"))
    for cf in CSV_FILES:
        print(f"\n── {cf}")
        ci = csv_info(cf)
        print(f"  Exists:   {ci['exists']}")
        print(f"  Readable: {ci['readable']}")
        if ci.get("_error"):
            print(f"  ERROR:    {ci['_error']}")
        if ci["readable"]:
            print(f"  Rows:     {ci['rows']:,}")
            print(f"  Columns:  {ci['columns']}")
            print(f"  Cols:     {ci['col_names']}")
            print(f"  First row: {ci['first_row']}")
            print(f"  Has timestamp: {ci['has_timestamp']}")
            print(f"  Has actual/target/pred: {ci['has_actual_target_pred']}")

    # ── 2. JSON Validation ──
    print(banner("VALIDASI JSON"))
    for jf in JSON_FILES:
        print(f"\n── {jf}")
        ji = json_info(jf)
        print(f"  Exists:      {ji['exists']}")
        print(f"  Valid JSON:  {ji['valid_json']}")
        if ji.get("_error"):
            print(f"  ERROR:       {ji['_error']}")
        if ji["valid_json"]:
            print(f"  Type:        {ji['top_level_type']}")
            if ji["top_level_keys"]:
                print(f"  Keys:        {ji['top_level_keys']}")
            if ji["metrics_available"]:
                print(f"  Metrics:     {ji['metrics_available']}")
            if ji["paths_referenced"]:
                print(f"  Paths:       {ji['paths_referenced']}")

    # ── 3. Generate Markdown Report ──
    report = build_report(CSV_FILES, JSON_FILES)
    REPORT_FILE.parent.mkdir(parents=True, exist_ok=True)
    REPORT_FILE.write_text(report)
    print(f"\n{'=' * 60}")
    print(f"✅ Laporan tersimpan di: {REPORT_FILE}")
    print(f"{'=' * 60}")

    # ── 4. Final Summary ──
    print(banner("RINGKASAN"))
    all_csv_ok = all(csv_info(cf)["readable"] for cf in CSV_FILES)
    all_json_ok = all(json_info(jf)["valid_json"] for jf in JSON_FILES)
    if all_csv_ok and all_json_ok:
        print("✅ SEMUA ARTIFACT VALID — Aman lanjut smoke test endpoint.")
    else:
        failed = []
        for cf in CSV_FILES:
            if not csv_info(cf)["readable"]:
                failed.append(cf)
        for jf in JSON_FILES:
            if not json_info(jf)["valid_json"]:
                failed.append(jf)
        print(f"❌ {len(failed)} artifact(s) bermasalah: {failed}")


if __name__ == "__main__":
    main()