# test_lightgbm.py
import pandas as pd
import numpy as np
import lightgbm as lgb
from sklearn.metrics import mean_absolute_percentage_error
import time
import psutil
import os

# Baca data 15 menit yang sudah bersih (dari Langkah 1)
csv_path = "data/p_ave_15min_clean.csv"
if not os.path.exists(csv_path):
    raise FileNotFoundError(f"Dataset tidak ditemukan di {csv_path}. Jalankan prepare_and_test.py terlebih dahulu.")

df = pd.read_csv(csv_path, parse_dates=['timestamp'])
y = df['P_AVE'].values

# Buat fitur lag (96 lag = 24 jam)
lag = 96
X = np.column_stack([np.roll(y, i) for i in range(1, lag+1)])[lag:]
y = y[lag:]

# Train/val split time-based (80/20)
split = int(0.8 * len(X))
X_train, X_val = X[:split], X[split:]
y_train, y_val = y[:split], y[split:]

print(f"Training samples: {len(X_train)}, Validation samples: {len(X_val)}")

# LightGBM dengan parameter ringan untuk M1 8GB
model = lgb.LGBMRegressor(
    n_estimators=200,
    max_depth=8,
    learning_rate=0.05,
    num_threads=2,           # batasi thread agar RAM aman
    verbose=-1,
    random_state=42
)

start_time = time.time()
model.fit(X_train, y_train)
train_time = time.time() - start_time

pred = model.predict(X_val)
mape = mean_absolute_percentage_error(y_val, pred) * 100

ram = psutil.virtual_memory().used / (1024**3)  # RAM sistem

print(f"\n📊 LightGBM Validation Results")
print(f"   - MAPE: {mape:.2f}%")
print(f"   - Training time: {train_time:.3f} seconds")
print(f"   - System RAM usage: {ram:.2f} GB")
