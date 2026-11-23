from ai_models.forecasting import MultiEndUseForecaster, simulate_multi_end_use_dataset


def main():
    """Contoh penggunaan modul forecasting multi-end-use end-to-end."""
    df = simulate_multi_end_use_dataset(periods=24 * 14)
    forecaster = MultiEndUseForecaster(
        end_use_cols=["HVAC", "Lighting", "Pump"],
        sequence_length=24,
        forecast_horizon=12,
        model_type="auto",
        scaler_type="standard",
    )
    train_info = forecaster.train(df, epochs=8, batch_size=16, verbose=0, validation_split=0.15, patience=4)
    forecast = forecaster.forecast_next(df)
    multi_forecast = forecaster.forecast_multi_step(df, horizon=12)
    new_data = simulate_multi_end_use_dataset(periods=18, seed=99)[["timestamp", "HVAC", "Lighting", "Pump", "temperature", "humidity", "wind_speed", "ghi"]]
    rolling_info = forecaster.rolling_retrain(new_data, retrain_window=24 * 14, epochs=2, batch_size=16, verbose=0, incremental=True)

    print("=== ECO-AIMS AI Forecasting Demo ===")
    print("Backend:", train_info["backend"])
    print("Loss history:", train_info["loss_history"][-3:])
    print("Metrics:", train_info["metrics"]["overall"])
    print("Next timestep forecast:", forecast.values)
    print("12-step forecast head:", multi_forecast.values[:3])
    print("Rolling retrain status:", rolling_info["retrained"])


if __name__ == "__main__":
    main()
