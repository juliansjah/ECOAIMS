# Report Tahap 5G — Endpoint Production Predictions Supply Ensemble

## 1. Tujuan

Tahap ini bertujuan menambahkan endpoint Backend production predictions untuk mendukung sinkronisasi grafik PV, WT, dan Total Supply dengan model `EnsembleWeightedAverage`.

## 2. Latar Belakang

Tahap 5E/5F sudah menyelesaikan sinkronisasi leaderboard dan manifest production antara Backend dan Frontend. Namun grafik PV/WT/Total di Frontend masih menggunakan endpoint baseline predictions.

Audit Tahap 5G menemukan bahwa endpoint baseline predictions sudah tersedia, tetapi endpoint production predictions tanpa `/baseline` belum tersedia.

## 3. Source of Truth

Source CSV:

`supply_forecasting/artifacts/ensemble_test_predictions.csv`

Artifact ini berisi:
- 1.096 baris
- 16 kolom
- rentang tanggal 2022-01-01 s.d. 2024-12-31
- tanpa null

## 4. Endpoint Baru

Endpoint baru:

`GET /api/v1/forecast/supply/predictions/test`

Response berbentuk dict dengan field:
- `status`
- `source`
- `model`
- `target_source`
- `rows`
- `columns`
- `records`

Model:

`EnsembleWeightedAverage`

## 5. Kolom Utama untuk Grafik

Kolom minimal untuk grafik:
- `date`
- `pv_actual`
- `pv_ensemble_pred`
- `wt_actual`
- `wt_ensemble_pred`
- `total_actual`
- `total_ensemble_pred`

Semua 16 kolom dari CSV tetap disertakan untuk transparansi dan kemungkinan perbandingan dengan base models.

## 6. File yang Diubah

File yang dibuat/diubah:
- `api/routes/supply_predictions.py`
- `api/routes/__init__.py`
- `api/app_factory.py`

## 7. Validasi

Validasi yang dilakukan:
- `py_compile` untuk route dan app factory: PASS
- CSV source exists: PASS
- row count: 1.096
- required columns lengkap: PASS
- null check: PASS
- runtime endpoint: PASS

Hasil runtime endpoint:

- `status_code = 200`
- `status = ok`
- `model = EnsembleWeightedAverage`
- `target_source = physical_estimate`
- `rows = 1096`
- `columns_len = 16`
- `records_len = 1096`
- `pv_ensemble_pred` tersedia
- `wt_ensemble_pred` tersedia
- `total_ensemble_pred` tersedia

## 8. Verdict

PASS — Endpoint production predictions supply ensemble sudah tersedia dan siap digunakan Frontend untuk sinkronisasi grafik PV/WT/Total.

