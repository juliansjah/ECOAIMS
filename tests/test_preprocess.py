import numpy as np
import pandas as pd
from preprocessing.simple_pipeline import preprocess

def test_preprocess_missing_fill_mean_and_filter():
    df = pd.DataFrame({"year": [2020, 2021, 2022], "x": [1.0, np.nan, 3.0]})
    cfg = {
        "filter": {"rules": [{"col": "year", "op": ">=", "value": 2021}]},
        "missing": {"method": "fill_mean", "columns": ["x"]},
    }
    out = preprocess(df, cfg)
    assert out["year"].min() == 2021
    assert out["x"].isna().sum() == 0

def test_preprocess_normalize_zscore():
    df = pd.DataFrame({"a": [1.0, 2.0, 3.0]})
    cfg = {"normalize": {"method": "zscore", "columns": ["a"]}}
    out = preprocess(df, cfg)
    assert abs(out["a"].mean()) < 1e-9
