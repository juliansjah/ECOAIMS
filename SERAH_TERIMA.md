# Serah Terima ECO-AIMS (Mahasiswa A, Harun Arrosyid)

Dokumen ini untuk tim ECO-AIMS yang melanjutkan bagian peramalan AI, MPC *precooling*, dan tahap L0, L1, dan L2 di ruang AOE-Genesys Gedung 625. Semua perintah dijalankan dari folder BE setelah venv aktif.

```powershell
cd "D:\BRIN ECOAIMS\ECOAIMS_Adv_BE-v-4"
.\.venv\Scripts\activate
```

## 1. Menjalankan sistem

Jalankan BE dan FE di dua jendela PowerShell yang berbeda.

```powershell
# jendela 1, backend
uvicorn api.qa_scorecard_fastapi:app --host 127.0.0.1 --port 8008 --reload

# jendela 2, frontend
cd "D:\BRIN ECOAIMS\ECOAIMS_Adv_FE-v4-baru"
python -m ecoaims_frontend.app
```

Dokumentasi API ada di `http://127.0.0.1:8008/docs`. Dashboard ada di `http://127.0.0.1:8051`. Tab yang ditambahkan selama magang adalah AI Forecast (5 Model) dan L0 Shadow.

## 2. Rutinitas data mingguan

Lakukan setiap kali data logger diunduh, misalnya setiap Senin.

1. Unduh data logger Extech SD800 (CHA01001) dan salin ke `D:\BRIN ECOAIMS\dataset\logger_live\`. Setel ulang jam logger setelah mengunduh.
2. Periksa jam logger. Kalau ada titik "jam mundur", tentukan besar koreksinya lalu simpan CSV yang sudah dikoreksi.
   ```powershell
   python -m shadow.logger_koreksi_jam --xls "<berkas logger>.XLS"
   python -m shadow.logger_koreksi_jam --xls "<berkas logger>.XLS" --from-pos <Position> --shift-min <menit> --out "<berkas>_jam_dikoreksi.csv"
   ```
3. Perbarui cuaca NASA POWER. NASA punya jeda sekitar 2 sampai 3 hari untuk suhu dan 5 sampai 7 hari untuk radiasi.
   ```powershell
   python -m weather.nasa_power_update --csv "D:\BRIN ECOAIMS\dataset\S_2025_2026_ekstensi.csv"
   ```
4. Jalankan penjadwal L0. Hari yang cuacanya belum lengkap dilewati otomatis.
   ```powershell
   python -m shadow.l0_scheduler --logger-dir "D:\BRIN ECOAIMS\dataset\logger_live" --weather "D:\BRIN ECOAIMS\dataset\S_2025_2026_ekstensi.csv" --out results\l0_live_krke --params krke --calibration auto
   ```
5. Buka tab L0 Shadow, pilih run `l0_live_krke`, lalu isi keputusan operator di panel L1 berdasarkan formulir OB (`dataset\formulir_ob_ac.csv`).
6. Bila ingin melihat keputusan otomatis, naikkan mode ke L2 (simulasi). Hasilnya tersimpan di `results\l2\auto_<run>.csv`.
7. Jalankan tes, lalu *commit* hasil di `results\`.

Langkah 1, 3, dan 4 juga bisa dilakukan dari panel data L0 *live* di tab L0 Shadow (unggah *logger*, perbarui NASA, jalankan L0). Pemeriksaan jam *logger* pada langkah 2 tetap dilakukan lewat perintah.

## 3. Tahap L0, L1, dan L2

| Tahap | Isi | Syarat naik |
|---|---|---|
| L0 | Rekomendasi hanya dicatat berdampingan dengan kondisi ruang | - |
| L1 | Rekomendasi ditampilkan, operator menyetujui, menolak, atau mengubah | Gerbang (a), (b), (c), dan audit kebocoran lolos |
| L2 simulasi | Rekomendasi yang lolos pemeriksaan keselamatan langsung menjadi keputusan otomatis di web | Gerbang L1 lolos dan jalur *override* operator sudah diuji |

Pemeriksaan keselamatan L2 adalah batas *setpoint* 18 sampai 28 °C, perubahan paling banyak 1,5 °C per jam pada hari yang sama, dan umur data *logger* paling lama 1 jam. Bila rekomendasi kosong atau data terlalu lama, *setpoint* ditahan pada nilai sebelumnya. **Tidak ada perintah yang dikirim ke AC pada tahap mana pun.** L2 sungguhan memerlukan alat pengendali AC (misalnya IR *blaster*) dan persetujuan pembimbing.

Berkas utama ada di `shadow\l1_advisory.py`. Endpoint ada di `api\routes\l0_dashboard.py` (`/api/v1/l0/mode`, `/advice`, `/decision`, `/decisions`, `/auto`).

## 4. Uji setpoint 26 °C

Uji dijalankan pada 30 November sampai 6 Desember 2026 dan dibandingkan dengan periode *setpoint* OB 10 sampai 19 November 2026. Jam *logger* bagian 5 tertinggal 2 hari 3 jam 20 menit mulai Position 4846, sehingga dipakai berkas yang sudah dikoreksi.

```powershell
python -m shadow.uji_setpoint26 --logger "D:\BRIN ECOAIMS\dataset\CHA01001_bagian_5_jam_dikoreksi.csv" --weather "D:\BRIN ECOAIMS\dataset\S_2025_2026_ekstensi.csv"
```

Hasil ada di `results\uji26\ringkasan.json` dan `per_hari.csv`. Tanpa suhu luar, suhu ruang jam kerja 25,79 °C pada uji 26 °C dan 25,97 °C pada periode OB, dengan waktu nyaman 68,9 % dan 63,8 %. Bagian `koreksi_suhu_luar` baru terisi setelah NASA diperbarui sampai 6 Desember.

## 5. Tes dan audit

```powershell
python -m pytest -q -p no:faulthandler
python -m pytest -q tests\test_l2_simulasi.py tests\test_l1_advisory.py tests\test_l0_dashboard.py tests\test_uji_setpoint26.py
python -m ai_forecast.audit.leakage_audit --aws <aws csv> --nasa <nasa csv> --logger <berkas logger>
```

Pemilihan model memakai data validasi, sedangkan data uji disegel dan hanya untuk melaporkan galat akhir (revisi Desember 2026). Ramalan beban hibrida juga memilih model antar-model dari MAE validasi.

```powershell
python -m ai_forecast.compare.select_best_model              # bawaan --fold val
python -m ai_forecast.compare.hybrid_load
```

Validasi *rolling-origin* (*walk-forward*) untuk melihat kestabilan galat. Hasil ada di `results\walk_forward\` (JSON per variabel dan tugas, serta `ringkasan.md`). Hiperparameter tidak diubah dan hasilnya tidak dipakai untuk memilih model.

```powershell
python -m ai_forecast.compare.walk_forward --variable temp --task nowcast --models lightgbm,mlp
python -m ai_forecast.compare.walk_forward --variable temp --task dayahead --models mlp
python -m ai_forecast.compare.walk_forward --variable load --task nowcast --models lightgbm,mlp
python -m ai_forecast.compare.walk_forward --variable load --task dayahead --models lightgbm,mlp
```

Evaluasi lengkap dan uji statistik (revisi Desember 2026). Hasil ada di `results\evaluasi\`.

```powershell
python -m ai_forecast.compare.evaluasi_ramalan
python -m shadow.evaluasi_model_ruang --logger "D:\BRIN ECOAIMS\dataset\logger_live\CHA01001_sampai_24Nov.XLS" --weather "D:\BRIN ECOAIMS\dataset\S_2025_2026_ekstensi.csv" --l0 results\l0_live_krke\l0_live.csv
python -m shadow.evaluasi_kpi_mpc --logger "D:\BRIN ECOAIMS\dataset\logger_live\CHA01001_sampai_24Nov.XLS" --weather "D:\BRIN ECOAIMS\dataset\nasa_l0_live\nasa_l0_live_krke.csv" --ac-log "D:\BRIN ECOAIMS\dataset\formulir_ob_ac.csv" --decisions results\l1\decisions.csv --uji26 results\uji26\per_hari.csv
```

## 6. Keterbatasan dan saran lanjutan

1. Penghematan energi belum bisa dibuktikan. Selisih energi MPC terhadap rencana OB di `kpi_mpc.json` adalah prediksi model. Data HIOKI adalah beban gabungan gedung, sehingga perlu submeter khusus AC.
2. Ramalan beban *day-ahead* belum mengalahkan pembanding dan belum dipakai untuk keputusan.
3. Lingkup gerbang hanya ruang AOE-Genesys. Zona lain perlu *logger* sendiri.
4. Fitur MPC adaptif (RLS) baru diuji pada simulasi dan data *logger* yang sudah terekam (`control\adaptive_mpc.py`, `results\adaptive_l2`).
5. Ramalan PV, angin, dan BESS adalah bagian Mahasiswa B.

## 7. Dokumen terkait

Laporan magang, panduan proyek, *progress tracker* v11, dan logbook ada di `D:\BRIN ECOAIMS\Laporan\Laporan dan keberkasan\` dan `D:\BRIN ECOAIMS\`.
