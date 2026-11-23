# Skema Fitur & Target Forecast — Item 2.4 (Nowcast) dan 2.5 (H+24)

Kode sumber kebenaran: `ai_forecast/features/forecast_schema.py` (versi `2.4-2.5/v1`).
Bukti validasi ke data asli: `python ai_forecast/features/check_forecast_schema.py`.
Test: `pytest tests/test_ai_forecast_schema.py` (15 test lulus).

Sesuai revisi v7/v8: AI **hanya** meramal kondisi mentah (suhu luar & beban listrik).
Keputusan setpoint/trigger tetap di MPC/CEM/GA (`precooling/optimizer.py`). RH **bukan** target (item 2.5A).

## 1. Target

| Variabel | Kolom | Satuan | Sumber default | Cara hitung |
|---|---|---|---|---|
| Suhu luar | `outdoor_temp_c` | °C | `S_2006_2024.csv` kolom `T2M` (NASA, 2006–2024, per jam, tanpa gap) | dipakai apa adanya |
| Beban listrik | `load_kw` | kW | HIOKI `lt2_*.xlsx` kolom `WP+_INTVL[Wh]_1` (Lantai 2, 1 menit) | rata-rata (Wh/menit × 60 / 1000) per jam, valid jika ≥ 45 sampel |

Nama kolom target: `y_<kolom>_hHH`, contoh `y_outdoor_temp_c_h01`, `y_load_kw_h24` (dipakai 2.7).

| Task | Item | Horizon | Kapan dipakai MPC |
|---|---|---|---|
| `nowcast` | 2.4 | h = 1..6 jam dari t0 | koreksi sepanjang hari / jelang jendela precooling |
| `dayahead` | 2.5 | h = 1..24 jam dari t0 (bergulir) | ramalan resmi t0 = 20:00 → mencakup precooling & jam kerja besok |

## 2. Aturan anti-leakage

- t0 = jam terakhir yang datanya sudah lengkap. Semua fitur hanya dari observasi jam ≤ t0.
- Pengecualian: kalender yang sudah diketahui (jam, hari, libur resmi) dan prakiraan cuaca resmi yang terbit ≤ t0.
- Agregat "harian" dihitung sebagai jendela bergulir yang **berakhir di t0** (`*_roll24_*`), bukan agregat hari kalender (agregat hari kalender di `train_precooling_ai.py` lama ikut melihat jam setelah t0).
- Nilai aktual masa depan tidak boleh dipakai sebagai pengganti prakiraan cuaca.

## 3. Fitur per task

| Grup | Nowcast (2.4) | Day-ahead (2.5) |
|---|---|---|
| Kalender t0 | hour/dow/doy sin-cos, is_workday, is_holiday, is_rainy_season | sama |
| Kalender masa depan (beban) | `hours_to_occupancy` | `next_day_is_workday`, `next_day_is_holiday` |
| Lag variabel sendiri | lag 0,1,2,3,6,23 | lag 0..23 (profil 24 jam) + lag 167 |
| Tren | delta 1 jam, delta 3 jam | – |
| Rolling (berakhir di t0) | mean 3/6 jam; mean/min/max 24 jam | mean/min/max 24 jam; mean 168 jam |
| Cuaca teramati (suhu saja) | RH2M, T2MDEW, ALLSKY/CLRSKY GHI, WS10M, PS, PRECTOTCORR, GHI roll 3 jam | sama |
| Kualitas data (beban) | `load_kw_missing_24h` | sama |
| **Belum aktif** | `outdoor_temp_c_obs` utk beban | + `nwp_temp_c_fcst_h01..h24` |

Jumlah fitur aktif: nowcast suhu 30, nowcast beban 24, day-ahead suhu 46, day-ahead beban 41.

Kolom NASA yang sengaja tidak dipakai: `ALLSKY_KT`, `ALLSKY_SRF_ALB` (49% −999), `WSC` (31.6% NaN), serta kolom redundan (lihat `EXCLUDED_SOURCE_COLUMNS`).

## 4. Hasil uji ke data asli

| Seri | Rentang | Jam valid | Pasangan (t0,h) valid nowcast / day-ahead |
|---|---|---|---|
| Suhu NASA | 2006-01-01 → 2024-12-31 | 166.560 (100%) | 999.339 / 3.997.140 |
| Beban lt2 | 2026-04-21 → 2026-06-29 | 1.137 dari 1.656 (68,7%) | 5.589 / 19.536 |

Persentase jam beban valid per jam-dalam-hari:

```
jam   00 01 02 03 04 05 06 07 08 09 10 11 12 13 14 15 16 17-23
%    100 100 100 39  0  0 43 48 51 54 54 55 52 55 55 58 84 100
```

## 5. Temuan yang perlu diketahui pembimbing

1. **Bug parsing Excel di lt2/lt3.** Sel `P_AVE[W]_1` yang tersimpan sebagai angka bernilai 1000× (contoh `+13.847E+03` terbaca 13.847.000). Karena itu target beban diambil dari `WP+_INTVL[Wh]_1` yang seluruhnya teks dan konsisten (230,8 Wh/menit × 60 = 13,85 kW, sama dengan P_AVE versi teks). Catatan 2.3 "kualitas bagus" perlu ditambah poin ini.
2. **Jam 04:00–05:59 tidak pernah terukur di lt2**, dan jam 06–15 hanya ada di sekitar separuh hari. Akibatnya tidak ada satu pun t0 dengan 24 target beban lengkap. Skema memakai kebijakan `mask_per_horizon`: target NaN dibuang per horizon, bukan per baris. Ini justru jam jendela precooling, jadi akurasi beban di jam itu tidak bisa dievaluasi dengan data sekarang.
3. **Data beban hanya ±69 hari** dan tidak tumpang-tindih dengan NASA (berhenti 2024); dengan AWS BRIN hanya 9 hari. Fitur suhu untuk model beban (`outdoor_temp_c_obs`) dimatikan sampai strategi overlap diputuskan.
4. **Libur nasional 2026** belum ada di data HIOKI. `is_holiday` untuk data 2026 harus diisi dari daftar libur resmi (SKB 3 Menteri) saat 2.6.
5. **Prakiraan cuaca untuk 2.5** butuh arsip prakiraan historis (BMKG/Open-Meteo). Slot fitur `nwp_temp_c_fcst_hHH` sudah disiapkan tapi dimatikan.

## 6. Default yang dipilih (bisa diubah di `forecast_schema.py`)

- Nowcast 6 jam (`NOWCAST_HORIZONS`); day-ahead 24 jam bergulir, ramalan operasional jam 20:00 (`DAYAHEAD_OPERATIONAL_ISSUE_HOUR`).
- Sumber suhu NASA `T2M` (alternatif AWS BRIN menunggu keputusan pembimbing).
- Beban dari lt2 saja; lt3 tidak dipakai (banyak P negatif, bukan lantai target).
- Jam beban valid jika ≥ 45 dari 60 sampel (`LOAD_MIN_SAMPLES_PER_HOUR`).
