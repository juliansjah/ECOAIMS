"""
Lightweight tests for supply_forecasting.train_baseline.

Uses a tiny temporary canonical CSV so no real data is needed.
Does NOT train on the real 6940-row dataset.
"""

from __future__ import annotations

import json
import os
import tempfile

import numpy as np
import pandas as pd
import pytest

from supply_forecasting.train_baseline import (
    CANONICAL_CSV,
    TRAIN_START,
    TRAIN_END,
    VAL_START,
    VAL_END,
    TEST_START,
    TEST_END,
    TARGET_PV,
    TARGET_WT,
    TARGET_TOTAL,
    FORBIDDEN_FEATURE_COLS,
    load_canonical_data,
    select_features,
    validate_no_feature_leakage,
    split_chronologically,
    train_ridge,
    train_random_forest,
    predict_ridge,
    predict_rf,
    build_manifest,
    run_baseline_training,
)

# ── Sample Canonical CSV (minimal 9 days to cover all splits) ────────
SAMPLE_CANONICAL = """\
date,ghi_daily,ghi_mean,ghi_max,temperature_mean,temperature_max,temperature_min,humidity_mean,wind_speed_mean,wind_speed_max,day_of_year_sin,day_of_year_cos,month_sin,month_cos,ghi_daily_rolling_3d,ghi_daily_rolling_7d,ghi_daily_rolling_30d,wind_speed_mean_rolling_3d,wind_speed_mean_rolling_7d,wind_speed_mean_rolling_30d,temperature_mean_rolling_3d,temperature_mean_rolling_7d,temperature_mean_rolling_30d,humidity_mean_rolling_3d,humidity_mean_rolling_7d,humidity_mean_rolling_30d,pv_physical_kWh_day,wt_physical_kWh_day,total_physical_supply_kWh_day
2006-01-01,4.5,200,600,25.0,30.0,20.0,75,3.5,8.0,0.0,1.0,0.0,1.0,4.5,4.5,4.5,3.5,3.5,3.5,25.0,25.0,25.0,75,75,75,100.0,50.0,150.0
2006-01-02,4.0,180,550,24.5,29.0,19.5,76,4.0,9.0,0.0,1.0,0.0,1.0,4.25,4.25,4.25,3.75,3.75,3.75,24.75,24.75,24.75,75.5,75.5,75.5,90.0,55.0,145.0
2006-01-03,5.0,220,650,26.0,31.0,21.0,74,3.0,7.0,0.0,1.0,0.0,1.0,4.5,4.5,4.5,3.5,3.5,3.5,25.17,25.17,25.17,75.0,75.0,75.0,110.0,45.0,155.0
2019-01-01,4.2,190,580,24.8,29.5,20.2,77,3.8,8.5,0.0,1.0,0.0,1.0,4.2,4.2,4.2,3.8,3.8,3.8,24.8,24.8,24.8,77,77,77,95.0,52.0,147.0
2019-01-02,4.8,210,620,25.5,30.5,21.0,73,3.2,7.5,0.0,1.0,0.0,1.0,4.5,4.5,4.5,3.5,3.5,3.5,25.15,25.15,25.15,75.0,75.0,75.0,105.0,48.0,153.0
2019-01-03,3.8,170,500,24.0,28.5,19.0,78,4.2,9.5,0.0,1.0,0.0,1.0,4.27,4.27,4.27,3.73,3.73,3.73,24.77,24.77,24.77,76.0,76.0,76.0,85.0,55.0,140.0
2022-01-01,4.6,200,600,25.2,30.2,20.5,76,3.6,8.0,0.0,1.0,0.0,1.0,4.6,4.6,4.6,3.6,3.6,3.6,25.2,25.2,25.2,76,76,76,102.0,51.0,153.0
2022-01-02,4.1,185,560,24.7,29.2,19.8,75,3.9,8.8,0.0,1.0,0.0,1.0,4.35,4.35,4.35,3.75,3.75,3.75,24.95,24.95,24.95,75.5,75.5,75.5,92.0,53.0,145.0
2022-01-03,4.9,230,670,26.2,31.5,21.2,72,3.1,7.2,0.0,1.0,0.0,1.0,4.53,4.53,4.53,3.53,3.53,3.53,25.37,25.37,25.37,74.33,74.33,74.33,115.0,47.0,162.0
"""


@pytest.fixture
def tmp_canonical_csv():
    """Create a temporary canonical CSV with sample data."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
        f.write(SAMPLE_CANONICAL)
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
# 0. Feature Leakage Protection
# ===========================================================
class TestFeatureLeakage:
    def test_select_features_excludes_pv_target(self, tmp_canonical_csv):
        """select_features harus mengecualikan pv_physical_kWh_day."""
        df = load_canonical_data(tmp_canonical_csv)
        feat = select_features(df)
        assert TARGET_PV not in feat, (
            f"Fitur '{TARGET_PV}' tidak boleh masuk feature_cols (data leakage!)"
        )

    def test_select_features_excludes_wt_target(self, tmp_canonical_csv):
        """select_features harus mengecualikan wt_physical_kWh_day."""
        df = load_canonical_data(tmp_canonical_csv)
        feat = select_features(df)
        assert TARGET_WT not in feat, (
            f"Fitur '{TARGET_WT}' tidak boleh masuk feature_cols (data leakage!)"
        )

    def test_select_features_excludes_total_physical_supply(self, tmp_canonical_csv):
        """select_features harus mengecualikan total_physical_supply_kWh_day."""
        df = load_canonical_data(tmp_canonical_csv)
        feat = select_features(df)
        assert TARGET_TOTAL not in feat, (
            f"Fitur '{TARGET_TOTAL}' tidak boleh masuk feature_cols (data leakage!)"
        )

    def test_validate_no_feature_leakage_raises_for_forbidden_cols(self, tmp_canonical_csv):
        """validate_no_feature_leakage harus raise ValueError jika forbidden col masuk."""
        # Siapkan list feature yang mengandung forbidden column
        leaked_features = list(FORBIDDEN_FEATURE_COLS) + ["ghi_daily", "temperature_mean"]
        with pytest.raises(ValueError, match="Feature leakage detected"):
            validate_no_feature_leakage(leaked_features)

    def test_validate_no_feature_leakage_passes_clean(self):
        """validate_no_feature_leakage harus lulus jika tidak ada forbidden col."""
        clean_features = ["ghi_daily", "temperature_mean", "day_of_year_sin"]
        # Tidak boleh raise ValueError
        validate_no_feature_leakage(clean_features)

    def test_manifest_contains_leakage_guard_passed(self, tmp_canonical_csv, tmp_output_dir):
        """Manifest harus berisi leakage_guard: 'passed'."""
        output_dir = tmp_output_dir
        model_dir = os.path.join(tmp_output_dir, "model_artifacts")

        run_baseline_training(
            csv_path=tmp_canonical_csv,
            output_dir=output_dir,
            model_dir=model_dir,
        )

        manifest_path = os.path.join(output_dir, "baseline_training_manifest.json")
        assert os.path.isfile(manifest_path), "Manifest JSON tidak ditemukan"

        with open(manifest_path) as f:
            manifest = json.load(f)

        assert "leakage_guard" in manifest["metadata"], (
            "Manifest metadata harus memiliki key 'leakage_guard'"
        )
        assert manifest["metadata"]["leakage_guard"] == "passed", (
            f"leakage_guard harus 'passed', got: {manifest['metadata']['leakage_guard']}"
        )


# ===========================================================
# 1. Split kronologis berjalan benar
# ===========================================================
class TestChronologicalSplit:
    def test_split_sizes(self, tmp_canonical_csv):
        """Split harus menghasilkan 3 dataframe dengan ukuran yang sesuai."""
        df = load_canonical_data(tmp_canonical_csv)
        train_df, val_df, test_df = split_chronologically(df)

        assert len(train_df) == 3  # 2006-01-01 s/d 2006-01-03
        assert len(val_df) == 3    # 2019-01-01 s/d 2019-01-03
        assert len(test_df) == 3   # 2022-01-01 s/d 2022-01-03

    def test_split_no_overlap(self, tmp_canonical_csv):
        """Tidak ada overlap antar split."""
        df = load_canonical_data(tmp_canonical_csv)
        train_df, val_df, test_df = split_chronologically(df)

        train_dates = set(train_df["date"])
        val_dates = set(val_df["date"])
        test_dates = set(test_df["date"])

        assert train_dates.isdisjoint(val_dates)
        assert train_dates.isdisjoint(test_dates)
        assert val_dates.isdisjoint(test_dates)

    def test_split_chronological_order(self, tmp_canonical_csv):
        """Semua train date < val date < test date."""
        df = load_canonical_data(tmp_canonical_csv)
        train_df, val_df, test_df = split_chronologically(df)

        assert train_df["date"].max() < val_df["date"].min()
        assert val_df["date"].max() < test_df["date"].min()

    def test_split_empty_raises(self, tmp_canonical_csv):
        """Jika split menghasilkan dataset kosong, harus raise ValueError."""
        df = load_canonical_data(tmp_canonical_csv)
        # Filter hanya data train (2006) — val dan test akan kosong
        df_train_only = df[df["date"].dt.year == 2006].copy()
        # Tetapi fungsi split tetap menggunakan konstanta global, jadi val/test kosong
        with pytest.raises(ValueError, match="Split 'Validation'|Split 'Test'"):
            split_chronologically(df_train_only)


# ===========================================================
# 2. Fitur kalender terbentuk
# ===========================================================
class TestCalendarFeatures:
    def test_calendar_features_present(self, tmp_canonical_csv):
        """Fitur kalender day_of_year_sin, day_of_year_cos, month_sin, month_cos harus ada."""
        df = load_canonical_data(tmp_canonical_csv)
        feat = select_features(df)
        assert "day_of_year_sin" in feat
        assert "day_of_year_cos" in feat
        assert "month_sin" in feat
        assert "month_cos" in feat

    def test_calendar_features_not_nan(self, tmp_canonical_csv):
        """Fitur kalender tidak boleh NaN."""
        df = load_canonical_data(tmp_canonical_csv)
        for col in ["day_of_year_sin", "day_of_year_cos", "month_sin", "month_cos"]:
            assert col in df.columns, f"Kolom {col} tidak ada"
            assert not df[col].isna().any(), f"Kolom {col} mengandung NaN"


# ===========================================================
# 3. Ridge training menghasilkan prediksi non-negatif
# ===========================================================
class TestRidgeTraining:
    def test_ridge_prediction_non_negative(self, tmp_canonical_csv):
        """Prediksi Ridge harus non-negatif untuk target energi."""
        df = load_canonical_data(tmp_canonical_csv)
        feature_cols = select_features(df)

        train_df, _, test_df = split_chronologically(df)
        X_train = train_df[feature_cols].values.astype(np.float64)
        X_test = test_df[feature_cols].values.astype(np.float64)

        for target_col in [TARGET_PV, TARGET_WT]:
            y_train = train_df[target_col].values.astype(np.float64)
            scaler, model = train_ridge(X_train, y_train)
            pred = predict_ridge(scaler, model, X_test)
            assert (pred >= 0).all(), (
                f"Ridge prediction for {target_col} has negative values: {pred}"
            )


# ===========================================================
# 4. Random Forest training menghasilkan prediksi non-negatif
# ===========================================================
class TestRandomForestTraining:
    def test_rf_prediction_non_negative(self, tmp_canonical_csv):
        """Prediksi Random Forest harus non-negatif untuk target energi."""
        df = load_canonical_data(tmp_canonical_csv)
        feature_cols = select_features(df)

        train_df, _, test_df = split_chronologically(df)
        X_train = train_df[feature_cols].values.astype(np.float64)
        X_test = test_df[feature_cols].values.astype(np.float64)

        for target_col in [TARGET_PV, TARGET_WT]:
            y_train = train_df[target_col].values.astype(np.float64)
            model = train_random_forest(X_train, y_train)
            pred = predict_rf(model, X_test)
            assert (pred >= 0).all(), (
                f"Random Forest prediction for {target_col} has negative values: {pred}"
            )


# ===========================================================
# 5. Leaderboard terbentuk
# ===========================================================
class TestLeaderboard:
    def test_leaderboard_created(self, tmp_canonical_csv, tmp_output_dir):
        """Leaderboard CSV harus terbentuk dengan kolom-kolom wajib."""
        output_dir = tmp_output_dir
        model_dir = os.path.join(tmp_output_dir, "model_artifacts")

        run_baseline_training(
            csv_path=tmp_canonical_csv,
            output_dir=output_dir,
            model_dir=model_dir,
        )

        lb_path = os.path.join(output_dir, "baseline_model_leaderboard.csv")
        assert os.path.isfile(lb_path), "Leaderboard CSV tidak ditemukan"

        lb_df = pd.read_csv(lb_path)
        assert len(lb_df) > 0, "Leaderboard kosong"

        required_cols = [
            "model_name", "target_name", "mae", "rmse", "nrmse",
            "smape", "r2", "bias",
        ]
        for col in required_cols:
            assert col in lb_df.columns, f"Kolom leaderboard '{col}' tidak ditemukan"

        # Harus ada Ridge dan RandomForest
        models_present = lb_df["model_name"].unique().tolist()
        assert "Ridge" in models_present
        assert "RandomForest" in models_present

        # Harus ada PV dan WT
        targets_present = lb_df["target_name"].unique().tolist()
        assert TARGET_PV in targets_present
        assert TARGET_WT in targets_present


# ===========================================================
# 6. Test predictions berisi PV, WT, dan total
# ===========================================================
class TestTestPredictions:
    def test_predictions_columns(self, tmp_canonical_csv, tmp_output_dir):
        """Test predictions CSV harus memiliki kolom PV, WT, dan total."""
        output_dir = tmp_output_dir
        model_dir = os.path.join(tmp_output_dir, "model_artifacts")

        run_baseline_training(
            csv_path=tmp_canonical_csv,
            output_dir=output_dir,
            model_dir=model_dir,
        )

        pred_path = os.path.join(output_dir, "test_predictions_baseline.csv")
        assert os.path.isfile(pred_path), "Test predictions CSV tidak ditemukan"

        pred_df = pd.read_csv(pred_path)
        assert len(pred_df) > 0, "Test predictions kosong"

        # Ridge
        assert "ridge_pv_pred" in pred_df.columns
        assert "ridge_wt_pred" in pred_df.columns
        assert "ridge_total_pred" in pred_df.columns

        # Random Forest
        assert "random_forest_pv_pred" in pred_df.columns
        assert "random_forest_wt_pred" in pred_df.columns
        assert "random_forest_total_pred" in pred_df.columns


# ===========================================================
# 7. total_pred = pv_pred + wt_pred
# ===========================================================
class TestTotalPrediction:
    def test_total_equals_pv_plus_wt(self, tmp_canonical_csv, tmp_output_dir):
        """total_pred harus sama dengan pv_pred + wt_pred."""
        output_dir = tmp_output_dir
        model_dir = os.path.join(tmp_output_dir, "model_artifacts")

        run_baseline_training(
            csv_path=tmp_canonical_csv,
            output_dir=output_dir,
            model_dir=model_dir,
        )

        pred_path = os.path.join(output_dir, "test_predictions_baseline.csv")
        pred_df = pd.read_csv(pred_path)

        for prefix in ["ridge", "random_forest"]:
            total_col = f"{prefix}_total_pred"
            pv_col = f"{prefix}_pv_pred"
            wt_col = f"{prefix}_wt_pred"

            total_calc = pred_df[pv_col].values + pred_df[wt_col].values
            np.testing.assert_almost_equal(
                pred_df[total_col].values,
                total_calc,
                decimal=10,
                err_msg=f"total_pred untuk {prefix} tidak sama dengan pv + wt",
            )


# ===========================================================
# 8. Error jelas jika kolom wajib hilang
# ===========================================================
class TestMissingColumns:
    def test_missing_pv_target_raises(self, tmp_canonical_csv):
        """Jika kolom pv_physical_kWh_day hilang, harus raise ValueError."""
        df = pd.read_csv(tmp_canonical_csv)
        df = df.drop(columns=[TARGET_PV])
        # Tulis ulang tanpa PV
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
            df.to_csv(f, index=False)
            bad_path = f.name
        try:
            with pytest.raises(ValueError, match=TARGET_PV):
                load_canonical_data(bad_path)
        finally:
            os.unlink(bad_path)

    def test_missing_date_raises(self, tmp_canonical_csv):
        """Jika kolom date hilang, harus raise ValueError."""
        df = pd.read_csv(tmp_canonical_csv)
        df = df.drop(columns=["date"])
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
            df.to_csv(f, index=False)
            bad_path = f.name
        try:
            with pytest.raises(ValueError, match="date"):
                load_canonical_data(bad_path)
        finally:
            os.unlink(bad_path)


# ===========================================================
# 9. Manifest terbentuk
# ===========================================================
class TestManifest:
    def test_manifest_created(self, tmp_canonical_csv, tmp_output_dir):
        """Manifest JSON harus terbentuk dengan keys yang diharapkan."""
        output_dir = tmp_output_dir
        model_dir = os.path.join(tmp_output_dir, "model_artifacts")

        run_baseline_training(
            csv_path=tmp_canonical_csv,
            output_dir=output_dir,
            model_dir=model_dir,
        )

        manifest_path = os.path.join(output_dir, "baseline_training_manifest.json")
        assert os.path.isfile(manifest_path), "Manifest JSON tidak ditemukan"

        with open(manifest_path) as f:
            manifest = json.load(f)

        for key in ["metadata", "splits", "features", "models", "outputs"]:
            assert key in manifest, f"Manifest missing key: {key}"

        # Metadata harus berisi catatan physical estimate
        assert "physical_estimate" in manifest["metadata"]["target_type"]
        assert "physical-target" in manifest["metadata"]["target_note"]

        # Splits
        assert manifest["splits"]["train"]["rows"] == 3
        assert manifest["splits"]["validation"]["rows"] == 3
        assert manifest["splits"]["test"]["rows"] == 3


# ===========================================================
# 10. Module import check (ringan)
# ===========================================================
class TestImport:
    def test_import_module(self):
        """Pastikan modul bisa di-import tanpa error."""
        import supply_forecasting.train_baseline  # noqa: F401