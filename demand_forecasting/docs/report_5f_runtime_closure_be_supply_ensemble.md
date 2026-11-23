# Report Tahap 5F — Runtime Closure Backend Supply Ensemble

## 1. Tujuan

Tahap ini bertujuan menutup audit runtime Backend setelah `EnsembleWeightedAverage` diekspos melalui endpoint supply leaderboard dan supply manifest.

## 2. Commit Backend Terkait

Commit Backend terkait:

`df1fc9a — Expose ensemble model in supply leaderboard and manifest`

Commit ini menambahkan dukungan `EnsembleWeightedAverage` pada loader leaderboard dan manifest.

## 3. Masalah Runtime yang Ditemukan

Setelah commit Backend berhasil, direct loader lokal sudah menghasilkan data yang benar, tetapi endpoint runtime pada:

`http://127.0.0.1:8008`

masih menampilkan response lama.

Gejala awal:
- `EnsembleWeightedAverage` belum muncul di runtime leaderboard.
- Artifact ensemble belum muncul di runtime manifest.
- DLinear masih tampil sebagai `available`.

## 4. Analisis Penyebab

Proses Backend pada port `8008` ternyata sudah berjalan sekitar 20 jam dan masih memuat kode lama di memori.

Proses lama:
- command: `python -m uvicorn api.app_factory:app --host 127.0.0.1 --port 8008`
- working directory: `ECOAIMS_Adv_BE v-4`

Kesimpulan: kode repository sudah benar, tetapi runtime server perlu restart agar memuat commit terbaru.

## 5. Tindakan

Backend lama dihentikan secara aman menggunakan `kill -TERM`.

Backend kemudian dijalankan ulang dengan:

`python -m uvicorn api.app_factory:app --host 127.0.0.1 --port 8008`

## 6. Hasil Validasi Runtime

Setelah restart, endpoint runtime berhasil divalidasi.

Endpoint leaderboard:

`/api/v1/forecast/supply/leaderboard`

Hasil:
- status code: 200
- `EnsembleWeightedAverage`: true
- `removed`: true

Endpoint manifest:

`/api/v1/forecast/supply/manifest`

Hasil:
- status code: 200
- `EnsembleWeightedAverage`: true
- `ensemble_metrics.json`: true
- `ensemble_test_predictions.csv`: true
- `ensemble_config.json`: true
- `removed`: true

## 7. Keterkaitan dengan Frontend

Frontend kemudian berhasil membaca endpoint production Backend dan menampilkan:
- Ridge — available
- RandomForestRegressor — available
- XGBRegressor — available
- DLinear — Archived / removed
- EnsembleWeightedAverage — production

Manifest production juga berhasil ditampilkan di UI Frontend.

## 8. Caveat

Status card dan grafik PV/WT/Total di Frontend masih menggunakan endpoint baseline. Hal ini disengaja agar grafik existing tetap stabil. Migrasi predictions/chart ke ensemble production dapat dilakukan pada tahap lanjutan.

## 9. Verdict

PASS — Backend runtime sudah memuat kode terbaru, endpoint production supply leaderboard dan manifest sudah menampilkan `EnsembleWeightedAverage`, dan integrasi dengan Frontend sudah tervalidasi.
