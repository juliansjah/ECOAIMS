# Tahap 5A-4G — Status Model: PASS, PARTIAL PASS, FAIL & Rekomendasi

**Timestamp:** 2026-05-15 08:21 WIB
**Sumber:**
- `docs/report_metrics_base_models_5a3f.md` — Ringkasan metrics 4 model
- `docs/report_audit_metrics_ridge_5a3b.md` — Audit Ridge
- `docs/report_audit_metrics_random_forest_5a3c.md` — Audit RF
- `docs/report_audit_metrics_xgboost_5a3d.md` — Audit XGB
- `docs/report_audit_metrics_dlinear_5a3e.md` — Audit DLinear
- `supply_forecasting/artifacts/supply_model_leaderboard.csv` — Leaderboard aktual

---

## 1. Status Model — PASS / PARTIAL PASS / FAIL

### 1.1. Tabel Status

| # | Model | Status | Kriteria Penilaian | Skor Rata-rata |
|---|---|---|---|---|
| 1 | **Ridge** | ✅ **PASS** | PV RMSE 0.0057 (1st), PV R² 1.000 (1st), WT sMAPE 52.55% (1st) | Sangat Baik |
| 2 | **XGBRegressor** | ✅ **PASS** | WT RMSE 0.286 (1st), WT R² 0.998 (1st), PV sMAPE 0.25% (1st), WT Bias 0.003 (1st) | Sangat Baik |
| 3 | **RandomForestRegressor** | ⚠️ **PARTIAL PASS** | PV RMSE 333× Ridge, WT sMAPE 162.92%, namun memberikan diversitas algoritma (tree-ensemble) | Cukup |
| 4 | **DLinear** | ❌ **FAIL** | PV R² 0.255, WT R² 0.451, 383 prediksi WT negatif, PV RMSE 4955× Ridge | Sangat Buruk |

### 1.2. Detail Scoring per Model

| Model | PV RMSE Score | PV R² Score | PV sMAPE Score | PV Bias Score | WT RMSE Score | WT R² Score | WT Bias Score | Rata-rata |
|---|---|---|---|---|---|---|---|---|
| Ridge | 🥇 1st | 🥇 1st | 🥈 2nd | 🥇 1st | 🥈 2nd | 🥈 2nd | 🥉 3rd | **1.7** |
| XGBRegressor | 🥈 2nd | 🥈 2nd | 🥇 1st | 🥈 2nd | 🥇 1st | 🥇 1st | 🥇 1st | **1.4** |
| RFRegressor | 🥉 3rd | 🥉 3rd | 🥉 3rd | 🥉 3rd | 🥉 3rd | 🥉 3rd | 🥈 2nd | **2.9** |
| DLinear | 4th | 4th | 4th | 4th | 4th | 4th | 4th | **4.0** |

---

## 2. Analisis Mendetail per Model

### 2.1. Ridge — ✅ PASS

| Metrik | Nilai | Ranking | Verdict |
|---|---|---|---|
| PV RMSE | **0.005746** | 🥇 1st dari 4 | Sangat superior — 145× lebih kecil dari XGB |
| PV R² | **1.000000** | 🥇 1st dari 4 | Hampir sempurna |
| PV sMAPE | **0.29%** | 🥈 2nd dari 4 | Sangat rendah |
| PV Bias | **-0.001335** | 🥇 1st dari 4 | Mendekati nol |
| WT RMSE | **0.499709** | 🥈 2nd dari 4 | Baik, 1.7× XGB |
| WT R² | **0.992730** | 🥈 2nd dari 4 | Sangat baik |
| WT sMAPE | **52.55%** | 🥇 1st dari 4 | Terendah (data zero-inflated) |
| WT Bias | **0.132177** | 🥉 3rd dari 4 | Bias moderat |

**Kesimpulan:** Ridge adalah model **terkuat untuk PV** dan **cukup kuat untuk WT**. 
- Bobot PV: ~97% (ensembel)
- Bobot WT: ~30% (ensembel)
- **Rekomendasi: TETAP sebagai base model.**

### 2.2. XGBRegressor — ✅ PASS

| Metrik | Nilai | Ranking | Verdict |
|---|---|---|---|
| PV RMSE | **0.833178** | 🥈 2nd dari 4 | Baik |
| PV R² | **0.999358** | 🥈 2nd dari 4 | Sangat baik |
| PV sMAPE | **0.25%** | 🥇 1st dari 4 | Terbaik dari semua model |
| PV Bias | **-0.009762** | 🥈 2nd dari 4 | Mendekati nol |
| WT RMSE | **0.286289** | 🥇 1st dari 4 | Terbaik — 1.7× lebih baik dari Ridge |
| WT R² | **0.997614** | 🥇 1st dari 4 | Terbaik |
| WT MAE | **0.0582** | 🥇 1st dari 4 | Terbaik — 4.7× lebih baik dari Ridge |
| WT Bias | **0.002510** | 🥇 1st dari 4 | Mendekati nol — 53× lebih baik dari Ridge |

**Kesimpulan:** XGB adalah model **terkuat untuk WT** dan **sangat baik untuk PV**.
- Bobot PV: ~2% (ensembel, karena Ridge dominan)
- Bobot WT: ~60% (ensembel)
- **Rekomendasi: TETAP sebagai base model.**

### 2.3. RandomForestRegressor — ⚠️ PARTIAL PASS

| Metrik | Nilai | Ranking | Verdict |
|---|---|---|---|
| PV RMSE | **1.902798** | 🥉 3rd dari 4 | 333× Ridge, batas wajar |
| PV R² | **0.996649** | 🥉 3rd dari 4 | Masih sangat baik |
| PV sMAPE | **0.59%** | 🥉 3rd dari 4 | Masih rendah |
| PV Bias | **0.033290** | 🥉 3rd dari 4 | Overestimasi ringan |
| WT RMSE | **0.741338** | 🥉 3rd dari 4 | 2.6× XGB, moderat |
| WT R² | **0.984000** | 🥉 3rd dari 4 | Masih baik |
| WT MAE | **0.2573** | 🥈 2nd dari 4 | Lebih baik dari Ridge! |
| WT sMAPE | **162.92%** | 🥉 3rd dari 4 | Sangat tinggi (zero-inflated) |
| WT Bias | **0.100436** | 🥈 2nd dari 4 | Lebih baik dari Ridge |

**Kesimpulan:** RF memiliki kelemahan pada PV RMSE (333× Ridge) dan WT sMAPE (162.92%), namun memberikan **diversitas algoritma yang berharga**:
- Ridge = Linear (regularized)
- XGB = Gradient boosting (tree-based)
- RF = Bagging ensemble (tree-based)
- **Tiga algoritma berbeda** → Ensemble lebih robust

**Alasan tetap dipertahankan:**
1. ✅ MAE WT lebih baik dari Ridge (0.257 vs 0.272)
2. ✅ Bias WT lebih baik dari Ridge (0.100 vs 0.132)
3. ✅ Diversitas algoritma penting untuk Ensemble
4. ✅ Bobot rendah (PV ~1%, WT ~10%) — tidak dominan

**Rekomendasi: TETAP sebagai base model untuk diversitas.**

### 2.4. DLinear — ❌ FAIL

| Metrik | Nilai | Ranking | Verdict |
|---|---|---|---|
| PV RMSE | **28.455549** | 4th dari 4 | 4955× Ridge — sangat buruk |
| PV R² | **0.255286** | 4th dari 4 | Hampir tidak ada korelasi |
| PV sMAPE | **14.31%** | 4th dari 4 | Error 14% vs Ridge 0.29% |
| PV Bias | **-2.583475** | 4th dari 4 | Underestimasi sistematis besar |
| WT RMSE | **4.383355** | 4th dari 4 | 15.3× XGB — sangat buruk |
| WT R² | **0.451281** | 4th dari 4 | Hampir tidak ada korelasi |
| WT Bias | **0.721429** | 4th dari 4 | Bias besar |
| WT Raw Predictions | **383 negatif** | ❌ | Tidak valid secara fisik |

**Kesimpulan:** DLinear **tidak layak** sebagai base model Ensemble.
- **Rekomendasi: TIDAK MASUK base model.** 
- **Tetap sebagai comparator** di leaderboard/report untuk referensi deep learning.

---

## 3. Analisis Alternatif — Apakah Ada Model Pengganti?

### 3.1. Opsi Pengganti untuk RandomForestRegressor (PARTIAL PASS)

Secara teori, RF bisa diganti dengan model berikut:

| Model | Kelebihan vs RF | Kekurangan | Status Training |
|---|---|---|---|
| **GradientBoostingRegressor** | Mungkin RMSE lebih baik | Sama keluarga dengan XGB (boosting) | ❌ Belum di-training |
| **SVR (RBF kernel)** | Algoritma berbeda (kernel) | Lambat, scaling sensitif | ❌ Belum di-training |
| **ElasticNet** | Linear + L1/L2 | Sama keluarga dengan Ridge | ❌ Belum di-training |
| **HuberRegressor** | Robust outlier | Sama keluarga dengan Ridge | ❌ Belum di-training |
| **KNeighborsRegressor** | Instance-based, diversitas tinggi | Sensitif noise, prediksi diskrit | ❌ Belum di-training |
| **LightGBM** | Lebih cepat dari XGB | Overfit mudah pada 1K rows | ❌ Belum di-training |
| **CatBoost** | Robust ke kategorikal | Berat, categorical features tidak ada | ❌ Belum di-training |

### 3.2. Risiko Mengganti RF

| Risiko | Dampak |
|---|---|
| **Harus training dari awal** | Waktu + resource tambahan |
| **Belum ada artifacts predictions** | Tidak bisa langsung ensemble |
| **Tidak ada jaminan performa lebih baik** | RF R² 0.997 PV, 0.984 WT — sudah sangat baik |
| **Kehilangan diversitas bagging** | RF adalah satu-satunya bagging ensemble |
| **Kompleksitas bertambah** | Pipeline training + artifacts baru |

### 3.3. Rekomendasi Final untuk RF

**Keputusan: TETAPKAN RandomForestRegressor sebagai base model.**

Alasan:
1. ✅ **MAE WT lebih baik dari Ridge** — RF unggul di aspek tertentu
2. ✅ **Diversitas algoritma** — 3 algoritma berbeda lebih baik dari 2
3. ✅ **Bobot rendah** — RF hanya mendapat bobot ~1% PV, ~10% WT
4. ❌ **Tidak ada kandidat pengganti yang sudah siap** — semua alternatif perlu training ulang
5. ❌ **Resiko > Benefit** — mengganti RF dengan model lain tidak menjamin peningkatan

---

## 4. Opsi Jika Ingin Ekspansi (Setelah Ensemble Implemented)

Jika di masa depan ingin menambah base models:

| Tahap | Model Baru | Alasan | Syarat |
|---|---|---|---|
| **5B (post-Ensemble v1)** | **GradientBoostingRegressor** | Boosting sklearn-native, diversitas dari XGB | Training + artifacts + predictions |
| **5C (post-Ensemble v1)** | **ElasticNet** | L1 regularization, diversitas dari Ridge | Training + artifacts + predictions |
| **5D (post-Ensemble v1)** | **LightGBM** | Lebih cepat, performa kompetitif | Training + artifacts + predictions |

---

## 5. Ringkasan Akhir

### 5.1. Status Model untuk Base Model Ensemble

| Model | Status | Peran dalam Ensemble | Bobot PV (estimasi) | Bobot WT (estimasi) |
|---|---|---|---|---|
| Ridge | ✅ **PASS** | Model linear kuat untuk PV | ~97% | ~30% |
| XGBRegressor | ✅ **PASS** | Model boosting kuat untuk WT | ~2% | ~60% |
| RandomForestRegressor | ⚠️ **PARTIAL PASS** (tetap) | Diversitas bagging ensemble | ~1% | ~10% |
| DLinear | ❌ **FAIL** | Comparator (tidak masuk base) | 0% | 0% |

### 5.2. Rekomendasi Pengganti

| Model Asli | Status | Diganti? | Pengganti | Alasan Tidak Diganti |
|---|---|---|---|---|
| Ridge | ✅ PASS | ❌ Tidak | — | Terbaik PV, tidak ada yang lebih baik |
| XGBRegressor | ✅ PASS | ❌ Tidak | — | Terbaik WT, tidak ada yang lebih baik |
| RFRegressor | ⚠️ PARTIAL PASS | ❌ Tidak | Tidak ada alternatif siap | Diversitas > perfoma marginal |
| DLinear | ❌ FAIL | ✅ Konfirmasi | Tidak diganti (comparator) | Tidak ada model deep learning lain |

### 5.3. Verdict Akhir

| Item | Status |
|---|---|
| **PASS model count** | **2** — Ridge, XGBRegressor |
| **PARTIAL PASS model count** | **1** — RandomForestRegressor (tetap dipertahankan) |
| **FAIL model count** | **1** — DLinear (comparator saja) |
| **Ada model pengganti untuk PARTIAL PASS?** | ❌ Tidak — RF tetap dipertahankan untuk diversitas |
| **Ada model pengganti untuk FAIL?** | ❌ Tidak perlu — DLinear tetap sebagai comparator |
| **Konfigurasi Ensemble siap** | ✅ Ridge + XGB + RF sebagai base models |

**Keputusan Final:**
1. **Ridge** — ✅ PASS → Tetap sebagai base model utama untuk PV
2. **XGBRegressor** — ✅ PASS → Tetap sebagai base model utama untuk WT
3. **RandomForestRegressor** — ⚠️ PARTIAL PASS → **TETAP dipertahankan** untuk diversitas algoritma
4. **DLinear** — ❌ FAIL → Tetap sebagai comparator, tidak masuk base model
5. **Tidak ada model pengganti** yang perlu ditambahkan saat ini
6. **Ekspansi masa depan** (post-Ensemble v1) bisa mempertimbangkan GradientBoosting, ElasticNet, LightGBM

**Verdict: PASS** ✅ — Konfigurasi 3 base models (Ridge + XGB + RF) optimal untuk EnsembleWeightedAverage. Aman lanjut ke implementasi.