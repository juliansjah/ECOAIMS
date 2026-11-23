import os
import pandas as pd
from data_pipeline import pipeline

def test_pipeline_nonstreaming(tmp_path, monkeypatch):
    d = pd.DataFrame({
        "year": [2020, 2020, 2021],
        "val_d": [1.0, 2.0, 3.0],
    })
    s = pd.DataFrame({
        "year": [2020, 2021, 2022],
        "val_s": [10.0, 20.0, 30.0],
    })
    d_path = tmp_path / "d.csv"
    s_path = tmp_path / "s.csv"
    d.to_csv(d_path, index=False)
    s.to_csv(s_path, index=False)
    monkeypatch.setenv("ECOAIMS_STREAMING", "0")
    res = pipeline(str(d_path), str(s_path))
    assert "demand_report" in res
    assert "supply_report" in res
    assert "merge_report" in res
    assert "summary" in res
    assert res["merged_df"] is not None
    assert res["merge_report"]["rows_merged"] >= 3

def test_pipeline_streaming(tmp_path, monkeypatch):
    d = pd.DataFrame({
        "year": list(range(1000)),
        "val_d": list(range(1000)),
    })
    s = pd.DataFrame({
        "year": list(range(1000)),
        "val_s": list(range(1000)),
    })
    d_path = tmp_path / "d_big.csv"
    s_path = tmp_path / "s_big.csv"
    d.to_csv(d_path, index=False)
    s.to_csv(s_path, index=False)
    monkeypatch.setenv("ECOAIMS_STREAMING", "1")
    res = pipeline(str(d_path), str(s_path))
    assert res["merge_report"]["mode"] == "streaming_skipped_merge"
    assert res["summary"]["demand_summary"]["count"] == 1000
