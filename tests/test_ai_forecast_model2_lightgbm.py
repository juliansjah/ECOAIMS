"""Test item 2.11 -- Model #2 LightGBM (ai_forecast/models/model2_lightgbm.py)."""

import json

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("lightgbm")

from ai_forecast.features import forecast_schema as fs  # noqa: E402
from ai_forecast.features.datasets import prepare_splits  # noqa: E402
from ai_forecast.models import model2_lightgbm as m2  # noqa: E402

FAST = dict(n_estimators=40, learning_rate=0.2)


def _load_df(days=40):
    idx = pd.date_range("2026-04-21", periods=24 * days, freq="h", name="timestamp")
    rng = np.random.default_rng(0)
    y = 3 + 8 * ((idx.hour >= 8) & (idx.hour < 17) & (idx.dayofweek < 5)) + rng.normal(0, 0.3, len(idx))
    s = pd.Series(y, index=idx)
    s[idx.hour.isin([4, 5])] = np.nan  # pola gap lt2
    return pd.DataFrame({"load_kw": s})


@pytest.fixture(scope="module")
def ds():
    with pytest.warns(UserWarning):  # peringatan libur 2026 belum diisi
        return prepare_splits("nowcast", "load", source_df=_load_df())


def test_one_model_per_horizon_and_masking(ds):
    b = m2.train_lightgbm(ds, params=FAST, n_jobs=1, verbose=False)
    assert sorted(b["models"]) == list(fs.NOWCAST_HORIZONS)
    for h, v in b["val_metrics"].items():
        col = fs.target_col("load", h)
        assert v["n_train"] == int(ds.train[col].notna().sum())  # baris target NaN di-mask
        assert v["n"] == int(ds.val[col].notna().sum())
    assert b["feature_cols"] == fs.feature_columns("nowcast", "load")
    assert b["notes"]  # catatan libur ikut tersimpan


def test_model_learns_pattern(ds):
    b = m2.train_lightgbm(ds, params=dict(n_estimators=200, learning_rate=0.1), n_jobs=1, verbose=False)
    # pola jam kerja jelas -> R2 validasi harus tinggi untuk h=1
    assert b["val_metrics"][1]["r2"] > 0.8


def test_predict_shape_and_columns(ds):
    b = m2.train_lightgbm(ds, params=FAST, n_jobs=1, verbose=False)
    pred = m2.predict(b, ds.test)
    assert list(pred.columns) == fs.target_columns("nowcast", "load")
    assert pred.index.equals(ds.test.index)
    assert np.isfinite(pred.values).all()


def test_test_fold_not_used(ds, monkeypatch):
    # merusak fold test tidak boleh mengubah hasil training sedikit pun
    b1 = m2.train_lightgbm(ds, params=FAST, n_jobs=1, verbose=False)
    ds.test.loc[:, :] = 1e6
    b2 = m2.train_lightgbm(ds, params=FAST, n_jobs=1, verbose=False)
    assert b1["val_metrics"][1]["mae"] == pytest.approx(b2["val_metrics"][1]["mae"])


def test_cli_writes_artifacts(tmp_path, monkeypatch):
    def fake_prepare(task, variable, holiday_dates=None):
        return prepare_splits(task, variable, source_df=_load_df())
    monkeypatch.setattr(m2, "prepare_splits", fake_prepare)
    monkeypatch.setitem(m2.PARAMS, "load", {**m2.PARAMS["load"], **FAST})
    with pytest.warns(UserWarning):
        assert m2.main(["--task", "nowcast", "--variable", "load", "--out", str(tmp_path), "--n-jobs", "1"]) == 0
    assert (tmp_path / "nowcast_load.joblib").exists()
    summary = json.loads((tmp_path / "train_summary.json").read_text())
    assert "nowcast_load" in summary and "h01" in summary["nowcast_load"]["val_per_horizon"]


def test_same_data_as_model1(ds):
    # tracker 2.11: fitur, target, dan data train HARUS sama persis dengan Model #1
    b = m2.train_lightgbm(ds, params=FAST, n_jobs=1, verbose=False)
    m1 = pytest.importorskip("ai_forecast.models.model1_xgboost")
    b1 = m1.train_xgboost(ds, params=dict(n_estimators=10), n_jobs=1, verbose=False)
    assert b["feature_cols"] == b1["feature_cols"]
    assert b["train_period"] == b1["train_period"] and b["val_period"] == b1["val_period"]
    assert {h: v["n_train"] for h, v in b["val_metrics"].items()} == \
        {h: v["n_train"] for h, v in b1["val_metrics"].items()}


def test_version_guard_windows(monkeypatch):
    # lightgbm 4.7.x crash di Windows -> harus berhenti dengan pesan jelas, bukan crash
    monkeypatch.setattr(m2.sys, "platform", "win32")
    monkeypatch.setattr(m2.lgb, "__version__", "4.7.0")
    monkeypatch.delenv("ECOAIMS_ALLOW_LGBM47", raising=False)
    with pytest.raises(RuntimeError, match="pip install lightgbm==4.6.0"):
        m2.check_lightgbm_version()
    monkeypatch.setattr(m2.lgb, "__version__", "4.6.0")
    m2.check_lightgbm_version()
