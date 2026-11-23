"""Test item 2.19 -- evaluasi Model #5 MLP di fold TEST (evaluate_test.run_evaluation)."""

import json

import joblib
import numpy as np
import pandas as pd
import pytest

from ai_forecast.features import forecast_schema as fs
from ai_forecast.features.datasets import prepare_splits
from ai_forecast.models import evaluate_model5_mlp as ev5
from ai_forecast.models import evaluate_test as et
from ai_forecast.models import evaluation as E
from ai_forecast.models import model5_mlp as m5

FAST = dict(max_epochs=3, patience=2, hidden_layer_sizes=(8,))


def _load_df(days=40):
    idx = pd.date_range("2026-04-21", periods=24 * days, freq="h", name="timestamp")
    rng = np.random.default_rng(0)
    y = 3 + 8 * ((idx.hour >= 8) & (idx.hour < 17) & (idx.dayofweek < 5)) + rng.normal(0, 0.3, len(idx))
    s = pd.Series(y, index=idx)
    s[idx.hour.isin([4, 5])] = np.nan
    return pd.DataFrame({"load_kw": s})


@pytest.fixture()
def evaluated(tmp_path, monkeypatch):
    df = _load_df()
    monkeypatch.setattr(et, "load_source", lambda v: (df, "<sintetis>"))
    real_prepare = prepare_splits
    monkeypatch.setattr(et, "prepare_splits",
                        lambda task, variable, holiday_dates=None, source_df=None:
                        real_prepare(task, variable, source_df=df))
    models = tmp_path / "models"
    models.mkdir()
    with pytest.warns(UserWarning):
        for task in fs.TASKS:
            ds = real_prepare(task, "load", source_df=df)
            joblib.dump(m5.train_mlp(ds, params=FAST, verbose=False), models / f"{task}_load.joblib")
        (tmp_path / "metrics_model4_prophet.json").write_text(json.dumps(
            {"model_number": 4, "model_name": "model4_prophet",
             "headline": {"load": {"mae": 9.0, "rmse": 9.0, "r2": 0.1, "unit": "kW"}}}))
        rc = ev5.main(["--variable", "load", "--models", str(models), "--out", str(tmp_path)])
    return tmp_path, df, rc


def test_writes_metrics_model5_json(evaluated):
    out_dir, df, rc = evaluated
    assert rc == 0
    m = json.loads((out_dir / "metrics_model5_mlp.json").read_text(encoding="utf-8"))
    assert m["model_number"] == 5 and m["model_name"] == "model5_mlp"
    assert m["evaluated_on"] == "test" and "MLPRegressor" in m["algorithm"]
    assert set(m["headline"]["load"]) >= {"mae", "rmse", "r2"}
    ds = prepare_splits("dayahead", "load", source_df=df)
    assert m["results"]["dayahead"]["load"]["pooled"]["n"] == int(ds.test[ds.target_cols].notna().sum().sum())
    assert "issue_20_00" in m["results"]["dayahead"]["load"]


def test_writes_predictions_model5(evaluated):
    out_dir, _, _ = evaluated
    p = E.read_predictions(out_dir / "predictions" / "predictions_model5_mlp.csv.gz")
    assert list(p.columns) == E.PREDICTION_COLUMNS
    assert set(p.model_name) == {"model5_mlp"} and set(p.task) == set(fs.TASKS)
    m = json.loads((out_dir / "metrics_model5_mlp.json").read_text(encoding="utf-8"))
    d = p[p.task == "dayahead"]
    assert (d.actual - d.predicted).abs().mean() == pytest.approx(
        m["results"]["dayahead"]["load"]["pooled"]["mae"], abs=1e-3)


def test_rejects_bundle_with_other_schema(evaluated):
    out_dir, df, _ = evaluated
    ds = prepare_splits("nowcast", "load", source_df=df)
    bundle = joblib.load(out_dir / "models" / "nowcast_load.joblib")
    bundle["feature_cols"] = bundle["feature_cols"][:-1]
    with pytest.raises(ValueError, match="latih ulang"):
        et.evaluate_bundle(m5, bundle, ds, df["load_kw"])


def test_missing_bundle_is_skipped(tmp_path, monkeypatch):
    df = _load_df()
    monkeypatch.setattr(et, "load_source", lambda v: (df, "<sintetis>"))
    rc = ev5.main(["--variable", "load", "--models", str(tmp_path / "kosong"), "--out", str(tmp_path)])
    assert rc == 1 and not (tmp_path / "metrics_model5_mlp.json").exists()
