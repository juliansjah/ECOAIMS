# Report Tahap 6A-D — TCN Sequence Dry-run Pipeline

## 1. Tujuan

Tahap ini memvalidasi sequence pipeline untuk Temporal Convolutional Network (TCN) native PyTorch sebelum dilakukan training.

Tahap ini belum melakukan training model, belum membuat artifact prediksi, belum membuat metrics, dan belum mengubah endpoint/API/Frontend.

## 2. File Baru

Script dry-run:

`scripts/dryrun_tcn_sequence_pipeline.py`

Script ini memvalidasi pembentukan sequence window untuk model TCN menggunakan data dan feature pipeline existing.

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

TCN tidak menggunakan seluruh 41 kolom mentah agar tidak memasukkan target fisik atau rolling target sebagai fitur.

## 5. Split Data

Split mengikuti pipeline existing:

- train: 2006-01-01 s.d. 2018-12-31
- validation: 2019-01-01 s.d. 2021-12-31
- test: 2022-01-01 s.d. 2024-12-31

## 6. Windowing

Window TCN:

- lookback window: 30 hari
- target: hari ke-31
- sequence tidak crossing split boundary

Hasil sequence:

| Split | PV Shape | WT Shape |
|---|---:|---:|
| Train | (4718, 30, 35) | (4718, 30, 35) |
| Validation | (1066, 30, 35) | (1066, 30, 35) |
| Test | (1066, 30, 35) | (1066, 30, 35) |

Tanggal target setelah windowing:

- train: 2006-01-31 s.d. 2018-12-31
- validation: 2019-01-31 s.d. 2021-12-31
- test: 2022-01-31 s.d. 2024-12-31

Tanggal test mulai 2022-01-31 karena window 30 hari, sehingga 30 hari awal digunakan sebagai konteks input.

## 7. Null dan Non-finite Check

Hasil dry-run final menunjukkan tidak ada null atau non-finite values pada X/y PV maupun WT.

## 8. Catatan Perbaikan

Pada eksekusi awal, script sempat gagal di bagian verdict karena bug unpacking pada pengecekan akhir. Bug tersebut diperbaiki, kemudian dry-run dijalankan ulang dan menghasilkan verdict PASS.

## 9. Implikasi

Sequence pipeline TCN sudah siap untuk tahap training controlled.

Namun TCN belum boleh masuk leaderboard, endpoint comparison, atau Frontend karena belum memiliki artifact:

- `supply_forecasting/artifacts/tcn_test_predictions.csv`
- `supply_forecasting/artifacts/tcn_metrics.json`

## 10. Verdict

PASS — Sequence pipeline TCN native PyTorch valid dan siap untuk tahap training ringan/controlled.
