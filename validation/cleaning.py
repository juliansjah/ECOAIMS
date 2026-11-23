
import pandas as pd
import numpy as np
from typing import Any, Dict, List, Optional, Union

def _select_numeric(df: pd.DataFrame, cols: Optional[List[str]]) -> List[str]:
    """Helper to select numeric columns."""
    if cols:
        return [c for c in cols if c in df.columns]
    return df.select_dtypes(include=[np.number]).columns.tolist()

def handle_missing_values(df: pd.DataFrame, config: Dict[str, Any]) -> pd.DataFrame:
    """
    Handle missing values based on configuration.
    
    config:
        method: drop_rows, fill_constant, fill_mean, fill_median, fill_zero, ffill, bfill
        columns: list of columns to apply to (optional, default all)
        value: value for fill_constant
    """
    if not config:
        return df
        
    method = str(config.get("method", "")).lower()
    cols = config.get("columns")
    
    # If columns specified, verify they exist
    columns = [c for c in cols if c in df.columns] if isinstance(cols, list) else None
    
    out = df.copy()
    
    if method == "drop_rows":
        return out.dropna(subset=columns)
        
    if method == "fill_constant":
        value = config.get("value", 0)
        if columns:
            out[columns] = out[columns].fillna(value)
        else:
            out = out.fillna(value)
        return out
        
    if method in ("fill_mean", "fill_median", "fill_zero"):
        # Select numeric columns from the target columns (or all if columns is None)
        target_cols = _select_numeric(out, columns)
        
        if not target_cols:
            return out
            
        if method == "fill_zero":
            out[target_cols] = out[target_cols].fillna(0)
            return out
            
        # Calculate stats only on numeric columns
        stats = out[target_cols].mean() if method == "fill_mean" else out[target_cols].median()
        out[target_cols] = out[target_cols].fillna(stats)
        return out
        
    if method in ("ffill", "bfill"):
        if columns:
            out[columns] = out[columns].ffill() if method == "ffill" else out[columns].bfill()
        else:
            out = out.ffill() if method == "ffill" else out.bfill()
        return out
        
    # If method not recognized or empty, return original
    return df

def remove_duplicates(df: pd.DataFrame, config: Dict[str, Any]) -> pd.DataFrame:
    """
    Remove duplicate rows.
    
    config:
        subset: list of columns to consider for duplicates
        keep: 'first', 'last', or False (drop all)
    """
    if not config.get("enabled", True):
        return df
        
    subset = config.get("subset")
    keep = config.get("keep", "first")
    
    return df.drop_duplicates(subset=subset, keep=keep)

def filter_data(df: pd.DataFrame, config: Dict[str, Any]) -> pd.DataFrame:
    """
    Filter rows based on conditions.
    
    config:
        rules: list of dicts with {col, op, value}
    """
    rules = config.get("rules", [])
    if not isinstance(rules, list) or not rules:
        return df
        
    out = df.copy()
    mask = pd.Series(True, index=out.index)
    
    for r in rules:
        col = r.get("col")
        op = str(r.get("op", "")).strip()
        val = r.get("value")
        
        if col not in out.columns:
            continue
            
        s = out[col]
        
        if op == "==":
            m = s == val
        elif op == "!=":
            m = s != val
        elif op == ">":
            m = s > val
        elif op == ">=":
            m = s >= val
        elif op == "<":
            m = s < val
        elif op == "<=":
            m = s <= val
        elif op == "in":
            m = s.isin(val if isinstance(val, list) else [val])
        elif op == "not_in":
            m = ~s.isin(val if isinstance(val, list) else [val])
        elif op == "between":
            if not isinstance(val, list) or len(val) != 2:
                # Log warning or skip
                continue
            m = s.between(val[0], val[1])
        else:
            continue
            
        mask &= m.fillna(False)
        
    return out.loc[mask]

def handle_outliers(df: pd.DataFrame, config: Dict[str, Any]) -> pd.DataFrame:
    """
    Handle outliers using IQR method.
    
    config:
        method: 'iqr'
        columns: list of columns to check
        factor: multiplier for IQR (default 1.5)
        action: 'clip' or 'remove' (default 'clip')
    """
    if not config:
        return df
        
    method = config.get("method", "iqr")
    if method != "iqr":
        return df
        
    cols = config.get("columns")
    target_cols = _select_numeric(df, cols if isinstance(cols, list) else None)
    
    if not target_cols:
        return df
        
    factor = config.get("factor", 1.5)
    action = config.get("action", "clip")
    
    out = df.copy()
    
    for col in target_cols:
        Q1 = out[col].quantile(0.25)
        Q3 = out[col].quantile(0.75)
        IQR = Q3 - Q1
        lower_bound = Q1 - (factor * IQR)
        upper_bound = Q3 + (factor * IQR)
        
        if action == "remove":
            out = out[(out[col] >= lower_bound) & (out[col] <= upper_bound)]
        elif action == "clip":
            out[col] = out[col].clip(lower=lower_bound, upper=upper_bound)
            
    return out

def generate_quality_report(df: pd.DataFrame) -> Dict[str, Any]:
    """
    Generate a data quality report.
    """
    report = {
        "rows": len(df),
        "columns": len(df.columns),
        "missing_values": df.isnull().sum().to_dict(),
        "duplicates": df.duplicated().sum(),
        "dtypes": {k: str(v) for k, v in df.dtypes.items()}
    }
    return report
