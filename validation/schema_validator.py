import logging
from typing import Dict, Any, List, Optional
import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)


def _dtype_matches(series: pd.Series, expected: str) -> bool:
    e = str(expected).lower().strip()
    if e in ("number", "numeric", "float", "int", "integer"):
        return pd.api.types.is_numeric_dtype(series)
    if e in ("float32", "float64"):
        return pd.api.types.is_float_dtype(series)
    if e in ("int8", "int16", "int32", "int64", "int", "integer"):
        return pd.api.types.is_integer_dtype(series)
    if e in ("datetime", "datetime64", "timestamp"):
        return pd.api.types.is_datetime64_any_dtype(series) or isinstance(series.dtype, pd.DatetimeTZDtype)
    if e in ("string", "str", "object"):
        return pd.api.types.is_string_dtype(series) or pd.api.types.is_object_dtype(series)
    if e in ("bool", "boolean"):
        return pd.api.types.is_bool_dtype(series)
    try:
        return str(series.dtype) == e
    except Exception:
        return False


def validate_schema(
    df: pd.DataFrame,
    required_columns: Optional[List[str]] = None,
    dtype_map: Optional[Dict[str, str]] = None,
    timestamp_col: Optional[str] = "timestamp",
    timestamp_format: Optional[str] = None
) -> Dict[str, Any]:
    required = required_columns or []
    dtypes = dtype_map or {}
    missing_columns = [c for c in required if c not in df.columns]
    dtype_mismatches = {}
    for col, expected in dtypes.items():
        if col not in df.columns:
            continue
        if not _dtype_matches(df[col], expected):
            dtype_mismatches[col] = {
                "expected": expected,
                "actual": str(df[col].dtype)
            }
    timestamp_check = {
        "column": timestamp_col,
        "exists": bool(timestamp_col and timestamp_col in df.columns),
        "invalid_count": 0,
        "valid_ratio": None
    }
    if timestamp_col and timestamp_col in df.columns:
        # Hindari parsing ulang jika sudah bertipe datetime
        src = df[timestamp_col]
        if pd.api.types.is_datetime64_any_dtype(src) or isinstance(src.dtype, pd.DatetimeTZDtype):
            parsed = pd.to_datetime(src, errors="coerce")
        elif timestamp_format:
            parsed = pd.to_datetime(src, format=timestamp_format, errors="coerce")
        else:
            parsed = pd.to_datetime(src, errors="coerce", format="mixed")
        invalid = int(parsed.isna().sum())
        timestamp_check["invalid_count"] = invalid
        timestamp_check["valid_ratio"] = float((~parsed.isna()).mean()) if len(df) > 0 else 1.0
    is_valid = (len(missing_columns) == 0) and (len(dtype_mismatches) == 0)
    if timestamp_col:
        is_valid = is_valid and timestamp_check["exists"] and timestamp_check["invalid_count"] == 0
    return {
        "is_valid": bool(is_valid),
        "row_count": int(len(df)),
        "required_columns": required,
        "missing_columns": missing_columns,
        "dtype_mismatches": dtype_mismatches,
        "timestamp_check": timestamp_check
    }
