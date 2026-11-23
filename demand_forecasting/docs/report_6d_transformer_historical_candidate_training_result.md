# Report Tahap 6D-F2 — Transformer Historical Baseline Candidate Training Result

## 1. Tujuan

Tahap ini menjalankan controlled training untuk Transformer historical baseline pada PV-WT Supply Forecasting.

Model ini tidak menggunakan future NWP token dan hanya memakai historical lookback features.

Tahap ini tidak mengubah production model, endpoint, leaderboard, manifest, atau Frontend.

## 2. Script

Script training:

`scripts/train_transformer_historical_candidate.py`

Output temporary:

`output/tmp/transformer_historical_candidate/`

Output ini bukan production artifact.

## 3. Arsitektur Model

Transformer historical baseline menggunakan native PyTorch:

- input: `(batch, 30, 35)`
- projection: `Linear(35 → 64)`
- positional encoding sinusoidal
- TransformerEncoderLayer:
  - `d_model=64`
  - `nhead=4`
  - `dim_feedforward=128`
  - `dropout=0.1`
  - `batch_first=True`
- TransformerEncoder: 1 layer
- last token representation
- regression head: `Linear(64 → 1)`

PV dan WT dilatih sebagai dua model terpisah.

## 4. Data dan Split

Dataset:

`supply_forecasting/artifacts/canonical_supply_daily.csv`

Split:

- train: 2006-01-01 s.d. 2018-12-31
- validation: 2019-01-01 s.d. 2021-12-31
- test: 2022-01-01 s.d. 2024-12-31

Setelah windowing 30 hari:

- test target start: 2022-01-31
- test target end: 2024-12-31
- test sequences: 1.066

## 5. Output Temporary

Output temporary:

- `transformer_historical_candidate_predictions.csv`
- `transformer_historical_candidate_metrics.json`
- `transformer_historical_candidate_summary.json`

Prediction CSV:

- rows: 1.066
- columns: 7
- date_min: 2022-01-31
- date_max: 2024-12-31
- nulls: 0
- duplicate dates: 0

## 6. Controlled Training

Konfigurasi training:

- epochs: 30
- batch size: 64
- learning rate: 0.001
- patience: 5
- d_model: 64
- nhead: 4
- num_layers: 1
- dim_feedforward: 128
- dropout: 0.1
- device: MPS
- NWP/future token: tidak digunakan
- historical only: true

Best epoch:

- PV best epoch: 6
- WT best epoch: 3

Best validation loss:

- PV best val loss: 0.6666
- WT best val loss: 0.2087

## 7. Metrics Test

Hasil controlled run:

| Target | RMSE | R² | Bias | sMAPE |
|---|---:|---:|---:|---:|
| PV | 27.8182 | 0.2883 | 3.8264 | 13.4338 |
| WT | 4.1053 | 0.5187 | -0.6731 | 178.0134 |
| Total | 27.5797 | 0.2656 | 3.1533 | 12.9906 |

## 8. Constraints

Summary JSON menyimpan constraints berikut:

- production artifacts touched: false
- leaderboard updated: false
- manifest updated: false
- endpoint updated: false
- frontend updated: false
- NWP future token used: false
- historical only: true

## 9. Perbandingan dengan Bi-LSTM

Bi-LSTM candidate sebelumnya menghasilkan:

| Target | RMSE | R² |
|---|---:|---:|
| PV | 27.0258 | 0.3282 |
| WT | 4.0386 | 0.5342 |
| Total | 26.9164 | 0.3005 |

Transformer historical baseline belum mengungguli Bi-LSTM pada PV, WT, maupun Total.

## 10. Interpretasi

Transformer historical baseline valid secara teknis dan bebas dari future NWP leakage.

Namun berdasarkan controlled run ini, performanya masih di bawah Bi-LSTM. Karena itu Transformer historical baseline belum layak dipromosikan menjadi production model atau candidate comparison resmi.

## 11. Batasan

Tahap ini tidak melakukan:

- perubahan production model
- update endpoint
- update leaderboard
- update manifest
- update Frontend
- penulisan ke `supply_forecasting/artifacts/`
- penggunaan future NWP token

## 12. Status Model

Status setelah tahap ini:

- `EnsembleWeightedAverage`: production model
- `Bi-LSTM`: best sequential/hybrid candidate comparison
- `Transformer Historical`: evaluated baseline candidate, not promoted
- `CNN-LSTM`: evaluated but not promoted
- `LSTM`: promising candidate
- `TCN`: evaluated but not promoted
- `DLinear`: archived comparison

## 13. Verdict

PASS secara teknis — Transformer historical baseline berhasil dilatih dan menghasilkan prediction serta metrics temporary yang valid.

HOLD secara metodologis — belum dipromosikan karena belum mengungguli Bi-LSTM.
