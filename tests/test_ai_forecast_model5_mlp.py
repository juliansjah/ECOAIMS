"""Test item 2.18 -- Model #5 MLP scikit-learn (ai_forecast/models/model5_mlp.py)."""

import json

import numpy as np
import pandas as pd
import pytest

from ai_forecast.features import forecast_schema as fs
from ai_forecast.features.datasets import prepare_splits
from ai_forecast.models import model5_mlp as m5

FAST = dict(max_epochs=3, patience=2, hidden_layer_sizes=(8,))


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
    b = m5.train_mlp(ds, params=FAST, verbose=False)
    assert sorted(b["models"]) == list(fs.NOWCAST_HORIZONS)
    for h, v in b["val_metrics"].items():
        col = fs.target_col("load", h)
        assert v["n_train"] == int(ds.train[col].notna().sum())  # baris target NaN di-mask
        assert v["n"] == int(ds.val[col].notna().sum())
        assert 1 <= v["best_epoch"] <= v["epochs_run"] <= FAST["max_epochs"]
    assert b["feature_cols"] == fs.feature_columns("nowcast", "load")
    assert b["notes"] and b["n_parameters"] > 0


def test_scaler_fit_on_train_only(ds):
    sc = m5.FeatureScaler(ds.feature_cols).fit(ds.train)
    Z = sc.transform(ds.train)
    assert np.isfinite(Z).all()                                     # NaN jam 04-05 sudah diimputasi
    assert np.abs(Z.mean(axis=0)).max() < 1e-6
    assert np.isfinite(sc.transform(ds.test)).all()
    bad = ds.train.copy()
    bad.loc[:, ds.feature_cols] = bad[ds.feature_cols] * 3 + 10
    sc2 = m5.FeatureScaler(ds.feature_cols).fit(bad)
    assert not np.allclose(sc.mean, sc2.mean)                       # scaler memang belajar dari data yg diberi


def test_model_learns_pattern(ds):
    b = m5.train_mlp(ds, params=dict(max_epochs=150, patience=20, hidden_layer_sizes=(16,)), verbose=False)
    assert b["val_metrics"][1]["r2"] > 0.8


def test_early_stopping_keeps_best_weights(ds):
    b = m5.train_mlp(ds, params=dict(max_epochs=40, patience=3, hidden_layer_sizes=(8,)), verbose=False)
    v = b["val_metrics"][1]
    # berhenti sebelum max_epochs hanya bila patience tercapai; epoch terbaik selalu <= epoch berjalan
    assert v["epochs_run"] <= 40 and v["best_epoch"] <= v["epochs_run"]
    if v["epochs_run"] < 40:
        assert v["epochs_run"] - v["best_epoch"] == 3


def test_predict_shape_and_columns(ds):
    b = m5.train_mlp(ds, params=FAST, verbose=False)
    pred = m5.predict(b, ds.test)
    assert list(pred.columns) == fs.target_columns("nowcast", "load")
    assert pred.index.equals(ds.test.index)
    assert np.isfinite(pred.values).all()


def test_test_fold_not_used(ds):
    b1 = m5.train_mlp(ds, params=FAST, verbose=False)
    saved = ds.test.copy()
    try:
        ds.test.loc[:, :] = 1e6
        b2 = m5.train_mlp(ds, params=FAST, verbose=False)
    finally:
        ds.test.loc[:, :] = saved
    assert b1["val_metrics"][1]["mae"] == pytest.approx(b2["val_metrics"][1]["mae"])


def test_deterministic_with_seed(ds):
    b1 = m5.train_mlp(ds, params=FAST, verbose=False, seed=3)
    b2 = m5.train_mlp(ds, params=FAST, verbose=False, seed=3)
    assert b1["val_metrics"][1]["mae"] == pytest.approx(b2["val_metrics"][1]["mae"])


def test_cli_writes_artifacts(tmp_path, monkeypatch):
    def fake_prepare(task, variable, holiday_dates=None):
        return prepare_splits(task, variable, source_df=_load_df())
    monkeypatch.setattr(m5, "prepare_splits", fake_prepare)
    monkeypatch.setitem(m5.PARAMS, "load", {**m5.PARAMS["load"], **FAST})
    with pytest.warns(UserWarning):
        assert m5.main(["--task", "nowcast", "--variable", "load", "--out", str(tmp_path), "--epochs", "2"]) == 0
    assert (tmp_path / "nowcast_load.joblib").exists()
    summary = json.loads((tmp_path / "train_summary.json").read_text())
    assert "nowcast_load" in summary and "h01" in summary["nowcast_load"]["val_per_horizon"]


def test_same_data_as_model1_and_2(ds):
    # tracker 2.18: fitur & target SAMA PERSIS dengan Model #1/#2 (prepare_splits)
    b = m5.train_mlp(ds, params=FAST, verbose=False)
    assert b["feature_cols"] == ds.feature_cols and b["target_cols"] == ds.target_cols
    assert b["train_period"] == ds.period("train") and b["val_period"] == ds.period("val")
    assert {h: v["n_train"] for h, v in b["val_metrics"].items()} == \
        {h: int(ds.train[fs.target_col("load", h)].notna().sum()) for h in fs.NOWCAST_HORIZONS}


def test_scaler_is_picklable_from_cli_runs():
    # bug 13 Okt 2026: FeatureScaler yang didefinisikan di script training ter-pickle sebagai
    # __main__.FeatureScaler saat `python -m ai_forecast.models.model5_mlp`, lalu gagal dimuat oleh
    # evaluate_model5_mlp. Kelas harus hidup di modul sendiri.
    assert m5.FeatureScaler.__module__ == "ai_forecast.features.scaling"
