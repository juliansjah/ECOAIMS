# Report Tahap 6C-B — CNN-LSTM Shape Dry-run Pipeline

## 1. Tujuan

Tahap ini memvalidasi shape pipeline CNN-LSTM native PyTorch untuk PV-WT Supply Forecasting sebelum dilakukan training.

Tahap ini belum melakukan training, belum membuat prediction artifact, belum membuat metrics, dan belum mengubah endpoint/API/Frontend.

## 2. File Baru

Script dry-run:

`scripts/dryrun_cnn_lstm_shape_pipeline.py`

Script ini memvalidasi sequence pipeline dan transformasi tensor untuk arsitektur CNN-LSTM.

## 3. Sumber Data

Dataset:

`supply_forecasting/artifacts/canonical_supply_daily.csv`

Jumlah data:

- 6.940 baris
- 41 kolom

Split:

- train: 4.748 baris
- validation: 1.096 baris
- test: 1.096 baris

## 4. Feature Pipeline

Feature columns menggunakan fungsi existing:

- `get_pv_feature_columns`
- `get_wt_feature_columns`

Hasil:

- PV feature count: 35
- WT feature count: 35
- leakage check: clean untuk PV dan WT

## 5. Sequence Windowing

Window:

- lookback: 30 hari
- target: hari ke-31

Hasil test sequence:

- PV X_test shape: `(1066, 30, 35)`
- WT X_test shape: `(1066, 30, 35)`
- test target start: 2022-01-31
- test target end: 2024-12-31
- null/non-finite: tidak ada

## 6. CNN-LSTM Shape Chain

Shape chain yang divalidasi:

| Tahap | Shape |
|---|---:|
| Input tensor | `(8, 30, 35)` |
| Conv1d input | `(8, 35, 30)` |
| Conv1d output | `(8, 32, 30)` |
| LSTM input | `(8, 30, 32)` |
| LSTM output | `(8, 30, 32)` |
| Last timestep | `(8, 32)` |
| Linear head output | `(8, 1)` |

Shape ini valid untuk PV dan WT.

## 7. Interpretasi

CNN-LSTM membutuhkan transpose sebelum Conv1d karena `nn.Conv1d` memakai format:

`(batch, channels, seq_len)`

Sedangkan LSTM dengan `batch_first=True` memakai format:

`(batch, seq_len, input_size)`

Dry-run membuktikan bahwa sequence `(batch, 30, 35)` dapat diproses menjadi Conv1d input `(batch, 35, 30)`, lalu dikembalikan ke LSTM input `(batch, 30, 32)`.

## 8. Implikasi

Pipeline shape CNN-LSTM siap untuk tahap controlled training.

Namun CNN-LSTM belum boleh masuk leaderboard, endpoint comparison, manifest, atau Frontend sebelum menghasilkan artifact temporary yang valid:

- `output/tmp/cnn_lstm_candidate/cnn_lstm_candidate_predictions.csv`
- `output/tmp/cnn_lstm_candidate/cnn_lstm_candidate_metrics.json`
- `output/tmp/cnn_lstm_candidate/cnn_lstm_candidate_summary.json`

## 9. Verdict

PASS — CNN-LSTM sequence dan shape pipeline valid. Tahap berikutnya adalah controlled CNN-LSTM training candidate.
