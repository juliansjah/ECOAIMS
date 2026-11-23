"""Test item 2.15 -- evaluasi Model #3 LSTM di fold TEST (evaluate_test.run_evaluation).

Butuh torch; di lingkungan tanpa torch test ini di-skip.
"""

import json

import numpy as np
import pandas as pd
import pytest

try:
    import torch  # noqa: F401
except Exception as _e:  # ImportError, atau OSError (DLL torch rusak di Windows, WinError 1114)
    pytest.skip(f"torch tidak bisa dimuat: {_e}", allow_module_level=True)

from ai_forecast.features import forecast_schema as fs  # noqa: E402
from ai_forecast.features.datasets import prepare_splits  # noqa: E402
from ai_forecast.models import evaluate_model3_lstm as ev3  # noqa: E402
from ai_forecast.models import evaluate_test as et  # noqa: E402
from ai_forecast.models import evaluation as E  # noqa: E402
from ai_forecast.models import model3_lstm as m3  # noqa: E402

FAST = dict(max_epochs=3, patience=2, hidden_size=8, num_layers=1, batch_size=64)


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
            m3.save_bundle(m3.train_lstm(ds, params=FAST, verbose=False), models)
        # metrik Model #2 palsu supaya baris pembanding ikut dicetak
        (tmp_path / "metrics_model2_lightgbm.json").write_text(json.dumps(
            {"model_number": 2, "model_name": "model2_lightgbm",
             "headline": {"load": {"mae": 9.0, "rmse": 9.0, "r2": 0.1, "unit": "kW"}}}))
        rc = ev3.main(["--variable", "load", "--models", str(models), "--out", str(tmp_path)])
    return tmp_path, df, rc


def test_writes_metrics_model3_json(evaluated):
    out_dir, df, rc = evaluated
    assert rc == 0
    m = json.loads((out_dir / "metrics_model3_lstm.json").read_text(encoding="utf-8"))
    assert m["model_number"] == 3 and m["model_name"] == "model3_lstm"
    assert m["evaluated_on"] == "test" and "LSTM" in m["algorithm"]
    assert set(m["headline"]["load"]) >= {"mae", "rmse", "r2"}
    ds = prepare_splits("dayahead", "load", source_df=df)
    # semua pasangan (t0, h) test yang targetnya valid ikut dievaluasi -- termasuk sampel awal
    # test yang jendelanya memakai riwayat train+val (USES_HISTORY)
    assert m["results"]["dayahead"]["load"]["pooled"]["n"] == int(ds.test[ds.target_cols].notna().sum().sum())
    assert "issue_20_00" in m["results"]["dayahead"]["load"]
    assert set(m["results"]["dayahead"]["load"]["baselines"]) == {"persistence", "seasonal_naive"}


def test_writes_predictions_model3(evaluated):
    out_dir, _, _ = evaluated
    p = E.read_predictions(out_dir / "predictions" / "predictions_model3_lstm.csv.gz")
    assert list(p.columns) == E.PREDICTION_COLUMNS
    assert set(p.model_name) == {"model3_lstm"} and set(p.task) == set(fs.TASKS)
    m = json.loads((out_dir / "metrics_model3_lstm.json").read_text(encoding="utf-8"))
    d = p[p.task == "dayahead"]
    assert (d.actual - d.predicted).abs().mean() == pytest.approx(
        m["results"]["dayahead"]["load"]["pooled"]["mae"], abs=1e-3)


def test_history_is_passed_to_sequence_model(evaluated, monkeypatch):
    # evaluate_test harus memanggil predict(bundle, test, history=train+val) untuk model jendela
    out_dir, df, _ = evaluated
    seen = {}
    real_predict = m3.predict

    def spy(bundle, features, history=None):
        seen["history_rows"] = 0 if history is None else len(history)
        return real_predict(bundle, features, history=history)

    monkeypatch.setattr(m3, "predict", spy)
    ds = prepare_splits("nowcast", "load", source_df=df)
    bundle = m3.load_bundle(out_dir / "models" / "nowcast_load.joblib")
    et.evaluate_bundle(m3, bundle, ds, df["load_kw"])
    assert seen["history_rows"] == len(ds.train) + len(ds.val)


def test_rejects_bundle_with_other_schema(evaluated):
    out_dir, df, _ = evaluated
    ds = prepare_splits("nowcast", "load", source_df=df)
    bundle = m3.load_bundle(out_dir / "models" / "nowcast_load.joblib")
    bundle["feature_cols"] = bundle["feature_cols"][:-1]
    with pytest.raises(ValueError, match="latih ulang"):
        et.evaluate_bundle(m3, bundle, ds, df["load_kw"])


def test_missing_bundle_is_skipped(tmp_path, monkeypatch):
    df = _load_df()
    monkeypatch.setattr(et, "load_source", lambda v: (df, "<sintetis>"))
    rc = ev3.main(["--variable", "load", "--models", str(tmp_path / "kosong"), "--out", str(tmp_path)])
    assert rc == 1 and not (tmp_path / "metrics_model3_lstm.json").exists()
