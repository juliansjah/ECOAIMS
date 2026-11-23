# Report Tahap 6D-A — Transformer + NWP Readiness Audit

## 1. Tujuan

Tahap ini mengaudit kesiapan awal untuk pengembangan Transformer + NWP pada PV-WT Supply Forecasting.

Tahap ini belum melakukan training, belum membuat artifact prediction, belum membuat metrics, dan belum mengubah endpoint, leaderboard, manifest, atau Frontend.

## 2. Konteks

Tahap sebelumnya telah mengevaluasi model advanced temporal/sequential:

- TCN: evaluated but not promoted
- LSTM: promising candidate
- Bi-LSTM: best sequential/hybrid candidate
- CNN-LSTM: evaluated but not promoted
- EnsembleWeightedAverage: tetap production model

Transformer + NWP menjadi tahap berikutnya sesuai roadmap advanced AI modeling.

## 3. Dependency Check

Dependency dasar yang tersedia:

- `torch`: FOUND
- `numpy`: FOUND
- `pandas`: FOUND
- `sklearn`: FOUND

Dengan demikian, implementasi Transformer native PyTorch memungkinkan tanpa menambah dependency baru pada tahap awal.

## 4. Weather / NWP Artifact Check

Audit menemukan file manifest dan staging weather upload:

- `supply_forecasting/artifacts/baseline_training_manifest.json`
- `supply_forecasting/artifacts/supply_data_manifest.json`
- `supply_forecasting/artifacts/training_data_manifest.json`
- `supply_forecasting/loader_manifest.py`
- `supply_forecasting/staging/weather_uploads/daily/...`
- `supply_forecasting/staging/weather_uploads/raw/...`

Namun belum ditemukan artifact NWP forecast resmi untuk supply forecasting.

File pada `supply_forecasting/staging/weather_uploads/` adalah hasil upload/staging cuaca dan belum boleh diperlakukan otomatis sebagai NWP forecast masa depan.

## 5. Catatan Leakage

Transformer + NWP tidak boleh menggunakan weather actual masa depan sebagai input prediksi jika skenario deployment-nya adalah forecasting.

Input cuaca masa depan harus berasal dari salah satu sumber berikut:

- NWP forecast resmi
- forecast weather provider
- scenario forecast yang diberi label eksplisit
- synthetic forecast dengan batasan metodologis yang jelas

Jika model memakai weather actual dari periode test sebagai input masa depan, maka hasil evaluasi berisiko mengalami data leakage.

## 6. Kebutuhan Kontrak NWP

Sebelum training Transformer, perlu dibuat kontrak data NWP yang mendefinisikan:

- sumber NWP
- horizon forecast
- temporal resolution
- kolom wajib
- satuan
- timestamp/date convention
- aturan missing values
- larangan leakage
- mapping ke feature pipeline supply forecasting

## 7. Rekomendasi Desain Input Transformer

Input Transformer untuk tahap awal sebaiknya tidak langsung memakai NWP production.

Tahap aman berikutnya adalah membuat kontrak data NWP terlebih dahulu, lalu dry-run shape pipeline.

Desain awal yang direkomendasikan:

- historical lookback window: 30 hari
- input feature size: 35 existing supply features
- optional NWP future horizon: ditentukan setelah kontrak
- target: PV dan WT terpisah
- output: one-step daily prediction atau horizon prediction, diputuskan pada tahap desain

## 8. Batasan Tahap Ini

Tahap ini tidak melakukan:

- training Transformer
- pembuatan prediction artifact
- pembuatan metrics
- perubahan production model
- perubahan endpoint
- perubahan leaderboard
- perubahan manifest
- perubahan Frontend

## 9. Keputusan

Transformer + NWP belum siap untuk training langsung.

Tahap berikutnya harus berupa:

`6D-B — NWP Input Contract for Transformer Supply Forecasting`

## 10. Verdict

PASS — dependency dasar tersedia dan audit awal selesai.

HOLD — training Transformer ditunda sampai kontrak NWP dibuat dan risiko data leakage dikendalikan.
