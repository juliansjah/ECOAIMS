# Report Tahap 6B-B — LSTM/Bi-LSTM Sequence Dry-run Pipeline

## 1. Tujuan

Tahap ini memvalidasi sequence pipeline untuk LSTM/Bi-LSTM native PyTorch pada PV-WT Supply Forecasting.

Tahap ini belum melakukan training model, belum membuat prediction artifact, belum membuat metrics, dan belum mengubah endpoint/API/Frontend.

## 2. File Baru

Script dry-run:

`scripts/dryrun_lstm_bilstm_sequence_pipeline.py`

Script ini memvalidasi input sequence untuk LSTM dan Bi-LSTM dengan format native PyTorch.

## 3. Sumber Data

Dataset:

`supply_forecasting/artifacts/canonical_supply_daily.csv`

Target:

- `pv_physical_kWh_day`
- `wt_physical_kWh_day`

Target total hanya digunakan sebagai referensi, bukan target training utama.

## 4. Feature Pipeline

Feature columns diambil dari fungsi existing:

- `get_pv_feature_columns`
- `get_wt_feature_columns`

Leakage guard menggunakan fungsi existing:

- `validate_no_leakage`

Hasil validasi:

- PV feature count: 35
- WT feature count: 35
- leakage guard: lolos

## 5. Split Data

Split mengikuti pipeline existing:

- train: 2006-01-01 s.d. 2018-12-31
- validation: 2019-01-01 s.d. 2021-12-31
- test: 2022-01-01 s.d. 2024-12-31

## 6. Windowing

Window:

- lookback window: 30 hari
- target: hari ke-31
- sequence tidak crossing split boundary

Hasil sequence:

| Split | PV Shape | WT Shape |
|---|---:|---:|
| Train | (4718, 30, 35) | (4718, 30, 35) |
| Validation | (1066, 30, 35) | (1066, 30, 35) |
| Test | (1066, 30, 35) | (1066, 30, 35) |

Tanggal target test setelah windowing:

2022-01-31 s.d. 2024-12-31

## 7. Validasi Input LSTM/Bi-LSTM

Input siap untuk native PyTorch:

`nn.LSTM(batch_first=True)`

Format input:

`(batch, seq_len, input_size)`

Dengan konfigurasi:

- batch: dynamic
- seq_len: 30
- input_size: 35

Bi-LSTM tidak mengubah input shape. Perbedaannya ada pada arah hidden state dan output hidden dimension internal.

## 8. Null dan Non-finite Check

Hasil dry-run menunjukkan tidak ada null atau non-finite values pada X/y PV maupun WT.

## 9. Implikasi

Pipeline LSTM/Bi-LSTM siap untuk tahap controlled training.

Namun LSTM/Bi-LSTM belum boleh masuk leaderboard, endpoint comparison, manifest, atau Frontend sebelum menghasilkan artifact:

- `lstm_test_predictions.csv`
- `lstm_metrics.json`
- `bilstm_test_predictions.csv`
- `bilstm_metrics.json`

Output awal training harus tetap ke `output/tmp/`.

## 10. Verdict

PASS — Sequence pipeline LSTM/Bi-LSTM native PyTorch valid dan siap untuk tahap controlled training.
