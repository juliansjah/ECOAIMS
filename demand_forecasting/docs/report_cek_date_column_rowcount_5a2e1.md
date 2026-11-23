# Laporan Tahap 5A-2E-1: Cek Date Column dan Row Count 4 Model

**Tanggal:** 2026-05-15 07:34 WIB
**Tujuan:** Verifikasi ketersediaan kolom tanggal dan jumlah row dari 4 prediction files sebagai langkah awal alignment untuk Ensemble/Stacking.

---

## Hasil Pengecekan per File

| Model | File | Date Column | Row Count | Status |
|---|---:|---:|---:|---:|
| Ridge | supply_forecasting/artifacts/ridge_test_predictions.csv | `date` | 1.096 | ✅ OK |
| Random Forest | supply_forecasting/artifacts/random_forest_test_predictions.csv | `date` | 1.096 | ✅ OK |
| XGBoost | supply_forecasting/artifacts/xgboost_test_predictions.csv | `date` | 1.096 | ✅ OK |
| DLinear | supply_forecasting/artifacts/dlinear_test_predictions.csv | `date` | 1.066 | ✅ OK |

---

## Detail Header & Row Count

### 1. Ridge
- **File:** `supply_forecasting/artifacts/ridge_test_predictions.csv`
- **Ukuran:** 107.699 bytes
- **Header:** `date,pv_actual_or_target,pv_ridge_pred,wt_actual_or_target,wt_ridge_pred,total_target_kWh_day,total_ridge_pred`
- **Total rows (incl header):** 1.097
- **Data rows:** 1.096

### 2. Random Forest
- **File:** `supply_forecasting/artifacts/random_forest_test_predictions.csv`
- **Ukuran:** 118.703 bytes
- **Header:** `date,pv_actual_or_target,pv_rf_pred,wt_actual_or_target,wt_rf_pred,total_target_kWh_day,total_rf_pred`
- **Total rows (incl header):** 1.097
- **Data rows:** 1.096

### 3. XGBoost
- **File:** `supply_forecasting/artifacts/xgboost_test_predictions.csv`
- **Ukuran:** 90.073 bytes
- **Header:** `date,pv_actual_or_target,pv_xgb_pred,wt_actual_or_target,wt_xgb_pred,total_target_kWh_day,total_xgb_pred`
- **Total rows (incl header):** 1.097
- **Data rows:** 1.096

### 4. DLinear
- **File:** `supply_forecasting/artifacts/dlinear_test_predictions.csv`
- **Ukuran:** 89.089 bytes
- **Header:** `date,pv_actual,pv_dlinear_pred_raw,pv_dlinear_pred,wt_actual,wt_dlinear_pred_raw,wt_dlinear_pred,total_actual,total_dlinear_pred`
- **Total rows (incl header):** 1.067
- **Data rows:** 1.066

---

## Checklist

| Item | Status |
|---|---|
| Semua file tersedia | ✅ Ya |
| Semua file punya date column (`date`) | ✅ Ya |
| Semua row count terbaca | ✅ Ya |
| Tidak ada file yang diubah | ✅ Ya |

### Catatan:
- Semua 4 file memiliki kolom **`date`** yang konsisten.
- **Ridge, Random Forest, XGBoost** memiliki **1.096 data rows** (identik).
- **DLinear** memiliki **1.066 data rows** (30 rows lebih sedikit).
- Perbedaan row count DLinear dengan 3 model lainnya perlu diperhatikan pada tahap alignment berikutnya (5A-2E-2) terkait kemungkinan missing dates atau perbedaan date range.

---

## Verdict

✅ **PASS** — Aman lanjut ke **Tahap 5A-2E-2** (aligment & ensemble input validation).

> ⚠️ **Catatan untuk 5A-2E-2:** DLinear memiliki 30 baris lebih sedikit (1.066 vs 1.096). Perlu investigasi lebih lanjut apakah ini disebabkan oleh date range yang berbeda atau data yang hilang.