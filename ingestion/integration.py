
import pandas as pd
from typing import Any, Dict, List, Optional, Union

def align_datasets(df1: pd.DataFrame, df2: pd.DataFrame, config: Dict[str, Any]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Align two datasets (e.g., NASA and PLN) based on time keys.
    
    config:
        on: list of columns to join on (e.g., ['year', 'month'])
        how: join type (inner, outer, left, right)
        suffixes: tuple of suffixes to apply to overlapping columns
    """
    on = config.get("on", ["year", "month"])
    how = config.get("how", "inner")
    suffixes = config.get("suffixes", ("_nasa", "_pln"))
    
    # Ensure join keys exist in both dataframes
    missing_cols1 = [c for c in on if c not in df1.columns]
    missing_cols2 = [c for c in on if c not in df2.columns]
    
    if missing_cols1 or missing_cols2:
        # Log warning or raise error
        print(f"Missing columns for join: {missing_cols1} in df1, {missing_cols2} in df2")
        return df1, df2
        
    merged = pd.merge(df1, df2, on=on, how=how, suffixes=suffixes)
    
    return merged

def check_temporal_alignment(df: pd.DataFrame, time_col: str, freq: str = 'H') -> Dict[str, Any]:
    """
    Check for missing timestamps or gaps in time series.
    
    time_col: name of timestamp column
    freq: expected frequency (e.g., 'H' for hourly)
    """
    if time_col not in df.columns:
        return {"status": "error", "message": "Timestamp column not found"}
        
    timestamps = pd.to_datetime(df[time_col]).sort_values()
    
    if timestamps.empty:
        return {"status": "empty"}
        
    full_range = pd.date_range(start=timestamps.min(), end=timestamps.max(), freq=freq)
    missing = full_range.difference(timestamps)
    
    return {
        "start": timestamps.min(),
        "end": timestamps.max(),
        "expected_count": len(full_range),
        "actual_count": len(timestamps),
        "missing_count": len(missing),
        "missing_timestamps": missing.tolist()[:10]  # Show first 10 missing
    }
