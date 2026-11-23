# Report Tahap 6A — TCN Candidate Audit

## 1. Tujuan

Tahap ini mengaudit kesiapan Temporal Convolutional Network (TCN) sebagai advanced temporal model candidate untuk Supply Forecasting.

DLinear tidak dihapus. DLinear tetap dipertahankan sebagai archived/removed comparison karena performanya tidak memenuhi standar production pada evaluasi sebelumnya.

## 2. Latar Belakang

Model production saat ini adalah `EnsembleWeightedAverage`. Model comparison yang sudah tersedia meliputi Ridge, RandomForestRegressor, XGBRegressor, DLinear Archived, dan EnsembleWeightedAverage Production.

TCN dipilih sebagai kandidat advanced temporal model karena lebih sesuai untuk time-series dibanding model linear sequence sederhana, tetapi relatif lebih ringan daripada Transformer/TFT.

## 3. Hasil Audit File TCN

Audit menemukan beberapa aset TCN:

- `scripts/test_tcn.py`
- `test_tcn_fallback.py`
- `TCN_FALLBACK_IMPLEMENTATION.md`
- `models/tcn_checkpoint.pt`
- `models/tcn_checkpoint.pt.ckpt`
- integrasi fallback pada `forecasting/ensemble/ensemble_engine.py`

Namun aset tersebut belum cukup untuk memasukkan TCN ke leaderboard production/comparison.

## 4. Dependency Status

Dependency tersedia:

- `torch`
- `numpy`
- `pandas`
- `sklearn`

Dependency belum tersedia:

- `darts`
- `pytorch_lightning`

Karena checkpoint TCN lama tampaknya terkait Darts/PyTorch Lightning, checkpoint tersebut tidak langsung digunakan pada tahap ini.

## 5. Artifact TCN yang Belum Ada

Artifact penting yang belum tersedia:

- `supply_forecasting/artifacts/tcn_test_predictions.csv`
- `supply_forecasting/artifacts/tcn_metrics.json`

Tanpa dua artifact tersebut, TCN belum dapat diplot, belum dapat dihitung performanya, dan belum dapat dibandingkan secara adil terhadap Ridge, RandomForestRegressor, XGBRegressor, DLinear, dan EnsembleWeightedAverage.

## 6. Keputusan Status Model

Status model setelah audit:

- `EnsembleWeightedAverage`: production
- `Ridge`: comparison/base model
- `RandomForestRegressor`: comparison/base model
- `XGBRegressor`: comparison/base model
- `DLinear`: archived/removed comparison
- `TCN`: experimental candidate

TCN belum masuk production dan belum masuk endpoint comparison sampai artifact prediksi dan metrics tervalidasi.

## 7. Kontrak Artifact TCN

Agar TCN dapat dibandingkan dengan model lain, artifact minimal yang wajib dibuat adalah:

### 7.1 Predictions CSV

Path:

`supply_forecasting/artifacts/tcn_test_predictions.csv`

Kolom minimal:

- `date`
- `pv_actual`
- `pv_tcn_pred`
- `wt_actual`
- `wt_tcn_pred`
- `total_actual`
- `total_tcn_pred`

Jika memungkinkan, tanggal test sebaiknya disejajarkan dengan artifact production comparison, yaitu 2022-01-01 sampai 2024-12-31. Jika TCN memakai window 30 hari dan mulai valid pada 2022-01-31, caveat tanggal harus dicatat seperti DLinear.

### 7.2 Metrics JSON

Path:

`supply_forecasting/artifacts/tcn_metrics.json`

Metrik minimal:

- `pv_test_rmse`
- `pv_test_r2`
- `pv_test_bias`
- `pv_test_smape`
- `wt_test_rmse`
- `wt_test_r2`
- `wt_test_bias`
- `wt_test_smape`
- `total_test_rmse`
- `total_test_r2`
- `total_test_bias`
- `total_test_smape`

## 8. Rekomendasi Implementasi

Tidak disarankan langsung menginstal `darts` dan `pytorch_lightning` di environment utama karena dapat membuat environment berat dan berisiko mengganggu Backend yang sudah stabil.

Rekomendasi implementasi paling aman:

1. Gunakan native PyTorch TCN ringan karena `torch` sudah tersedia.
2. Gunakan data dan split yang sama dengan pipeline supply forecasting existing.
3. Generate prediction CSV dan metrics JSON terlebih dahulu.
4. Validasi artifact TCN secara read-only.
5. Baru setelah validasi PASS, update endpoint comparison dan UI chart.

## 9. Batasan

Tahap ini belum melakukan training TCN, belum membuat prediction CSV, belum membuat metrics JSON, dan belum mengubah endpoint/API/Frontend.

## 10. Verdict

PASS — Audit TCN selesai. TCN layak dilanjutkan sebagai experimental advanced temporal candidate, tetapi belum siap dibandingkan langsung sampai prediction CSV dan metrics JSON dibuat serta divalidasi.
