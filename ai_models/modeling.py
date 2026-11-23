
import pandas as pd
from typing import Any, Dict, Tuple, Optional

def split_train_test(df: pd.DataFrame, target_col: str, train_ratio: float = 0.8) -> Tuple[pd.DataFrame, pd.Series, pd.DataFrame, pd.Series]:
    """
    Split time-series data into training and testing sets.
    
    Args:
        df: Input DataFrame
        target_col: Name of the target variable column
        train_ratio: Ratio of data to use for training (0.0 to 1.0)
        
    Returns:
        (X_train, y_train, X_test, y_test)
    """
    if df.empty:
        raise ValueError("Input DataFrame is empty")
        
    if target_col not in df.columns:
        raise ValueError(f"Target column '{target_col}' not found in DataFrame")
        
    data = df.copy()
    if isinstance(data.index, pd.DatetimeIndex):
        data = data.sort_index()
    elif "timestamp" in data.columns:
        ts = pd.to_datetime(data["timestamp"], errors="coerce")
        data = data.assign(_ts=ts).sort_values("_ts").drop(columns=["_ts"])
    elif all(c in data.columns for c in ["YEAR", "MO", "DY", "HR"]):
        ts = pd.to_datetime(
            {
                "year": pd.to_numeric(data["YEAR"], errors="coerce"),
                "month": pd.to_numeric(data["MO"], errors="coerce"),
                "day": pd.to_numeric(data["DY"], errors="coerce"),
                "hour": pd.to_numeric(data["HR"], errors="coerce"),
            },
            errors="coerce",
        )
        data = data.assign(_ts=ts).sort_values("_ts").drop(columns=["_ts"])
    data = data.reset_index(drop=True)
    
    n = len(data)
    train_size = int(n * train_ratio)
    
    train_df = data.iloc[:train_size]
    test_df = data.iloc[train_size:]
    
    X_train = train_df.drop(columns=[target_col])
    y_train = train_df[target_col]
    
    X_test = test_df.drop(columns=[target_col])
    y_test = test_df[target_col]
    
    return X_train, y_train, X_test, y_test

def create_optimization_dataset(df: pd.DataFrame, target_col: str) -> pd.DataFrame:
    """
    Prepare dataset for optimization pipeline (e.g., ensure no missing values in features).
    """
    # Simple pass-through for now, can add specific checks
    return df.copy()
