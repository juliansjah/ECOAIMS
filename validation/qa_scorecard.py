import json
from pathlib import Path
from typing import Dict, Any
import pandas as pd


def build_qa_scorecard_row(
    source: str,
    run_date: str,
    schema_report: Dict[str, Any],
    physical_report: Dict[str, Any],
    flag_summary: Dict[str, Any]
) -> pd.DataFrame:
    missing_columns = schema_report.get("missing_columns", []) or []
    dtype_mismatches = schema_report.get("dtype_mismatches", {}) or {}
    timestamp_check = schema_report.get("timestamp_check", {}) or {}
    violations = physical_report.get("violations", {}) or {}
    row = {
        "run_date": str(run_date),
        "source": str(source),
        "schema_is_valid": bool(schema_report.get("is_valid", False)),
        "schema_missing_columns_count": int(len(missing_columns)),
        "schema_missing_columns": json.dumps(missing_columns, ensure_ascii=False),
        "schema_dtype_mismatches_count": int(len(dtype_mismatches)),
        "schema_dtype_mismatches": json.dumps(dtype_mismatches, ensure_ascii=False),
        "schema_timestamp_exists": bool(timestamp_check.get("exists", False)),
        "schema_timestamp_invalid_count": int(timestamp_check.get("invalid_count", 0) or 0),
        "physical_is_valid": bool(physical_report.get("is_valid", False)),
        "physical_violations_count": int(len(violations)),
        "physical_violations": json.dumps(violations, ensure_ascii=False),
        "flag_clean": int(flag_summary.get("clean", 0)),
        "flag_imputed": int(flag_summary.get("imputed", 0)),
        "flag_outlier": int(flag_summary.get("outlier", 0)),
        "flag_suspect": int(flag_summary.get("suspect", 0)),
        "flag_total": int(flag_summary.get("total", 0)),
    }
    return pd.DataFrame([row])


def _upsert_scorecard_frame(scorecard_df: pd.DataFrame, existing: pd.DataFrame | None = None) -> pd.DataFrame:
    if existing is not None:
        merged = pd.concat([existing, scorecard_df], ignore_index=True)
    else:
        merged = scorecard_df.copy()
    keep_cols = [c for c in ["run_date", "source"] if c in merged.columns]
    if "run_date" in merged.columns:
        merged["run_date"] = merged["run_date"].astype(str)
    if "source" in merged.columns:
        merged["source"] = merged["source"].astype(str)
    if keep_cols:
        merged = merged.drop_duplicates(subset=keep_cols, keep="last")
    merged = merged.reset_index(drop=True)
    return merged


def upsert_scorecard_csv(scorecard_df: pd.DataFrame, output_csv_path: str) -> pd.DataFrame:
    target = Path(output_csv_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        existing = pd.read_csv(target, dtype={"run_date": str, "source": str})
        merged = _upsert_scorecard_frame(scorecard_df, existing=existing)
    else:
        merged = _upsert_scorecard_frame(scorecard_df, existing=None)
    merged.to_csv(target, index=False)
    return merged


def upsert_scorecard_json(scorecard_df: pd.DataFrame, output_json_path: str) -> pd.DataFrame:
    target = Path(output_json_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        with open(target, "r", encoding="utf-8") as f:
            payload = json.load(f)
        existing_records = payload if isinstance(payload, list) else []
        existing = pd.DataFrame(existing_records)
        merged = _upsert_scorecard_frame(scorecard_df, existing=existing)
    else:
        merged = _upsert_scorecard_frame(scorecard_df, existing=None)
    with open(target, "w", encoding="utf-8") as f:
        json.dump(merged.to_dict(orient="records"), f, ensure_ascii=False, indent=2)
    return merged
