import pandas as pd
from validation.schema_validator import validate_schema


def test_validate_schema_success():
    df = pd.DataFrame({
        "timestamp": pd.date_range("2024-01-01", periods=3, freq="h"),
        "GHI": [0.1, 0.2, 0.3],
        "wind_speed": [2.0, 3.0, 4.0]
    })
    report = validate_schema(
        df,
        required_columns=["timestamp", "GHI", "wind_speed"],
        dtype_map={"GHI": "numeric", "wind_speed": "float", "timestamp": "datetime"},
        timestamp_col="timestamp"
    )
    assert report["is_valid"] is True
    assert report["missing_columns"] == []
    assert report["timestamp_check"]["invalid_count"] == 0


def test_validate_schema_fail_on_missing_and_dtype():
    df = pd.DataFrame({
        "timestamp": ["bad-ts", "2024-01-01 01:00:00"],
        "GHI": ["a", "b"]
    })
    report = validate_schema(
        df,
        required_columns=["timestamp", "GHI", "wind_speed"],
        dtype_map={"GHI": "numeric", "timestamp": "datetime"},
        timestamp_col="timestamp"
    )
    assert report["is_valid"] is False
    assert "wind_speed" in report["missing_columns"]
    assert "GHI" in report["dtype_mismatches"]
    assert report["timestamp_check"]["invalid_count"] >= 1
