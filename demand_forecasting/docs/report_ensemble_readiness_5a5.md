# Tahap 5A-5 — Ringkasan Kesiapan Ensemble/Stacking sebagai Model ke-5

**Timestamp:** 2026-05-15 08:35 WIB
**Tahap Sumber:**
- 5A-1: Audit artifacts input Ensemble
- 5A-2F (1-5): Verdict kesiapan predictions dan alignment
- 5A-3A s.d. 5A-3F: Audit metrics dan kandidat base models
- 5A-4A s.d. 5A-4G: Desain kontrak artifacts Ensemble

---

## 1. Ringkasan Kesiapan Input Artifacts

### Predictions (4 model, 4 file)

| Model | File | Exists | Size (bytes) | Row Count | Date Range | NaN | Negatif Final Pred | Status |
|---|---|---|---|---|---|---|---|---|
| **Ridge** | `ridge_test_predictions.csv` | ✅ YES | 107,699 | 1,096 | 2022-01-01 — 2024-12-31 | ✅ None | ✅ None | ✅ **Siap** |
| **RandomForestRegressor** | `random_forest_test_predictions.csv` | ✅ YES | 118,703 | 1,096 | 2022-01-01 — 2024-12-31 | ✅ None | ✅ None | ✅ **Siap** |
| **XGBRegressor** | `xgboost_test_predictions.csv` | ✅ YES | 90,073 | 1,096 | 2022-01-01 — 2024-12-31 | ✅ None | ✅ None | ✅ **Siap** |
| **DLinear** | `dlinear_test_predictions.csv` | ✅ YES | 89,089 | 1,066 | 2022-01-31 — 2024-12-31 | ✅ None | ✅ None | ⚠️ **Siap dgn caveat** |

### Metrics (4 model, 4 JSON files)

| Model | File | Exists | Valid JSON | Keys | Status |
|---|---|---|---|---|---|
| **Ridge** | `ridge_metrics.json` | ✅ YES | ✅ | 37 | ✅ **Siap** |
| **RandomForestRegressor** | `random_forest_metrics.json` | ✅ YES | ✅ | 37 | ✅ **Siap** |
| **XGBRegressor** | `xgboost_metrics.json` | ✅ YES | ✅ | 37 | ✅ **Siap** |
| **DLinear** | `dlinear_metrics.json` | ✅ YES | ✅ | 17 | ⚠️ **Siap (struktur berbeda)** |

### Leaderboard

| File | Exists | Rows | Columns | Status |
|---|---|---|---|---|
| `supply_model_leaderboard.csv` | ✅ YES | 4 + header | 10 | ✅ **Siap** |

**Ringkasan:** 9 dari 9 artifacts (4 predictions CSV + 4 metrics JSON + 1 leaderboard CSV) tersedia dan valid.

---

## 2. Ringkasan Kesiapan Alignment Predictions

| Aspek | Ridge / RF / XGB | DLinear |
|---|---|---|
| **Row count** | 1,096 rows | 1,066 rows |
| **Date range** | 2022-01-01 s.d. 2024-12-31 | 2022-01-31 s.d. 2024-12-31 |
| **Selisih** | — | Kehilangan 30 hari pertama (window_size=30) |

### Common Aligned Dataset

| Item | Tanpa DLinear | Dengan DLinear |
|---|---|---|
| **Join method** | Inner join by `date` | Inner join by `date` |
| **Sort** | Sort by `date` ascending | Sort by `date` ascending |
| **Common rows** | **1,096 rows** | **1,066 rows** |
| **Date range** | 2022-01-01 — 2024-12-31 | 2022-01-31 — 2024-12-31 |

### Keputusan Alignment Ensemble v1

Karena **DLinear tidak masuk sebagai base model Ensemble v1** (comparator only), maka:

> ✅ **Ensemble CUKUP menggunakan 1,096 rows** dari Ridge + RF + XGB
> ✅ **Inner join by `date`** hanya untuk 3 model (semua punya 1,096 rows → hasilnya tetap 1,096 rows)
> ✅ **Sort by `date` ascending**
> ✅ **Tidak perlu mengorbankan 30 hari pertama** (2022-01-01 s.d. 2022-01-30 tetap dipakai)

---

## 3. Ringkasan Kandidat Base Models Ensemble v1

### Base Models PV (sama untuk PV dan WT)

| # | Model | PV RMSE | PV R² | PV sMAPE | PV Bias | WT RMSE | WT R² | WT sMAPE | WT Bias | Peran |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | **Ridge** | **0.0057** | **1.000** | 0.29% | **-0.001** | 0.500 | 0.993 | **52.55%** | 0.132 | ✅ Base model |
| 2 | **XGBRegressor** | 0.833 | 0.999 | **0.25%** | -0.010 | **0.286** | **0.998** | 157.45% | **0.003** | ✅ Base model |
| 3 | **RandomForestRegressor** | 1.903 | 0.997 | 0.59% | 0.033 | 0.741 | 0.984 | 162.92% | 0.100 | ✅ Base model (diversitas) |
| — | **DLinear** | 28.456 | 0.255 | 14.31% | -2.583 | 4.383 | 0.451 | 108.20% | 0.721 | ❌ **Comparator only** |

### Alasan Pemilihan

| Model | Alasan Masuk/Keluar |
|---|---|
| **Ridge** | ✅ **PASS** — PV RMSE 0.0057 (terbaik), PV R² 1.000, WT sMAPE terendah (52.55%). Tidak perlu replacement. |
| **XGBRegressor** | ✅ **PASS** — WT MAE 0.058 (terbaik), WT RMSE 0.286 (terbaik), WT Bias 0.003 (mendekati nol). Tidak perlu replacement. |
| **RandomForestRegressor** | ⚠️ **PARTIAL PASS** — Tetap dipakai untuk diversitas algoritma (bagging). Bobot rendah (~1-10%). Tidak perlu replacement karena RF unik sebagai satu-satunya tree-ensemble berbasis bagging. |
| **DLinear** | ❌ **FAIL** — PV R² 0.255 (sangat lemah), WT R² 0.451, 383 prediksi WT negatif. Tidak layak sebagai base model v1. Hanya sebagai comparator. |

### Rekomendasi Final: Tidak Ada Model yang Perlu Diganti

| Model | Status | Tindakan |
|---|---|---|
| Ridge | ✅ PASS | Tetap, bobot PV ~97% |
| XGBRegressor | ✅ PASS | Tetap, bobot WT ~60% |
| RandomForestRegressor | ⚠️ PARTIAL PASS | Tetap, bobot rendah untuk diversitas |
| DLinear | ❌ FAIL | Comparator only, tidak masuk bobot |

**Alternatif yang Dipertimbangkan (untuk post-v1):**

| Alternatif | Alasan Ditunda |
|---|---|
| GradientBoostingRegressor | Perlu training ulang, belum tentu lebih baik dari RF |
| SVR | Kompleksitas tinggi, tidak cocok CPU-only untuk 1.096 rows |
| ElasticNet | Linear juga (seperti Ridge), redundancy tinggi |
| LightGBM | GPU optimal, CPU-only belum optimal |
| CatBoost | Kategori fitur tidak dominan di dataset ini |

---

## 4. Ringkasan Alasan DLinear Tidak Masuk Base Model Ensemble v1

| Alasan | Detail |
|---|---|
| **Performa PV rendah** | R² 0.255 — hanya mampu menjelaskan 25.5% varians PV (Ridge 99.9%, XGB 99.9%) |
| **Performa WT lemah** | R² 0.451 — hanya 45.1% (XGB 99.8%), MAE 2.24 (XGB 0.058, 38.6× lebih besar) |
| **WT raw predictions banyak negatif** | 383 prediksi WT negatif dari 1.066 rows (35.9%). Meskipun sudah di-clip ke 0, jumlah negatif yang besar mengindikasikan model bias sistematis |
| **WT sMAPE perlu interpretasi hati-hati** | Data WT zero-inflated → sMAPE bisa menyesatkan |
| **Kehilangan 30 hari pertama** | DLinear hanya 1.066 rows vs 3 model lain 1.096 rows. Jika DLinear masuk base model, dataset menyusut 30 hari |
| **Tetap berguna sebagai comparator** | DLinear tetap dipertahankan di leaderboard sebagai deep learning baseline untuk referensi dan perbandingan di masa depan |

---

## 5. Ringkasan Desain Ensemble v1

| Item | Detail |
|---|---|
| **Nama model** | `EnsembleWeightedAverage` |
| **Metode** | `inverse_rmse_weighted_average` |
| **Target PV** | Dihitung terpisah dengan bobot inverse RMSE PV (Ridge ~97%, XGB ~2%, RF ~1%) |
| **Target WT** | Dihitung terpisah dengan bobot inverse RMSE WT (XGB ~60%, Ridge ~30%, RF ~10%) |
| **Total supply** | PV ensemble + WT ensemble |
| **Base models PV** | Ridge, RandomForestRegressor, XGBRegressor |
| **Base models WT** | Ridge, RandomForestRegressor, XGBRegressor |
| **DLinear** | Comparator only — tidak masuk perhitungan bobot |
| **Training berat** | ❌ Tidak ada — weighted average statis dari leaderboard metrics |
| **Cocok CPU-only** | ✅ Ya — hanya operasi numpy/pandas dasar |
| **Lebih aman dari stacking trainable** | ✅ Ya — tidak perlu cross-validation tambahan, tidak ada risk overfitting |

### Keuntungan Metode Weighted Average vs Stacking Trainable

| Aspek | Weighted Average | Stacking Trainable |
|---|---|---|
| **Kompleksitas** | Rendah (hitung inverse RMSE + dot product) | Tinggi (meta-model training + CV) |
| **Training time** | Detik | Menit-jam |
| **Overfitting risk** | Minimal | Moderate (tergantung meta-model) |
| **CPU-only friendly** | ✅ Sangat cocok | ⚠️ Bisa berat |
| **Interpretability** | Tinggi (bobot jelas) | Rendah (meta-model black box) |
| **Cocok untuk v1** | ✅ Ya | ❌ Tidak |

---

## 6. Ringkasan Kontrak Artifacts (Akan Dibuat saat Implementasi 5B)

| Artifact | Path | Fungsi |
|---|---|---|
| **Predictions CSV** | `supply_forecasting/artifacts/ensemble_test_predictions.csv` | 16 kolom: date, actuals, base model preds (3×2=6), ensemble preds (PV+WT), totals (5) |
| **Metrics JSON** | `supply_forecasting/artifacts/ensemble_metrics.json` | 15 metrics + 9 metadata + 2 weight objects |
| **Config PV** | `supply_forecasting/artifacts/model_artifacts/pv/ensemble_config.json` | Konfigurasi Ensemble untuk target PV |
| **Config WT** | `supply_forecasting/artifacts/model_artifacts/wt/ensemble_config.json` | Konfigurasi Ensemble untuk target WT |

---

## 7. Ringkasan Rencana Update setelah Ensemble Dibuat (Saat 5B)

| Area | Perubahan |
|---|---|
| **Leaderboard** | Tambah row `EnsembleWeightedAverage` sebagai model ke-5 (setelah Ridge, RF, XGB, DLinear) |
| **Manifest** | Tambah `EnsembleWeightedAverage` di `AVAILABLE_MODELS` + `MODEL_NAME_MAP` |
| **Manifest artifacts** | Tambah 4 entries: metrics + predictions + 2 configs |
| **Manifest kategori baru** | Tambah kategori `CONFIG_ARTIFACTS` |
| **Endpoint** | Regression test: leaderboard, manifest, baseline — **tidak diubah strukturnya** |
| **best_model_config.json** | ❌ **Tidak diubah** — Ridge tetap best model sampai evaluasi Ensemble selesai |

---

## 8. Risiko dan Mitigasi

| Risiko | Dampak | Mitigasi |
|---|---|---|
| **Alignment tanggal** | Row mismatch antar predictions file | ✅ Inner join by `date` + sort by `date` — sudah ditetapkan sebagai aturan wajib |
| **DLinear lemah** | Jika DLinear salah dimasukkan, Ensemble justru turun performa | ✅ DLinear comparator only — tidak masuk bobot. Tidak ada risiko kontaminasi |
| **RF partial pass** | Bobot RF rendah (~1% PV, ~10% WT) — hampir tidak berkontribusi | ✅ Bobot rendah tetapi tetap menyediakan diversitas algoritma. Jika di masa depan RF meningkat, bobot bisa disesuaikan |
| **CPU-only** | Metode kompleks (stacking, neural) tidak bisa dijalankan | ✅ Weighted average tanpa training berat. Inverse RMSE hanya butuh numpy |
| **Artifact mismatch** | Kolom predictions CSV tidak cocok dengan config JSON | ✅ Kontrak artifacts sudah didesain detail (16 kolom, 2 config). Validasi per file akan dilakukan saat implementasi |
| **Bobot statis dari leaderboard** | Jika base models di-retrain, bobot tidak otomatis update | ✅ Bobot dihitung sekali dari leaderboard saat implementasi. Refresh bobot membutuhkan re-run implementasi |
| **Ensemble bukan model trainable** | Tidak bisa adaptif terhadap perubahan data | ✅ Weighted average adalah pilihan yang aman untuk v1. Stacking trainable bisa dipertimbangkan untuk v2 |

---

## 9. Tabel Ringkasan Status

| Area | Status | Catatan |
|---|---|---|
| **Prediction artifacts** | ✅ **Siap** | 4 predictions CSV (Ridge, RF, XGB, DLinear) — semua > 0 bytes, valid |
| **Metrics artifacts** | ✅ **Siap** | 4 metrics JSON — valid, DLinear hanya 17 keys (sisanya 37) |
| **Alignment tanggal** | ✅ **Siap** | Inner join by date, sort ascending. Tanpa DLinear = 1,096 rows; dengan DLinear = 1,066 rows |
| **Base models PV** | ✅ **Siap** | Ridge + XGBRegressor + RandomForestRegressor — 3 model siap |
| **Base models WT** | ✅ **Siap** | Ridge + XGBRegressor + RandomForestRegressor — 3 model siap |
| **DLinear status** | ✅ **Comparator only** | FAIL sebagai base model — tidak masuk bobot Ensemble v1 |
| **Desain Ensemble** | ✅ **Siap** | `EnsembleWeightedAverage`, inverse RMSE weighted average |
| **Kontrak artifacts** | ✅ **Siap** | Predictions CSV (16 kolom) + Metrics JSON (26 field) + Configs (2 file) |
| **Risiko** | ⚠️ **Teridentifikasi** | 7 risiko + mitigasi tercatat. Tidak ada blocker |

---

## 10. Checklist Akhir

| Item | Status |
|---|---|
| 4 model dasar tersedia | ✅ Ya — Ridge, RF, XGB, DLinear |
| Predictions tersedia | ✅ Ya — 4 file CSV |
| Metrics tersedia | ✅ Ya — 4 file JSON |
| Alignment tanggal siap | ✅ Ya — inner join by date, sort ascending |
| Common aligned rows = 1.066 (dengan DLinear) / 1.096 (tanpa DLinear) | ✅ Ya |
| Base models Ensemble v1 ditentukan | ✅ Ya — Ridge, RF, XGB (PV dan WT) |
| DLinear ditetapkan sebagai comparator only | ✅ Ya — FAIL sebagai base model |
| Desain artifacts Ensemble siap | ✅ Ya — predictions (16 kolom), metrics (26 field), configs (2 file) |
| Tidak ada production file yang dibuat | ✅ Ya — hanya dokumen markdown |
| Tidak ada training/Ensemble dibuat pada tahap ini | ✅ Ya — semua masih desain dan audit |
| Tidak ada leaderboard/manifest/endpoint diubah | ✅ Ya — semua tetap |
| Tidak ada model baru ditambahkan sebelum Ensemble v1 | ✅ Ya — tidak ada LSTM/ExtraTrees/GRU baru |

---

## 11. Verdict

**PASS** ✅

| Kriteria | Status |
|---|---|
| ✅ Semua artifacts input (predictions + metrics + leaderboard) tersedia dan valid | ✅ |
| ✅ Alignment predictions (inner join + sort by date) siap digunakan | ✅ |
| ✅ Base models Ensemble v1 sudah ditentukan: Ridge + XGBRegressor + RandomForestRegressor | ✅ |
| ✅ DLinear ditetapkan sebagai comparator only — tidak masuk base model | ✅ |
| ✅ Alasan keputusan base models terdokumentasi (metrics, risks, diversity) | ✅ |
| ✅ Desain EnsembleWeightedAverage (nama, metode, bobot) siap | ✅ |
| ✅ Kontrak artifacts (predictions, metrics, configs) sudah didesain detail | ✅ |
| ✅ Semua risiko teridentifikasi dengan mitigasi tercatat | ✅ |
| ✅ Tidak ada replacement model yang diperlukan untuk v1 | ✅ |

### Rekomendasi

**AMAN LANJUT ke Tahap 5B — Implementasi EnsembleWeightedAverage v1 secara bertahap** ✅

Langkah implementasi yang direkomendasikan:
1. **5B-1**: Buat predictions Ensemble (gabungkan 3 base models dengan weighted average)
2. **5B-2**: Hitung metrics Ensemble (RMSE, MAE, R², sMAPE, Bias untuk PV, WT, Total)
3. **5B-3**: Buat config artifacts (JSON config PV + WT)
4. **5B-4**: Update leaderboard (tambah row EnsembleWeightedAverage)
5. **5B-5**: Update manifest (tambah AVAILABLE_MODELS + CONFIG_ARTIFACTS)
6. **5B-6**: Regression test (leaderboard, manifest, baseline endpoints)

---