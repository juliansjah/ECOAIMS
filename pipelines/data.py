import os
import logging
from typing import Optional, Tuple, List
import pandas as pd
import numpy as np
from preprocessing.simple_pipeline import preprocess

logger = logging.getLogger(__name__)

def _normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]
    return df

def _detect_time_key(cols: List[str]) -> Optional[str]:
    candidates = ["datetime", "timestamp", "date", "period", "time", "year"]
    for c in candidates:
        if c in cols:
            return c
    return None

def _coerce_datetime(df: pd.DataFrame, key: str) -> pd.DataFrame:
    out = df.copy()
    if key in out.columns:
        if key == "year":
            out["year"] = pd.to_numeric(out["year"], errors="coerce").astype("Int64")
        else:
            out[key] = pd.to_datetime(out[key], errors="coerce", utc=True, infer_datetime_format=True)
    return out

def _basic_validations(df: pd.DataFrame, name: str) -> dict:
    report = {}
    report["rows"] = int(len(df))
    report["cols"] = int(len(df.columns))
    report["nulls_pct"] = df.isna().mean().round(4).to_dict()
    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    report["numeric_cols"] = numeric_cols
    report["non_numeric_cols"] = [c for c in df.columns if c not in numeric_cols]
    dup_rows = int(df.duplicated().sum())
    report["duplicate_rows"] = dup_rows
    if dup_rows > 0:
        logger.warning("%s has %d duplicate rows", name, dup_rows)
    return report

def load_csv(path: str, expected_min_cols: int = 2, name: Optional[str] = None, nrows: Optional[int] = None, chunksize: Optional[int] = None):
    p = os.path.abspath(path)
    if not os.path.exists(p):
        raise FileNotFoundError(p)
    if chunksize:
        iterator = pd.read_csv(p, chunksize=chunksize)
        first = next(iterator)
        first = _normalize_columns(first)
        key = _detect_time_key(first.columns.tolist())
        first = _coerce_datetime(first, key) if key else first
        rep_first = _basic_validations(first, name or os.path.basename(p))
        rep_first["time_key"] = key
        rep_first["path"] = p
        def gen():
            yield first
            for chunk in iterator:
                yield chunk
        return gen(), rep_first
    df = pd.read_csv(p, nrows=nrows)
    df = _normalize_columns(df)
    if len(df.columns) < expected_min_cols:
        raise ValueError("insufficient_columns")
    key = _detect_time_key(df.columns.tolist())
    df = _coerce_datetime(df, key) if key else df
    rep = _basic_validations(df, name or os.path.basename(p))
    rep["time_key"] = key
    rep["path"] = p
    return df, rep

def align_and_merge(demand: pd.DataFrame, supply: pd.DataFrame, demand_name: str = "demand", supply_name: str = "supply") -> Tuple[pd.DataFrame, dict]:
    d = demand.copy()
    s = supply.copy()
    d_cols = d.columns.tolist()
    s_cols = s.columns.tolist()
    keys = None
    for k in ["datetime", "timestamp", "date", "period", "time"]:
        if k in d_cols and k in s_cols:
            keys = [k]
            break
    if keys is None:
        granular = [c for c in ["year", "mo", "dy", "hr"] if c in d_cols and c in s_cols]
        keys = granular if granular else None
    if keys is None:
        d["key_index"] = d.index
        s["key_index"] = s.index
        keys = ["key_index"]
    d_renamed = {c: f"{demand_name}_{c}" for c in d.columns if c not in keys}
    s_renamed = {c: f"{supply_name}_{c}" for c in s.columns if c not in keys}
    d = d.rename(columns=d_renamed)
    s = s.rename(columns=s_renamed)
    merged = pd.merge(d, s, on=keys, how="outer", sort=True, validate="m:m", indicator=True)
    metrics = {}
    metrics["merge_keys"] = keys
    metrics["rows_demand"] = int(len(demand))
    metrics["rows_supply"] = int(len(supply))
    metrics["rows_merged"] = int(len(merged))
    if "_merge" in merged.columns:
        metrics["left_only"] = int((merged["_merge"] == "left_only").sum())
        metrics["right_only"] = int((merged["_merge"] == "right_only").sum())
        merged = merged.drop(columns=["_merge"])
    else:
        metrics["left_only"] = 0
        metrics["right_only"] = 0
    return merged, metrics

def compute_summary(df: pd.DataFrame) -> dict:
    out = {}
    numeric = df.select_dtypes(include=[np.number])
    out["count"] = int(len(df))
    out["numeric_cols"] = numeric.columns.tolist()
    out["describe"] = numeric.describe().to_dict()
    if numeric.shape[1] >= 2:
        corr = numeric.corr(numeric_only=True).round(4)
        out["correlation"] = corr.to_dict()
    else:
        out["correlation"] = {}
    return out

def _file_size(path: str) -> int:
    try:
        return os.path.getsize(path)
    except Exception:
        return 0

def _streaming_summary(it) -> dict:
    count_rows = 0
    sums = None
    mins = None
    maxs = None
    counts = None
    numeric_cols = None
    for chunk in it:
        chunk = _normalize_columns(chunk)
        num = chunk.select_dtypes(include=[np.number])
        if num.empty:
            continue
        if numeric_cols is None:
            numeric_cols = num.columns
            sums = pd.Series(0.0, index=numeric_cols)
            mins = pd.Series(np.inf, index=numeric_cols)
            maxs = pd.Series(-np.inf, index=numeric_cols)
            counts = pd.Series(0, index=numeric_cols)
        num = num[numeric_cols]
        valid = num.notna()
        counts += valid.sum()
        sums += num.fillna(0).sum()
        mins = pd.concat([mins, num.min()], axis=1).min(axis=1)
        maxs = pd.concat([maxs, num.max()], axis=1).max(axis=1)
        count_rows += len(chunk)
    out = {}
    out["count"] = int(count_rows)
    out["numeric_cols"] = [] if numeric_cols is None else list(numeric_cols)
    if numeric_cols is None:
        out["describe"] = {}
    else:
        means = (sums / counts.replace(0, np.nan)).to_dict()
        out["describe"] = {
            "count": counts.to_dict(),
            "mean": means,
            "min": mins.replace(np.inf, np.nan).to_dict(),
            "max": maxs.replace(-np.inf, np.nan).to_dict(),
        }
    out["correlation"] = {}
    return out


def _is_streaming_enabled(demand_path: str, supply_path: str) -> bool:
    size_d = _file_size(demand_path)
    size_s = _file_size(supply_path)
    threshold = int(os.getenv("ECOAIMS_STREAM_THRESHOLD_MB", "200")) * 1024 * 1024
    env_streaming = os.getenv("ECOAIMS_STREAMING", "").lower() in ["1", "true", "yes"]
    return (size_d + size_s) > threshold or env_streaming


def _build_pipeline_result(
    demand_report: dict,
    supply_report: dict,
    merge_report: dict,
    summary: dict,
    merged_df: Optional[pd.DataFrame],
) -> dict:
    return {
        "demand_report": demand_report,
        "supply_report": supply_report,
        "merge_report": merge_report,
        "summary": summary,
        "merged_df": merged_df,
    }


def _run_streaming_pipeline(demand_path: str, supply_path: str) -> dict:
    chunksize = int(os.getenv("ECOAIMS_CHUNK_ROWS", "100000"))
    d_it, d_rep = load_csv(demand_path, name="demand", chunksize=chunksize)
    s_it, s_rep = load_csv(supply_path, name="supply", chunksize=chunksize)
    logger.info("streaming_mode")
    d_sum = _streaming_summary(d_it)
    s_sum = _streaming_summary(s_it)
    merge_report = {"mode": "streaming_skipped_merge"}
    summary = {"demand_summary": d_sum, "supply_summary": s_sum}
    return _build_pipeline_result(d_rep, s_rep, merge_report, summary, None)


def _run_full_pipeline(demand_path: str, supply_path: str, preprocess_config: Optional[dict] = None) -> dict:
    d_df, d_rep = load_csv(demand_path, name="demand")
    logger.info("loading_supply")
    s_df, s_rep = load_csv(supply_path, name="supply")
    if preprocess_config:
        d_df = preprocess(d_df, preprocess_config.get("demand"))
        s_df = preprocess(s_df, preprocess_config.get("supply"))
    logger.info("merging")
    merged, m_rep = align_and_merge(d_df, s_df)
    if preprocess_config:
        merged = preprocess(merged, preprocess_config.get("merged"))
    logger.info("summary")
    summary = compute_summary(merged)
    return _build_pipeline_result(d_rep, s_rep, m_rep, summary, merged)

def pipeline(demand_path: str, supply_path: str, preprocess_config: Optional[dict] = None) -> dict:
    logger.info("loading_demand")
    if _is_streaming_enabled(demand_path, supply_path):
        return _run_streaming_pipeline(demand_path, supply_path)
    return _run_full_pipeline(demand_path, supply_path, preprocess_config=preprocess_config)
