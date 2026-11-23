
import pandas as pd
from typing import Dict, Any, Optional
from validation.cleaning import handle_missing_values, filter_data, handle_outliers
from feature_engineering.time_series import FeatureEngineer

def preprocess(df: pd.DataFrame, config: Optional[Dict[str, Any]] = None) -> pd.DataFrame:
    """
    Pipeline praproses sederhana berbasis konfigurasi:
    - filter: rules [{col, op, value}]
    - missing: {method, columns}
    - outliers: {method, columns, factor, action}
    - normalize: {method, columns}
    """
    cfg = config or {}
    out = df.copy()
    if "filter" in cfg:
        out = filter_data(out, cfg["filter"])
    if "missing" in cfg:
        out = handle_missing_values(out, cfg["missing"])
    if "outliers" in cfg:
        out = handle_outliers(out, cfg["outliers"])
    if "normalize" in cfg:
        eng = FeatureEngineer()
        out = eng.normalize_features(out, method=cfg["normalize"].get("method", "minmax"),
                                     columns=cfg["normalize"].get("columns"))
    return out

__all__ = ["preprocess"]
