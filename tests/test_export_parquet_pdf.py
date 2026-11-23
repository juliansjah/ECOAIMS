from pathlib import Path
import pandas as pd
from utils.output_utils import ensure_output_dirs, save_parquet, save_report_pdf

def test_save_parquet_with_schema(tmp_path):
    ensure_output_dirs(str(tmp_path))
    df = pd.DataFrame({"id": [1, 2], "name": ["a", "b"]})
    schema = {"id": "int64", "name": "large_string"}
    p = save_parquet(df, "merged", base=str(tmp_path), compression="zstd", schema=schema)
    assert Path(p).exists()
    assert Path(p).stat().st_size > 0

def test_save_report_pdf(tmp_path):
    ensure_output_dirs(str(tmp_path))
    ctx = {
        "summary_text": "ok",
        "demand_report_df": pd.DataFrame([{"rows": 1}]),
        "supply_report_df": pd.DataFrame([{"rows": 1}]),
        "merge_report_df": pd.DataFrame([{"rows": 1}]),
    }
    p = save_report_pdf(ctx, name="report", base=str(tmp_path), template_path=None)
    assert Path(p).exists()
    assert Path(p).stat().st_size > 0
