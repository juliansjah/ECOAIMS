"""Test item 2.12 -- evaluasi Model #2 LightGBM di fold TEST (evaluate_test.run_evaluation)."""

import json

import joblib
import numpy as np
import pandas as pd
import pytest

pytest.importorskip("lightgbm")

from ai_forecast.features import forecast_schema as fs  # noqa: E402
from ai_forecast.features.datasets import prepare_splits  # noqa: E402
from ai_forecast.models import evaluate_model2_lightgbm as ev2  # noqa: E402
from ai_forecast.models import evaluate_test as et  # noqa: E402
from ai_forecast.models import evaluation as E  # noqa: E402
from ai_forecast.models import model2_lightgbm as m2  # noqa: E402

FAST = dict(n_estimators=40, learning_rate=0.2)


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
            joblib.dump(m2.train_lightgbm(ds, params=FAST, n_jobs=1, verbose=False),
                        models / f"{task}_load.joblib")
        # metrik Model #1 palsu supaya baris pembanding ikut dicetak
        (tmp_path / "metrics_model1_xgboost.json").write_text(json.dumps(
            {"model_number": 1, "model_name": "model1_xgboost",
             "headline": {"load": {"mae": 9.0, "rmse": 9.0, "r2": 0.1, "unit": "kW"}}}))
        rc = ev2.main(["--variable", "load", "--models", str(models), "--out", str(tmp_path)])
    return tmp_path, df, rc


def test_writes_metrics_model2_json(evaluated):
    out_dir, df, rc = evaluated
    assert rc == 0
    m = json.loads((out_dir / "metrics_model2_lightgbm.json").read_text(encoding="utf-8"))
    assert m["model_number"] == 2 and m["model_name"] == "model2_lightgbm"
    assert m["evaluated_on"] == "test" and "LGBMRegressor" in m["algorithm"]
    assert set(m["headline"]["load"]) >= {"mae", "rmse", "r2"}
    ds = prepare_splits("dayahead", "load", source_df=df)
    assert m["results"]["dayahead"]["load"]["pooled"]["n"] == int(ds.test[ds.target_cols].notna().sum().sum())


def test_writes_predictions_model2(evaluated):
    out_dir, _, _ = evaluated
    p = E.read_predictions(out_dir / "predictions" / "predictions_model2_lightgbm.csv.gz")
    assert list(p.columns) == E.PREDICTION_COLUMNS
    assert set(p.model_name) == {"model2_lightgbm"}
    m = json.loads((out_dir / "metrics_model2_lightgbm.json").read_text(encoding="utf-8"))
    d = p[p.task == "dayahead"]
    assert (d.actual - d.predicted).abs().mean() == pytest.approx(
        m["results"]["dayahead"]["load"]["pooled"]["mae"], abs=1e-3)


def test_same_metric_code_as_model1(evaluated):
    # metrik Model #2 harus bisa dihitung ulang persis dengan evaluation.py dari file prediksi
    out_dir, _, _ = evaluated
    p = E.read_predictions(out_dir / "predictions" / "predictions_model2_lightgbm.csv.gz")
    m = json.loads((out_dir / "metrics_model2_lightgbm.json").read_text(encoding="utf-8"))
    d = p[p.task == "nowcast"]
    again = E.metrics(d.actual, d.predicted)
    assert again["n"] == m["results"]["nowcast"]["load"]["pooled"]["n"]
    assert again["rmse"] == pytest.approx(m["results"]["nowcast"]["load"]["pooled"]["rmse"], abs=1e-3)


def test_earlier_models_listed(evaluated):
    out_dir, _, _ = evaluated
    assert "model1_xgboost" in et._earlier_headlines(out_dir, 2)
    assert et._earlier_headlines(out_dir, 1) == {}
