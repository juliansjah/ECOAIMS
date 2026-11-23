import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_percentage_error
import time
import psutil
import os

# =============================================
# 1. Buat data sintetis 30 hari, resolusi 1 menit
# =============================================
print("📊 Generating synthetic 1-minute data...")
start_time = datetime(2026, 4, 1, 0, 0, 0)
end_time = datetime(2026, 4, 30, 23, 59, 59)
timestamps = pd.date_range(start=start_time, end=end_time, freq='1T')
num_points = len(timestamps)

# Buat pola beban: beban dasar + fluktuasi siang + efek PV (penurunan siang)
hour_of_day = timestamps.hour
day_of_week = timestamps.dayofweek

# Beban dasar (300-500 kW)
base_load = 400 + 50 * np.sin(2 * np.pi * (hour_of_day - 8) / 12)

# Efek hari kerja vs akhir pekan (weekend lebih rendah)
weekend_factor = np.where(day_of_week >= 5, 0.7, 1.0)

# Efek PV (pengurangan beban pada siang hari, puncak sekitar jam 12-14)
pv_factor = 1 - 0.4 * np.exp(-((hour_of_day - 13) / 3) ** 2)

# Noise acak
noise = np.random.normal(0, 15, num_points)

# Gabungkan
p_ave = base_load * weekend_factor * pv_factor + noise
p_ave = np.maximum(p_ave, 50)

df_1min = pd.DataFrame({'timestamp': timestamps, 'P_AVE': p_ave})
print(f"✅ Generated {len(df_1min)} rows (1-min resolution)")

# =============================================
# 2. Resample ke 15 menit (aggregate mean)
# =============================================
print("\n🔄 Resampling to 15-minute resolution...")
df_1min.set_index('timestamp', inplace=True)
df_15min = df_1min.resample('15T').mean().dropna()
df_15min.reset_index(inplace=True)
print(f"✅ Resampled to {len(df_15min)} rows (15-min resolution)")

# Simpan ke CSV
output_dir = "data"
os.makedirs(output_dir, exist_ok=True)
csv_path = os.path.join(output_dir, "p_ave_15min_clean.csv")
df_15min.to_csv(csv_path, index=False)
print(f"✅ Data saved to {csv_path}")

# =============================================
# 3. Test DLinear (Ridge) dengan lag features
# =============================================
print("\n🚀 Running DLinear (Ridge) validation...")
df = pd.read_csv(csv_path, parse_dates=['timestamp'])
y = df['P_AVE'].values

# Buat fitur lag: 24 jam = 96 steps (karena 15 menit)
lag = 96
X = np.column_stack([np.roll(y, i) for i in range(1, lag+1)])[lag:]
y = y[lag:]

# Train/val split time-based (80/20)
split = int(0.8 * len(X))
X_train, X_val = X[:split], X[split:]
y_train, y_val = y[:split], y[split:]

# Train Ridge
model = Ridge(alpha=1.0)
start_time = time.time()
model.fit(X_train, y_train)
train_time = time.time() - start_time

# Predict
pred = model.predict(X_val)
mape = mean_absolute_percentage_error(y_val, pred) * 100

# Monitor RAM usage
ram_used = psutil.virtual_memory().used / (1024**3)

print(f"\n📈 VALIDATION RESULTS (DLinear / Ridge):")
print(f"   - Training time: {train_time:.3f} seconds")
print(f"   - MAPE: {mape:.2f}%")
print(f"   - RAM usage (current process): {ram_used:.2f} GB")
print(f"   - Number of validation samples: {len(y_val)}")

# Plot (opsional)
try:
    import matplotlib.pyplot as plt
    plt.figure(figsize=(12,5))
    plt.plot(y_val[:100], label='Actual')
    plt.plot(pred[:100], label='Predicted')
    plt.title('DLinear (Ridge) Forecast - First 100 validation points')
    plt.legend()
    plt.savefig(os.path.join(output_dir, 'dlinear_validation_plot.png'))
    print(f"✅ Plot saved to {os.path.join(output_dir, 'dlinear_validation_plot.png')}")
except ImportError:
    print("⚠️ matplotlib not available, skip plotting.")

print("\n✅ Done. Data and validation ready for ensemble integration.")
