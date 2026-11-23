# Report Tahap 6D-C — NWP Contract Validator Dry-run

## 1. Tujuan

Tahap ini membuat dan memvalidasi dry-run validator untuk kontrak NWP daily yang akan digunakan pada rencana Transformer + NWP Supply Forecasting.

Tahap ini belum melakukan training Transformer, belum membuat prediction artifact, belum membuat metrics model, dan belum mengubah endpoint, leaderboard, manifest, atau Frontend.

## 2. File Baru

Script validator:

`scripts/dryrun_nwp_contract_validator.py`

Output temporary sample:

`output/tmp/nwp_contract/sample_nwp_daily_contract.csv`

Output temporary ini tidak dianggap sebagai production artifact.

## 3. Sample NWP Synthetic

Sample synthetic dibuat secara deterministic dan tidak mengambil data actual weather dari `canonical_supply_daily.csv`.

Jumlah data:

- rows: 45
- columns: 18
- date_min: 2025-01-01
- date_max: 2025-02-14

## 4. Kolom Wajib

Kolom wajib NWP daily:

- `date`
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

Semua kolom wajib tersedia.

## 5. Kolom Metadata

Kolom metadata:

- `forecast_issue_time`
- `forecast_horizon_days`
- `source`
- `station_id`
- `provider`
- `scenario_id`
- `is_synthetic`

Semua kolom metadata tersedia dan tidak kosong.

## 6. Hasil Validasi

Validator menghasilkan:

- file exists: PASS
- required columns present: PASS
- metadata columns present: PASS
- date parseable: PASS
- forecast_issue_time parseable: PASS
- duplicate dates: 0
- missing required values: 0
- non-finite numeric values: 0
- horizon min/max: 0 / 44
- forecast_issue_time <= date: PASS
- is_synthetic boolean-like: PASS
- metadata not empty: PASS
- leakage guard status: PASS

## 7. Leakage Guard

Validator mengecek kata kunci berisiko pada `source` dan `provider`, seperti:

- actual
- observed
- observation

Synthetic sample lolos leakage guard karena sumber dan provider diberi label forecast/synthetic yang eksplisit.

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

Kontrak NWP daily kini memiliki validator awal yang dapat digunakan untuk memeriksa sample/scenario NWP sebelum masuk ke pipeline Transformer.

Transformer training tetap belum boleh dilakukan sampai shape pipeline Transformer + NWP divalidasi.

## 10. Rekomendasi Lanjutan

Tahap berikutnya:

`6D-D — Transformer + NWP Shape Dry-run`

Tahap tersebut harus memvalidasi bentuk input Transformer tanpa training:

- historical lookback sequence
- NWP future feature vector
- concat/embedding strategy
- target PV dan WT
- no leakage guard

## 11. Verdict

PASS — NWP contract validator dry-run berhasil dibuat dan sample synthetic NWP daily lolos validasi.
