# Report Tahap 6C-G — Bi-LSTM Candidate Integration into Supply Comparison Endpoint

## 1. Tujuan

Tahap ini menambahkan Bi-LSTM sebagai candidate comparison pada endpoint:

`GET /api/v1/forecast/supply/predictions/comparison/test`

Tahap ini tidak mengganti production model dan tidak mengubah Frontend, leaderboard, atau manifest.

## 2. File yang Diubah

File yang diubah:

- `api/routes/supply_predictions.py`

## 3. Artifact yang Digunakan

Artifact Bi-LSTM candidate:

- `supply_forecasting/artifacts/bilstm_test_predictions.csv`
- `supply_forecasting/artifacts/bilstm_metrics.json`

Artifact ini berstatus candidate comparison, bukan production model.

## 4. Kolom Baru pada Response

Kolom Bi-LSTM yang ditambahkan ke endpoint comparison:

- `pv_bilstm_pred`
- `wt_bilstm_pred`
- `total_bilstm_pred`

## 5. Metadata Baru pada Response

Metadata Bi-LSTM yang ditambahkan:

- `candidate_models`
- `bilstm_available`
- `bilstm_status`
- `bilstm_first_valid_date`
- `bilstm_last_valid_date`
- `bilstm_null_rows`
- `source.bilstm`

## 6. Validasi Endpoint

Endpoint comparison berhasil mengembalikan:

- status: `ok`
- production model: `EnsembleWeightedAverage`
- candidate models: `Bi-LSTM`
- archived models: `DLinear`
- rows: 1.096
- records: 1.096
- Bi-LSTM available: true
- Bi-LSTM status: `candidate_comparison`
- Bi-LSTM first valid date: 2022-01-31
- Bi-LSTM last valid date: 2024-12-31

## 7. Catatan Null Rows

`bilstm_null_rows` bernilai 30.

Ini normal karena endpoint comparison berbasis ensemble rows mulai 2022-01-01, sedangkan Bi-LSTM prediction memakai window 30 hari sehingga prediksi pertama tersedia pada 2022-01-31.

Missing value dikembalikan sebagai `null`, bukan `NaN`.

## 8. Batasan

Tahap ini tidak melakukan:

- perubahan production model
- update leaderboard
- update manifest
- update Frontend
- penghapusan DLinear
- perubahan artifact ensemble production

## 9. Status Model Setelah Tahap Ini

Status model:

- `EnsembleWeightedAverage`: production model
- `Bi-LSTM`: candidate comparison
- `DLinear`: Archived/Removed comparison
- `CNN-LSTM`: evaluated but not promoted
- `LSTM`: promising candidate
- `TCN`: evaluated but not promoted

## 10. Rekomendasi Lanjutan

Tahap berikutnya adalah validasi Frontend readiness. Frontend dapat ditambahkan trace Bi-LSTM pada grafik comparison, tetapi harus dilakukan sebagai tahap terpisah setelah endpoint Backend ini committed dan stabil.

## 11. Verdict

PASS — Bi-LSTM candidate berhasil ditambahkan ke endpoint comparison tanpa mengubah production model.
