# 3.1 — Pemetaan format input MPC/CEM/GA (precooling) dan sumber datanya

Disusun 16 Okt 2026, Mahasiswa A. Dasar: kode `precooling/` di BE (versi 16 Okt), arahan pembimbing
16 Okt (SNI 25–27 °C, RH 55 %, HVAC 08–16 Senin–Jumat), dan uji sensitivitas
`precooling/scripts/sensitivity_input_3_1.py`.

## 1. Ringkasan

1. Ketiga optimizer (grid, MPC, CEM, GA) menerima **satu kontrak yang sama**: `PrecoolingEngineInput`
   (`precooling/contracts.py`). Tidak ada format input terpisah per algoritma.
2. Yang benar-benar menggerakkan keputusan: **deret suhu luar** (`weather[].outdoor_temp_c`),
   **deret RH luar** (`weather[].outdoor_rh_pct`), **kondisi awal ruangan** (`indoor[0]`), dan
   **batas kenyamanan** (dari konfigurasi). Ini dibuktikan uji sensitivitas di bagian 4.
3. **Saat ini tidak ada sumber cuaca nyata.** Bila payload kosong, `precooling/api.py`
   (`_ensure_minimum_payload`) mengisi cuaca tiruan 30–33 °C / RH 75–82 % dan ruangan 26 °C / 60 %.
   Jadi ramalan suhu AI (Bulan 2) punya tempat yang jelas: mengisi `weather[].outdoor_temp_c`.
   Ini sejalan dengan arahan pembimbing: suhu luar diserap bangunan, suhu dalam diatur HVAC.
4. **Ramalan beban listrik (load) belum punya tempat** di kontrak. Simulator menghitung beban HVAC
   sendiri dari model termal; beban internal gedung dianggap konstan (`building.internal_gain_w`, 800 W).
5. Batas kenyamanan default di kode = **21–25 °C, RH 40–60 %** (bukan "ASHRAE 22,0–24,5" seperti tertulis
   di tracker). Untuk SNI cukup **ubah konfigurasi** (`ComfortLimitsSettings`), algoritma tidak perlu diubah,
   karena `config_service.apply_to_payload` selalu menimpa batas di payload dengan nilai konfigurasi.
6. Field `ai_target_setpoint_c` / `ai_model_confidence` **belum ada**, begitu juga auto-executor/penjadwal.

## 2. Tabel field: dipakai di mana, sumber sekarang, usulan sumber

| Field `PrecoolingEngineInput` | Dipakai oleh | Sumber SEKARANG | Usulan sumber (3.2) |
|---|---|---|---|
| `weather[].timestamp` | sumbu waktu semua optimizer (`ts = [p.timestamp for p in weather]`), jam mulai | placeholder dari API | jam ramalan, **wajib ber-zona waktu `+07:00`** (timestamp tanpa zona membuat engine error) |
| `weather[].outdoor_temp_c` | simulator `step_thermal`: q_env = (T_luar − T_zona)/R; skor risiko (maks. suhu) | placeholder 30–33 °C | **ramalan AI suhu day-ahead** (model terpilih otomatis 2.21: MLP) |
| `weather[].outdoor_rh_pct` | model laten (kelembaban masuk), skor risiko (maks. RH) | placeholder 75–82 % | **data aktual/ramalan non-AI**: NASA RH2M atau AWS BRIN (`rh_source.py`, 2.5A). RH tidak diramal AI |
| `indoor[0].zone_temp_c`, `zone_rh_pct` | kondisi awal simulasi (hanya titik pertama yang dipakai) | placeholder 26 °C / 60 % | **logger ruangan CHA01001** (bacaan terakhir sebelum jendela precooling) |
| `indoor[].co2_ppm` | tidak memengaruhi keputusan | – | opsional dari logger |
| `occupancy[]` (`occupancy_level`, `working_hour`) | validasi kelengkapan + skor; **simulator tidak memakainya** untuk beban panas | placeholder | jadwal HVAC **08:00–16:00 Senin–Jumat** (arahan pembimbing) |
| `energy[]` (`pv_forecast_kw`, `wt_forecast_kw`, `battery_soc`, tarif, faktor emisi) | biaya, emisi, SOC baterai, skor | placeholder / default 1600 Rp/kWh, 0,68 kg/kWh | tetap seperti sekarang (di luar lingkup AI forecast) |
| `building.internal_gain_w` | beban panas internal, **konstan** sepanjang horizon | default 800 W | – (lihat keputusan D2) |
| `comfort_temp_min_c/max_c`, `comfort_rh_min/max_pct` | batas kenyamanan di simulator & skor | **ditimpa dari konfigurasi** (21/25, 40/60) | konfigurasi SNI: 25/27 °C, RH sekitar 55 % (lihat D3) |
| `hvac` (setpoint 18–28 °C, RH 40–65 %, kapasitas) | ruang pencarian kandidat | default | tetap |
| `mpc_horizon_steps` (default 8) | panjang horizon MPC | default | tetap |
| `optimizer_backend` | pilih grid / mpc / cem / ga | dari permintaan | tetap |

Catatan teknis:
- Ramalan AI dibuat per jam (H+1..H+24); jendela precooling 04:00–09:00 (`TimeWindowSettings`), jadi
  adaptor cukup memotong jam yang dibutuhkan dari ramalan day-ahead yang dikeluarkan pukul 20:00 hari sebelumnya.
- Kelembaban dari NASA bisa > 100 %, harus dipotong ke 100 sebelum masuk payload (kontrak membatasi 0–100).

## 3. Lokasi pengaturan SNI

`precooling/config_models.py` → `ComfortLimitsSettings`:

| Field | Default kode | Usulan SNI (arahan 16 Okt) |
|---|---|---|
| `minimum_indoor_temperature_c` | 21,0 | 25,0 |
| `maximum_indoor_temperature_c` | 25,0 | 27,0 |
| `pre_occupancy_target_temperature_c` | 22,0 | 25,0–26,0 (perlu disepakati) |
| `minimum_rh_pct` / `maximum_rh_pct` | 40 / 60 | perlu disepakati (55 % sebagai target, rentang ±5 %?) |
| `pre_occupancy_target_rh_pct` | 55,0 | 55,0 (sudah sama) |

Bisa diubah lewat API pengaturan precooling (`settings_api.py`) tanpa mengubah kode. SNI 6390:2020
pasal 4.1.1a hanya menyebut ruang kerja **minimum 25 °C dengan RH 55 %** (ruang transit minimum 27 °C);
batas atas 27 °C berasal dari arahan pembimbing.

## 4. Uji sensitivitas (bukti field mana yang menggerakkan keputusan)

Data: cuaca NASA aktual 15 Okt 2024 jam 04–16 (suhu 22,7–31,1 °C, RH 58–96 %); kondisi awal ruangan
28,5 °C / RH 69 % (bacaan CHA01001 pagi hari saat AC mati); hunian 08–16. Dijalankan tanpa DB.
Kolom: setpoint terendah, energi HVAC (kWh), puncak (kW), kepatuhan kenyamanan (%), suhu ruang pukul 08.

**MPC, batas default 21–25 °C**

| Skenario | Setpoint min | Energi | Puncak | Nyaman | T ruang 08:00 |
|---|---|---|---|---|---|
| Dasar | 21,0 | 27,4 | 8,85 | 38,5 % | 23,5 |
| Suhu luar +3 °C | 21,0 | 31,2 | 8,75 | 38,5 % | 25,6 |
| RH luar +10 % | 22,0 | 19,3 | 8,75 | 0 % | 23,5 |
| Ruang mulai 26 °C/49 % | 21,0 | 19,5 | 6,05 | 38,5 % | 25,1 |

**MPC, batas SNI 25–27 °C (RH 50–60 % diasumsikan)**

| Skenario | Setpoint min | Energi | Puncak | Nyaman | T ruang 08:00 |
|---|---|---|---|---|---|
| Dasar | 25,0 | 15,2 | 3,75 | 30,8 % | 25,7 |
| Suhu luar +3 °C | 25,0 | 19,9 | 4,37 | 30,8 % | 27,5 |
| RH luar +10 % | 25,0 | 9,8 | 3,75 | 0 % | 25,7 |
| Ruang mulai 26 °C/49 % | 25,0 | 9,6 | 5,54 | 30,8 % | 25,8 |

Temuan:
1. **Suhu luar** (+3 °C) menaikkan energi 14–31 % (MPC) dan menggeser suhu ruang saat jam masuk —
   jadi akurasi ramalan suhu AI benar-benar berpengaruh pada keputusan.
2. **RH luar** sangat menentukan "nyaman/tidak": +10 % RH membuat kepatuhan jatuh ke 0–8 % di semua
   algoritma. Sumber RH yang akurat sama pentingnya dengan ramalan suhu.
3. **Kondisi awal ruangan** mengubah energi sampai ±30–40 % → data logger CHA01001 perlu masuk ke `indoor[0]`.
4. **SNI 25–27 °C** memangkas energi MPC sekitar 45 % (27,4 → 15,2 kWh) dan puncak dari 8,9 ke 3,8 kW.
   Grid dan CEM kadang jatuh ke *rule_based* pada batas SNI (kasus suhu +3 °C dan ruang mulai 26 °C).
5. Angka kepatuhan rendah bukan karena suhu: pada jam kerja 08–16 suhu sudah di dalam batas 7 dari 8 jam
   (default maupun SNI). Penyebabnya **RH pagi yang masih tinggi (75–81 %)** dan cara hitung simulator
   yang **menghitung semua jam termasuk 04–08 sebelum kantor buka** (`simulator.py`, `comfort_ok`).
   Ini perlu dicatat saat membaca KPI kenyamanan nanti (lihat D5).

Hasil lengkap 32 run (4 algoritma × 4 skenario × 2 batas) ada di
`output/precooling/sensitivity_3_1.json` setelah skrip dijalankan.

## 5. Keputusan pembimbing D1–D5 (19–22 Okt 2026)

Bagian ini menggantikan daftar pertanyaan D1–D5 versi 16 Okt. Pertanyaan aslinya disimpan di bawah
sebagai riwayat.

| Kode | Keputusan | Pelaksanaan di kode (paket 3.2/3.3) |
|---|---|---|
| D1 | Ramalan AI **tidak menggantikan** data cuaca terukur. Dipakai untuk memprediksi perubahan suhu (idealnya juga RH) ruangan dan kebutuhan energi ke depan. | `weather[]` = data terukur s.d. t0, jam sesudah t0 = placeholder persistensi 24 jam berlabel. Ramalan masuk blok terpisah `ai_forecast` (`precooling/contracts.py`). `precooling/forecast_context.py` hanya memakai ramalan untuk jam **sesudah** `issue_time`; titik terukur tidak pernah ditimpa. |
| D2 | Ramalan beban untuk memprediksi pasokan energi (PV, WT, baterai, grid). | `ai_forecast.points[].load_kw` (di-clip ≥ 0 kW) dibawa di kontrak; **belum dipakai optimizer** dan **tidak** dipakai sebagai panas internal (HIOKI lt2 termasuk AC, lihat 3.13). Ramalan PV/WT dari Mahasiswa B/BMS (3.18). |
| D3–D5 | KPI kenyamanan Permenkes RI 48/2016: **23–26 °C, RH 40–60 %, CO₂ ≤ 1000 ppm**, hanya jam operasional **07.30–16.00**. Suhu = bola kering. | Bawaan `ComfortLimitsSettings` dan `settings_api` diubah ke 23–26 °C. `simulator.py` menghitung KPI kenyamanan hanya pada langkah `occupancy.working_hour = True` (tanpa info jam kerja: perilaku lama, semua langkah). Adaptor menandai langkah jam 07 (50 % terisi) s.d. 15 pada Senin–Jumat. CO₂ belum dimodelkan engine (3.17). |

Catatan penting:

- **Konfigurasi yang sudah tersimpan tidak berubah otomatis.** Contoh: `output/precooling/zones/floor2_a/settings_active.json`
  di BE_NEW masih 21–25 °C, dan `apply_to_payload` memakai nilai tersimpan itu. Ubah lewat tab Settings atau reset
  ke bawaan sebelum menjalankan engine untuk zona lantai 2. Skrip verifikasi 3.2/3.3 memakai konfigurasi
  terisolasi (`ai_forecast.mpc_adapter.isolated_precooling_config`) supaya hasilnya tidak bergantung pada isi `output/`.
- Field `ai_target_setpoint_c` / `ai_model_confidence` (desain v8) **belum ditambahkan**; perlu keputusan apakah
  tetap dipakai berdampingan dengan `ai_forecast`.
- Koreksi deviasi model fisika oleh AI setelah data cukup = **di luar lingkup** (pembimbing).

### Riwayat: pertanyaan D1–D5 versi 16 Okt 2026


- **D1 — Cara AI masuk ke MPC (penting untuk 3.2).** Tracker v8 merancang AI sebagai *prior* lewat
  field baru `ai_target_setpoint_c`. Kenyataannya, yang dibutuhkan MPC adalah deret cuaca dan saat ini
  diisi placeholder. Usulan: ramalan suhu AI **mengisi `weather[].outdoor_temp_c`** (MPC tetap yang
  memutuskan setpoint), sesuai penjelasan pembimbing 16 Okt. Field prior tetap bisa ditambahkan belakangan.
- **D2 — Ramalan beban listrik dipakai untuk apa?** Tidak ada slot di kontrak. Pilihan: (a) hanya untuk
  dashboard/pembanding energi, (b) diubah jadi `internal_gain` per jam (perlu ubah simulator).
  Catatan: model beban terpilih (Prophet) belum mengalahkan baseline, dan Prophet/MLP masih menghasilkan
  nilai negatif → wajib dipotong ≥ 0 kW sebelum dipakai.
- **D3 — Rentang RH untuk SNI.** "RH 55 %" sebagai target, batas atas, atau rentang (mis. 50–60 %)?
- **D4 — Batas atas 27 °C.** SNI 6390:2020 hanya menulis minimum 25 °C untuk ruang kerja; mohon sumber 27 °C
  untuk dikutip di laporan.
- **D5 — KPI kenyamanan** sebaiknya dihitung hanya pada jam kerja 08–16 (sekarang semua jam).

## 6. Yang belum ada (status 24 Okt 2026)

- ~~Adaptor `ramalan AI + RH aktual + logger ruangan → PrecoolingEngineInput`~~ → **sudah ada**:
  `ai_forecast/mpc_adapter.py` (v2), diuji `tests/test_ai_forecast_mpc_adapter.py`.
- Sumber cuaca nyata menggantikan placeholder di `precooling/api.py`.
- Penjadwal otomatis (auto-executor) — belum ada di repo.
