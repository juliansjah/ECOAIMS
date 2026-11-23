"""Test item 2.10 -- evaluasi Model #1 XGBoost di fold TEST + metrics_model1_xgboost.json
(+ 2.11: file prediksi TEST format bersama predictions_model1_xgboost.csv.gz)."""

import json

import joblib
import numpy as np
import pandas as pd
import pytest

pytest.importorskip("xgboost")

from ai_forecast.features import forecast_schema as fs  # noqa: E402
from ai_forecast.features.datasets import prepare_splits  # noqa: E402
from ai_forecast.models import evaluate_model1_xgboost as ev  # noqa: E402
from ai_forecast.models import evaluation as E  # noqa: E402
from ai_forecast.models import model1_xgboost as m1  # noqa: E402

FAST = dict(n_estimators=40, learning_rate=0.2)


def _load_df(days=40):
    idx = pd.date_range("2026-04-21", periods=24 * days, freq="h", name="timestamp")
    rng = np.random.default_rng(0)
    y = 3 + 8 * ((idx.hour >= 8) & (idx.hour < 17) & (idx.dayofweek < 5)) + rng.normal(0, 0.3, len(idx))
    s = pd.Series(y, index=idx)
    s[idx.hour.isin([4, 5])] = np.nan
    return pd.DataFrame({"load_kw": s})


def test_metrics_values():
    m = E.metrics([1, 2, 3, 4], [1, 2, 3, 6])
    assert m["mae"] == pytest.approx(0.5)
    assert m["rmse"] == pytest.approx(1.0)
    assert m["n"] == 4
    assert E.metrics([np.nan], [1.0])["n"] == 0


def test_pooled_masks_nan_targets():
    idx = pd.date_range("2024-01-01", periods=3, freq="h")
    cols = fs.target_columns("nowcast", "temp")
    Y = pd.DataFrame(1.0, index=idx, columns=cols)
    Y.iloc[0, 0] = np.nan
    P = Y.fillna(999.0) + 1.0  # prediksi di target NaN tidak boleh ikut dihitung
    r = E.evaluate_forecast(Y, P, "nowcast", "temp")
    assert r["pooled"]["n"] == 3 * 6 - 1
    assert r["pooled"]["mae"] == pytest.approx(1.0)
    assert r["per_horizon"]["h01"]["n"] == 2


def test_seasonal_naive_uses_same_hour_yesterday():
    idx = pd.date_range("2024-01-01", periods=72, freq="h")
    s = pd.Series(np.arange(72, dtype=float), index=idx)
    t0 = idx[[30, 40]]
    B = E.baseline_predictions(s, t0, "dayahead", "temp")
    for h in (1, 12, 24):
        c = fs.target_col("temp", h)
        assert list(B["seasonal_naive"][c]) == [30 + h - 24, 40 + h - 24]  # tidak melihat masa depan
        assert list(B["persistence"][c]) == [30, 40]


def test_cli_evaluates_test_fold_and_writes_json(tmp_path, monkeypatch):
    df = _load_df()
    monkeypatch.setattr(ev, "load_source", lambda v: (df, "<sintetis>"))
    real_prepare = prepare_splits

    def fake_prepare(task, variable, holiday_dates=None, source_df=None):
        return real_prepare(task, variable, source_df=df)
    monkeypatch.setattr(ev, "prepare_splits", fake_prepare)

    models = tmp_path / "models"
    models.mkdir()
    with pytest.warns(UserWarning):
        for task in fs.TASKS:
            ds = real_prepare(task, "load", source_df=df)
            joblib.dump(m1.train_xgboost(ds, params=FAST, n_jobs=1, verbose=False),
                        models / f"{task}_load.joblib")
        assert ev.main(["--variable", "load", "--models", str(models), "--out", str(tmp_path)]) == 0

    out = json.loads((tmp_path / "metrics_model1_xgboost.json").read_text(encoding="utf-8"))
    assert out["evaluated_on"] == "test" and out["model_name"] == "model1_xgboost"
    assert set(out["headline"]["load"]) >= {"mae", "rmse", "r2"}
    r = out["results"]["dayahead"]["load"]
    ds = real_prepare("dayahead", "load", source_df=df)
    n_test_pairs = int(ds.test[ds.target_cols].notna().sum().sum())
    assert r["pooled"]["n"] == n_test_pairs  # dihitung tepat di fold test
    assert set(r["baselines"]) == {"persistence", "seasonal_naive"}
    assert "issue_20_00" in r and "issue_20_00" not in out["results"]["nowcast"]["load"]


def test_predictions_long_format():
    idx = pd.date_range("2024-01-01 20:00", periods=2, freq="h")
    cols = fs.target_columns("nowcast", "temp")
    Y = pd.DataFrame(np.arange(12, dtype=float).reshape(2, 6), index=idx, columns=cols)
    Y.iloc[1, 5] = np.nan
    out = E.predictions_long(Y, Y + 0.5, "nowcast", "temp", "model1_xgboost")
    assert list(out.columns) == E.PREDICTION_COLUMNS
    assert len(out) == 11  # target NaN tidak ikut
    r = out[(out.t0 == idx[0]) & (out.horizon == 3)].iloc[0]
    assert r.target_time == idx[0] + pd.Timedelta(hours=3)
    assert r.actual == 2.0 and r.predicted == 2.5 and r.unit == "°C"


def test_cli_writes_predictions_file(tmp_path, monkeypatch):
    test_cli_evaluates_test_fold_and_writes_json(tmp_path, monkeypatch)
    p = tmp_path / "predictions" / "predictions_model1_xgboost.csv.gz"
    df = E.read_predictions(p)
    assert list(df.columns) == E.PREDICTION_COLUMNS
    assert set(df.task) == {"nowcast", "dayahead"} and set(df.variable) == {"load"}
    m = json.loads((tmp_path / "metrics_model1_xgboost.json").read_text(encoding="utf-8"))
    d = df[df.task == "dayahead"]
    assert len(d) == m["results"]["dayahead"]["load"]["pooled"]["n"]
    assert (d.actual - d.predicted).abs().mean() == pytest.approx(
        m["results"]["dayahead"]["load"]["pooled"]["mae"], abs=1e-3)
