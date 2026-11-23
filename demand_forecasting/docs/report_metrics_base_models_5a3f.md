# Tahap 5A-3F — Ringkasan Semua Metrics dan Kandidat Base Model Ensemble

**Timestamp:** 2026-05-15 08:12 WIB
**Sumber:**
- 5A-3A: Audit schema `supply_model_leaderboard.csv`
- 5A-3B: Audit metrics Ridge
- 5A-3C: Audit metrics RandomForestRegressor
- 5A-3D: Audit metrics XGBRegressor
- 5A-3E: Audit metrics DLinear

---

## Tabel Metrics Semua Model

Data bersumber dari `supply_forecasting/artifacts/supply_model_leaderboard.csv`.

| Model | PV RMSE | PV R² | PV sMAPE | PV Bias | WT RMSE | WT R² | WT sMAPE | WT Bias | Catatan |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Ridge | **0.005746** | **1.000000** | 0.29% | **-0.001335** | 0.499709 | 0.992730 | **52.55%** | 0.132177 | ✅ PV terbaik, WT sMAPE terendah |
| RandomForestRegressor | 1.902798 | 0.996649 | 0.59% | 0.033290 | 0.741338 | 0.984000 | 162.92% | 0.100436 | ✅ Diversitas, MAE WT lebih kecil dari Ridge |
| XGBRegressor | 0.833178 | 0.999358 | **0.25%** | -0.009762 | **0.286289** | **0.997614** | 157.45% | **0.002510** | ✅ WT terbaik, PV sMAPE terendah |
| DLinear | 28.455549 | 0.255286 | 14.31% | -2.583475 | 4.383355 | 0.451281 | 108.20% | 0.721429 | ⚠️ Comparator saja, tidak layak base model |

---

## Ranking PV

Prioritas: RMSE lebih kecil lebih baik → R² lebih besar lebih baik → sMAPE lebih kecil lebih baik → bias mendekati 0 lebih baik.

| Rank | Model | RMSE | R² | sMAPE | Bias | Alasan |
|---:|---|---:|---:|---:|---:|---|
| **1** | **Ridge** | **0.0057** | **1.0000** | 0.29% | -0.0013 | Dominan di semua metrik PV — RMSE 145× lebih kecil dari XGB, R² hampir sempurna, bias mendekati nol. |
| **2** | **XGBRegressor** | 0.8332 | 0.9994 | **0.25%** | -0.0098 | sMAPE terendah (0.25%), R² 0.9994, RMSE lebih besar dari Ridge tapi masih sangat baik. |
| **3** | **RandomForestRegressor** | 1.9028 | 0.9966 | 0.59% | 0.0333 | RMSE 333× Ridge, overestimasi ringan. Namun R² masih 0.997 — layak untuk diversitas. |
| **4** | **DLinear** | 28.4555 | 0.2553 | 14.31% | -2.5835 | Sangat inferior — R² hanya 0.255, underestimasi sistematis besar. Tidak layak. |

---

## Ranking WT

Prioritas: RMSE lebih kecil lebih baik → R² lebih besar lebih baik → bias mendekati 0 lebih baik → sMAPE digunakan hati-hati (data zero-inflated).

| Rank | Model | RMSE | R² | MAE | Bias | sMAPE | Alasan |
|---:|---|---:|---:|---:|---:|---|
| **1** | **XGBRegressor** | **0.2863** | **0.9976** | **0.0582** | **0.0025** | 157.45% | Dominan di semua metrik objektif (MAE, RMSE, R², Bias). sMAPE tinggi karena zero-inflated, bukan indikasi error besar. |
| **2** | **Ridge** | 0.4997 | 0.9927 | 0.2720 | 0.1322 | **52.55%** | sMAPE terendah, namun MAE 4.7× XGB, RMSE 1.7× XGB, Bias 53× XGB. |
| **3** | **RandomForestRegressor** | 0.7413 | 0.9840 | 0.2573 | 0.1004 | 162.92% | MAE lebih kecil dari Ridge, namun RMSE dan R² lebih buruk. Masih layak untuk diversitas. |
| **4** | **DLinear** | 4.3834 | 0.4513 | 2.2427 | 0.7214 | 108.20% | Sangat inferior — R² 0.451, MAE 38.5× XGB, 383 prediksi WT negatif. Tidak layak. |

---

## Rekomendasi Kandidat Base Model

| Target | Kandidat Base Models | Model Pembanding Saja | Alasan |
|---|---|---|---|
| **PV** | Ridge, XGBRegressor, RandomForestRegressor | DLinear | Ridge unggul absolut PV (RMSE 0.0057, R² 1.000). XGB unggul sMAPE (0.25%). RF menyediakan diversitas. |
| **WT** | XGBRegressor, Ridge, RandomForestRegressor | DLinear | XGB unggul semua metrik objektif WT. Ridge sMAPE terendah. RF diversitas. |
| **Total Supply (PV+WT)** | Ridge, XGBRegressor, RandomForestRegressor | DLinear | Ridge dominan PV, XGB dominan WT — saling melengkapi. RF untuk diversitas dan regularisasi Ensemble. |

### Detail Kekuatan & Kelemahan per Model

| Model | Kekuatan | Kelemahan | Peran dalam Ensemble |
|---|---|---|---|
| **Ridge** | ✅ PV RMSE terkecil (0.0057) | ⚠️ WT MAE 4.7× XGB | Bobot tinggi untuk PV |
| | ✅ PV R² hampir sempurna | ⚠️ WT Bias 53× XGB | Bobot sedang untuk WT |
| | ✅ WT sMAPE terendah (52.55%) | | |
| **XGBRegressor** | ✅ PV sMAPE terendah (0.25%) | ⚠️ PV RMSE 145× Ridge | Bobot tinggi untuk WT |
| | ✅ WT MAE,RMSE,R²,Bias terbaik | | Bobot sedang untuk PV |
| **RandomForestRegressor** | ✅ Diversitas model | ⚠️ PV RMSE 333× Ridge | Bobot rendah untuk regularisasi |
| | ✅ WT MAE lebih kecil dari Ridge | ⚠️ WT sMAPE tertinggi | Mencegah overfitting Ensemble |
| **DLinear** | ✅ Sebagai comparator | ❌ Semua metrik inferior | **Tidak masuk base model** |
| | ✅ Validasi deep learning | ❌ 383 WT negatif raw | Hanya untuk laporan |

---

## Rekomendasi Metode Ensemble

### Ensemble Weighted Average — Inverse RMSE

| Item | Detail |
|---|---|
| **Nama metode** | `EnsembleWeightedAverage` |
| **Base models** | Ridge (`ridge`), XGBRegressor (`xgb`), RandomForestRegressor (`rf`) |
| **Model yang dikeluarkan dari base** | DLinear (hanya sebagai comparator) |
| **Alasan** | Inverse RMSE weighting: model dengan RMSE lebih kecil mendapat bobot lebih besar, optimal untuk 1.066-1.096 rows test set. Tiga model mencakup 3 algoritma berbeda (linear, tree-ensemble, tree-boosted) untuk diversitas maksimal. |
| **Bobot PV** | Ridge ~0.97, XGB ~0.02, RF ~0.01 (proporsional inverse RMSE PV) |
| **Bobot WT** | XGB ~0.60, Ridge ~0.30, RF ~0.10 (proporsional inverse RMSE WT) |
| **Risiko** | Ridge bobot dominan untuk PV bisa membuat Ensemble hampir sama dengan Ridge saja. Namun Ridge memang superior untuk PV. Diversitas tetap terjaga untuk WT. |
| **Risiko PV Ensemble** | Jika Ridge sudah mencapai R² 1.000, Ensemble tidak akan signifikan lebih baik dari Ridge untuk PV. Ensemble tetap berguna untuk WT dan generalisasi. |
| **Caveat** | Weighting perlu dihitung pada common 1.066 rows jika DLinear di-include dalam evaluasi. Tanpa DLinear, cukup 1.096 rows (atau 1.066 rows untuk fair comparison). |

### Aturan Alignment dari 5A-2F

| Aturan | Detail |
|---|---|
| Join key | `date` |
| Metode join | Inner join by `date` |
| Urutan | Sort by `date` ascending |
| Common rows (tanpa DLinear) | 1.096 rows |
| Common rows (dengan DLinear) | 1.066 rows (DLinear hilang 30 hari pertama) |
| Jika DLinear tidak dipakai | Evaluasi Ensemble pada 1.096 rows cukup |
| Jika DLinear tetap dibandingkan | Evaluasi Ensemble pada 1.066 rows agar fair |

---

## Checklist

| Item | Status |
|---|---|
| Metrics 4 model tersedia | ✅ Ya — Ridge, RF, XGB, DLinear dari leaderboard & JSON |
| Ranking PV selesai | ✅ Ya — Ridge(1) > XGB(2) > RF(3) > DLinear(4) |
| Ranking WT selesai | ✅ Ya — XGB(1) > Ridge(2) > RF(3) > DLinear(4) |
| Kandidat base model ditentukan | ✅ Ya — Ridge + XGB + RF untuk PV dan WT |
| DLinear diputuskan sebagai comparator saja | ✅ Ya — tidak layak base model (R² 0.255/0.451, 383 WT negatif) |
| Tidak ada Ensemble dibuat | ✅ Ya — hanya rekomendasi, belum implementasi |
| Tidak ada artifacts baru dibuat | ✅ Ya — hanya laporan markdown |
| Tidak ada leaderboard/manifest/endpoint diubah | ✅ Ya — semua tetap |

---

## Ringkasan Keputusan

1. **3 kandidat base model Ensemble:** Ridge, XGBRegressor, RandomForestRegressor
2. **1 model comparator:** DLinear (deep learning baseline, tidak masuk bobot Ensemble)
3. **Metode rekomendasi:** `EnsembleWeightedAverage` dengan inverse RMSE weighting
4. **Bobot PV:** Ridge dominan (inverse RMSE 0.0057 → bobot ~97%)
5. **Bobot WT:** XGB dominan (inverse RMSE 0.286 → bobot ~60%)
6. **Alignment:** Inner join by `date`, sort by `date`, common rows = 1.096 (tanpa DLinear) / 1.066 (dengan DLinear)

### Esensi Model untuk Ensemble

| Target | Model Terkuat | Model Pendukung | Model untuk Diversitas |
|---|---|---|---|
| **PV** | Ridge (RMSE 0.006) | XGB (sMAPE 0.25%) | RF (R² 0.997) |
| **WT** | XGB (MAE 0.058) | Ridge (sMAPE 52.55%) | RF (MAE 0.257) |

---

## Verdict

**PASS** ✅

- ✅ Metrics keempat model sudah diaudit dan tervalidasi.
- ✅ Ranking PV dan WT sudah ditentukan berdasarkan data objektif.
- ✅ Kandidat base model sudah dipilih: Ridge, XGBRegressor, RandomForestRegressor.
- ✅ DLinear diputuskan sebagai comparator saja, tidak masuk base model Ensemble.
- ✅ Rekomendasi metode `EnsembleWeightedAverage` dengan inverse RMSE siap untuk tahap berikutnya.
- ✅ Alignment by `date` (inner join, sort by date) sudah siap digunakan.
- ✅ Aman lanjut ke **Tahap 5A-4: Desain Kontrak Artifacts Ensemble**.