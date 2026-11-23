"""
Benchmarking Processor - Menyiapkan data untuk 4 tabel Reports
Table 9 (PV), Table 10 (WT), Table 11 (Total), Table 12 (Ranking)
"""

import json
from pathlib import Path
from typing import Dict, List, Any
import math

from supply_forecasting.loader_leaderboard import load_supply_leaderboard


def _safe_metric(metrics: Dict, metric_key: str, fmt: str = "float") -> str | float:
    """Get metric from nested dict, return '-' if missing or None."""
    val = metrics.get(metric_key)
    if val is None:
        return "-"
    if fmt == "pct":
        return f"{round(float(val), 2)}%"
    return round(float(val), 4)


def _build_table_row(model: Dict, target: str = "pv") -> Dict:
    """Buat satu baris tabel sesuai format screenshot"""
    prefix = target.lower()
    model_name = model.get("model_name", "Unknown")
    
    # Metrics are stored inside model["metrics"] dict (flattened structure: pv_test_rmse, wt_test_r2, etc.)
    metrics = model.get("metrics", {})
    
    return {
        "Model Category": "Operational reference" if "ensemble" in model_name.lower() else "Candidate model",
        "Model": model_name,
        "RMSE": _safe_metric(metrics, f"{prefix}_test_rmse"),
        "MAE": "-",  # Belum ada di metrics, bisa dihitung nanti
        "MAPE / sMAPE": _safe_metric(metrics, f"{prefix}_test_smape", "pct"),
        "R²": _safe_metric(metrics, f"{prefix}_test_r2"),
        "Performance Interpretation": "Production reference for endpoint comparison" 
            if "ensemble" in model_name.lower() 
            else f"Candidate model for {target.upper()} forecasting"
    }


def _get_total_rmse(model: Dict) -> float:
    """Get total_test_rmse from model's metrics dict, return inf if missing."""
    val = model.get("metrics", {}).get("total_test_rmse")
    return float(val) if val is not None else float('inf')


def get_benchmarking_tables() -> Dict[str, Any]:
    """Return data siap pakai untuk ke-4 tabel di Reports"""
    data = load_supply_leaderboard()
    models = data.get("all_models", [])
    
    pv_table = []
    wt_table = []
    total_table = []
    ranking_rows = []

    for model in models:
        metrics = model.get("metrics", {})
        model_name = model.get("model_name", "Unknown")
        
        # Tabel PV (Table 9)
        pv_table.append(_build_table_row(model, "pv"))
        
        # Tabel WT (Table 10)
        wt_table.append(_build_table_row(model, "wt"))
        
        # Tabel Total (Table 11) - use metrics dict for total_test_rmse
        total_row = _build_table_row(model, "total")
        total_rmse_val = metrics.get("total_test_rmse")
        total_row["RMSE"] = round(float(total_rmse_val), 4) if total_rmse_val is not None else "-"
        total_table.append(total_row)

        # Untuk Ranking Table (Table 12)
        ranking_rows.append({
            "Candidate Model": model_name,
            "PV Rank": "-",
            "WT Rank": "-",
            "Total-Supply Rank": "-",
            "Aggregate Rank": "-",
            "Candidate-Level Interpretation": "Strong candidate" if "gru" in model_name.lower() else "Competitive candidate"
        })

    # Simple ranking (bisa di-improve nanti)
    # Sort berdasarkan total_test_rmse dari metrics dict
    sorted_models = sorted(
        [m for m in models if m.get("metrics", {}).get("total_test_rmse") is not None],
        key=_get_total_rmse
    )
    
    for i, model in enumerate(sorted_models, 1):
        for row in ranking_rows:
            if row["Candidate Model"] == model["model_name"]:
                row["Total-Supply Rank"] = i
                row["Aggregate Rank"] = round(i, 2)

    return {
        "status": "success",
        "pv_table": pv_table,
        "wt_table": wt_table,
        "total_table": total_table,
        "ranking_table": ranking_rows,
        "operational_reference": data.get("operational_reference")
    }


# Test
if __name__ == "__main__":
    result = get_benchmarking_tables()
    print(json.dumps(result, indent=2, default=str)[:2000])  # print sebagian
