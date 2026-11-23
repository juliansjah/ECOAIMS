# Report Tahap 6A-C — TCN Data Pipeline Readiness

## 1. Tujuan

Tahap ini memvalidasi kesiapan data dan feature pipeline untuk pengembangan Temporal Convolutional Network (TCN) sebagai experimental advanced temporal model candidate pada Supply Forecasting.

Tahap ini belum melakukan training TCN dan belum membuat artifact prediksi/metrics.

## 2. Dataset Utama

Dataset utama yang digunakan:

`supply_forecasting/artifacts/canonical_supply_daily.csv`

Hasil audit:

- jumlah baris: 6.940
- jumlah kolom: 41
- tanggal awal: 2006-01-01
- tanggal akhir: 2024-12-31
- null total: 0
- duplicate date: 0

Dataset ini siap digunakan sebagai sumber data utama untuk eksperimen TCN.

## 3. Target Forecasting

Target yang tersedia:

- `pv_physical_kWh_day`
- `wt_physical_kWh_day`
- `total_physical_supply_kWh_day`

Target source masih `physical_estimate`, bukan actual production.

TCN harus diperlakukan sebagai model untuk mendekati physical target, konsisten dengan Ridge, RandomForestRegressor, XGBRegressor, DLinear, dan EnsembleWeightedAverage yang sudah dievaluasi sebelumnya.

## 4. Split Data

Split data mengikuti manifest existing:

- train: 2006-01-01 s.d. 2018-12-31
- validation: 2019-01-01 s.d. 2021-12-31
- test: 2022-01-01 s.d. 2024-12-31

Jumlah baris:

- train rows: 4.748
- validation rows: 1.096
- test rows: 1.096

Periode test memiliki 1.096 baris dan cocok dengan artifact comparison production yang sudah digunakan pada Tahap 5G.

## 5. Feature Pipeline

Fungsi feature pipeline tersedia pada:

`supply_forecasting/training_data.py`

Fungsi penting:

- `split_train_validation_test`
- `get_pv_feature_columns`
- `get_wt_feature_columns`
- `validate_no_leakage`

Manifest menunjukkan:

- `pv_feature_count`: 35
- `wt_feature_count`: 35
- `leakage_check_status`: lolos untuk PV dan WT

## 6. Leakage Guard

TCN tidak boleh memakai seluruh 41 kolom mentah dari `canonical_supply_daily.csv`.

TCN wajib memakai feature columns yang dihasilkan oleh:

- `get_pv_feature_columns()`
- `get_wt_feature_columns()`

Hal ini penting karena dataset mengandung kolom target fisik dan rolling turunan target, seperti:

- `pv_physical_kWh_day`
- `wt_physical_kWh_day`
- `total_physical_supply_kWh_day`
- rolling target PV/WT/Total

Kolom-kolom tersebut tidak boleh masuk sebagai fitur karena berisiko menyebabkan data leakage.

## 7. Kesesuaian untuk TCN

Data siap untuk TCN native PyTorch karena:

- data harian lengkap
- tanggal kontinu sampai 2024-12-31
- tidak ada null
- tidak ada duplicate date
- target PV/WT/Total tersedia
- split train/validation/test tersedia
- feature columns aman tersedia
- periode test sejajar dengan endpoint comparison existing

## 8. Implikasi untuk TCN

TCN harus dibuat sebagai experimental candidate terlebih dahulu.

Artifact minimal yang harus dihasilkan pada tahap berikutnya:

- `supply_forecasting/artifacts/tcn_test_predictions.csv`
- `supply_forecasting/artifacts/tcn_metrics.json`

TCN belum boleh masuk endpoint comparison atau leaderboard sampai kedua artifact tersebut dibuat dan divalidasi.

## 9. Verdict

PASS — Data dan feature pipeline siap untuk tahap desain/dry-run TCN native PyTorch. Tahap berikutnya adalah membuat dry-run script TCN yang memvalidasi sequence shape, feature columns, target, split, dan leakage guard tanpa langsung melakukan training berat.
