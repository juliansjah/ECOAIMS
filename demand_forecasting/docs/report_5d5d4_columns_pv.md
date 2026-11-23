# Report 5D-5D-4 — Cek Prediction Columns, Actual Column, dan Date Column Config PV

**Tahap:** 5D-5D-4
**Status:** ✅ PASS
**Deskripsi:** Validasi prediction_columns, actual_column, dan date_column pada config PV EnsembleWeightedAverage production.

---

## Sumber Data

**File:** `supply_forecasting/artifacts/model_artifacts/pv/ensemble_config.json`

---

## Hasil Pengecekan

### prediction_columns

| Field | Value |
|---|---|
| ensemble_prediction | `pv_ensemble_pred` |
| base_model_predictions[0] | `pv_ridge_pred` (→ Ridge) |
| base_model_predictions[1] | `pv_random_forest_pred` (→ RandomForestRegressor) |
| base_model_predictions[2] | `pv_xgboost_pred` (→ XGBRegressor) |

### actual_column & date_column

| Field | Value | Status |
|---|---|---|
| actual_column | `pv_actual` | ✅ benar (PV actual) |
| date_column | `date` | ✅ benar |

### DLinear Check

| Item | Hasil |
|---|---|
| DLinear in prediction_columns | ❌ tidak |
| DLinear in base_model_predictions | ❌ tidak |

### RF Naming Note

RF prediction column menggunakan `pv_random_forest_pred` (bukan `pv_rf_pred`). Naming ini eksplisit dan tidak ambigu — tidak ada masalah, hanya perlu dicatat untuk konsistensi referensi.

---

## Output Table

| Field | Value / Status |
|---|---:|
| prediction_columns | `pv_ensemble_pred` + [`pv_ridge_pred`, `pv_random_forest_pred`, `pv_xgboost_pred`] |
| actual_column | `pv_actual` ✅ |
| date_column | `date` ✅ |
| DLinear in prediction_columns | ❌ tidak |
| RF prediction column naming | `pv_random_forest_pred` (eksplisit, bukan `pv_rf_pred`) |

---

## Checklist

| Item | Hasil |
|---|---|
| Prediction columns tersedia | ✅ ya |
| 3 base model columns tersedia di config (Ridge, RF, XGB) | ✅ ya |
| Actual column PV benar (`pv_actual`) | ✅ ya |
| Date column benar (`date`) | ✅ ya |
| DLinear excluded dari prediction_columns | ✅ ya |
| RF naming tercatat (`pv_random_forest_pred`) | ✅ ya |
| Tidak ada file diubah | ✅ ya |
| Leaderboard/manifest/endpoint tidak diubah | ✅ ya |
| `best_model_config.json` tidak diubah | ✅ ya |

---

## Verdict

**✅ PASS — Columns config PV valid. Prediction columns untuk 3 base models tersedia, actual column (`pv_actual`) dan date column (`date`) benar, DLinear excluded. RF naming eksplisit (`pv_random_forest_pred`). Aman lanjut ke 5D-5D-5.**

---

*Laporan 5D-5D-4 — validasi prediction_columns, actual_column, dan date_column config PV.*