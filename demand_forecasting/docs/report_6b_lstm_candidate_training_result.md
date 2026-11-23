# Report Tahap 6B-C — LSTM Candidate Controlled Training Result

## 1. Tujuan

Tahap ini menjalankan controlled training untuk LSTM native PyTorch sebagai experimental sequential model candidate pada PV-WT Supply Forecasting.

Tahap ini belum mempromosikan LSTM ke production, leaderboard, endpoint comparison, manifest, atau Frontend.

## 2. Script

Script training:

`scripts/train_lstm_candidate.py`

Output sementara disimpan ke:

`output/tmp/lstm_candidate/`

Output ini tidak dianggap sebagai production artifact.

## 3. Konfigurasi Model

Model menggunakan native PyTorch LSTM:

- `nn.LSTM`
- `batch_first=True`
- input size: 35
- sequence length: 30 hari
- hidden size: 32
- num layers: 1
- dropout: 0.0
- regression head: linear layer
- PV dan WT dilatih terpisah

Training menggunakan standardization:

- scaler X fit hanya pada train split
- scaler y fit hanya pada train split
- validation dan test memakai scaler dari train

## 4. Data dan Split

Dataset:

`supply_forecasting/artifacts/canonical_supply_daily.csv`

Split mengikuti pipeline supply forecasting existing:

- train: 2006-01-01 s.d. 2018-12-31
- validation: 2019-01-01 s.d. 2021-12-31
- test: 2022-01-01 s.d. 2024-12-31

Setelah windowing 30 hari, periode target test menjadi:

2022-01-31 s.d. 2024-12-31

Jumlah test sequence:

1.066 baris.

## 5. Output Temporary

Output temporary:

- `output/tmp/lstm_candidate/lstm_candidate_predictions.csv`
- `output/tmp/lstm_candidate/lstm_candidate_metrics.json`
- `output/tmp/lstm_candidate/lstm_candidate_summary.json`

Prediction CSV memiliki:

- 1.066 baris
- 7 kolom
- tanggal awal: 2022-01-31
- tanggal akhir: 2024-12-31
- null: 0
- duplicate dates: 0

## 6. Hasil Controlled Training

Training controlled dijalankan dengan:

- max epochs: 30
- batch size: 64
- learning rate: 0.001
- early stopping patience: 5
- device: MPS
- duration: 28.09 detik

Best epoch:

- PV best epoch: 9
- WT best epoch: 8

Best validation loss:

- PV best val loss: 0.6552
- WT best val loss: 0.2078

## 7. Metrics Test

Hasil test LSTM:

| Target | RMSE | R² | Bias | sMAPE |
|---|---:|---:|---:|---:|
| PV | 27.2677 | 0.3162 | 1.6699 | 13.3303 |
| WT | 4.1936 | 0.4978 | -0.1320 | 177.5189 |
| Total | 27.1948 | 0.2860 | 1.5379 | 12.9423 |

## 8. Interpretasi

LSTM menunjukkan performa lebih baik dibanding DLinear dan TCN pada evaluasi awal.

Dibandingkan DLinear, LSTM lebih baik pada:

- PV RMSE dan PV R²
- WT RMSE dan WT R²
- Total RMSE dan Total R²

Namun LSTM belum dipromosikan karena:

1. Bi-LSTM belum dievaluasi.
2. Output masih berada di `output/tmp/`.
3. Artifact production belum dibuat.
4. Belum ada validasi promosi ke leaderboard, manifest, endpoint, atau Frontend.

## 9. Status Model

Status setelah tahap ini:

- `EnsembleWeightedAverage`: production model
- `DLinear`: Archived/Removed comparison
- `TCN`: evaluated experimental candidate, not promoted
- `LSTM`: promising experimental candidate, not promoted yet
- `Bi-LSTM`: pending evaluation

## 10. Rekomendasi Lanjutan

Tahap berikutnya adalah mengevaluasi Bi-LSTM menggunakan pipeline yang sama.

Jika Bi-LSTM tidak mengungguli LSTM secara signifikan, LSTM dapat dipertimbangkan sebagai sequential candidate terbaik untuk tahap promosi terbatas, tetapi tetap harus melalui validasi artifact resmi terlebih dahulu.

## 11. Verdict

PASS secara teknis — LSTM native PyTorch berhasil dilatih dan menghasilkan prediction serta metrics temporary yang valid.

HOLD secara metodologis — LSTM belum dipromosikan sampai Bi-LSTM dievaluasi dan proses validasi artifact resmi dilakukan.
