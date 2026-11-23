"""
Test LSTM training with MultiEndUseForecaster.
Tries multiple approaches to work around Keras 3 hang issue.
"""
import os
import sys
import time
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3'

import pandas as pd
import numpy as np
from ai_models.forecasting import MultiEndUseForecaster

# ============================================================
# Create model and data
# ============================================================
model = MultiEndUseForecaster(
    end_use_cols=['HVAC', 'Lighting', 'Pump'],
    sequence_length=24, forecast_horizon=1,
    model_type='lstm', scaler_type='standard',
)

np.random.seed(42)
n = 48
idx = pd.date_range('2026-04-23', periods=n, freq='h')
df = pd.DataFrame({
    'timestamp': idx,
    'HVAC': 50 + 10*np.sin(2*np.pi*np.arange(n)/24) + np.random.normal(0,2,n),
    'Lighting': 20 + 15*np.sin(2*np.pi*(np.arange(n)-6)/24) + np.random.normal(0,1,n),
    'Pump': 15 + 5*np.sin(2*np.pi*(np.arange(n)+3)/24) + np.random.normal(0,1,n),
    'temperature': 30 + 5*np.sin(2*np.pi*np.arange(n)/24),
    'humidity': 65 - 10*np.sin(2*np.pi*np.arange(n)/24),
})

clean = model._sanitize_dataframe(df)
feat = model._build_feature_frame(clean, fit=True)
fv = feat[model._feature_cols].values.astype(float)
tv = feat[model._target_cols].values.astype(float)
model._fit_scalers(fv, tv)
xf = model._transform_features(fv)
yt = model._transform_targets(tv)
X, y = model._build_sequences(xf, yt, horizon=1)

print(f'X: {X.shape} {X.dtype}, y: {y.shape} {y.dtype}', flush=True)
print(f'NaN? X:{np.isnan(X).any()} y:{np.isnan(y).any()}', flush=True)
print(f'Inf? X:{np.isinf(X).any()} y:{np.isinf(y).any()}', flush=True)

# ============================================================
# Approach 1: Use tf.data.Dataset
# ============================================================
print('\n=== Approach 1: tf.data.Dataset ===', flush=True)
import tensorflow as tf

m1 = tf.keras.Sequential([
    tf.keras.layers.Input(shape=(X.shape[1], X.shape[2])),
    tf.keras.layers.LSTM(96),
    tf.keras.layers.Dense(64, activation='relu'),
    tf.keras.layers.Dense(y.shape[1]),
])
m1.compile(optimizer='adam', loss='mse')

dataset = tf.data.Dataset.from_tensor_slices((X, y))
dataset = dataset.batch(16).prefetch(1)

t0 = time.time()
h1 = m1.fit(dataset, epochs=3, verbose=1)
t1 = time.time()
print(f'OK! Loss: {h1.history["loss"]}, Time: {t1-t0:.1f}s', flush=True)

# ============================================================
# Approach 2: Use build_lstm_model + fit with tf.data
# ============================================================
print('\n=== Approach 2: build_lstm_model + tf.data ===', flush=True)
m2 = model.build_lstm_model(input_shape=(X.shape[1], X.shape[2]), output_size=y.shape[1])
dataset2 = tf.data.Dataset.from_tensor_slices((X, y)).batch(16).prefetch(1)
t0 = time.time()
h2 = m2.fit(dataset2, epochs=3, verbose=1)
t1 = time.time()
print(f'OK! Loss: {h2.history["loss"]}, Time: {t1-t0:.1f}s', flush=True)

# ============================================================
# Approach 3: Use build_model + fit with tf.data
# ============================================================
print('\n=== Approach 3: build_model + tf.data ===', flush=True)
model3 = MultiEndUseForecaster(
    end_use_cols=['HVAC', 'Lighting', 'Pump'],
    sequence_length=24, forecast_horizon=1,
    model_type='lstm', scaler_type='standard',
)
model3._build_feature_frame(clean, fit=True)
model3._fit_scalers(fv, tv)
backend = model3.build_model(input_shape=(X.shape[1], X.shape[2]), output_size=y.shape[1])
print(f'Backend: {backend}', flush=True)
dataset3 = tf.data.Dataset.from_tensor_slices((X, y)).batch(16).prefetch(1)
t0 = time.time()
h3 = model3.model.fit(dataset3, epochs=3, verbose=1)
t1 = time.time()
print(f'OK! Loss: {h3.history["loss"]}, Time: {t1-t0:.1f}s', flush=True)

# ============================================================
# Approach 4: train() method with tf.data internally
# ============================================================
print('\n=== Approach 4: train() method ===', flush=True)
model4 = MultiEndUseForecaster(
    end_use_cols=['HVAC', 'Lighting', 'Pump'],
    sequence_length=24, forecast_horizon=1,
    model_type='lstm', scaler_type='standard',
)
t0 = time.time()
result = model4.train(df, epochs=3, batch_size=16, verbose=0, validation_split=0.0)
t1 = time.time()
print(f'Backend: {result["backend"]}, Loss: {result["loss_history"]}, Time: {t1-t0:.1f}s', flush=True)
if result['backend'] == 'lstm':
    print('LSTM BERHASIL!', flush=True)
else:
    print('LSTM GAGAL (fallback to linear)', flush=True)
