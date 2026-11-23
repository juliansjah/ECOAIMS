# test_tcn.py
import pandas as pd
import numpy as np
import time
import psutil
import os
import torch
from darts import TimeSeries
from darts.models import TCNModel
from sklearn.metrics import mean_absolute_percentage_error

# Cek MPS availability
device = "mps" if torch.backends.mps.is_available() else "cpu"
print(f"Using device: {device}")

# Data
csv_path = "data/p_ave_15min_clean.csv"
if not os.path.exists(csv_path):
    raise FileNotFoundError(f"Dataset tidak ditemukan di {csv_path}. Jalankan prepare_and_test.py terlebih dahulu.")

df = pd.read_csv(csv_path, parse_dates=['timestamp'])
# Cast ke float32 agar kompatibel dengan MPS (Metal) yg tdk support float64
df['P_AVE'] = df['P_AVE'].astype('float32')
series = TimeSeries.from_dataframe(df, time_col='timestamp', value_cols='P_AVE')

# Split train/val (80% train, 20% val)
train, val = series.split_before(0.8)
print(f"Train length: {len(train)} points, Val length: {len(val)} points")

# Parameter ringan untuk M1 8GB
model = TCNModel(
    input_chunk_length=48,      # 12 jam (48 * 15 menit)
    output_chunk_length=24,     # 6 jam prediksi
    num_filters=32,
    kernel_size=3,
    n_epochs=50,
    batch_size=32,
    random_state=42,
    pl_trainer_kwargs={
        "accelerator": device,
        "devices": 1,
        "enable_progress_bar": False
    }
)

print("Training TCN...")
start_time = time.time()
model.fit(train, verbose=False)
train_time = time.time() - start_time

# Prediksi 24 step (6 jam) untuk validation
pred = model.predict(n=24, series=train)
# Ambil 24 titik pertama dari validation set untuk perbandingan
actual = val[:24].values().flatten()
predicted = pred.values().flatten()

mape = mean_absolute_percentage_error(actual, predicted) * 100

ram = psutil.virtual_memory().used / (1024**3)

print(f"\n📊 TCN Validation Results (first 24 steps / 6 hours)")
print(f"   - MAPE: {mape:.2f}%")
print(f"   - Training time: {train_time:.2f} seconds")
print(f"   - System RAM usage: {ram:.2f} GB")
print(f"   - Device used: {device}")

# Save model checkpoint untuk ensemble
os.makedirs("models", exist_ok=True)
ckpt_path = "models/tcn_checkpoint.pt"
model.save(ckpt_path)
print(f"✅ TCN checkpoint saved to {ckpt_path}")
