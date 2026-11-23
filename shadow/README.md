# shadow/ -- perangkat L0 (mode bayangan) dan replay

Item tracker 3.30 (perangkat) dan 3.4 (L0 shadow murni). Dibuat ulang 24 Okt 2026.

**L0** = sistem menghitung setpoint rekomendasi dan mencatatnya berdampingan dengan setpoint aktual.
Tidak ada rekomendasi ke operator, tidak ada perintah, tidak ada perubahan operasi AC.

| Modul | Fungsi utama | Syarat yang dijaga |
|---|---|---|
| `hashing.py` | `copy_raw`, `sha256_file`, `write_manifest`, `verify_manifest` | replay (i): berkas mentah disalin apa adanya + hash |
| `indoor_logger.py` | `read_logger`, `quality_report`, `gaps_table`, `operational_kpi`, `hourly_mean` | gerbang (a): celah <= 2 %, tiap celah punya kolom `penyebab` |
| `ac_event_log.py` | `read_events`, `ac_state_at`, `read_occupancy`, `write_template` | setpoint aktual hanya dari kejadian <= t; okupansi agregat |
| `l0_dataset.py` | `build_l0_dataset`, `save_l0_dataset`, `check_safety`, `make_mpc_recommender` | replay (ii) data <= t0; replay (iii) label mode; gerbang (c) 0 pelanggaran |

## Format logger (diperiksa pada CHA01001.XLS asli)
Teks TSV ber-ekstensi `.XLS` (bukan Excel), pemisah baris CR, kolom `Position, Date, Time, ChN_Value, ChN_Unit`,
satuan di tiap baris (`%RH`, `DEGREE C`, `PPM`). Kanal dikenali dari satuan. Cap waktu diasumsikan WIB.
Jangan buka berkas logger di Excel lalu simpan ulang: hash akan berubah.

Berkas asli: `ai_forecast/data/raw/indoor_logger/CHA01001.XLS` + `manifest.json` (sha256 `c28bf7d6...a39b`).

## Contoh
```python
from shadow import indoor_logger as il, l0_dataset as l0
df = il.read_logger("ai_forecast/data/raw/indoor_logger/CHA01001.XLS")
rep = il.quality_report(df)                      # rep["gap_pct"], rep["gaps"], rep["restarts"]
il.gaps_table(rep).to_csv("celah_CHA01001.csv", index=False)   # isi kolom 'penyebab'
print(il.operational_kpi(df))                    # KPI Permenkes per hari kerja
ds = l0.build_l0_dataset(times, df, recommender=None, mode="replay")
```

## Batasan saat ini
- `make_mpc_recommender` menolak jalan (`WeatherUnavailableError`) bila cuaca luar terukur <= t0 tidak ada atau
  lebih tua dari 2 jam. Untuk Okt 2026 sumber cuaca luar belum ada (3.21), jadi rekomendasi belum bisa dibuat.
- Batas laju perubahan setpoint belum ditetapkan pembimbing -> `check_safety` melaporkan `tidak_diperiksa`.
- Formulir OB (`write_template`) ditahan sampai pembimbing menjawab apakah pencatatan perlu.

Test: `tests/test_shadow_l0.py` (13).
