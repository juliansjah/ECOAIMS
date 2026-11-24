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

## Satu perintah: logger + cuaca -> MPC -> keluaran L0 (item 3.8)
```
python -m shadow.run_l0 --logger <CHA01001.XLS> --weather <S_2025_2026_ekstensi.csv> \
    --start 2026-11-02 --end 2026-11-05 --out output/l0/replay_nov2026
```
Keluaran: `l0_replay.csv` (kolom `L0_COLUMNS`, hash logger per baris, `mode=replay`) dan `summary_replay.json`
(kualitas logger, cek batas setpoint 18-28 °C; cek batas laju = `tidak_diperiksa` sampai pembimbing menetapkan angkanya).
Tiap langkah hanya memakai data <= t0. Diuji di `tests/test_e2e_l0_pipeline.py` (logger asli CHA01001.XLS).
Kondisi awal ruangan di jalur L0 = pembacaan logger terakhir <= t0 (item 3.19 untuk jalur L0).
CATATAN: `prediksi_suhu_ruang_c` dan `prediksi_energi_kwh` berasal dari model termal bawaan engine yang BELUM
dikalibrasi (tau bawaan 3,0 jam vs teramati ±1,7 jam; lihat tracker 3.37/3.40). Jangan dipakai sebagai angka penghematan.

## Pemeriksaan data ruang sebelum MPC (item 3.9)
`build_l0_dataset` tidak memberi rekomendasi (kolom `catatan` berisi alasannya) bila
- pembacaan ruang terakhir lebih tua dari 1 jam (`max_indoor_age_h`): logger diduga mati;
- suhu di luar 10-45 °C, RH di luar 5-100 %, atau kosong: nilai tidak masuk akal;
- suhu DAN RH persis sama selama 3 jam (`stuck_h`): sensor diduga macet
  (pada 42 hari data CHA01001 kondisi ini tidak pernah terjadi, jadi tidak ada alarm palsu);
- engine gagal pada satu langkah, atau setpoint engine bukan angka. Run tidak berhenti.
Replay nyata 22 Okt-5 Nov 2026: 143/143 langkah direkomendasikan, 0 alarm palsu, setpoint 24-26 °C.
Tes: `tests/test_disturbance_3_9.py` (12 tes, termasuk cuaca 38-40 °C dan 15 °C dengan beban panas KRKE berat).
