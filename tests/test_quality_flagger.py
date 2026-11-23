import pandas as pd
from validation.quality_flagger import apply_quality_flags, summarize_quality_flags


def test_apply_quality_flags_priority():
    original = pd.DataFrame({
        "timestamp": pd.date_range("2024-01-01", periods=4, freq="h"),
        "GHI": [0.1, None, 0.3, 0.4],
        "wind_speed": [2.0, 2.2, 2.4, 2.6]
    })
    processed = original.copy()
    processed.loc[1, "GHI"] = 0.2
    outlier_mask = pd.DataFrame(False, index=original.index, columns=["GHI", "wind_speed"])
    outlier_mask.loc[2, "GHI"] = True
    suspect_mask = pd.DataFrame(False, index=original.index, columns=["GHI", "wind_speed"])
    suspect_mask.loc[3, "wind_speed"] = True
    flagged = apply_quality_flags(original, processed, outlier_mask=outlier_mask, suspect_mask=suspect_mask)
    assert flagged.loc[0, "quality_flag"] == "clean"
    assert flagged.loc[1, "quality_flag"] == "imputed"
    assert flagged.loc[2, "quality_flag"] == "outlier"
    assert flagged.loc[3, "quality_flag"] == "suspect"


def test_summarize_quality_flags():
    df = pd.DataFrame({"quality_flag": ["clean", "imputed", "outlier", "suspect", "clean"]})
    summary = summarize_quality_flags(df)
    assert summary["clean"] == 2
    assert summary["imputed"] == 1
    assert summary["outlier"] == 1
    assert summary["suspect"] == 1
    assert summary["total"] == 5
