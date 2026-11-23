# Report Tahap 6C-E — CNN-LSTM Final Closure and Decision Gate

## 1. Tujuan

Dokumen ini menutup Tahap 6C sebagai evaluasi CNN-LSTM untuk PV-WT Supply Forecasting.

Tahap ini tidak melakukan promosi model ke production, leaderboard, endpoint comparison, manifest, atau Frontend.

## 2. Commit Terkait

Commit utama Tahap 6C:

- `e5e8ead — Add CNN-LSTM candidate audit and design report`
- `0c1070e — Add CNN-LSTM shape dry-run pipeline`
- `fb600eb — Add CNN-LSTM candidate training script and report`
- `4083775 — Add CNN-LSTM comparison closure report`

## 3. Ringkasan Evaluasi

CNN-LSTM berhasil:

- diaudit dan didesain
- divalidasi shape pipeline-nya
- dilatih secara controlled
- menghasilkan prediction CSV temporary
- menghasilkan metrics JSON temporary
- dibandingkan dengan LSTM dan Bi-LSTM

Namun CNN-LSTM tidak dipromosikan karena tidak mengungguli Bi-LSTM.

## 4. Status Model Final Setelah Tahap 6C

Status model setelah Tahap 6C:

- `EnsembleWeightedAverage`: production model
- `Ridge`: active comparison/base model
- `RandomForestRegressor`: active comparison/base model
- `XGBRegressor`: active comparison/base model
- `DLinear`: Archived/Removed comparison
- `TCN`: evaluated but not promoted
- `LSTM`: promising sequential candidate
- `Bi-LSTM`: best sequential/hybrid experimental candidate sejauh ini
- `CNN-LSTM`: evaluated hybrid candidate, not promoted

## 5. Best Candidate Saat Ini

Kandidat advanced temporal/sequential terbaik saat ini adalah:

`Bi-LSTM`

Alasannya:

- mengungguli LSTM
- mengungguli TCN
- mengungguli DLinear
- mengungguli CNN-LSTM
- valid pada PV, WT, dan Total berdasarkan RMSE dan R²

## 6. Keputusan Decision Gate

Keputusan Tahap 6C-E:

1. CNN-LSTM tidak dipromosikan.
2. Bi-LSTM tetap menjadi best sequential/hybrid experimental candidate.
3. Production model tetap `EnsembleWeightedAverage`.
4. Endpoint, leaderboard, manifest, dan Frontend tidak diubah.
5. Artifact resmi Bi-LSTM belum dibuat pada tahap ini.
6. Semua output advanced model masih berada pada temporary candidate workflow.

## 7. Jalur Lanjutan yang Aman

Ada dua jalur aman setelah Tahap 6C:

### Jalur A — Bi-LSTM Candidate Artifact Promotion

Membuat artifact resmi Bi-LSTM candidate:

- `supply_forecasting/artifacts/bilstm_test_predictions.csv`
- `supply_forecasting/artifacts/bilstm_metrics.json`

Catatan: ini bukan mengganti production model, hanya menambahkan candidate comparison artifact.

### Jalur B — Transformer + NWP Readiness

Lanjut ke Tahap 6D:

`Transformer + NWP readiness`

Catatan: tahap ini harus dimulai dari kontrak data NWP, karena Transformer + NWP membutuhkan prediksi cuaca masa depan, bukan hanya weather actual historical.

## 8. Rekomendasi Utama

Rekomendasi utama adalah melakukan Jalur A terlebih dahulu: membuat artifact resmi Bi-LSTM candidate sebagai best sequential/hybrid comparison, tanpa mengubah production model.

Setelah artifact Bi-LSTM candidate tervalidasi, lanjut ke Jalur B: Transformer + NWP readiness.

## 9. Verdict

PASS — Tahap 6C selesai.

CNN-LSTM evaluated but not promoted. Bi-LSTM tetap best sequential/hybrid experimental candidate sejauh ini.
