
import pytest
import pandas as pd
import numpy as np
from preprocessing.cleaning import handle_missing_values, remove_duplicates, filter_data, handle_outliers, generate_quality_report

def test_handle_missing_values():
    df = pd.DataFrame({
        "A": [1, np.nan, 3],
        "B": ["x", "y", "z"]
    })
    
    config = {
        "method": "fill_zero",
        "columns": ["A"]
    }
    
    out = handle_missing_values(df, config)
    
    assert out["A"].iloc[1] == 0.0

def test_remove_duplicates():
    df = pd.DataFrame({
        "A": [1, 1, 2],
        "B": ["x", "x", "z"]
    })
    
    config = {
        "subset": ["A", "B"],
        "keep": "first"
    }
    
    out = remove_duplicates(df, config)
    
    assert len(out) == 2

def test_filter_data():
    df = pd.DataFrame({
        "A": [1, 2, 3, 4, 5],
        "B": ["a", "b", "c", "d", "e"]
    })
    
    config = {
        "rules": [
            {"col": "A", "op": ">", "value": 3}
        ]
    }
    
    out = filter_data(df, config)
    
    assert len(out) == 2
    assert out["A"].iloc[0] == 4

def test_handle_outliers():
    df = pd.DataFrame({
        "A": [1, 2, 3, 4, 100]  # 100 is outlier
    })
    
    config = {
        "method": "iqr",
        "columns": ["A"],
        "action": "clip"
    }
    
    out = handle_outliers(df, config)
    
    # Q1=2, Q3=4, IQR=2. Upper = 4 + 1.5*2 = 7.
    assert out["A"].iloc[4] <= 7
