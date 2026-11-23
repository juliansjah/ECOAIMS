# Report Tahap 6B-D — Bi-LSTM Candidate Controlled Training Result

## 1. Tujuan

Tahap ini menjalankan controlled training untuk Bi-LSTM native PyTorch sebagai pembanding langsung LSTM pada PV-WT Supply Forecasting.

Tahap ini belum mempromosikan Bi-LSTM ke production, leaderboard, endpoint comparison, manifest, atau Frontend.

## 2. Script

Script training:

`scripts/train_bilstm_candidate.py`

Output sementara disimpan ke:

`output/tmp/bilstm_candidate/`

Output ini tidak dianggap sebagai production artifact.

## 3. Konfigurasi Model

Model menggunakan native PyTorch Bi-LSTM:

- `nn.LSTM`
- `batch_first=True`
- `bidirectional=True`
- input size: 35
- sequence length: 30 hari
- hidden size: 32
- num layers: 1
- dropout: 0.0
- regression head: linear layer dengan input dimension `hidden_size * 2`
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

- `output/tmp/bilstm_candidate/bilstm_candidate_predictions.csv`
- `output/tmp/bilstm_candidate/bilstm_candidate_metrics.json`
- `output/tmp/bilstm_candidate/bilstm_candidate_summary.json`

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
- hidden size: 32
- num layers: 1
- dropout: 0.0
- bidirectional: true
- device: MPS
- duration: 35.38 detik

Best epoch:

- PV best epoch: 5
- WT best epoch: 10

Best validation loss:

- PV best val loss: 0.6598
- WT best val loss: 0.2080

## 7. Metrics Test

Hasil test Bi-LSTM:

| Target | RMSE | R² | Bias | sMAPE |
|---|---:|---:|---:|---:|
| PV | 27.0258 | 0.3282 | 2.0501 | 13.1389 |
| WT | 4.0386 | 0.5342 | -0.1988 | 177.2402 |
| Total | 26.9164 | 0.3005 | 1.8513 | 12.7594 |

## 8. Perbandingan dengan LSTM

LSTM controlled training sebelumnya menghasilkan:

| Target | RMSE | R² |
|---|---:|---:|
| PV | 27.2677 | 0.3162 |
| WT | 4.1936 | 0.4978 |
| Total | 27.1948 | 0.2860 |

Bi-LSTM mengungguli LSTM pada PV, WT, dan Total berdasarkan RMSE dan R².

## 9. Interpretasi

Bi-LSTM menjadi sequential candidate terbaik sejauh ini pada pipeline PV-WT Supply Forecasting.

Dibandingkan model sequential/temporal sebelumnya:

- Bi-LSTM lebih baik dari LSTM.
- Bi-LSTM lebih baik dari TCN.
- Bi-LSTM lebih baik dari DLinear.

Namun Bi-LSTM belum dipromosikan karena:

1. Output masih berada di `output/tmp/`.
2. Artifact production belum dibuat.
3. Belum ada validasi promosi ke leaderboard, manifest, endpoint, atau Frontend.
4. Performa masih perlu dibandingkan secara resmi terhadap model production existing.

## 10. Status Model

Status setelah tahap ini:

- `EnsembleWeightedAverage`: production model
- `DLinear`: Archived/Removed comparison
- `TCN`: evaluated experimental candidate, not promoted
- `LSTM`: promising experimental candidate
- `Bi-LSTM`: best sequential experimental candidate so far, not promoted yet

## 11. Rekomendasi Lanjutan

Tahap berikutnya adalah melakukan closure dan comparison report untuk LSTM vs Bi-LSTM vs TCN vs DLinear.

Jika Bi-LSTM dipilih untuk promosi terbatas, tahap promosi harus dilakukan terpisah dengan artifact resmi:

- `bilstm_test_predictions.csv`
- `bilstm_metrics.json`

Promosi tidak boleh dilakukan sebelum validasi artifact resmi selesai.

## 12. Verdict

PASS secara teknis — Bi-LSTM native PyTorch berhasil dilatih dan menghasilkan prediction serta metrics temporary yang valid.

HOLD secara metodologis — Bi-LSTM belum dipromosikan sampai dilakukan comparison closure dan validasi artifact resmi.
