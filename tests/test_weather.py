
import pytest
import pandas as pd
import numpy as np
from preprocessing.weather import convert_timestamp, interpolate_weather_data, aggregate_weather_data, add_statistical_features

def test_convert_timestamp():
    df = pd.DataFrame({
        "timestamp": ["2023-01-01 10:00:00", "2023-01-01 11:00:00"],
        "temp": [25, 26]
    })
    
    # Test UTC to Asia/Jakarta conversion
    config = {
        "column": "timestamp",
        "timezone_from": "UTC",
        "timezone_to": "Asia/Jakarta"
    }
    
    out = convert_timestamp(df, config)
    
    assert "year" in out.columns
    assert "hour" in out.columns
    # UTC 10:00 is Jakarta 17:00
    assert out["timestamp"].dt.hour.iloc[0] == 17

def test_interpolate_weather_data():
    df = pd.DataFrame({
        "timestamp": pd.date_range("2023-01-01", periods=5, freq="h"),
        "temp": [20, np.nan, 22, np.nan, 24]
    })
    
    config = {"method": "linear"}
    out = interpolate_weather_data(df, config)
    
    assert out["temp"].isnull().sum() == 0
    assert out["temp"].iloc[1] == 21.0

def test_aggregate_weather_data():
    df = pd.DataFrame({
        "timestamp": pd.date_range("2023-01-01", periods=48, freq="h"),
        "temp": [20] * 24 + [30] * 24
    })
    
    config = {
        "freq": "D",
        "agg_funcs": {"temp": "mean"}
    }
    
    out = aggregate_weather_data(df, config)
    
    assert len(out) == 2
    assert out["temp"].iloc[0] == 20.0
    assert out["temp"].iloc[1] == 30.0

def test_add_statistical_features():
    df = pd.DataFrame({
        "temp": [1, 2, 3, 4, 5]
    })
    
    config = {
        "window": 3,
        "columns": ["temp"],
        "stats": ["mean"]
    }
    
    out = add_statistical_features(df, config)
    
    assert "temp_roll_mean_3" in out.columns
    # First two should be NaN because window=3
    assert pd.isna(out["temp_roll_mean_3"].iloc[0])
    assert pd.isna(out["temp_roll_mean_3"].iloc[1])
    assert out["temp_roll_mean_3"].iloc[2] == 2.0  # (1+2+3)/3
