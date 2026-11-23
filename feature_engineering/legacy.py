
import pandas as pd
import numpy as np
from typing import Any, Dict, List, Optional, Union

def _select_numeric(df: pd.DataFrame, cols: Optional[List[str]]) -> List[str]:
    """Helper to select numeric columns."""
    if cols:
        return [c for c in cols if c in df.columns]
    return df.select_dtypes(include=[np.number]).columns.tolist()

def normalize_features(df: pd.DataFrame, config: Dict[str, Any]) -> pd.DataFrame:
    """
    Normalize features (minmax, zscore, robust).
    
    config:
        method: 'minmax', 'zscore', 'robust'
        columns: list of columns to normalize
    """
    if not config:
        return df
        
    method = str(config.get("method", "")).lower()
    cols = config.get("columns")
    
    target_cols = _select_numeric(df, cols if isinstance(cols, list) else None)
    
    if not target_cols:
        return df
        
    out = df.copy()
    
    if method == "zscore":
        mean = out[target_cols].mean()
        std = out[target_cols].std(ddof=0).replace(0, np.nan)
        out[target_cols] = (out[target_cols] - mean) / std
        return out
        
    if method == "minmax":
        mn = out[target_cols].min()
        mx = out[target_cols].max()
        denom = (mx - mn).replace(0, np.nan)
        out[target_cols] = (out[target_cols] - mn) / denom
        return out
        
    if method == "robust":
        q1 = out[target_cols].quantile(0.25)
        q3 = out[target_cols].quantile(0.75)
        iqr = (q3 - q1).replace(0, np.nan)
        median = out[target_cols].median()
        out[target_cols] = (out[target_cols] - median) / iqr
        return out
        
    return df

def transform_features(df: pd.DataFrame, config: Dict[str, Any]) -> pd.DataFrame:
    """
    Apply mathematical transformations to features.
    
    config:
        transforms: list of dicts with {kind, source, target, ...}
    """
    transforms = config.get("transforms", [])
    if not isinstance(transforms, list) or not transforms:
        return df
        
    out = df.copy()
    
    for t in transforms:
        kind = str(t.get("kind", "")).lower()
        src = t.get("source")
        dst = t.get("target") or src
        
        if src not in out.columns:
            continue
            
        s = out[src]
        
        try:
            if kind == "log1p":
                out[dst] = np.log1p(pd.to_numeric(s, errors="coerce"))
            elif kind == "sqrt":
                out[dst] = np.sqrt(pd.to_numeric(s, errors="coerce").clip(lower=0))
            elif kind == "clip":
                lo = t.get("min", -np.inf)
                hi = t.get("max", np.inf)
                out[dst] = pd.to_numeric(s, errors="coerce").clip(lower=lo, upper=hi)
            elif kind == "to_numeric":
                out[dst] = pd.to_numeric(s, errors="coerce")
            elif kind == "binning":
                bins = t.get("bins", 5)
                labels = t.get("labels", False)
                out[dst] = pd.cut(pd.to_numeric(s, errors="coerce"), bins=bins, labels=labels)
            else:
                # Log warning
                pass
        except Exception as e:
            print(f"Error transforming {src} with {kind}: {e}")
            
    return out
