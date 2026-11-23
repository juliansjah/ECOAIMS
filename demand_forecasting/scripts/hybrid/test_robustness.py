from hybrid_cascade import run_hybrid_cascade
import pandas as pd

# Load data
df = pd.read_csv("data/processed/demand_enriched.csv")
data_subset = df.tail(24)['kWh_per_jam'].tolist()

# Skenario: Batas dinamis (500 saat jam sibuk, 300 saat jam malam)
# Jam 0-6 (malam) = 300, Jam 7-24 (siang/sibuk) = 500
dynamic_limits = [300 if i < 7 else 500 for i in range(24)]

# Uji per jam
results = []
for i in range(24):
    val = run_hybrid_cascade([data_subset[i]], dynamic_limits[i])
    results.append(val[0])

print("Uji Robustness dengan Kapasitas Dinamis Selesai.")
print("Hasil per jam:", results[:10], "...")
