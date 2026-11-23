# Audit Artifacts Ensemble Input — Tahap 5A-1

**Timestamp:** 2026-05-15 07:00 WIB  
**Status:** ✅ PASS

---

## 1. Tabel Status Artifacts Predictions

| File | Exists | Size (bytes) | Size > 0 | Modified Time |
|------|--------|-------------|----------|---------------|
| `ridge_test_predictions.csv` | ✅ YES | 107,699 | ✅ YES | May 13 19:46:25 2026 |
| `random_forest_test_predictions.csv` | ✅ YES | 118,703 | ✅ YES | May 13 20:15:43 2026 |
| `xgboost_test_predictions.csv` | ✅ YES | 90,073 | ✅ YES | May 13 20:37:46 2026 |
| `dlinear_test_predictions.csv` | ✅ YES | 89,089 | ✅ YES | May 14 23:09:21 2026 |

## 2. Tabel Status Artifacts Metrics

| File | Exists | Size (bytes) | Size > 0 | Valid JSON | Top-level Keys Count |
|------|--------|-------------|----------|-----------|---------------------|
| `ridge_metrics.json` | ✅ YES | 1,379 | ✅ YES | ✅ YES | 37 keys |
| `random_forest_metrics.json` | ✅ YES | 1,593 | ✅ YES | ✅ YES | 37 keys |
| `xgboost_metrics.json` | ✅ YES | 1,732 | ✅ YES | ✅ YES | 37 keys |
| `dlinear_metrics.json` | ✅ YES | 640 | ✅ YES | ✅ YES | 17 keys |

## 3. Status Leaderboard

- **File:** `supply_model_leaderboard.csv`
- **Exists:** ✅ YES
- **Size:** 864 bytes (> 0 ✅)
- **Rows:** 4 (header + 4 model entries = Ridge, RandomForest, XGBoost, DLinear)
- **Columns:** `model, target_source, pv_test_rmse, pv_test_r2, pv_test_smape, pv_test_bias, wt_test_rmse, wt_test_r2, wt_test_smape, wt_test_bias`

## 4. Header Masing-masing Predictions CSV

### ridge_test_predictions.csv
`date, pv_actual_or_target, pv_ridge_pred, wt_actual_or_target, wt_ridge_pred, total_target_kWh_day, total_ridge_pred`

### random_forest_test_predictions.csv
`date, pv_actual_or_target, pv_rf_pred, wt_actual_or_target, wt_rf_pred, total_target_kWh_day, total_rf_pred`

### xgboost_test_predictions.csv
`date, pv_actual_or_target, pv_xgb_pred, wt_actual_or_target, wt_xgb_pred, total_target_kWh_day, total_xgb_pred`

### dlinear_test_predictions.csv
`date, pv_actual, pv_dlinear_pred_raw, pv_dlinear_pred, wt_actual, wt_dlinear_pred_raw, wt_dlinear_pred, total_actual, total_dlinear_pred`

## 5. File yang Hilang

✅ Tidak ada — seluruh 9 file artifacts (4 predictions CSV + 4 metrics JSON + 1 leaderboard CSV) ditemukan.

## 6. File Kosong

✅ Tidak ada — seluruh file memiliki size > 0.

## 7. Catatan Struktur Kolom

- **Ridge, RF, XGBoost** memiliki struktur header yang identik: `date`, `pv_actual_or_target`, `pv_<model>_pred`, `wt_actual_or_target`, `wt_<model>_pred`, `total_target_kWh_day`, `total_<model>_pred`.
- **DLinear** memiliki struktur berbeda dengan tambahan kolom `pv_dlinear_pred_raw`, `wt_dlinear_pred_raw`, dan kolom actual/total yang terpisah.
- Semua predictions CSV mengandung kolom **date** sebagai key joining yang umum.
- Semua metrics JSON berisi metrik per-target (pv_*, wt_*) untuk subset test dan validation.

## Verdict

**PASS** ✅ — Semua artifacts input untuk Ensemble/Stacking tersedia lengkap:
- 4 predictions CSV ✅ (ridge, random_forest, xgboost, dlinear)
- 4 metrics JSON ✅ (ridge, random_forest, xgboost, dlinear)
- 1 leaderboard CSV ✅ (berisi 4 model)

**Aman lanjut ke Tahap 5A-2.**