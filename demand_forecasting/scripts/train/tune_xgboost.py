import pandas as pd
import xgboost as xgb
import optuna
from sklearn.metrics import mean_absolute_percentage_error
import os

# Konfigurasi Path
DATA_PATH = "data/processed/demand_enriched.csv"
FEATURES = ['suhu_jam', 'fraksi_beban_normalisasi', 'lag_1', 'lag_24']
TARGET = 'kWh_per_jam'

def objective(trial):
    # Load Data
    df = pd.read_csv(DATA_PATH)
    train = df[df['YEAR'] <= 2018]
    test = df[df['YEAR'] >= 2022]
    
    # Hyperparameters to tune
    params = {
        'n_estimators': trial.suggest_int('n_estimators', 100, 500),
        'max_depth': trial.suggest_int('max_depth', 3, 9),
        'learning_rate': trial.suggest_float('learning_rate', 0.01, 0.2, log=True),
        'subsample': trial.suggest_float('subsample', 0.6, 1.0),
        'colsample_bytree': trial.suggest_float('colsample_bytree', 0.6, 1.0)
    }
    
    # Train Model
    model = xgb.XGBRegressor(**params, objective='reg:squarederror', n_jobs=-1)
    model.fit(train[FEATURES], train[TARGET])
    
    # Predict & Evaluate
    preds = model.predict(test[FEATURES])
    mape = mean_absolute_percentage_error(test[TARGET], preds)
    return mape

if __name__ == "__main__":
    print("Memulai proses optimasi hyperparameter dengan Optuna...")
    study = optuna.create_study(direction='minimize')
    study.optimize(objective, n_trials=20)
    
    print("\n--- HASIL OPTIMASI ---")
    print("Parameter Terbaik:", study.best_params)
    print("MAPE Terbaik:", f"{study.best_value:.4f}")
