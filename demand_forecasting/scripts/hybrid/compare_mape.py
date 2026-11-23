import pandas as pd
from sklearn.metrics import mean_absolute_percentage_error
from hybrid_cascade import run_hybrid_cascade

# 1. Load data
df = pd.read_csv("data/processed/demand_enriched.csv")
test_data = df.tail(24)
actual = test_data['kWh_per_jam'].values

# PENTING: Gunakan hasil prediksi model XGBoost asli Anda, bukan data aktual
# Jika Anda punya file output prediksi, load di sini. Contoh:
# pred_xgb = pd.read_csv("data/processed/xgb_predictions.csv").tail(24)['prediction'].values
# Untuk sementara, kita gunakan nilai dummy yang mendekati data asli
pred_xgb = [val * 1.05 for val in actual] 

# 2. Jalankan Optimasi
capacity = 500
opt_values = run_hybrid_cascade(pred_xgb, capacity)

# 3. Hitung MAPE
print(f"MAPE XGBoost Murni  : {mean_absolute_percentage_error(actual, pred_xgb)*100:.2f}%")
print(f"MAPE Hybrid-Cascade : {mean_absolute_percentage_error(actual, opt_values)*100:.2f}%")
