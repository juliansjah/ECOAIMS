"""Test item 2.17 -- evaluasi Model #4 Prophet di fold TEST (evaluate_test.run_evaluation).

Butuh prophet; di lingkungan tanpa prophet test ini di-skip.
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
from ai_forecast.models import evaluate_model4_prophet as ev4  # noqa: E402
from ai_forecast.models import evaluate_test as et  # noqa: E402
from ai_forecast.models import evaluation as E  # noqa: E402
from ai_forecast.models import model4_prophet as m4  # noqa: E402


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
    with pytest.warns(UserWarning):
        for task in fs.TASKS:
            ds = real_prepare(task, "load", source_df=df)
            m4.save_bundle(m4.train_prophet(ds, df["load_kw"], verbose=False), models)
        (tmp_path / "metrics_model3_lstm.json").write_text(json.dumps(
            {"model_number": 3, "model_name": "model3_lstm",
             "headline": {"load": {"mae": 9.0, "rmse": 9.0, "r2": 0.1, "unit": "kW"}}}))
        rc = ev4.main(["--variable", "load", "--models", str(models), "--out", str(tmp_path)])
    return tmp_path, df, rc


def test_writes_metrics_model4_json(evaluated):
    out_dir, df, rc = evaluated
    assert rc == 0
    m = json.loads((out_dir / "metrics_model4_prophet.json").read_text(encoding="utf-8"))
    assert m["model_number"] == 4 and m["model_name"] == "model4_prophet"
    assert m["evaluated_on"] == "test" and "Prophet" in m["algorithm"]
    assert set(m["headline"]["load"]) >= {"mae", "rmse", "r2"}
    ds = prepare_splits("dayahead", "load", source_df=df)
    assert m["results"]["dayahead"]["load"]["pooled"]["n"] == int(ds.test[ds.target_cols].notna().sum().sum())
    assert "issue_20_00" in m["results"]["dayahead"]["load"]
    assert set(m["results"]["dayahead"]["load"]["baselines"]) == {"persistence", "seasonal_naive"}


def test_writes_predictions_model4(evaluated):
    out_dir, _, _ = evaluated
    p = E.read_predictions(out_dir / "predictions" / "predictions_model4_prophet.csv.gz")
    assert list(p.columns) == E.PREDICTION_COLUMNS
    assert set(p.model_name) == {"model4_prophet"} and set(p.task) == set(fs.TASKS)
    m = json.loads((out_dir / "metrics_model4_prophet.json").read_text(encoding="utf-8"))
    d = p[p.task == "dayahead"]
    assert (d.actual - d.predicted).abs().mean() == pytest.approx(
        m["results"]["dayahead"]["load"]["pooled"]["mae"], abs=1e-3)


def test_rejects_bundle_with_other_schema(evaluated):
    out_dir, df, _ = evaluated
    ds = prepare_splits("nowcast", "load", source_df=df)
    bundle = m4.load_bundle(out_dir / "models" / "nowcast_load.joblib")
    bundle["feature_cols"] = bundle["feature_cols"][:-1]
    with pytest.raises(ValueError, match="latih ulang"):
        et.evaluate_bundle(m4, bundle, ds, df["load_kw"])


def test_missing_bundle_is_skipped(tmp_path, monkeypatch):
    df = _load_df()
    monkeypatch.setattr(et, "load_source", lambda v: (df, "<sintetis>"))
    rc = ev4.main(["--variable", "load", "--models", str(tmp_path / "kosong"), "--out", str(tmp_path)])
    assert rc == 1 and not (tmp_path / "metrics_model4_prophet.json").exists()
