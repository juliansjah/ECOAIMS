# Report Tahap 6D-F1 — Transformer Historical Baseline Shape Dry-run

## 1. Tujuan

Tahap ini memvalidasi shape pipeline Transformer historical baseline untuk PV-WT Supply Forecasting.

Tahap ini tidak menggunakan future NWP token, tidak melakukan training model, tidak membuat prediction artifact, tidak membuat metrics model, dan tidak mengubah endpoint, leaderboard, manifest, atau Frontend.

## 2. File Baru

Script dry-run:

`scripts/dryrun_transformer_historical_shape_pipeline.py`

## 3. Data Source

Dataset:

`supply_forecasting/artifacts/canonical_supply_daily.csv`

Jumlah data:

- rows: 6.940
- columns: 41
- date range: 2006-01-01 s.d. 2024-12-31

## 4. Pipeline Historical Sequence

Lookback window:

- 30 hari

Feature count:

- PV: 35
- WT: 35

Sequence shape:

| Split | PV Shape | WT Shape |
|---|---:|---:|
| Train | `(4718, 30, 35)` | `(4718, 30, 35)` |
| Validation | `(1066, 30, 35)` | `(1066, 30, 35)` |
| Test | `(1066, 30, 35)` | `(1066, 30, 35)` |

Test target start:

- 2022-01-31

## 5. Transformer Shape Chain

Simulasi batch size:

- 8

Shape chain:

| Tahap | Shape |
|---|---:|
| Input historical | `(8, 30, 35)` |
| Projection `Linear(35→64)` | `(8, 30, 64)` |
| Positional encoding | `(8, 30, 64)` |
| Transformer encoder output | `(8, 30, 64)` |
| Last token representation | `(8, 64)` |
| Regression head output | `(8, 1)` |

## 6. Leakage Guard

Leakage guard PASS untuk:

- PV features
- WT features

Semua 35 feature PV dan 35 feature WT tervalidasi clean.

## 7. Null dan Non-finite Check

Tidak ditemukan null atau non-finite values pada historical sequences PV maupun WT.

## 8. Interpretasi

Transformer historical baseline valid secara shape dan bebas dari future NWP leakage karena hanya memakai historical lookback features.

Model ini dapat menjadi baseline Transformer yang lebih adil untuk dibandingkan dengan LSTM, Bi-LSTM, CNN-LSTM, dan TCN.

## 9. Batasan

Tahap ini tidak melakukan:

- training Transformer
- pembuatan prediction artifact
- pembuatan metrics model
- perubahan production model
- perubahan endpoint
- perubahan leaderboard
- perubahan manifest
- perubahan Frontend
- penulisan ke `supply_forecasting/artifacts/`

## 10. Rekomendasi Lanjutan

Tahap berikutnya:

`6D-F2 — Controlled Transformer Historical Baseline Training Script`

Training harus dimulai dengan smoke run terlebih dahulu, output hanya ke:

`output/tmp/transformer_historical_candidate/`

Transformer historical baseline tidak boleh langsung masuk production, endpoint, leaderboard, manifest, atau Frontend.

## 11. Verdict

PASS — Transformer historical baseline shape dry-run berhasil. Pipeline siap untuk controlled training script.
