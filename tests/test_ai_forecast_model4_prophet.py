"""Test item 2.16 -- Model #4 Prophet (ai_forecast/models/model4_prophet.py).

Butuh prophet (ai_forecast/requirements.txt). Di lingkungan tanpa prophet test ini di-skip.
"""

import json

import numpy as np
import pandas as pd
import pytest

try:
    import prophet  # noqa: F401
except Exception as _e:  # pragma: no cover
    pytest.skip(f"prophet tidak bisa dimuat: {_e}", allow_module_level=True)

from ai_forecast.features import forecast_schema as fs  # noqa: E402
from ai_forecast.features.datasets import prepare_splits  # noqa: E402
from ai_forecast.models import model4_prophet as m4  # noqa: E402


def _load_df(days=40):
    idx = pd.date_range("2026-04-21", periods=24 * days, freq="h", name="timestamp")
    rng = np.random.default_rng(0)
    y = 3 + 8 * ((idx.hour >= 8) & (idx.hour < 17) & (idx.dayofweek < 5)) + rng.normal(0, 0.3, len(idx))
    s = pd.Series(y, index=idx)
    s[idx.hour.isin([4, 5])] = np.nan  # pola gap lt2
    return pd.DataFrame({"load_kw": s})


@pytest.fixture(scope="module")
def df():
    return _load_df()


@pytest.fixture(scope="module")
def ds(df):
    with pytest.warns(UserWarning):  # peringatan libur 2026 belum diisi
        return prepare_splits("nowcast", "load", source_df=df)


@pytest.fixture(scope="module")
def bundle(ds, df):
    return m4.train_prophet(ds, df["load_kw"], verbose=False)


def test_bundle_structure_and_masking(bundle, ds):
    assert bundle["model_name"] == "model4_prophet" and bundle["horizons"] == list(fs.NOWCAST_HORIZONS)
    assert bundle["feature_cols"] == fs.feature_columns("nowcast", "load")
    assert bundle["target_cols"] == fs.target_columns("nowcast", "load")
    assert isinstance(bundle["prophet_json"], str) and len(bundle["prophet_json"]) > 10
    assert 0.0 <= bundle["phi"] < 1.0 and bundle["residual_ar"] is True
    for h, v in bundle["val_metrics"].items():
        assert v["n"] == int(ds.val[fs.target_col("load", h)].notna().sum())   # target NaN di-mask
        assert v["n_train"] == bundle["n_train_points"]
    assert set(bundle["val_metrics_pure_prophet"]) == set(bundle["val_metrics_residual_ar"]) == set(fs.NOWCAST_HORIZONS)


def test_trained_on_train_fold_only(bundle, ds, df):
    # titik data Prophet = jam terukur <= akhir fold train (tidak ada val/test)
    s = df["load_kw"]
    expect = int(s[s.index <= ds.train.index.max()].notna().sum())
    assert bundle["n_train_points"] == expect
    assert expect < int(s.notna().sum())


def test_model_learns_pattern(bundle):
    # pola jam kerja jelas -> Prophet (musiman harian+mingguan) + koreksi residual: R2 val h=1 tinggi
    assert bundle["val_metrics"][1]["r2"] > 0.7


def test_residual_correction_helps_short_horizon(bundle):
    # koreksi residual AR(1) tidak boleh lebih buruk dari Prophet murni di h=1 (memakai observasi t0)
    assert bundle["val_metrics_residual_ar"][1]["mae"] <= 1.05 * bundle["val_metrics_pure_prophet"][1]["mae"]


def test_predict_shape_columns_and_no_future_use(bundle, ds):
    pred = m4.predict(bundle, ds.test)
    assert list(pred.columns) == fs.target_columns("nowcast", "load")
    assert pred.index.equals(ds.test.index) and np.isfinite(pred.values).all()
    # anti-leakage: prediksi baris t0 hanya bergantung pada baris t0 (lag0) -> merusak baris lain tidak berpengaruh
    i = len(ds.test) // 2
    corrupted = ds.test.copy()
    corrupted.loc[corrupted.index != corrupted.index[i], ds.feature_cols] = 1e6
    pred2 = m4.predict(bundle, corrupted)
    np.testing.assert_allclose(pred2.iloc[i].values, pred.iloc[i].values)
    # urutan index acak -> tetap sejajar
    shuf = ds.test.sample(frac=1, random_state=1)
    p3 = m4.predict(bundle, shuf)
    assert p3.index.equals(shuf.index)
    np.testing.assert_allclose(p3.sort_index().values, pred.values)


def test_missing_lag0_gives_pure_prophet(bundle, ds):
    feats = ds.test.copy()
    feats[m4._lag0_col("load")] = np.nan
    pred_nan = m4.predict(bundle, feats)
    pure = dict(bundle, residual_ar=False)
    np.testing.assert_allclose(pred_nan.values, m4.predict(pure, ds.test).values)


def test_save_load_roundtrip(bundle, ds, tmp_path):
    jpath, ppath = m4.save_bundle(bundle, tmp_path)
    assert jpath.suffix == ".joblib" and ppath.name.endswith("_prophet.json")
    assert json.loads(ppath.read_text(encoding="utf-8"))  # JSON model Prophet valid
    bb = m4.load_bundle(jpath)
    np.testing.assert_allclose(m4.predict(bb, ds.test).values, m4.predict(bundle, ds.test).values)


def test_cli_writes_artifacts(tmp_path, monkeypatch, df):
    monkeypatch.setattr(m4, "load_source", lambda v: (df, "<sintetis>"))
    monkeypatch.setattr(m4, "prepare_splits",
                        lambda task, variable, holiday_dates=None, source_df=None:
                        prepare_splits(task, variable, source_df=df))
    with pytest.warns(UserWarning):
        assert m4.main(["--task", "nowcast", "--variable", "load", "--out", str(tmp_path)]) == 0
    assert (tmp_path / "nowcast_load.joblib").exists() and (tmp_path / "nowcast_load_prophet.json").exists()
    summary = json.loads((tmp_path / "train_summary.json").read_text())
    row = summary["nowcast_load"]
    assert "h01" in row["val_per_horizon"] and "phi_residual_ar1" in row
    assert set(row["val_mean_over_horizons"]) == {"mae", "rmse", "r2"}
    assert "val_mean_over_horizons_pure_prophet" in row


def test_pure_prophet_option(ds, df):
    b = m4.train_prophet(ds, df["load_kw"], params={"residual_ar": False}, verbose=False)
    assert b["residual_ar"] is False
    assert b["val_metrics"] == b["val_metrics_pure_prophet"]


def test_same_data_as_other_models(bundle, ds):
    assert bundle["feature_cols"] == ds.feature_cols and bundle["target_cols"] == ds.target_cols
    assert bundle["train_period"] == ds.period("train") and bundle["val_period"] == ds.period("val")
