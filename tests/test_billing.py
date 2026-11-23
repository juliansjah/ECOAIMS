
import pytest
import pandas as pd
import numpy as np
from preprocessing.billing import convert_billing_period, handle_billing_anomalies, generate_synthetic_billing

def test_convert_billing_period():
    df = pd.DataFrame({
        "PERIODE": ["202301", "202302"],
        "cost": [1000, 2000]
    })
    
    config = {
        "column": "PERIODE",
        "format": "%Y%m"
    }
    
    out = convert_billing_period(df, config)
    
    assert "year" in out.columns
    assert "month" in out.columns
    assert out["year"].iloc[0] == 2023
    assert out["month"].iloc[0] == 1

def test_handle_billing_anomalies():
    df = pd.DataFrame({
        "PEMAKAIAN_KWH": [100, -50, 200],
        "TAGIHAN_RP": [1500, 2000, -100]
    })
    
    config = {}
    
    out = handle_billing_anomalies(df, config)
    
    assert pd.isna(out["PEMAKAIAN_KWH"].iloc[1])
    assert pd.isna(out["TAGIHAN_RP"].iloc[2])

def test_generate_synthetic_billing():
    config = {
        "base_usage": 200,
        "usage_std": 20
    }
    
    out = generate_synthetic_billing("2023-01-01", "2023-03-01", 5, config)
    
    # 3 months (Jan, Feb, Mar) * 5 customers = 15 rows
    assert len(out) == 15
    assert "ID_PELANGGAN" in out.columns
    assert "TAGIHAN_RP" in out.columns
