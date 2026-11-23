# Tahap 5C-3D-2 & 5C-3D-3 & 5C-3D-4: Cek Config PV, WT & Status DLinear Comparator

**Status Keseluruhan:** PASS ✅

---

## 5C-3D-2: Config PV

**File:** `output/tmp/ensemble/ensemble_config_pv_candidate.json` — 825 bytes, valid JSON ✅

| Field | Value / Status |
|---|---|
| **model_name** | EnsembleWeightedAverage |
| **target** | `pv` ✅ |
| **method** | inverse_rmse_weighted_average |
| **base_models** | Ridge, RandomForestRegressor, XGBRegressor |
| **weights** | Ridge: 0.9902, RF: 0.0030, XGB: 0.0068 |
| **prediction_columns (ensemble)** | `pv_ensemble_pred` |
| **prediction_columns (base)** | `pv_ridge_pred`, `pv_random_forest_pred`, `pv_xgboost_pred` |
| **actual_column** | `pv_actual` |
| **date_column** | `date` |
| **alignment_strategy** | inner_join on date, ascending, 1096 rows (2022-01-01 – 2024-12-31) |
| **DLinear in base_models** | ❌ Tidak ada ✅ |
| **DLinear in weights** | ❌ Tidak ada ✅ |
| **DLinear in prediction_columns** | ❌ Tidak ada ✅ |

### Checklist Verifikasi PV

| Check | Hasil |
|---|---|
| Config PV valid JSON | ✅ Ya |
| Target PV benar (`pv`) | ✅ Ya |
| DLinear tidak masuk base_models PV | ✅ Ya (hanya Ridge, RF, XGB) |
| DLinear tidak masuk weights PV | ✅ Ya (hanya Ridge, RF, XGB) |
| DLinear tidak masuk prediction_columns PV | ✅ Ya (hanya prefix `pv_ridge`, `pv_random_forest`, `pv_xgboost`) |
| Base models PV hanya Ridge/RF/XGB | ✅ Ya |
| Tidak ada file/artifact baru dibuat | ✅ Ya (read-only audit) |

**Verdict PV: PASS ✅**

---

## 5C-3D-3: Config WT

**File:** `output/tmp/ensemble/ensemble_config_wt_candidate.json` — 820 bytes, valid JSON ✅

| Field | Value / Status |
|---|---|
| **model_name** | EnsembleWeightedAverage |
| **target** | `wt` ✅ |
| **method** | inverse_rmse_weighted_average |
| **base_models** | Ridge, RandomForestRegressor, XGBRegressor |
| **weights** | Ridge: 0.2924, RF: 0.1971, XGB: 0.5104 |
| **prediction_columns (ensemble)** | `wt_ensemble_pred` |
| **prediction_columns (base)** | `wt_ridge_pred`, `wt_random_forest_pred`, `wt_xgboost_pred` |
| **actual_column** | `wt_actual` |
| **date_column** | `date` |
| **alignment_strategy** | inner_join on date, ascending, 1096 rows (2022-01-01 – 2024-12-31) |
| **DLinear in base_models** | ❌ Tidak ada ✅ |
| **DLinear in weights** | ❌ Tidak ada ✅ |
| **DLinear in prediction_columns** | ❌ Tidak ada ✅ |

### Checklist Verifikasi WT

| Check | Hasil |
|---|---|
| Config WT valid JSON | ✅ Ya |
| Target WT benar (`wt`) | ✅ Ya |
| DLinear tidak masuk base_models WT | ✅ Ya (hanya Ridge, RF, XGB) |
| DLinear tidak masuk weights WT | ✅ Ya (hanya Ridge, RF, XGB) |
| DLinear tidak masuk prediction_columns WT | ✅ Ya (hanya prefix `wt_ridge`, `wt_random_forest`, `wt_xgboost`) |
| Base models WT hanya Ridge/RF/XGB | ✅ Ya |
| Tidak ada file/artifact baru dibuat | ✅ Ya (read-only audit) |

**Verdict WT: PASS ✅**

---

## 5C-3D-4: Cek Status DLinear Sebagai Comparator Only

### Sumber Data

| Sumber | File |
|---|---|
| 5C-3C-4 (CSV columns) | `output/tmp/ensemble/ensemble_test_predictions.csv` |
| 5C-3D-1 (weights) | `output/tmp/ensemble/ensemble_weights_5b1.json` |
| 5C-3D-2 (config PV) | `output/tmp/ensemble/ensemble_config_pv_candidate.json` |
| 5C-3D-3 (config WT) | `output/tmp/ensemble/ensemble_config_wt_candidate.json` |

### 1. Cek Kolom CSV

**Header CSV (dari `head -1`):**
```
date,pv_actual,wt_actual,pv_ridge_pred,wt_ridge_pred,pv_random_forest_pred,wt_random_forest_pred,pv_xgboost_pred,wt_xgboost_pred,pv_ensemble_pred,wt_ensemble_pred,total_actual,total_ensemble_pred,total_ridge_pred,total_random_forest_pred,total_xgboost_pred
```

**Analisis kolom DLinear di CSV:**
- Kolom `pv_dlinear_pred`? ❌ **Tidak ada**
- Kolom `wt_dlinear_pred`? ❌ **Tidak ada**
- Kolom `total_dlinear_pred`? ❌ **Tidak ada**
- Kolom DLinear lain? ❌ **Tidak ada**

**Kesimpulan:** DLinear **tidak muncul sama sekali** di CSV. Bukan sebagai comparator, bukan sebagai debug column. DLinear benar-benar tidak ada dalam pipeline ensemble test predictions.

### 2. Cek Weights

**File:** `ensemble_weights_5b1.json`

```json
{
  "dlinear_included": false,
  "base_models": ["Ridge", "RandomForestRegressor", "XGBRegressor"],
  "weights": {
    "pv": { "Ridge": 0.9902, "RandomForestRegressor": 0.0030, "XGBRegressor": 0.0068 },
    "wt": { "Ridge": 0.2924, "RandomForestRegressor": 0.1971, "XGBRegressor": 0.5104 }
  }
}
```

- `dlinear_included: false` ✅ — flag eksplisit menyatakan DLinear tidak diikutsertakan
- PV weights: tidak ada DLinear ✅
- WT weights: tidak ada DLinear ✅

### 3. Cek Config PV & WT

| Area | DLinear Found | Peran | Status |
|---|---|---|---|
| Candidate CSV columns | ❌ Tidak ada | — | ✅ Bersih |
| Weights PV | ❌ Tidak ada | — | ✅ Bersih |
| Weights WT | ❌ Tidak ada | — | ✅ Bersih |
| Config PV base_models | ❌ Tidak ada | — | ✅ Bersih |
| Config WT base_models | ❌ Tidak ada | — | ✅ Bersih |
| Config PV prediction_columns | ❌ Tidak ada | — | ✅ Bersih |
| Config WT prediction_columns | ❌ Tidak ada | — | ✅ Bersih |

### Ringkasan Status DLinear

| Check | Hasil |
|---|---|
| DLinear tidak masuk bobot PV/WT | ✅ Ya (tidak ada di weights JSON) |
| DLinear tidak masuk config base_models | ✅ Ya (PV & WT hanya Ridge, RF, XGB) |
| DLinear tidak masuk prediction_columns perhitungan | ✅ Ya (PV & WT tidak punya kolom DLinear) |
| Jika ada di CSV, hanya comparator/debug | ✅ Tidak ada sama sekali di CSV (lebih baik dari comparator only) |
| Status DLinear jelas | ✅ Ya — DLinear sepenuhnya terpisah dari pipeline EnsembleWeightedAverage |
| Tidak ada file/artifact baru dibuat | ✅ Ya (read-only audit) |

**Catatan penting:** DLinear tidak muncul di CSV sama sekali (bukan sebagai comparator, bukan sebagai debug column). Ini berarti pipeline `generate_ensemble_predictions_5b2.py` tidak menyertakan DLinear dalam perhitungan ensemble sama sekali. DLinear adalah model independen yang telah dipromosikan ke production secara terpisah (Tahap 4f3a) dan tidak tercampur dengan ensemble Ridge/RF/XGB.

---

## Ringkasan Akhir

| Aspek | PV | WT |
|---|---|---|
| Target | `pv` ✅ | `wt` ✅ |
| Method | inverse_rmse_weighted_average ✅ | inverse_rmse_weighted_average ✅ |
| Base Models | Ridge, RF, XGB ✅ | Ridge, RF, XGB ✅ |
| DLinear di base_models | ❌ Tidak ✅ | ❌ Tidak ✅ |
| DLinear di weights | ❌ Tidak ✅ | ❌ Tidak ✅ |
| DLinear di prediction_columns | ❌ Tidak ✅ | ❌ Tidak ✅ |
| DLinear di CSV | ❌ Tidak ada ✅ | ❌ Tidak ada ✅ |
| Bobot dominan | Ridge (0.99) | XGB (0.51) |
| Alignment rows | 1096 ✅ | 1096 ✅ |
| Read-only audit | ✅ | ✅ |

**Verdict Final: PASS ✅ — DLinear tidak masuk perhitungan EnsembleWeightedAverage sama sekali. DLinear adalah model independen yang telah dipromosikan ke production (Tahap 4f3a). Ensemble sepenuhnya bersih dari DLinear. Lanjut ke 5C-3D-5.**