# Tahap 5A-2F-1: Ringkasan Kesiapan Tiap Prediction File

**Timestamp:** 2026-05-15 08:00 WIB  
**Dasar:** Hasil audit 5A-1 (artifacts), 5A-2E-1 (row count/date column), inspeksi langsung CSV

---

## Tabel Ringkasan

| Model | File | Row Count | Date Range | PV Act Col | WT Act Col | PV Pred Col | WT Pred Col | NaN Issue | Negative Final Pred | Status |
|---|---|---|---:|---|---|---|---|---|---|
| Ridge | `ridge_test_predictions.csv` | 1.096 | 2022-01-01 — 2024-12-31 | `pv_actual_or_target` | `wt_actual_or_target` | `pv_ridge_pred` | `wt_ridge_pred` | ✅ None | ✅ None | ✅ **Siap** |
| Random Forest | `random_forest_test_predictions.csv` | 1.096 | 2022-01-01 — 2024-12-31 | `pv_actual_or_target` | `wt_actual_or_target` | `pv_rf_pred` | `wt_rf_pred` | ✅ None | ✅ None | ✅ **Siap** |
| XGBoost | `xgboost_test_predictions.csv` | 1.096 | 2022-01-01 — 2024-12-31 | `pv_actual_or_target` | `wt_actual_or_target` | `pv_xgb_pred` | `wt_xgb_pred` | ✅ None | ✅ None | ✅ **Siap** |
| DLinear | `dlinear_test_predictions.csv` | 1.066 | 2022-01-31 — 2024-12-31 | `pv_actual` | `wt_actual` | `pv_dlinear_pred` | `wt_dlinear_pred` | ✅ None | ✅ None | ⚠️ **Siap dgn catatan** |

---

## Detail Per Model

### 1. Ridge
- **File:** `supply_forecasting/artifacts/ridge_test_predictions.csv`
- **Row count:** 1.096
- **Date range:** 2022-01-01 to 2024-12-31
- **Kolom actual PV:** `pv_actual_or_target`
- **Kolom actual WT:** `wt_actual_or_target`
- **Kolom prediksi PV:** `pv_ridge_pred`
- **Kolom prediksi WT:** `wt_ridge_pred`
- **Kolom total pred:** `total_ridge_pred`
- **NaN pada kolom penting:** ✅ Tidak ada
- **Prediksi negatif pada kolom final:** ✅ Tidak ada
- **Status:** ✅ **Siap untuk Ensemble**

### 2. Random Forest
- **File:** `supply_forecasting/artifacts/random_forest_test_predictions.csv`
- **Row count:** 1.096
- **Date range:** 2022-01-01 to 2024-12-31
- **Kolom actual PV:** `pv_actual_or_target`
- **Kolom actual WT:** `wt_actual_or_target`
- **Kolom prediksi PV:** `pv_rf_pred`
- **Kolom prediksi WT:** `wt_rf_pred`
- **Kolom total pred:** `total_rf_pred`
- **NaN pada kolom penting:** ✅ Tidak ada
- **Prediksi negatif pada kolom final:** ✅ Tidak ada
- **Status:** ✅ **Siap untuk Ensemble**

### 3. XGBoost
- **File:** `supply_forecasting/artifacts/xgboost_test_predictions.csv`
- **Row count:** 1.096
- **Date range:** 2022-01-01 to 2024-12-31
- **Kolom actual PV:** `pv_actual_or_target`
- **Kolom actual WT:** `wt_actual_or_target`
- **Kolom prediksi PV:** `pv_xgb_pred`
- **Kolom prediksi WT:** `wt_xgb_pred`
- **Kolom total pred:** `total_xgb_pred`
- **NaN pada kolom penting:** ✅ Tidak ada
- **Prediksi negatif pada kolom final:** ✅ Tidak ada
- **Status:** ✅ **Siap untuk Ensemble**

### 4. DLinear
- **File:** `supply_forecasting/artifacts/dlinear_test_predictions.csv`
- **Row count:** 1.066 (30 baris lebih sedikit dari Ridge/RF/XGBoost)
- **Date range:** 2022-01-31 to 2024-12-31 (mulai 30 hari lebih lambat)
- **Kolom actual PV:** `pv_actual`
- **Kolom actual WT:** `wt_actual`
- **Kolom prediksi PV:** `pv_dlinear_pred`
- **Kolom prediksi WT:** `wt_dlinear_pred`
- **Kolom total pred:** `total_dlinear_pred`
- **NaN pada kolom penting:** ✅ Tidak ada
- **Prediksi negatif pada kolom final:** ✅ Tidak ada
- **Status:** ⚠️ **Siap dengan catatan** — data bersih (no NaN, no negatif), tetapi row count berbeda (1.066 vs 1.096) dan date range dimulai 2022-01-31 bukan 2022-01-01 seperti model lain.

---

## Checklist

| Item | Status |
|---|---|
| Ridge predictions siap | ✅ Ya |
| Random Forest predictions siap | ✅ Ya |
| XGBoost predictions siap | ✅ Ya |
| DLinear predictions siap | ⚠️ Ya, dengan catatan row count & date range |
| Tidak ada file/artifact baru dibuat | ✅ Ya (hanya laporan ringkasan) |

---

## Verdict

**PARTIAL PASS** ⚠️

- ✅ **Ridge, Random Forest, XGBoost** — aman, bersih, siap untuk alignment/Ensemble
- ⚠️ **DLinear** — secara kualitas prediksi bersih (tanpa NaN, tanpa negatif), namun memiliki perbedaan:
  - **Row count:** 1.066 (vs 1.096 pada 3 model lain → 30 baris lebih sedikit)
  - **Date range:** 2022-01-31 s.d. 2024-12-31 (mulai 30 hari lebih lambat)
- Hal ini perlu ditangani pada **Tahap 5A-2F-2 (alignment)** untuk menyamakan tanggal sebelum Ensemble.