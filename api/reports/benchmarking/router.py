from fastapi import APIRouter, HTTPException
from pathlib import Path
import json
from typing import Dict, Any

router = APIRouter(tags=["reports"])
v1_router = APIRouter(tags=["reports"])

# Path absolut relatif terhadap lokasi file router ini
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
_BENCHMARKING_JSON = _PROJECT_ROOT / "supply_forecasting" / "artifacts" / "benchmarking_summary.json"

@router.get("/api/reports/benchmarking-summary", response_model=Dict[str, Any])
@v1_router.get("/api/v1/reports/benchmarking-summary", response_model=Dict[str, Any])
async def get_benchmarking_summary():
    """SSOT Benchmarking Summary untuk Reports Tab"""
    if not _BENCHMARKING_JSON.exists():
        raise HTTPException(
            status_code=404,
            detail=f"File not found: {_BENCHMARKING_JSON}"
        )
    try:
        return json.loads(_BENCHMARKING_JSON.read_text(encoding="utf-8"))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/api/reports/benchmarking-results", response_model=Dict[str, Any])
@v1_router.get("/api/v1/reports/benchmarking-results", response_model=Dict[str, Any])
async def get_benchmarking_results():
    """Full benchmarking results with all tables (PV, WT, Total, Ranking)."""
    try:
        from api.reports.benchmarking.data import get_benchmarking_data
        data = get_benchmarking_data()
        return data.model_dump()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@v1_router.get("/api/v1/reports/benchmarking-results/{target}", response_model=Dict[str, Any])
async def get_benchmarking_results_by_target(target: str):
    """Single-target benchmarking results. target: pv | wt | total | ranking"""
    valid_targets = {"pv", "wt", "total", "ranking"}
    if target not in valid_targets:
        raise HTTPException(
            status_code=404,
            detail=f"Invalid target '{target}'. Must be one of: {sorted(valid_targets)}"
        )
    try:
        from api.reports.benchmarking.data import get_benchmarking_data
        data = get_benchmarking_data()
        dumped = data.model_dump()
        target_key_map = {
            "pv":      "pv_table",
            "wt":      "wt_table",
            "total":   "total_table",
            "ranking": "candidate_only_ranking",
        }
        key = target_key_map[target]
        return {
            "version":  "v1",
            "target":   target,
            "metadata": dumped.get("metadata"),
            "data":     {**dumped.get(key, {}), "target": target},
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
