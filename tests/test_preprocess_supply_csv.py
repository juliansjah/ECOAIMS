"""
Lightweight tests for scripts.preprocess_supply_csv.

Uses a tiny sample CSV in a temporary directory so no external DB or large files
are needed. Does NOT train any model.
"""

import json
import os
import tempfile

import pandas as pd
import pytest

from scripts.preprocess_supply_csv import (
    _read_and_normalize,
    _aggregate_daily,
    _normalize_ghi,
    _compute_physical_estimates,
    _build_manifest,
    COLUMN_MAP,
    DAILY_OUTPUT_COLUMNS,
    run_pipeline,
)

from supply_estimator.config import SupplyPhysicalConfig


# -----------------------------------------------------------
# Sample data: 2 days × 3 hours each (minimal but meaningful)
# -----------------------------------------------------------
SAMPLE_CSV_CONTENT = """YEAR,MO,DY,HR,tipe_hari,musim,ALLSKY_SFC_SW_DWN,CLRSKY_SFC_SW_DWN,ALLSKY_SFC_SW_DNI,ALLSKY_SFC_SW_DIFF,ALLSKY_KT,ALLSKY_SRF_ALB,SZA,T2M,T2MDEW,T2MWET,QV2M,RH2M,PRECTOTCORR,PS,WS10M,WD10M,WS50M,WD50M,WSC
2020,6,1,0,holiday,summer,0,0,0,0,-999,-999,90,25.0,20.0,21.0,15.0,80,0.0,101.0,3.0,180,5.0,180,0
2020,6,1,6,holiday,summer,200,220,150,50,0.8,0.2,30,27.0,21.0,22.0,16.0,75,0.0,101.0,4.0,200,6.0,200,0
2020,6,1,12,holiday,summer,600,650,500,100,0.85,0.15,15,30.0,22.0,23.5,17.0,65,0.0,101.0,5.0,210,7.0,210,0
2020,6,2,0,workday,summer,0,0,0,0,-999,-999,90,24.0,19.0,20.0,14.0,85,0.0,101.0,2.0,170,4.0,170,0
2020,6,2,6,workday,summer,100,120,80,30,0.7,0.25,35,26.0,20.0,21.5,15.5,78,0.0,101.0,3.5,190,5.5,190,0
2020,6,2,12,workday,summer,300,350,200,80,0.75,0.2,20,28.0,21.0,22.5,16.5,70,0.0,101.0,4.5,200,6.5,200,0
"""


@pytest.fixture
def tmp_csv():
    """Create a temporary CSV file with sample data."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
        f.write(SAMPLE_CSV_CONTENT)
        tmp_path = f.name
    yield tmp_path
    os.unlink(tmp_path)


@pytest.fixture
def tmp_output_dir():
    """Create a temporary output directory."""
    path = tempfile.mkdtemp()
    yield path
    for root, dirs, files in os.walk(path, topdown=False):
        for name in files:
            os.remove(os.path.join(root, name))
        for name in dirs:
            os.rmdir(os.path.join(root, name))
    os.rmdir(path)


# ===========================================================
# Unit-style tests for internal functions
# ===========================================================


class TestReadAndNormalize:
    def test_reads_correct_rows(self, tmp_csv):
        df = _read_and_normalize(tmp_csv)
        assert len(df) == 6  # 2 days × 3 hours
        assert "datetime" in df.columns
        assert "date" in df.columns

    def test_columns_renamed(self, tmp_csv):
        df = _read_and_normalize(tmp_csv)
        for canonical in COLUMN_MAP.values():
            assert canonical in df.columns

    def test_missing_file_raises(self):
        with pytest.raises(FileNotFoundError):
            _read_and_normalize("/nonexistent/file.csv")


class TestNormalizeGHI:
    def test_kwh_per_m2_unchanged(self, tmp_csv):
        df = _read_and_normalize(tmp_csv)
        original = df["ghi"].copy()
        df = _normalize_ghi(df, "kWh/m2")
        assert df["ghi"].equals(original)

    def test_wh_per_m2_converted(self, tmp_csv):
        df = _read_and_normalize(tmp_csv)
        # Temporarily scale to Wh/m2
        df["ghi"] = df["ghi"] * 1000.0
        df = _normalize_ghi(df, "Wh/m2")
        # Should be back to same magnitude as original
        assert df["ghi"].max() < 1000


class TestAggregateDaily:
    def test_two_days(self, tmp_csv):
        df = _read_and_normalize(tmp_csv)
        daily = _aggregate_daily(df)
        assert len(daily) == 2  # 2 unique dates

    def test_output_columns(self, tmp_csv):
        df = _read_and_normalize(tmp_csv)
        daily = _aggregate_daily(df)
        for col in [
            "date",
            "ghi_daily",
            "ghi_mean",
            "temperature_mean",
            "valid_records",
            "expected_records",
            "coverage_ratio",
            "day_status",
        ]:
            assert col in daily.columns

    def test_partial_day_status(self, tmp_csv):
        """Only 3 records per day → coverage_ratio = 3/24 = 0.125 → no_data."""
        df = _read_and_normalize(tmp_csv)
        daily = _aggregate_daily(df)
        # 3 records / 24 = 0.125, which is < 0.25
        assert all(status == "no_data" for status in daily["day_status"])
        assert all(daily["coverage_ratio"] == 3.0 / 24.0)


class TestPhysicalEstimates:
    def test_estimates_computed(self, tmp_csv):
        config = SupplyPhysicalConfig()
        df = _read_and_normalize(tmp_csv)
        daily = _aggregate_daily(df)
        daily = _compute_physical_estimates(daily, config)
        assert "pv_physical_kWh_day" in daily.columns
        assert "wt_physical_kWh_day" in daily.columns
        assert "total_physical_supply_kWh_day" in daily.columns
        # With GHI > 0 and wind > 0, estimates should be positive on some days
        assert daily["pv_physical_kWh_day"].sum() > 0
        assert daily["wt_physical_kWh_day"].sum() > 0


class TestManifest:
    def test_manifest_keys(self, tmp_csv, tmp_output_dir):
        config = SupplyPhysicalConfig()
        df = _read_and_normalize(tmp_csv)
        daily = _aggregate_daily(df)
        daily = _compute_physical_estimates(daily, config)
        manifest = _build_manifest(
            tmp_csv, df, daily, exec_time_s=0.5, ghi_unit="kWh/m2", config=config
        )
        for key in [
            "input_path",
            "input_rows",
            "output_days",
            "date_start",
            "date_end",
            "missing_values_per_column",
            "duplicate_timestamps",
            "pv_params",
            "wt_params",
            "execution_time_seconds",
        ]:
            assert key in manifest, f"Missing key: {key}"


# ===========================================================
# Integration-style test for run_pipeline
# ===========================================================


class TestRunPipeline:
    def test_full_pipeline_creates_outputs(self, tmp_csv, tmp_output_dir):
        result = run_pipeline(
            input_path=tmp_csv,
            output_dir=tmp_output_dir,
            ghi_unit="kWh/m2",
        )
        # Check CSV exists
        assert os.path.isfile(result["csv_path"])
        df_out = pd.read_csv(result["csv_path"])
        # Should have all expected columns
        for col in DAILY_OUTPUT_COLUMNS:
            assert col in df_out.columns, f"Missing output column: {col}"
        # Should have 2 days
        assert len(df_out) == 2

        # Check manifest exists
        assert os.path.isfile(result["manifest_path"])
        with open(result["manifest_path"]) as f:
            manifest = json.load(f)
        assert manifest["input_rows"] == 6
        assert manifest["output_days"] == 2

    def test_nonexistent_input_graceful(self, tmp_output_dir):
        with pytest.raises(FileNotFoundError):
            run_pipeline(
                input_path="/nonexistent/file.csv",
                output_dir=tmp_output_dir,
            )

    def test_validates_required_columns(self, tmp_output_dir):
        """CSV tanpa kolom yang diperlukan harus error graceful."""
        bad_csv = "YEAR,MO,DY\n2020,1,1\n"
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
            f.write(bad_csv)
            bad_path = f.name
        try:
            with pytest.raises(ValueError, match="Kolom berikut tidak ditemukan"):
                run_pipeline(
                    input_path=bad_path,
                    output_dir=tmp_output_dir,
                )
        finally:
            os.unlink(bad_path)


class TestRuffLintCompatible:
    """Ringan: pastikan import dan nama fungsi tidak broken."""

    def test_import_module(self):
        """Pastikan module bisa di-import tanpa error."""
        import scripts.preprocess_supply_csv  # noqa: F401