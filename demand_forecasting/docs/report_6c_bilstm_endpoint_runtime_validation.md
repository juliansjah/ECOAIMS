# Report Tahap 6C-G3 — Bi-LSTM Comparison Endpoint Runtime Validation

## 1. Tujuan

Tahap ini memvalidasi runtime endpoint:

`GET /api/v1/forecast/supply/predictions/comparison/test`

setelah Bi-LSTM candidate ditambahkan ke response comparison Backend.

## 2. Commit Terkait

Commit endpoint:

`ae0aefd — Add BiLSTM candidate to supply comparison endpoint`

## 3. Hasil Validasi Runtime

Endpoint berhasil mengembalikan:

- status: `ok`
- purpose: `model_comparison`
- production model: `EnsembleWeightedAverage`
- candidate models: `Bi-LSTM`
- archived models: `DLinear`
- unavailable models: `LSTM`, `GRU`, `TCN`, `CNN-LSTM`
- rows: 1.096
- records: 1.096
- Bi-LSTM available: true
- Bi-LSTM status: `candidate_comparison`
- Bi-LSTM first valid date: 2022-01-31
- Bi-LSTM last valid date: 2024-12-31

## 4. Kolom Bi-LSTM

Kolom berikut tersedia di response:

- `pv_bilstm_pred`
- `wt_bilstm_pred`
- `total_bilstm_pred`

Kolom existing tetap tersedia, termasuk:

- `pv_dlinear_pred`
- `pv_ensemble_pred`
- `wt_ensemble_pred`
- `total_ensemble_pred`

## 5. Null Rows

`bilstm_null_rows` bernilai 30.

Hasil computed null rows dari records juga bernilai 30.

Ini normal karena base comparison rows mulai 2022-01-01, sedangkan Bi-LSTM prediction memakai lookback window 30 hari sehingga prediksi pertama tersedia pada 2022-01-31.

Missing values dikembalikan sebagai `null`, bukan `NaN`.

## 6. Contoh Validitas Record

Record pertama endpoint pada 2022-01-01 memiliki Bi-LSTM prediction `null`.

Record Bi-LSTM pertama yang tidak null tersedia pada 2022-01-31.

Record terakhir tersedia pada 2024-12-31 dan memuat nilai Bi-LSTM untuk PV, WT, dan Total.

## 7. Batasan

Tahap ini tidak melakukan:

- perubahan production model
- update leaderboard
- update manifest
- update Frontend
- penghapusan DLinear
- perubahan artifact ensemble production

## 8. Status Model Setelah Runtime Validation

Status model:

- `EnsembleWeightedAverage`: production model
- `Bi-LSTM`: candidate comparison
- `DLinear`: Archived/Removed comparison
- `CNN-LSTM`: evaluated but not promoted
- `LSTM`: promising candidate
- `TCN`: evaluated but not promoted

## 9. Verdict

PASS — Bi-LSTM candidate comparison endpoint tervalidasi runtime dan siap untuk tahap Frontend integration.
