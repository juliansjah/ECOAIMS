# Report Tahap 6B-E — Sequential Model Comparison Closure

## 1. Tujuan

Laporan ini menutup evaluasi model sequential untuk PV-WT Supply Forecasting pada Tahap 6B.

Model yang dibandingkan:

- DLinear
- TCN
- LSTM
- Bi-LSTM

Tahap ini tidak melakukan promosi model ke production, leaderboard, endpoint comparison, manifest, atau Frontend.

## 2. Status Model Sebelum Evaluasi

Status model sebelum Tahap 6B:

- `EnsembleWeightedAverage`: production model
- `Ridge`: active comparison/base model
- `RandomForestRegressor`: active comparison/base model
- `XGBRegressor`: active comparison/base model
- `DLinear`: Archived/Removed comparison
- `TCN`: evaluated experimental candidate, not promoted

## 3. LSTM

LSTM native PyTorch dievaluasi menggunakan:

- window: 30 hari
- input size: 35 fitur
- hidden size: 32
- num layers: 1
- dropout: 0.0
- batch_first: true
- output: regression head
- PV dan WT dilatih terpisah

Hasil controlled training LSTM:

| Target | RMSE | R² |
|---|---:|---:|
| PV | 27.2677 | 0.3162 |
| WT | 4.1936 | 0.4978 |
| Total | 27.1948 | 0.2860 |

## 4. Bi-LSTM

Bi-LSTM native PyTorch dievaluasi menggunakan:

- window: 30 hari
- input size: 35 fitur
- hidden size: 32
- num layers: 1
- dropout: 0.0
- batch_first: true
- bidirectional: true
- output regression head dengan input dimension `hidden_size * 2`
- PV dan WT dilatih terpisah

Hasil controlled training Bi-LSTM:

| Target | RMSE | R² |
|---|---:|---:|
| PV | 27.0258 | 0.3282 |
| WT | 4.0386 | 0.5342 |
| Total | 26.9164 | 0.3005 |

## 5. TCN

TCN native PyTorch dievaluasi pada Tahap 6A dan ditutup dengan status `evaluated but not promoted`.

Best tuning TCN:

| Target | RMSE | R² |
|---|---:|---:|
| PV | 28.0683 | 0.2754 |
| WT | 4.4119 | 0.4441 |
| Total | 28.1054 | 0.2373 |

## 6. DLinear

DLinear tetap dipertahankan sebagai Archived/Removed comparison.

DLinear berada pada kisaran:

| Target | RMSE | R² |
|---|---:|---:|
| PV | ≈ 28.46 | ≈ 0.255 |
| WT | ≈ 4.38 | ≈ 0.451 |
| Total | tidak dipromosikan | tidak dipromosikan |

## 7. Perbandingan Sequential Models

Ringkasan perbandingan:

| Model | PV RMSE | PV R² | WT RMSE | WT R² | Total RMSE | Total R² | Status |
|---|---:|---:|---:|---:|---:|---:|---|
| DLinear | ≈ 28.46 | ≈ 0.255 | ≈ 4.38 | ≈ 0.451 | — | — | Archived |
| TCN | 28.0683 | 0.2754 | 4.4119 | 0.4441 | 28.1054 | 0.2373 | Evaluated, not promoted |
| LSTM | 27.2677 | 0.3162 | 4.1936 | 0.4978 | 27.1948 | 0.2860 | Promising candidate |
| Bi-LSTM | 27.0258 | 0.3282 | 4.0386 | 0.5342 | 26.9164 | 0.3005 | Best sequential candidate |

## 8. Interpretasi

Bi-LSTM menjadi sequential candidate terbaik sejauh ini karena mengungguli LSTM, TCN, dan DLinear pada PV, WT, dan Total berdasarkan RMSE dan R².

Namun Bi-LSTM belum dipromosikan karena:

1. Output masih berada pada `output/tmp/bilstm_candidate/`.
2. Artifact resmi belum dibuat di `supply_forecasting/artifacts/`.
3. Belum ada `bilstm_test_predictions.csv` dan `bilstm_metrics.json` resmi.
4. Belum dilakukan validasi runtime endpoint/manifest/leaderboard.
5. Production model existing `EnsembleWeightedAverage` masih jauh lebih kuat dan stabil.

## 9. Keputusan Status

Keputusan Tahap 6B-E:

- `Bi-LSTM`: best sequential experimental candidate
- `LSTM`: promising sequential candidate
- `TCN`: evaluated but not promoted
- `DLinear`: Archived/Removed comparison
- `EnsembleWeightedAverage`: tetap production model

Tidak ada model sequential yang dipromosikan ke production pada tahap ini.

## 10. Rekomendasi Lanjutan

Tahap berikutnya yang aman adalah membuat artifact resmi Bi-LSTM candidate secara terpisah:

- `supply_forecasting/artifacts/bilstm_test_predictions.csv`
- `supply_forecasting/artifacts/bilstm_metrics.json`

Namun promosi ini harus dilakukan sebagai tahap terpisah dan tidak otomatis mengubah production model.

Alternatif berikutnya sesuai roadmap adalah mulai Tahap 6C: CNN-LSTM untuk PV-WT Supply Forecasting.

## 11. Verdict

PASS — Evaluasi sequential models selesai.

Bi-LSTM dipilih sebagai best sequential experimental candidate, tetapi belum dipromosikan ke production, endpoint, manifest, leaderboard, atau Frontend.
