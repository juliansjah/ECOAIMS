#!/usr/bin/env python3
"""
scripts/generate_benchmarking_summary.py
===========================================
Single Source of Truth (SSOT) for model benchmarking aggregation.

Consolidates ALL model artifact metrics (*_metrics.json) into ONE structured JSON
file (benchmarking_summary.json) for reporting and Frontend integration.

VERSION 2.1 — Fixed Model Registry (11 models guaranteed):
  - operational_reference : EnsembleWeightedAverage (1 model)
  - candidate_models      : Ridge, RandomForestRegressor, XGBRegressor, DLinear,
                             LSTM, GRU, BiLSTM, CNNLSTM, TCN, Transformer (10 models)

Models without metrics files are still included with all-null values and
"Not Trained / Metrics Not Available" interpretation.

Discipline:
  - Standard library ONLY (pathlib, json, datetime)
  - Safe fallback null untuk setiap metric yang missing
  - Tidak mengedit file lain di luar scripts/ dan artifacts/
"""

from pathlib import Path
import json
from datetime import datetime
from typing import Dict, Any, Optional, List


# ── Project root discovery (dinamis, dari lokasi script) ──────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent.parent


# ═══════════════════════════════════════════════════════════════════════════════
# MASTER MODEL REGISTRY — Menjamin 11 Model selalu muncul
# ═══════════════════════════════════════════════════════════════════════════════

# Operational Reference (1 model)
OPERATIONAL_MODELS: List[Dict[str, str]] = [
    {
        "name":           "EnsembleWeightedAverage",
        "category":       "Operational Reference",
        "interpretation": "Production reference for endpoint comparison",
        "file_patterns":  ["ensemble_metrics.json"],
    },
]

# Candidate Models (10 models) — diurutkan by total_rmse ASC
CANDIDATE_MODELS: List[Dict[str, Any]] = [
    {
        "name":           "Ridge",
        "category":       "Candidate Model",
        "interpretation": "Baseline reference (physical estimate scale — not directly comparable to kWh/day deep learning models)",
        "file_patterns":  ["ridge_metrics.json", "ridge_candidate_metrics.json"],
    },
    {
        "name":           "RandomForestRegressor",
        "category":       "Candidate Model",
        "interpretation": "Baseline reference (physical estimate scale — not directly comparable to kWh/day deep learning models)",
        "file_patterns":  ["random_forest_metrics.json", "randomforest_metrics.json"],
    },
    {
        "name":           "XGBRegressor",
        "category":       "Candidate Model",
        "interpretation": "Baseline reference (physical estimate scale — not directly comparable to kWh/day deep learning models)",
        "file_patterns":  ["xgboost_metrics.json"],
    },
    {
        "name":           "DLinear",
        "category":       "Candidate Model",
        "interpretation": "Experimental candidate",
        "file_patterns":  ["dlinear_metrics.json", "dlinear_candidate_metrics.json"],
    },
    {
        "name":           "LSTM",
        "category":       "Candidate Model",
        "interpretation": "Best non-production sequential candidate",
        "file_patterns":  ["lstm_metrics.json", "lstm_candidate_metrics.json"],
    },
    {
        "name":           "GRU",
        "category":       "Candidate Model",
        "interpretation": "Best non-production sequential candidate",
        "file_patterns":  ["gru_metrics.json", "gru_candidate_metrics.json"],
    },
    {
        "name":           "BiLSTM",
        "category":       "Candidate Model",
        "interpretation": "Best non-production sequential candidate",
        "file_patterns":  ["bilstm_metrics.json", "bilstm_candidate_metrics.json"],
    },
    {
        "name":           "CNNLSTM",
        "category":       "Candidate Model",
        "interpretation": "Best non-production sequential candidate",
        "file_patterns":  ["cnn_lstm_metrics.json",
                           "cnn_lstm_candidate_metrics.json"],
    },
    {
        "name":           "TCN",
        "category":       "Candidate Model",
        "interpretation": "Best non-production sequential candidate",
        "file_patterns":  ["tcn_metrics.json", "tcn_candidate_metrics.json"],
    },
    {
        "name":           "Transformer",
        "category":       "Candidate Model",
        "interpretation": "Best non-production sequential candidate",
        "file_patterns":  ["transformer_metrics.json",
                           "transformer_historical_metrics.json",
                           "transformer_candidate_metrics.json",
                           "transformer_historical_candidate_metrics.json"],
    },
]


# ═══════════════════════════════════════════════════════════════════════════════
# Metric Extraction Helpers
# ═══════════════════════════════════════════════════════════════════════════════

def _safe_extract(data: Dict[str, Any], flat_keys: list,
                  nested_section: Optional[str] = None) -> Any:
    """
    Extract metric value dengan multi-strategy fallback:

    1. Cari key langsung di data (urutan flat_keys)
    2. Jika nested_section disediakan, cari key di data[nested_section]
    3. Return None jika tidak ditemukan
    """
    # Strategy 1: Direct flat keys
    for key in flat_keys:
        val = data.get(key)
        if val is not None:
            return val

    # Strategy 2: Nested section (untuk struktur Ensemble: data["pv"]["rmse"])
    if nested_section and nested_section in data \
            and isinstance(data[nested_section], dict):
        for key in flat_keys:
            # Hapus prefix untuk pencocokan di nested dict
            simple_key = key
            if nested_section and simple_key.startswith(nested_section + "_"):
                simple_key = simple_key[len(nested_section) + 1:]
            val = data[nested_section].get(simple_key)
            if val is not None:
                return val
            val = data[nested_section].get(key)
            if val is not None:
                return val

    return None


def extract_metric(data: Dict[str, Any], prefix: str, metric: str) -> Any:
    """
    Ekstrak satu metric untuk subsystem tertentu dengan fallback bertingkat.

    Priority order (contoh prefix="pv", metric="rmse"):
        1. data["pv_rmse"]           ← Candidate flat style (GRU, BiLSTM, CNN-LSTM)
        2. data["rmse"]               ← Flat fallback
        3. data["pv_test_rmse"]       ← Sklearn flat style (Ridge, RF, XGBoost, DLinear)
        4. data["pv"]["rmse"]         ← Ensemble nested style
        5. None                       ← Tidak tersedia
    """
    metric_key = f"{prefix}_{metric}"       # "pv_rmse"
    test_key   = f"{prefix}_test_{metric}"  # "pv_test_rmse"

    return _safe_extract(
        data,
        flat_keys=[metric_key, metric, test_key],
        nested_section=prefix,
    )


# ═══════════════════════════════════════════════════════════════════════════════
# Core: Build Single Model Entry
# ═══════════════════════════════════════════════════════════════════════════════

METRIC_FIELDS = ["rmse", "mae", "smape", "r2", "bias"]
SUBSYSTEMS    = ["pv", "wt", "total"]


def build_model_entry(data: Optional[Dict[str, Any]],
                      model_def: Dict[str, Any]) -> Dict[str, Any]:
    """
    Build satu entry model lengkap dengan 15 field metric (5 metric × 3 subsystem).

    Args:
        data:      Raw JSON metrics data (None jika file tidak ditemukan)
        model_def: Definisi model dari registry (name, category, interpretation)

    Returns:
        Dict dengan fields: model, category, interpretation, pv_*, wt_*, total_*
    """
    model_name  = model_def["name"]
    category    = model_def["category"]
    interpret   = model_def["interpretation"]

    entry = {
        "model":          model_name,
        "category":       category,
        "interpretation": interpret,
    }

    # Jika data tidak tersedia, semua metric = null
    if not data:
        for prefix in SUBSYSTEMS:
            for metric in METRIC_FIELDS:
                entry[f"{prefix}_{metric}"] = None
        return entry

    # Jika data tersedia, ekstrak metric
    for prefix in SUBSYSTEMS:
        for metric in METRIC_FIELDS:
            entry[f"{prefix}_{metric}"] = extract_metric(data, prefix, metric)

    return entry


# ═══════════════════════════════════════════════════════════════════════════════
# File I/O
# ═══════════════════════════════════════════════════════════════════════════════

def load_metrics_file(path: Path) -> Dict[str, Any]:
    """
    Load file JSON metrics dengan aman.
    Meng-handle FileNotFoundError dan JSONDecodeError tanpa crash.
    """
    if not path.exists():
        return {}

    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, Exception) as e:
        print(f"  ⚠️  Error reading {path.name}: {e}")
        return {}


def find_metrics_file(artifacts_dir: Path,
                      candidates_dir: Path,
                      file_patterns: List[str]) -> Optional[Path]:
    """
    Cari file metrics untuk model tertentu di kedua direktori.

    Prioritas:
      1. endpoint_candidates/ (lebih baru, mungkin override)
      2. artifacts/ (lama)

    Returns:
        Path ke file jika ditemukan, None jika tidak.
    """
    # Prioritaskan endpoint_candidates/
    for pattern in file_patterns:
        fp = candidates_dir / pattern
        if fp.exists():
            return fp

    # Fallback ke artifacts/
    for pattern in file_patterns:
        fp = artifacts_dir / pattern
        if fp.exists():
            return fp

    return None


# ═══════════════════════════════════════════════════════════════════════════════
# Main
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    artifacts_dir  = PROJECT_ROOT / "supply_forecasting" / "artifacts"
    candidates_dir = PROJECT_ROOT / "supply_forecasting" / "endpoint_candidates"

    summary: Dict[str, Any] = {
        "generated_at":           datetime.now().isoformat(),
        "total_models_processed": 0,
        "models_with_metrics":    0,
        "models_not_found":       0,
        "operational_reference":  [],
        "candidate_models":       [],
    }

    # ── 1. Operational Reference: EnsembleWeightedAverage ──────────────────
    for model_def in OPERATIONAL_MODELS:
        fp = find_metrics_file(artifacts_dir, candidates_dir,
                               model_def["file_patterns"])
        data = load_metrics_file(fp) if fp else None
        entry = build_model_entry(data, model_def)

        source = fp.name if fp else "NOT FOUND"
        status = "✓" if fp else "⚠️"

        print(f"  {status} {entry['model']:30s} ← {source}")
        summary["operational_reference"].append(entry)
        summary["total_models_processed"] += 1
        if fp:
            summary["models_with_metrics"] += 1
        else:
            summary["models_not_found"] += 1

    # ── 2. Candidate Models: 10 model dari registry ────────────────────────
    for model_def in CANDIDATE_MODELS:
        fp = find_metrics_file(artifacts_dir, candidates_dir,
                               model_def["file_patterns"])
        data = load_metrics_file(fp) if fp else None
        entry = build_model_entry(data, model_def)

        source = fp.name if fp else "NOT FOUND (null metrics)"
        status = "✓" if fp else "⚠️"

        print(f"  {status} {entry['model']:30s} ← {source}")
        summary["candidate_models"].append(entry)
        summary["total_models_processed"] += 1
        if fp:
            summary["models_with_metrics"] += 1
        else:
            summary["models_not_found"] += 1

    # ── 3. Sort candidate_models by total_rmse ascending ───────────────────
    #    Models with null total_rmse placed at the end (by float("inf"))
    summary["candidate_models"].sort(
        key=lambda x: (
            float("inf") if x.get("total_rmse") is None
            else float(x["total_rmse"])
        )
    )

    # ── 4. Write output JSON ───────────────────────────────────────────────
    output_path = artifacts_dir / "benchmarking_summary.json"
    output_path.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    # ── 5. Print Summary ───────────────────────────────────────────────────
    op_count   = len(summary["operational_reference"])
    cand_count = len(summary["candidate_models"])
    total      = summary["total_models_processed"]
    found      = summary["models_with_metrics"]
    missing    = summary["models_not_found"]

    print(f"\n{'=' * 60}")
    print(f"  ✅ BENCHMARKING SUMMARY GENERATED SUCCESSFULLY")
    print(f"{'=' * 60}")
    print(f"  Output file    : {output_path}")
    print(f"  Generated at   : {summary['generated_at']}")
    print(f"  ──────────────────────────────────────────")
    print(f"  Operational Ref : {op_count} model{'s' if op_count != 1 else ''}")
    print(f"  Candidate Models: {cand_count} model{'s' if cand_count != 1 else ''}")
    print(f"  ──────────────────────────────────────────")
    print(f"  Total Processed : {total} model{'s' if total != 1 else ''}")
    print(f"  With Metrics    : {found} model{'s' if found != 1 else ''}")
    print(f"  Not Found       : {missing} model{'s' if missing != 1 else ''}")
    print(f"{'=' * 60}")

    # ── 6. Candidate Ranking ───────────────────────────────────────────────
    if summary["candidate_models"]:
        print(f"\n  📊 Candidate Models Ranking (by total_rmse ASC):")
        for i, m in enumerate(summary["candidate_models"], 1):
            rmse_str = (f"{m['total_rmse']:.4f}"
                        if m["total_rmse"] is not None else "N/A (not trained)")
            found_icon = "✓" if m["total_rmse"] is not None else "⚠️"
            print(f"     {i:2d}. {found_icon} {m['model']:30s} total_rmse={rmse_str}")

    print()


if __name__ == "__main__":
    main()
