# Report Tahap 6D-D — Transformer + NWP Shape Dry-run

## 1. Tujuan

Tahap ini memvalidasi shape pipeline Transformer + NWP untuk PV-WT Supply Forecasting tanpa melakukan training model.

Tahap ini belum membuat prediction artifact, belum membuat metrics model, dan belum mengubah endpoint, leaderboard, manifest, atau Frontend.

## 2. File Baru

Script dry-run:

`scripts/dryrun_transformer_nwp_shape_pipeline.py`

Output temporary hanya berada pada:

`output/tmp/transformer_nwp_shape/`

Output ini bukan production artifact.

## 3. Source Data

Data yang digunakan:

- `supply_forecasting/artifacts/canonical_supply_daily.csv`
- `output/tmp/nwp_contract/sample_nwp_daily_contract.csv`

Canonical supply daily:

- rows: 6.940
- columns: 41
- date range: 2006-01-01 s.d. 2024-12-31

Synthetic NWP sample:

- rows: 45
- columns: 18
- date range: 2025-01-01 s.d. 2025-02-14

## 4. Historical Sequence Pipeline

Window historical:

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

## 5. NWP Feature Pipeline

NWP feature count:

- 10

NWP feature matrix shape:

`(45, 10)`

NWP feature columns:

- `ghi_daily_forecast`
- `ghi_mean_forecast`
- `ghi_max_forecast`
- `temperature_mean_forecast`
- `temperature_max_forecast`
- `temperature_min_forecast`
- `humidity_mean_forecast`
- `wind_speed_mean_forecast`
- `wind_speed_max_forecast`
- `wind_speed_min_forecast`

NWP features tidak memiliki null atau non-finite values.

## 6. Transformer Shape Chain

Simulasi batch size:

- 8

Shape chain yang divalidasi:

| Tahap | Shape |
|---|---:|
| Historical input | `(8, 30, 35)` |
| Historical projection `Linear(35→64)` | `(8, 30, 64)` |
| NWP input | `(8, 10)` |
| NWP projection `Linear(10→64)` | `(8, 64)` |
| NWP token | `(8, 1, 64)` |
| Historical + NWP tokens | `(8, 31, 64)` |
| Transformer encoder output | `(8, 31, 64)` |
| Last token representation | `(8, 64)` |
| Regression head output | `(8, 1)` |

## 7. Leakage Guard

Leakage guard PASS.

Validasi leakage:

- `is_synthetic = True`
- `source` tidak mengandung kata actual/observed/observation
- `provider` tidak mengandung kata actual/observed/observation
- historical feature leakage guard PV: PASS
- historical feature leakage guard WT: PASS

## 8. Batasan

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

## 9. Implikasi

Shape pipeline Transformer + NWP valid secara teknis.

Namun training Transformer tetap belum dilakukan karena tahap berikutnya harus menetapkan strategi modeling dan evaluation protocol, terutama bagaimana synthetic/real NWP akan dipakai tanpa leakage.

## 10. Rekomendasi Lanjutan

Tahap berikutnya:

`6D-E — Transformer + NWP Training Design Gate`

Tahap tersebut harus menetapkan apakah training awal menggunakan:

- synthetic NWP scenario
- historical lag-only Transformer tanpa future NWP
- real NWP file jika tersedia
- atau training ditunda sampai NWP source production tersedia

## 11. Verdict

PASS — Transformer + NWP shape dry-run berhasil. Historical sequence, NWP feature vector, token concatenation, Transformer encoder, dan regression head memiliki shape yang valid.
