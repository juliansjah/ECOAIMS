import pandas as pd
import numpy as np
from validation.quality_check import DataValidator

def test_missing_and_outliers_combined():
    idx = pd.date_range("2023-01-01", periods=50, freq="h")
    df = pd.DataFrame({
        "timestamp": idx,
        "A": np.concatenate([np.random.normal(10, 1, 45), np.array([np.nan]*5)]),
        "B": np.concatenate([np.random.normal(5, 0.5, 49), np.array([100])])  # outlier at end
    })
    v = DataValidator()
    df_clean = v.handle_missing_values(df, strategy="auto")
    assert df_clean["A"].isnull().sum() == 0
    mask = v.detect_outliers(df_clean, method="combined", columns=["B"])
    assert int(mask["B"].sum()) >= 1

def test_spike_detection_and_summary():
    idx = pd.date_range("2023-01-01", periods=100, freq="h")
    series = np.random.normal(10, 1, 100)
    series[50] = 30  # sudden spike
    df = pd.DataFrame({"timestamp": idx, "load": series})
    v = DataValidator()
    spikes = v.detect_spikes(df, columns=["load"], window=24, threshold_sigma=3.0)
    assert int(spikes["load"].sum()) >= 1
    summary = v.generate_batch_summary(df, dataset_name="test_batch", output_manager=None)
    assert "missing_pct" in summary and "outliers" in summary
