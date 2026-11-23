# Report Tahap 6C-F — Bi-LSTM Candidate Artifact Promotion

## 1. Tujuan

Tahap ini mempromosikan output temporary Bi-LSTM menjadi artifact resmi candidate comparison untuk PV-WT Supply Forecasting.

Tahap ini bukan production promotion dan tidak mengganti production model.

## 2. Artifact yang Dibuat

Artifact resmi candidate:

- `supply_forecasting/artifacts/bilstm_test_predictions.csv`
- `supply_forecasting/artifacts/bilstm_metrics.json`

Sumber temporary:

- `output/tmp/bilstm_candidate/bilstm_candidate_predictions.csv`
- `output/tmp/bilstm_candidate/bilstm_candidate_metrics.json`
- `output/tmp/bilstm_candidate/bilstm_candidate_summary.json`

## 3. Validasi Predictions

Prediction artifact memiliki:

- 1.066 baris
- 7 kolom
- tanggal awal: 2022-01-31
- tanggal akhir: 2024-12-31
- null: 0
- duplicate dates: 0

Kolom:

- `date`
- `pv_actual`
- `pv_bilstm_pred`
- `wt_actual`
- `wt_bilstm_pred`
- `total_actual`
- `total_bilstm_pred`

## 4. Metrics Bi-LSTM

Metrics candidate:

| Target | RMSE | R² |
|---|---:|---:|
| PV | 27.0258 | 0.3282 |
| WT | 4.0386 | 0.5342 |
| Total | 26.9164 | 0.3005 |

## 5. Status Model

Status setelah tahap ini:

- `EnsembleWeightedAverage`: tetap production model
- `Bi-LSTM`: official candidate comparison artifact
- `CNN-LSTM`: evaluated but not promoted
- `LSTM`: promising candidate
- `TCN`: evaluated but not promoted
- `DLinear`: Archived/Removed comparison

## 6. Batasan

Tahap ini tidak melakukan:

- perubahan production model
- update endpoint comparison
- update leaderboard
- update manifest
- update Frontend
- penghapusan DLinear

## 7. Rekomendasi Lanjutan

Tahap berikutnya dapat berupa:

1. update endpoint comparison agar menyertakan Bi-LSTM sebagai candidate comparison, atau
2. lanjut ke Transformer + NWP readiness.

Jika Bi-LSTM akan ditampilkan di grafik comparison, update endpoint dan FE harus dilakukan sebagai tahap terpisah.

## 8. Verdict

PASS — Bi-LSTM candidate artifact berhasil dibuat dan divalidasi sebagai official candidate comparison artifact tanpa mengubah production model.
