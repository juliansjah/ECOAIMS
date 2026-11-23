# Report Tahap 6A — TCN Final Closure

## 1. Tujuan

Laporan ini menutup Tahap 6A sebagai evaluasi Temporal Convolutional Network (TCN) untuk Supply Forecasting.

TCN dievaluasi sebagai advanced temporal model candidate untuk menggantikan posisi DLinear sebagai model temporal aktif. Namun DLinear tidak dihapus dan tetap dipertahankan sebagai Archived/Removed comparison.

## 2. Commit Terkait

Commit Backend terkait Tahap 6A:

- `7a9b75e — Add TCN candidate audit report`
- `d1a4c23 — Add TCN data pipeline readiness report`
- `cd3886c — Add TCN sequence dry-run pipeline`
- `60faefd — Add controlled TCN candidate training script and report`
- `bd25e80 — Add TCN tuning script and evaluation report`

## 3. Status Model Sebelum Tahap 6A

Status model sebelum evaluasi TCN:

- `EnsembleWeightedAverage`: production model
- `Ridge`: active comparison/base model
- `RandomForestRegressor`: active comparison/base model
- `XGBRegressor`: active comparison/base model
- `DLinear`: archived/removed comparison
- `TCN`: belum aktif, masih unavailable/experimental

## 4. Hasil Audit TCN

Audit menemukan bahwa TCN memiliki script dan checkpoint lama, tetapi belum memiliki artifact resmi:

- belum ada `tcn_test_predictions.csv`
- belum ada `tcn_metrics.json`
- dependency Darts/PyTorch Lightning tidak tersedia pada environment utama

Karena itu, pendekatan yang dipilih adalah membuat TCN native PyTorch ringan, bukan menggunakan checkpoint Darts lama.

## 5. Data Pipeline

Data pipeline TCN divalidasi menggunakan:

`supply_forecasting/artifacts/canonical_supply_daily.csv`

Hasil audit data:

- 6.940 baris
- 41 kolom
- tanggal: 2006-01-01 s.d. 2024-12-31
- null: 0
- duplicate date: 0
- test period: 2022-01-01 s.d. 2024-12-31
- test rows: 1.096

Feature columns menggunakan fungsi existing:

- `get_pv_feature_columns`
- `get_wt_feature_columns`

Jumlah fitur:

- PV: 35 fitur
- WT: 35 fitur

Leakage guard lolos.

## 6. Sequence Dry-run

TCN menggunakan window 30 hari.

Hasil sequence dry-run:

| Split | PV Shape | WT Shape |
|---|---:|---:|
| Train | (4718, 30, 35) | (4718, 30, 35) |
| Validation | (1066, 30, 35) | (1066, 30, 35) |
| Test | (1066, 30, 35) | (1066, 30, 35) |

Tanggal target test setelah windowing:

2022-01-31 s.d. 2024-12-31

Dry-run PASS.

## 7. Controlled Training

Training awal TCN native PyTorch berhasil secara teknis.

Hasil training awal:

| Target | RMSE | R² |
|---|---:|---:|
| PV | 28.49 | 0.253 |
| WT | 4.29 | 0.475 |
| Total | 28.53 | 0.214 |

Hasil ini belum cukup kuat untuk promosi.

## 8. Controlled Tuning

Tuning ringan dilakukan pada 4 konfigurasi.

Best configuration:

- hidden channels: 16
- dropout: 0.0
- learning rate: 0.001
- max epochs: 30
- patience: 5

Best metrics:

| Target | RMSE | R² |
|---|---:|---:|
| PV | 28.0683 | 0.2754 |
| WT | 4.4119 | 0.4441 |
| Total | 28.1054 | 0.2373 |

Prediction output temporary memiliki:

- 1.066 baris
- tanggal: 2022-01-31 s.d. 2024-12-31
- null: 0
- duplicate date: 0

## 9. Perbandingan dengan DLinear

DLinear sebelumnya berada pada kisaran:

- PV RMSE ≈ 28.46
- PV R² ≈ 0.255
- WT RMSE ≈ 4.38
- WT R² ≈ 0.451

Interpretasi:

- TCN tuning lebih baik dari DLinear pada PV.
- TCN tuning sedikit lebih buruk dari DLinear pada WT.
- TCN belum menunjukkan peningkatan konsisten yang cukup untuk promosi.
- TCN masih jauh lebih lemah dibanding Ridge, RandomForestRegressor, XGBRegressor, dan EnsembleWeightedAverage.

## 10. Keputusan Final Tahap 6A

Keputusan status model:

- `EnsembleWeightedAverage`: tetap production model
- `Ridge`: tetap active comparison/base model
- `RandomForestRegressor`: tetap active comparison/base model
- `XGBRegressor`: tetap active comparison/base model
- `DLinear`: tetap Archived/Removed comparison
- `TCN`: evaluated experimental candidate, not promoted

TCN tidak dimasukkan ke:

- production artifacts
- leaderboard
- manifest
- endpoint comparison
- Frontend chart

## 11. Alasan Tidak Dipromosikan

TCN tidak dipromosikan karena:

1. Tidak mengungguli DLinear secara konsisten pada PV dan WT.
2. Performa Total masih rendah.
3. R² masih jauh dari model base tree/linear dan ensemble.
4. Belum memberikan manfaat production yang cukup untuk mengganti model existing.
5. Production model EnsembleWeightedAverage tetap jauh lebih stabil.

## 12. Rekomendasi Lanjutan

Tahap berikutnya sebaiknya mengevaluasi model sequential lain sesuai roadmap penelitian:

- LSTM / Bi-LSTM
- CNN-LSTM
- Transformer + NWP untuk PV-WT forecasting

Untuk Transformer + NWP, diperlukan desain data NWP terlebih dahulu karena input yang dibutuhkan bukan hanya historical weather, tetapi prediksi cuaca masa depan.

## 13. Verdict

PASS secara teknis — TCN berhasil diaudit, divalidasi, dilatih, dan dituning.

HOLD secara metodologis — TCN tidak dipromosikan karena belum mengungguli DLinear secara konsisten dan masih jauh dari model production.

Tahap 6A ditutup dengan status:

`TCN evaluated but not promoted`.
