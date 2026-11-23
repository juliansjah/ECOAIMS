import pytest
from ai_models.forecasting import MultiEndUseForecaster, run_forecasting_demo, simulate_multi_end_use_dataset
import numpy as np


def test_make_sequences_shape():
    df = simulate_multi_end_use_dataset(periods=60)
    model = MultiEndUseForecaster(
        end_use_cols=["HVAC", "Lighting", "Pump"],
        sequence_length=8,
        forecast_horizon=3,
        model_type="linear",
        scaler_type="standard",
    )
    X, y = model.make_sequences(df)
    assert X.shape[1:] == (8, X.shape[2])
    assert y.shape[1] == 9


def test_train_and_forecast_linear():
    df = simulate_multi_end_use_dataset(periods=120)
    model = MultiEndUseForecaster(
        end_use_cols=["HVAC", "Lighting", "Pump"],
        sequence_length=12,
        forecast_horizon=6,
        model_type="linear",
        scaler_type="minmax",
    )
    train_info = model.train(df, epochs=4, batch_size=8, verbose=0, validation_split=0.2)
    assert train_info["backend"] == "linear_sequence"
    assert "metrics" in train_info
    assert "MAE" in train_info["metrics"]
    assert train_info["forecast_horizon"] == 6
    forecast = model.forecast_next(df)
    assert set(forecast.values.keys()) == {"HVAC", "Lighting", "Pump"}
    assert all(np.isfinite(v) for v in forecast.values.values())
    multi = model.forecast_multi_step(df, horizon=4)
    assert multi.horizon == 4
    assert len(multi.values) == 4
    assert set(multi.values[0].keys()) == {"HVAC", "Lighting", "Pump"}


def test_rolling_retrain_and_stream_update():
    base_df = simulate_multi_end_use_dataset(periods=150)
    model = MultiEndUseForecaster(
        end_use_cols=["HVAC", "Lighting", "Pump"],
        sequence_length=10,
        forecast_horizon=3,
        model_type="linear",
    )
    model.train(base_df, epochs=4, batch_size=8, verbose=0)
    new_data = simulate_multi_end_use_dataset(periods=20, seed=15)
    result = model.rolling_retrain(new_data, retrain_window=120, epochs=2, batch_size=8, verbose=0, incremental=True)
    assert result["retrained"] is True
    assert result["mode"] in {"incremental", "full_or_finetune"}
    update = model.update_stream(
        {
            "timestamp": "2026-02-10 11:00:00",
            "HVAC": 50.0,
            "Lighting": 30.0,
            "Pump": 12.0,
            "temperature": 30.0,
            "humidity": 65.0,
        },
        retrain_every=1,
        epochs=1,
        batch_size=8,
        verbose=0,
    )
    assert "forecast" in update
    assert isinstance(update["forecast"], dict) or update["forecast"] is None


def test_feature_store_batch_update():
    base_df = simulate_multi_end_use_dataset(periods=140)
    model = MultiEndUseForecaster(
        end_use_cols=["HVAC", "Lighting", "Pump"],
        sequence_length=12,
        forecast_horizon=4,
        model_type="linear",
    )
    model.train(base_df, epochs=4, batch_size=8, verbose=0)
    incoming = simulate_multi_end_use_dataset(periods=16, seed=33)
    update_info = model.update_from_feature_store(
        feature_store_df=incoming,
        retrain_window=200,
        epochs=2,
        batch_size=8,
        verbose=0,
        incremental=True,
    )
    assert update_info["retrained"] is True
    assert update_info["mode"] in {"incremental", "full_or_finetune"}


@pytest.mark.skip(reason='TensorFlow/Metal GPU hang in pytest on Apple M1 — run standalone only')
def test_demo_function_returns_expected_keys():
    out = run_forecasting_demo(sequence_length=8, forecast_horizon=4, epochs=3, batch_size=8, verbose=0)
    assert "train_info" in out
    assert "next_forecast" in out
    assert "multi_step_forecast" in out
    assert "rolling_info" in out
    assert set(out["next_forecast"].keys()) == {"HVAC", "Lighting", "Pump"}
    assert isinstance(out["multi_step_forecast"], list)
    assert len(out["multi_step_forecast"]) == 4
