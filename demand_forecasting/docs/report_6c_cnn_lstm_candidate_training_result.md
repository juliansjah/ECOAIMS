# Report Tahap 6C-C — CNN-LSTM Candidate Controlled Training Result

## 1. Tujuan

Tahap ini menjalankan controlled training untuk CNN-LSTM native PyTorch sebagai hybrid sequential model candidate pada PV-WT Supply Forecasting.

Tahap ini belum mempromosikan CNN-LSTM ke production, leaderboard, endpoint comparison, manifest, atau Frontend.

## 2. Script

Script training:

`scripts/train_cnn_lstm_candidate.py`

Output sementara disimpan ke:

`output/tmp/cnn_lstm_candidate/`

Output ini tidak dianggap sebagai production artifact.

## 3. Konfigurasi Model

Model menggunakan native PyTorch CNN-LSTM:

- input awal: `(batch, 30, 35)`
- transpose ke Conv1d input: `(batch, 35, 30)`
- Conv1d: `in_channels=35`, `out_channels=32`, `kernel_size=3`, `padding=1`
- activation: ReLU
- transpose kembali ke LSTM input: `(batch, 30, 32)`
- LSTM: `input_size=32`, `hidden_size=32`, `batch_first=True`
- regression head: `Linear(32, 1)`
- PV dan WT dilatih terpisah

## 4. Output Temporary

Output temporary:

- `output/tmp/cnn_lstm_candidate/cnn_lstm_candidate_predictions.csv`
- `output/tmp/cnn_lstm_candidate/cnn_lstm_candidate_metrics.json`
- `output/tmp/cnn_lstm_candidate/cnn_lstm_candidate_summary.json`

Prediction CSV memiliki:

- 1.066 baris
- 7 kolom
- tanggal awal: 2022-01-31
- tanggal akhir: 2024-12-31
- null: 0
- duplicate dates: 0

## 5. Hasil Controlled Training

Training controlled dijalankan dengan:

- max epochs: 30
- batch size: 64
- learning rate: 0.001
- early stopping patience: 5
- conv channels: 32
- kernel size: 3
- LSTM hidden size: 32
- num layers: 1
- dropout: 0.0
- device: MPS
- duration: 31.87 detik

Best epoch:

- PV best epoch: 8
- WT best epoch: 10

Best validation loss:

- PV best val loss: 0.6518
- WT best val loss: 0.2084

## 6. Metrics Test

| Target | RMSE | R² | Bias | sMAPE |
|---|---:|---:|---:|---:|
| PV | 27.2602 | 0.3165 | 2.8052 | 13.2341 |
| WT | 4.1782 | 0.5014 | -0.1281 | 177.5252 |
| Total | 27.1143 | 0.2902 | 2.6771 | 12.8275 |

## 7. Perbandingan dengan Bi-LSTM

Bi-LSTM controlled training sebelumnya menghasilkan:

| Target | RMSE | R² |
|---|---:|---:|
| PV | 27.0258 | 0.3282 |
| WT | 4.0386 | 0.5342 |
| Total | 26.9164 | 0.3005 |

CNN-LSTM tidak mengungguli Bi-LSTM pada PV, WT, maupun Total berdasarkan RMSE dan R².

## 8. Status Model

Status setelah tahap ini:

- `EnsembleWeightedAverage`: production model
- `DLinear`: Archived/Removed comparison
- `TCN`: evaluated experimental candidate, not promoted
- `LSTM`: promising sequential candidate
- `Bi-LSTM`: best sequential experimental candidate so far
- `CNN-LSTM`: evaluated hybrid candidate, not promoted yet

## 9. Verdict

PASS secara teknis — CNN-LSTM native PyTorch berhasil dilatih dan menghasilkan prediction serta metrics temporary yang valid.

HOLD secara metodologis — CNN-LSTM belum dipromosikan karena belum mengungguli Bi-LSTM.
