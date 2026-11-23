import json
import pandas as pd
from validation.qa_scorecard import build_qa_scorecard_row, upsert_scorecard_csv, upsert_scorecard_json


def test_build_qa_scorecard_row_columns():
    schema = {
        "is_valid": True,
        "missing_columns": [],
        "dtype_mismatches": {},
        "timestamp_check": {"exists": True, "invalid_count": 0},
    }
    physical = {"is_valid": True, "violations": {}}
    flags = {"clean": 10, "imputed": 1, "outlier": 2, "suspect": 0, "total": 13}
    row = build_qa_scorecard_row("merged", "20260307", schema, physical, flags)
    expected = {
        "run_date", "source", "schema_is_valid", "schema_missing_columns_count",
        "schema_missing_columns", "schema_dtype_mismatches_count", "schema_dtype_mismatches",
        "schema_timestamp_exists", "schema_timestamp_invalid_count", "physical_is_valid",
        "physical_violations_count", "physical_violations", "flag_clean", "flag_imputed",
        "flag_outlier", "flag_suspect", "flag_total"
    }
    assert set(row.columns) == expected
    assert row.loc[0, "run_date"] == "20260307"
    assert row.loc[0, "source"] == "merged"
    assert row.loc[0, "flag_total"] == 13


def test_upsert_scorecard_csv_deduplicates(tmp_path):
    p = tmp_path / "qa_scorecard_20260307.csv"
    df1 = pd.DataFrame([{"run_date": "20260307", "source": "merged", "flag_total": 1}])
    df2 = pd.DataFrame([{"run_date": "20260307", "source": "merged", "flag_total": 2}])
    upsert_scorecard_csv(df1, str(p))
    out = upsert_scorecard_csv(df2, str(p))
    assert len(out) == 1
    assert int(out.loc[0, "flag_total"]) == 2


def test_upsert_scorecard_json_deduplicates(tmp_path):
    p = tmp_path / "qa_scorecard_20260307.json"
    df1 = pd.DataFrame([{"run_date": "20260307", "source": "merged", "flag_total": 1}])
    df2 = pd.DataFrame([{"run_date": "20260307", "source": "merged", "flag_total": 3}])
    out1 = upsert_scorecard_json(df1, str(p))
    assert len(out1) == 1
    out2 = upsert_scorecard_json(df2, str(p))
    assert len(out2) == 1
    assert int(out2.loc[0, "flag_total"]) == 3
    with open(p, "r", encoding="utf-8") as f:
        payload = json.load(f)
    assert isinstance(payload, list)
    assert len(payload) == 1
    assert int(payload[0]["flag_total"]) == 3
