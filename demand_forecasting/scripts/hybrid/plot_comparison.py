import pandas as pd
import matplotlib.pyplot as plt
from hybrid_cascade import run_hybrid_cascade

# 1. Persiapan Data
df = pd.read_csv("data/processed/demand_enriched.csv")
data_subset = df.tail(24)['kWh_per_jam'].tolist()
CAPACITY_LIMIT = 500  # Sesuaikan dengan batas fisik gedung Anda

# 2. Mendapatkan hasil optimasi
optimized_results = run_hybrid_cascade(data_subset, CAPACITY_LIMIT)

# 3. Visualisasi
plt.figure(figsize=(12, 6))
plt.plot(data_subset, label='Prediksi XGBoost (Baseline)', marker='o', linestyle='--')
plt.plot(optimized_results, label='Hasil Hybrid-Cascade (Optimized)', marker='x', linewidth=2)
plt.axhline(y=CAPACITY_LIMIT, color='r', linestyle='-', label='Batas Kapasitas Fisik')

plt.title('Perbandingan Prediksi XGBoost vs Hybrid-Cascade Optimization')
plt.xlabel('Jam ke-')
plt.ylabel('Konsumsi Energi (kWh)')
plt.legend()
plt.grid(True)
plt.savefig('docs/plots/comparison_plot.png')
print("Plot telah disimpan di docs/plots/comparison_plot.png")
plt.show()
