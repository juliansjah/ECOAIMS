# Report Tahap 6C-D — CNN-LSTM Comparison Closure

## 1. Tujuan

Laporan ini menutup evaluasi CNN-LSTM sebagai hybrid sequential model candidate untuk PV-WT Supply Forecasting.

Tahap ini tidak melakukan promosi model ke production, leaderboard, endpoint comparison, manifest, atau Frontend.

## 2. Model yang Dibandingkan

Model yang dibandingkan dalam closure ini:

- LSTM
- Bi-LSTM
- CNN-LSTM
- TCN
- DLinear

Production model tetap:

- `EnsembleWeightedAverage`

## 3. CNN-LSTM

CNN-LSTM native PyTorch berhasil dibuat, divalidasi shape pipeline-nya, dan dilatih secara controlled.

Konfigurasi CNN-LSTM:

- Conv1d input: `(batch, 35, 30)`
- Conv1d output channels: 32
- kernel size: 3
- LSTM input: `(batch, 30, 32)`
- LSTM hidden size: 32
- regression head: `Linear(32, 1)`
- PV dan WT dilatih terpisah

## 4. Hasil CNN-LSTM

Hasil controlled training CNN-LSTM:

| Target | RMSE | R² |
|---|---:|---:|
| PV | 27.2602 | 0.3165 |
| WT | 4.1782 | 0.5014 |
| Total | 27.1143 | 0.2902 |

CNN-LSTM menghasilkan prediction temporary yang valid:

- 1.066 baris
- tanggal 2022-01-31 s.d. 2024-12-31
- null: 0
- duplicate dates: 0

## 5. Perbandingan dengan Bi-LSTM

Hasil Bi-LSTM controlled training:

| Target | RMSE | R² |
|---|---:|---:|
| PV | 27.0258 | 0.3282 |
| WT | 4.0386 | 0.5342 |
| Total | 26.9164 | 0.3005 |

Bi-LSTM mengungguli CNN-LSTM pada semua target berdasarkan RMSE dan R².

## 6. Perbandingan Model Sequential/Hybrid

| Model | PV RMSE | PV R² | WT RMSE | WT R² | Total RMSE | Total R² | Status |
|---|---:|---:|---:|---:|---:|---:|---|
| DLinear | ≈ 28.46 | ≈ 0.255 | ≈ 4.38 | ≈ 0.451 | — | — | Archived |
| TCN | 28.0683 | 0.2754 | 4.4119 | 0.4441 | 28.1054 | 0.2373 | Evaluated, not promoted |
| LSTM | 27.2677 | 0.3162 | 4.1936 | 0.4978 | 27.1948 | 0.2860 | Promising |
| CNN-LSTM | 27.2602 | 0.3165 | 4.1782 | 0.5014 | 27.1143 | 0.2902 | Evaluated, not promoted |
| Bi-LSTM | 27.0258 | 0.3282 | 4.0386 | 0.5342 | 26.9164 | 0.3005 | Best sequential/hybrid candidate |

## 7. Interpretasi

CNN-LSTM berhasil secara teknis dan sedikit lebih baik dari LSTM pada WT dan Total, tetapi tidak mengungguli Bi-LSTM.

Dengan konfigurasi saat ini, komponen Conv1d belum memberi peningkatan yang cukup dibanding Bi-LSTM. Bi-LSTM tetap menjadi kandidat sequential/hybrid terbaik sejauh ini.

## 8. Keputusan Status

Keputusan status setelah Tahap 6C:

- `Bi-LSTM`: best sequential/hybrid experimental candidate
- `CNN-LSTM`: evaluated hybrid candidate, not promoted
- `LSTM`: promising sequential candidate
- `TCN`: evaluated but not promoted
- `DLinear`: Archived/Removed comparison
- `EnsembleWeightedAverage`: tetap production model

Tidak ada perubahan production model.

## 9. Alasan CNN-LSTM Tidak Dipromosikan

CNN-LSTM tidak dipromosikan karena:

1. Tidak mengungguli Bi-LSTM pada PV, WT, atau Total.
2. Output masih berada di `output/tmp/cnn_lstm_candidate/`.
3. Artifact resmi belum dibuat di `supply_forecasting/artifacts/`.
4. Belum ada validasi runtime endpoint/leaderboard/manifest.
5. Production model `EnsembleWeightedAverage` tetap lebih stabil.

## 10. Rekomendasi Lanjutan

Ada dua jalur aman setelah Tahap 6C:

1. Menutup Tahap 6C dan lanjut ke Transformer + NWP readiness.
2. Membuat artifact resmi Bi-LSTM candidate sebagai best sequential/hybrid candidate untuk comparison tambahan, tanpa mengganti production model.

Rekomendasi utama adalah menutup Tahap 6C terlebih dahulu, lalu memutuskan apakah ingin promosi terbatas Bi-LSTM sebagai archived/candidate comparison sebelum masuk Transformer + NWP.

## 11. Verdict

PASS secara teknis — CNN-LSTM berhasil diaudit, divalidasi, dilatih, dan dievaluasi.

HOLD secara metodologis — CNN-LSTM tidak dipromosikan karena belum mengungguli Bi-LSTM.
