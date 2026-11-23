import pandas as pd
import os

# Konfigurasi Path
INPUT_PATH = "data/demand_canonical_clean.csv"
OUTPUT_DIR = "data/processed"
OUTPUT_PATH = os.path.join(OUTPUT_DIR, "demand_enriched.csv")

def add_lag_features():
    # Pastikan direktori output ada
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    
    # 1. Load Data
    if not os.path.exists(INPUT_PATH):
        print(f"Error: File {INPUT_PATH} tidak ditemukan.")
        return
        
    df = pd.read_csv(INPUT_PATH)
    
    # 2. Pastikan urut kronologis (Sangat penting untuk fitur lag)
    # Menggunakan timestamp canonical
    df['timestamp'] = pd.to_datetime({'year': df['YEAR'], 'month': df['MO'], 'day': df['DY'], 'hour': df['HR']})
    df = df.sort_values('timestamp')
    
    # 3. Create Lag Features
    # t-1: Beban 1 jam lalu
    # t-24: Beban 24 jam lalu (pola harian)
    df['lag_1'] = df['kWh_per_jam'].shift(1)
    df['lag_24'] = df['kWh_per_jam'].shift(24)
    
    # 4. Handle Missing Values hasil shifting (24 baris pertama akan jadi NaN)
    df = df.dropna()
    
    # 5. Simpan dataset hasil enriched
    df.to_csv(OUTPUT_PATH, index=False)
    print(f"Sukses! Dataset enriched tersimpan di: {OUTPUT_PATH}")
    print(f"Fitur baru yang ditambahkan: ['lag_1', 'lag_24']")
    print(f"Jumlah baris akhir: {len(df)}")

if __name__ == "__main__":
    add_lag_features()
