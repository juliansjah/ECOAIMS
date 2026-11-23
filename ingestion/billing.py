
import pandas as pd
import numpy as np
from typing import Any, Dict, List, Optional, Union
from datetime import datetime, timedelta

def convert_billing_period(df: pd.DataFrame, config: Dict[str, Any]) -> pd.DataFrame:
    """
    Convert billing period strings to datetime objects.
    
    config:
        column: name of the period column (e.g., 'PERIODE')
        format: format string (e.g., '%Y%m' for 202301)
    """
    col = config.get("column", "PERIODE")
    fmt = config.get("format", "%Y%m")
    
    if col not in df.columns:
        return df
        
    out = df.copy()
    
    # Try converting to datetime
    out['billing_date'] = pd.to_datetime(out[col], format=fmt, errors='coerce')
    
    # Set to first day of month usually
    out['year'] = out['billing_date'].dt.year
    out['month'] = out['billing_date'].dt.month
    
    return out

def handle_billing_anomalies(df: pd.DataFrame, config: Dict[str, Any]) -> pd.DataFrame:
    """
    Detect and handle billing anomalies (e.g., negative usage, extreme spikes).
    
    config:
        usage_col: column name for usage (kWh)
        cost_col: column name for cost (Rp)
        threshold_z: z-score threshold for outliers
    """
    usage_col = config.get("usage_col", "PEMAKAIAN_KWH")
    cost_col = config.get("cost_col", "TAGIHAN_RP")
    threshold = config.get("threshold_z", 3.0)
    
    out = df.copy()
    
    # Basic checks
    if usage_col in out.columns:
        # Negative usage is impossible -> set to NaN or 0
        out.loc[out[usage_col] < 0, usage_col] = np.nan
        
    if cost_col in out.columns:
        out.loc[out[cost_col] < 0, cost_col] = np.nan
        
    return out

def generate_synthetic_billing(start_date: str, end_date: str, num_customers: int, config: Dict[str, Any]) -> pd.DataFrame:
    """
    Generate synthetic billing data for testing or imputation.
    
    config:
        base_usage: mean usage
        usage_std: usage standard deviation
        trend: monthly trend factor
        seasonality: seasonality factor
    """
    dates = pd.date_range(start=start_date, end=end_date, freq='MS')
    customer_ids = [f"CUST_{i:04d}" for i in range(num_customers)]
    
    base_usage = config.get("base_usage", 200)
    usage_std = config.get("usage_std", 50)
    
    data = []
    
    for date in dates:
        month_factor = 1.0 + 0.1 * np.sin(2 * np.pi * date.month / 12)  # Simple seasonality
        
        for cust_id in customer_ids:
            # Random usage with some consistency per customer (could use seed based on cust_id)
            usage = max(0, np.random.normal(base_usage, usage_std) * month_factor)
            cost = usage * 1444.70  # Approx TDL
            
            data.append({
                "ID_PELANGGAN": cust_id,
                "PERIODE": date.strftime("%Y%m"),
                "PEMAKAIAN_KWH": round(usage, 2),
                "TAGIHAN_RP": round(cost, 2),
                "year": date.year,
                "month": date.month
            })
            
    return pd.DataFrame(data)
