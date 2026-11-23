# Report Tahap 6B-A — LSTM/Bi-LSTM Candidate Audit

## 1. Tujuan

Tahap ini mengaudit kesiapan LSTM/Bi-LSTM sebagai advanced sequential model candidate untuk PV-WT Supply Forecasting.

Tahap ini belum melakukan training, belum membuat artifact prediksi, belum membuat metrics, dan belum mengubah endpoint/API/Frontend.

## 2. Konteks

Tahap 6A telah mengevaluasi TCN dengan hasil `evaluated but not promoted`.

Tahap 6B memulai evaluasi model sequential berikutnya sesuai roadmap advanced AI modeling:

- LSTM
- Bi-LSTM

Production model saat ini tetap `EnsembleWeightedAverage`.

DLinear tetap `Archived/Removed comparison`.

## 3. Aset LSTM Existing

Audit menemukan aset LSTM existing:

- `_lstm_data.npz`
- `_test_lstm_fix.py`
- `scripts/lstm_subprocess_train.py`

Namun aset ini belum siap dipakai sebagai artifact Supply Forecasting PV-WT.

## 4. Analisis scripts/lstm_subprocess_train.py

`scripts/lstm_subprocess_train.py` adalah trainer berbasis TensorFlow yang dipanggil sebagai subprocess.

Script ini menerima input JSON berisi:

- `end_use_cols`
- `sequence_length`
- `forecast_horizon`
- `model_type`
- `scaler_type`
- `bootstrap_rows`
- `epochs`
- `batch_size`
- `validation_split`
- `patience`

Output script hanya berisi:

- `success`
- `backend`
- `loss_history`
- `error` jika gagal

Script ini dibuat untuk menghindari macOS threading deadlock saat TensorFlow digunakan bersama pandas/numpy dalam proses FastAPI.

## 5. Relevansi untuk Supply PV-WT

Script LSTM existing tidak langsung relevan untuk Supply PV-WT karena:

- memakai `MultiEndUseForecaster`
- berorientasi pada `end_use_cols`
- contoh test memakai `HVAC`, `Lighting`, dan `Pump`
- tidak menghasilkan `lstm_test_predictions.csv`
- tidak menghasilkan `lstm_metrics.json`
- tidak memakai split supply forecasting 2006–2018 / 2019–2021 / 2022–2024
- tidak memakai `get_pv_feature_columns` dan `get_wt_feature_columns`

## 6. Analisis _lstm_data.npz

File `_lstm_data.npz` ditemukan dan berisi:

- `X` dengan shape `(24, 24, 31)`
- `y` dengan shape `(24, 3)`

Ukuran data ini terlalu kecil untuk evaluasi Supply PV-WT yang membutuhkan ribuan sequence dan test period 2022-01-01 s.d. 2024-12-31.

File ini tidak digunakan untuk Tahap 6B Supply PV-WT.

## 7. Dependency

Dependency yang tersedia:

- `tensorflow`
- `keras`
- `torch`
- `numpy`
- `pandas`
- `sklearn`

Walaupun TensorFlow tersedia, pendekatan paling aman untuk Supply PV-WT adalah native PyTorch agar konsisten dengan pipeline TCN dan menghindari risiko subprocess/TensorFlow pada runtime Backend.

## 8. Keputusan Implementasi

Keputusan Tahap 6B:

- tidak memakai `scripts/lstm_subprocess_train.py` untuk Supply PV-WT
- tidak memakai `_lstm_data.npz`
- tidak memakai endpoint `api/routes/ai/forecasting.py`
- membuat pipeline LSTM/Bi-LSTM native PyTorch baru untuk Supply PV-WT

Pipeline baru wajib memakai:

- `supply_forecasting/artifacts/canonical_supply_daily.csv`
- `split_train_validation_test`
- `get_pv_feature_columns`
- `get_wt_feature_columns`
- `validate_no_leakage`
- window 30 hari
- PV dan WT dilatih terpisah
- output awal ke `output/tmp/lstm_candidate/`

## 9. Artifact Wajib Sebelum Promosi

LSTM/Bi-LSTM belum boleh masuk leaderboard, manifest, endpoint comparison, atau Frontend sebelum memiliki artifact tervalidasi:

- `lstm_test_predictions.csv`
- `lstm_metrics.json`
- `bilstm_test_predictions.csv`
- `bilstm_metrics.json`

Semua artifact awal harus dibuat di `output/tmp/` terlebih dahulu sebelum dipromosikan.

## 10. Status Model

Status setelah audit:

- `EnsembleWeightedAverage`: production model
- `DLinear`: Archived/Removed comparison
- `TCN`: evaluated experimental candidate, not promoted
- `LSTM`: experimental candidate, audit complete
- `Bi-LSTM`: experimental candidate, audit complete

## 11. Verdict

PASS — Audit LSTM/Bi-LSTM selesai. Aset LSTM existing tidak digunakan untuk Supply PV-WT. Tahap berikutnya adalah membuat sequence dry-run LSTM/Bi-LSTM native PyTorch menggunakan pipeline supply forecasting existing.
