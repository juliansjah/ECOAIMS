# Report Tahap 5E-3 — Ekspos EnsembleWeightedAverage ke Leaderboard dan Manifest API

## 1. Tujuan

Tahap ini bertujuan memastikan model production `EnsembleWeightedAverage` terekspos melalui supply leaderboard dan supply manifest agar dapat digunakan oleh frontend.

## 2. Latar Belakang

Tahap 5E-2 menemukan bahwa artifact production ensemble valid dan konsisten, tetapi `EnsembleWeightedAverage` belum muncul di endpoint leaderboard maupun manifest. Oleh karena itu, Tahap 5E-3 dilakukan untuk menutup gap integrasi API tersebut.

## 3. Source of Truth

Source-of-truth yang digunakan:
- `supply_forecasting/artifacts/ensemble_metrics.json`
- `supply_forecasting/artifacts/ensemble_test_predictions.csv`
- `supply_forecasting/artifacts/model_artifacts/pv/ensemble_config.json`
- `supply_forecasting/artifacts/model_artifacts/wt/ensemble_config.json`

## 4. Perubahan

File yang diubah:
- `supply_forecasting/loader_leaderboard.py`
- `supply_forecasting/loader_manifest.py`

## 5. Hasil Leaderboard

`EnsembleWeightedAverage` sudah muncul di output leaderboard.

DLinear tidak dihapus dari sumber lama, tetapi diberi status `removed`, sehingga tidak dianggap sebagai production active model.

## 6. Hasil Manifest

Manifest sudah mencantumkan:
- `ensemble_metrics.json`
- `ensemble_test_predictions.csv`
- `model_artifacts/pv/ensemble_config.json`
- `model_artifacts/wt/ensemble_config.json`

Field `ensemble_artifacts_available` sudah tersedia dan bernilai true jika seluruh artifact ensemble tersedia.

## 7. Hasil Direct Check

Hasil direct check:
- `Contains EnsembleWeightedAverage: True`
- `Contains ensemble_metrics.json: True`
- `Contains ensemble_test_predictions.csv: True`
- `Contains ensemble_config.json: True`
- `Contains ensemble_artifacts_available: True`
- `Contains DLinear removed: True`

Kategori artifact manifest:
- leaderboard: 1
- metrics: 4
- predictions: 5
- scalers: 4
- models: 8
- ensemble: 4

## 8. Validasi

`py_compile` dijalankan untuk:
- `supply_forecasting/loader_leaderboard.py`
- `supply_forecasting/loader_manifest.py`
- `api/routes/supply_leaderboard.py`
- `api/routes/supply_manifest.py`

Tidak ada artifact production yang diubah.

## 9. Verdict

PASS — `EnsembleWeightedAverage` sudah terekspos di leaderboard dan manifest tanpa mengubah artifact production. Tahap ini siap dilanjutkan ke sinkronisasi Frontend leaderboard/metrics.
