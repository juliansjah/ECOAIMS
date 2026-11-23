# Report Tahap 5G — Endpoint Comparison Predictions dengan DLinear Archived

## 1. Tujuan

Tahap ini menambahkan endpoint comparison predictions untuk mendukung grafik perbandingan model pada Frontend.

## 2. Latar Belakang

Endpoint production predictions sudah tersedia untuk `EnsembleWeightedAverage`. Namun untuk kebutuhan audit disertasi, grafik perlu menampilkan pembanding model lain, termasuk DLinear sebagai model archived/removed.

## 3. Endpoint Baru

Endpoint comparison:

`GET /api/v1/forecast/supply/predictions/comparison/test`

Endpoint ini terpisah dari endpoint production:

`GET /api/v1/forecast/supply/predictions/test`

## 4. Source Data

Source utama:

`supply_forecasting/artifacts/ensemble_test_predictions.csv`

Source DLinear:

`supply_forecasting/artifacts/dlinear_test_predictions.csv`

DLinear memiliki rentang tanggal lebih pendek, mulai 2022-01-31. Oleh karena itu DLinear ditampilkan sebagai comparison dengan caveat periode awal tidak tersedia.

## 5. Model dalam Comparison

Model yang tersedia:
- Ridge
- RandomForestRegressor
- XGBRegressor
- DLinear — Archived/Removed
- EnsembleWeightedAverage — Production

Model yang belum tersedia karena tidak ada artifact prediksi CSV:
- LSTM
- GRU
- TCN

## 6. Validasi Runtime

Endpoint comparison berhasil divalidasi:
- status code: 200
- status: ok
- purpose: model_comparison
- production_model: EnsembleWeightedAverage
- archived_models: DLinear
- unavailable_models: LSTM, GRU, TCN
- rows: 1096
- records_len: 1096
- dlinear_available: true
- dlinear_status: archived_removed
- dlinear_first_valid_date: 2022-01-31
- dlinear_null_rows: 30
- kolom DLinear tersedia setelah merge by date

## 7. Caveat

DLinear memiliki 1.066 baris dengan tanggal mulai 2022-01-31, sedangkan ensemble predictions memiliki 1.096 baris mulai 2022-01-01. Missing DLinear pada awal periode ditangani sebagai null.

LSTM/GRU/TCN tidak dimasukkan ke comparison endpoint karena belum memiliki artifact prediksi CSV yang tervalidasi.

## 8. Verdict

PASS — Endpoint comparison predictions tersedia dan siap digunakan Frontend untuk grafik Target Physical Supply vs Model Predictions.
