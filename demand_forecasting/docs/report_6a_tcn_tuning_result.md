# Report Tahap 6A-F — TCN Controlled Tuning Result

## 1. Tujuan

Tahap ini melakukan controlled tuning ringan terhadap Temporal Convolutional Network (TCN) native PyTorch sebagai experimental advanced temporal model candidate pada Supply Forecasting.

Tahap ini tidak mempromosikan TCN ke production, leaderboard, endpoint comparison, manifest, atau Frontend.

## 2. Script

Script tuning:

`scripts/tune_tcn_candidate.py`

Script ini melakukan tuning ringan menggunakan output sementara pada:

`output/tmp/tcn_tuning/`

Output temporary tidak dianggap sebagai production artifact.

## 3. Konteks Model

Status model sebelum tuning:

- `EnsembleWeightedAverage`: production model
- `Ridge`: active comparison/base model
- `RandomForestRegressor`: active comparison/base model
- `XGBRegressor`: active comparison/base model
- `DLinear`: archived/removed comparison
- `TCN`: experimental candidate

DLinear tidak dihapus dan tetap dipertahankan sebagai archived comparison.

## 4. Konfigurasi Tuning

Grid tuning kecil yang dijalankan:

- hidden channels: 16 dan 32
- dropout: 0.0 dan 0.1
- learning rate: 0.001
- max epochs: 30
- early stopping patience: 5
- window: 30 hari
- target PV dan WT dilatih terpisah

Jumlah konfigurasi yang dijalankan:

4 konfigurasi.

## 5. Output Tuning

Output temporary:

- `output/tmp/tcn_tuning/tcn_tuning_results.csv`
- `output/tmp/tcn_tuning/tcn_tuning_best_predictions.csv`
- `output/tmp/tcn_tuning/tcn_tuning_best_metrics.json`
- `output/tmp/tcn_tuning/tcn_tuning_summary.json`

Prediction output memiliki:

- 1.066 baris
- tanggal awal: 2022-01-31
- tanggal akhir: 2024-12-31
- null: 0
- duplicate dates: 0

## 6. Best Configuration

Best configuration berdasarkan ranking `total_rmse`, lalu `pv_rmse`, lalu `wt_rmse`:

- hidden channels: 16
- dropout: 0.0
- learning rate: 0.001
- max epochs: 30
- patience: 5

## 7. Best Metrics

Hasil best TCN tuning:

| Target | RMSE | R² |
|---|---:|---:|
| PV | 28.0683 | 0.2754 |
| WT | 4.4119 | 0.4441 |
| Total | 28.1054 | 0.2373 |

## 8. Perbandingan dengan DLinear

DLinear sebelumnya berada pada kisaran:

- PV RMSE ≈ 28.46
- PV R² ≈ 0.255
- WT RMSE ≈ 4.38
- WT R² ≈ 0.451

Interpretasi:

- TCN tuning lebih baik dari DLinear pada PV.
- TCN tuning sedikit lebih buruk dari DLinear pada WT.
- TCN tuning belum menunjukkan peningkatan yang cukup kuat untuk promosi production atau active comparison.

## 9. Keputusan Status

Status TCN setelah tuning:

`Experimental Candidate — evaluated but not promoted`

TCN belum dipromosikan ke:

- production model
- leaderboard
- endpoint comparison
- manifest
- Frontend chart

DLinear tetap dipertahankan sebagai Archived/Removed comparison.

Production model tetap `EnsembleWeightedAverage`.

## 10. Rekomendasi Lanjutan

Karena TCN belum unggul secara konsisten, tahap berikutnya yang lebih tepat adalah mengevaluasi model sequential lain sesuai roadmap penelitian, terutama:

- LSTM / Bi-LSTM
- CNN-LSTM
- Transformer + NWP, setelah data NWP siap

TCN dapat tetap disimpan sebagai experimental candidate dan evidence bahwa advanced temporal model sudah diuji tetapi belum layak dipromosikan pada konfigurasi saat ini.

## 11. Verdict

PASS secara teknis — TCN tuning berhasil berjalan dan menghasilkan predictions serta metrics valid.

HOLD secara metodologis — TCN belum layak dipromosikan karena belum mengungguli DLinear secara konsisten dan masih jauh dari performa EnsembleWeightedAverage.
