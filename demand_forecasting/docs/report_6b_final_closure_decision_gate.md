# Report Tahap 6B-F — Final Closure and Decision Gate

## 1. Tujuan

Dokumen ini menutup Tahap 6B sebagai evaluasi LSTM dan Bi-LSTM untuk PV-WT Supply Forecasting.

Tahap ini tidak melakukan promosi model ke production, leaderboard, endpoint comparison, manifest, atau Frontend.

## 2. Commit Terkait

Commit utama Tahap 6B:

- `bbc4113 — Add LSTM BiLSTM candidate audit report`
- `bc5fce9 — Add LSTM BiLSTM sequence dry-run pipeline`
- `27addf1 — Add LSTM candidate training script and report`
- `a841251 — Add BiLSTM candidate training script and report`
- `ced9c78 — Add sequential model comparison closure report`

## 3. Ringkasan Evaluasi

Model sequential yang sudah dievaluasi:

- DLinear
- TCN
- LSTM
- Bi-LSTM

Hasil terbaik sequential sejauh ini adalah Bi-LSTM.

## 4. Status Model Final Tahap 6B

Status model setelah Tahap 6B:

- `EnsembleWeightedAverage`: production model
- `Ridge`: active comparison/base model
- `RandomForestRegressor`: active comparison/base model
- `XGBRegressor`: active comparison/base model
- `DLinear`: Archived/Removed comparison
- `TCN`: evaluated but not promoted
- `LSTM`: promising sequential candidate
- `Bi-LSTM`: best sequential experimental candidate so far

## 5. Keputusan Decision Gate

Keputusan Tahap 6B-F:

1. Bi-LSTM tidak langsung dipromosikan ke production.
2. LSTM tidak langsung dipromosikan ke production.
3. Endpoint, leaderboard, manifest, dan Frontend tidak diubah.
4. Artifact resmi Bi-LSTM belum dibuat di `supply_forecasting/artifacts/`.
5. Semua output LSTM/Bi-LSTM masih dianggap temporary candidate output.

## 6. Alasan Tidak Langsung Promosi

Bi-LSTM belum langsung dipromosikan karena:

- output masih berada di `output/tmp/bilstm_candidate/`
- belum ada artifact resmi `bilstm_test_predictions.csv`
- belum ada artifact resmi `bilstm_metrics.json`
- belum ada integrasi runtime ke endpoint comparison
- production model `EnsembleWeightedAverage` masih jauh lebih stabil

## 7. Rekomendasi Lanjutan

Ada dua jalur aman setelah Tahap 6B:

### Jalur A — Lanjut Roadmap Model

Melanjutkan ke Tahap 6C:

`CNN-LSTM untuk PV-WT Supply Forecasting`

Jalur ini direkomendasikan jika tujuan utama adalah menyelesaikan roadmap model advanced sebelum memilih kandidat promosi.

### Jalur B — Promosi Terbatas Bi-LSTM Candidate

Membuat artifact resmi Bi-LSTM candidate:

- `supply_forecasting/artifacts/bilstm_test_predictions.csv`
- `supply_forecasting/artifacts/bilstm_metrics.json`

Namun jalur ini harus dilakukan sebagai tahap terpisah dan tidak otomatis mengganti production model.

## 8. Rekomendasi Utama

Rekomendasi utama adalah lanjut ke Tahap 6C-A untuk audit/desain CNN-LSTM terlebih dahulu.

Alasannya, roadmap advanced AI sudah menetapkan CNN-LSTM sebagai model berikutnya setelah LSTM/Bi-LSTM. Promosi Bi-LSTM sebaiknya menunggu setelah CNN-LSTM dievaluasi agar pemilihan kandidat sequential/hybrid lebih kuat secara metodologis.

## 9. Verdict

PASS — Tahap 6B selesai.

Bi-LSTM ditetapkan sebagai best sequential experimental candidate sejauh ini, tetapi belum dipromosikan ke production, endpoint, manifest, leaderboard, atau Frontend.
