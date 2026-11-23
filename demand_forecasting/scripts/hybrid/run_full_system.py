import pandas as pd
from hybrid_cascade import run_hybrid_cascade

# Load data hasil tuning baseline
df = pd.read_csv("data/processed/demand_enriched.csv")
# Mengambil sampel prediksi (misal: 24 jam terakhir)
data_subset = df.tail(24)['kWh_per_jam'].tolist()

# Batas fisik gedung (misal: kapasitas puncak 500 kWh)
CAPACITY_LIMIT = 500 

final_optimized = run_hybrid_cascade(data_subset, CAPACITY_LIMIT)
print(f"Optimasi selesai untuk {len(final_optimized)} jam.")
print(f"Contoh beban setelah optimasi: {final_optimized[:5]}")
