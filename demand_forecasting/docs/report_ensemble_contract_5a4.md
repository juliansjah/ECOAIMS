# Tahap 5A-4F — Ringkasan Final Kontrak Artifacts EnsembleWeightedAverage

**Timestamp:** 2026-05-15 08:18 WIB
**Sumber:**
- `docs/report_ensemble_nama_metode_5a4a.md` (5A-4A)
- `docs/report_ensemble_kontrak_csv_5a4b.md` (5A-4B)
- `docs/report_ensemble_kontrak_metrics_5a4c.md` (5A-4C)
- `docs/report_ensemble_kontrak_config_5a4d.md` (5A-4D)
- `docs/report_ensemble_update_leaderboard_manifest_5a4e.md` (5A-4E)

---

## 1. Keputusan Model

| Area | Keputusan | Catatan |
|---|---|---|
| **Nama model** | `EnsembleWeightedAverage` | Nama definitif untuk semua artifacts Ensemble |
| **Metode** | `inverse_rmse_weighted_average` | Weighted average berbasis inverse RMSE dari leaderboard |
| **Base models PV** | Ridge, RandomForestRegressor, XGBRegressor | Ridge dominan (RMSE 0.0057), XGB sMAPE terbaik (0.25%), RF untuk diversitas |
| **Base models WT** | Ridge, RandomForestRegressor, XGBRegressor | XGB dominan (MAE 0.058), Ridge sMAPE terendah (52.55%), RF untuk diversitas |
| **Status DLinear** | ❌ Tidak masuk base model awal; ✅ Tetap sebagai comparator di leaderboard/report | DLinear tidak dimasukkan ke config ensemble base models tahap awal; tetap ada sebagai model ke-4 di leaderboard |

---

## 2. Ringkasan Artifacts yang Akan Dibuat (Saat Implementasi)

| Artifact | Path | Role |
|---|---|---|
| Predictions CSV | `supply_forecasting/artifacts/ensemble_test_predictions.csv` | Menyimpan prediksi Ensemble + base models + aktual |
| Metrics JSON | `supply_forecasting/artifacts/ensemble_metrics.json` | Menyimpan metrics evaluasi Ensemble |
| Config PV | `supply_forecasting/artifacts/model_artifacts/pv/ensemble_config.json` | Konfigurasi Ensemble untuk target PV |
| Config WT | `supply_forecasting/artifacts/model_artifacts/wt/ensemble_config.json` | Konfigurasi Ensemble untuk target WT |

> **Ketentuan:** Keempat artifacts ini **hanya akan dibuat saat implementasi**, bukan sekarang.

---

## 3. Kontrak Predictions CSV

**File:** `supply_forecasting/artifacts/ensemble_test_predictions.csv`

**Struktur (16 kolom):**

| # | Kolom | Wajib | Sumber | Tipe |
|---|---|---|---|---|
| 1 | `date` | ✅ | Alignment | date (ISO 8601) |
| 2 | `pv_actual` | ✅ | Gabungan | float |
| 3 | `wt_actual` | ✅ | Gabungan | float |
| 4 | `pv_ridge_pred` | ✅ | Ridge PV predictions | float |
| 5 | `pv_random_forest_pred` | ✅ | RF PV predictions | float |
| 6 | `pv_xgboost_pred` | ✅ | XGB PV predictions | float |
| 7 | `pv_ensemble_pred` | ✅ | Ensemble PV | float |
| 8 | `wt_ridge_pred` | ✅ | Ridge WT predictions | float |
| 9 | `wt_random_forest_pred` | ✅ | RF WT predictions | float |
| 10 | `wt_xgboost_pred` | ✅ | XGB WT predictions | float |
| 11 | `wt_ensemble_pred` | ✅ | Ensemble WT | float |
| 12 | `total_actual` | ✅ (audit) | pv_actual + wt_actual | float |
| 13 | `total_ensemble_pred` | ✅ (audit) | pv_ensemble_pred + wt_ensemble_pred | float |
| 14 | `total_ridge_pred` | ✅ (audit) | pv_ridge_pred + wt_ridge_pred | float |
| 15 | `total_random_forest_pred` | ✅ (audit) | pv_random_forest_pred + wt_random_forest_pred | float |
| 16 | `total_xgboost_pred` | ✅ (audit) | pv_xgboost_pred + wt_xgboost_pred | float |

**Kolom opsional (DLinear):**
| # | Kolom | Wajib | Sumber | Tipe |
|---|---|---|---|---|
| 17 | `pv_dlinear_pred` | ❌ (opsional) | DLinear PV | float |
| 18 | `wt_dlinear_pred` | ❌ (opsional) | DLinear WT | float |
| 19 | `total_dlinear_pred` | ❌ (opsional) | pv_dlinear_pred + wt_dlinear_pred | float |

**Alignment:** Inner join by `date`, sort ascending, expected 1.066 rows, range `2022-01-31` s.d. `2024-12-31`.

---

## 4. Kontrak Metrics JSON

**File:** `supply_forecasting/artifacts/ensemble_metrics.json`

**Struktur (15 metrics + 9 metadata + 2 weight objects):**

### 4.1. Metadata
| Field | Tipe | Contoh |
|---|---|---|
| `model_name` | string | `EnsembleWeightedAverage` |
| `method` | string | `inverse_rmse_weighted_average` |
| `timestamp` | string | ISO 8601 |
| `target_source` | string | `physical_estimate` |
| `date_range` | object | `{"min": "2022-01-31", "max": "2024-12-31"}` |
| `total_rows` | int | 1066 |
| `base_models` | array | `["Ridge", "RandomForestRegressor", "XGBRegressor"]` |
| `weight_source` | string | `inverse_rmse_leaderboard` |
| `dlinear_included` | bool | `false` |

### 4.2. Metrics per Target (PV + WT + Total)
| Metric | PV | WT | Total |
|---|---|---|---|
| `rmse` | placeholder | placeholder | placeholder |
| `mae` | placeholder | placeholder | placeholder |
| `r2` | placeholder | placeholder | placeholder |
| `smape` | placeholder | placeholder | placeholder |
| `bias` | placeholder | placeholder | placeholder |

### 4.3. Weights
| Field | Tipe | Deskripsi |
|---|---|---|
| `weights.pv` | object | Bobot inverse RMSE untuk PV: Ridge, RF, XGB |
| `weights.wt` | object | Bobot inverse RMSE untuk WT: Ridge, RF, XGB |

---

## 5. Kontrak Config Artifacts

**File 1:** `supply_forecasting/artifacts/model_artifacts/pv/ensemble_config.json`
**File 2:** `supply_forecasting/artifacts/model_artifacts/wt/ensemble_config.json`

### 5.1. Field Config

| Field | Tipe | Wajib | Deskripsi |
|---|---|---|---|
| `model_name` | string | ✅ | `EnsembleWeightedAverage` |
| `target` | string | ✅ | `pv` atau `wt` |
| `method` | string | ✅ | `inverse_rmse_weighted_average` |
| `base_models` | array | ✅ | `["Ridge", "RandomForestRegressor", "XGBRegressor"]` |
| `weights` | object | ✅ | Bobot masing-masing base model (placeholder `0.0`) |
| `prediction_columns.ensemble_prediction` | string | ✅ | `pv_ensemble_pred` / `wt_ensemble_pred` |
| `prediction_columns.base_model_predictions` | array | ✅ | Kolom prediksi base models |
| `actual_column` | string | ✅ | `pv_actual` / `wt_actual` |
| `date_column` | string | ✅ | `date` |
| `alignment_strategy` | object | ✅ | Inner join, key `date`, sort ascending, 1.066 rows |
| `created_at` | string | ✅ | Timestamp ISO 8601 (diisi saat implementasi) |

### 5.2. Perbedaan Config PV vs WT

| Field | Config PV | Config WT |
|---|---|---|
| `target` | `pv` | `wt` |
| `ensemble_prediction` | `pv_ensemble_pred` | `wt_ensemble_pred` |
| `base_model_predictions` | `pv_ridge_pred`, `pv_random_forest_pred`, `pv_xgboost_pred` | `wt_ridge_pred`, `wt_random_forest_pred`, `wt_xgboost_pred` |
| `actual_column` | `pv_actual` | `wt_actual` |

---

## 6. Rencana Update Leaderboard

**File:** `supply_forecasting/artifacts/supply_model_leaderboard.csv`

### 6.1. Row Baru

| Field | Value |
|---|---|
| `model` | `EnsembleWeightedAverage` |
| `target_source` | `physical_estimate` |
| `pv_test_rmse` | Akan dihitung saat implementasi |
| `pv_test_r2` | Akan dihitung saat implementasi |
| `pv_test_smape` | Akan dihitung saat implementasi |
| `pv_test_bias` | Akan dihitung saat implementasi |
| `wt_test_rmse` | Akan dihitung saat implementasi |
| `wt_test_r2` | Akan dihitung saat implementasi |
| `wt_test_smape` | Akan dihitung saat implementasi |
| `wt_test_bias` | Akan dihitung saat implementasi |

### 6.2. Status Model di Leaderboard

| # | Model | Status |
|---|---|---|
| 1 | Ridge | ✅ Tetap |
| 2 | RandomForestRegressor | ✅ Tetap |
| 3 | XGBRegressor | ✅ Tetap |
| 4 | DLinear | ✅ Tetap (comparator) |
| 5 | **EnsembleWeightedAverage** | **Baru (model ke-5)** |

---

## 7. Rencana Update Manifest

**File:** `supply_forecasting/loader_manifest.py`

### 7.1. Perubahan Konstanta

| Konstanta | Perubahan |
|---|---|
| `AVAILABLE_MODELS` | Tambah `"EnsembleWeightedAverage"` |
| `MODEL_NAME_MAP` | Tambah `"ensemble" → "EnsembleWeightedAverage"` |

### 7.2. Penambahan Artifacts

| Kategori | Entry Baru |
|---|---|
| `METRICS_ARTIFACTS` | `EnsembleWeightedAverage` → `ensemble_metrics.json` |
| `PREDICTION_ARTIFACTS` | `EnsembleWeightedAverage` → `ensemble_test_predictions.csv` |
| `CONFIG_ARTIFACTS` (baru) | `EnsembleWeightedAverage`/pv → `model_artifacts/pv/ensemble_config.json` |
| `CONFIG_ARTIFACTS` (baru) | `EnsembleWeightedAverage`/wt → `model_artifacts/wt/ensemble_config.json` |

### 7.3. Update Fungsi

- Tambah kategori `configs` di response dictionary
- Tambah loop iterasi `CONFIG_ARTIFACTS`
- Update log counter untuk menyertakan `configs`

---

## 8. Catatan Risiko

| Risiko | Keterangan |
|---|---|
| **Alignment wajib inner join by date** | Semua predictions base models harus memiliki date yang sama; jika ada date yang tidak cocok, row akan hilang |
| **Common rows 1.066** | Jumlah row setelah alignment harus 1.066; jika kurang, ada kemungkinan data tidak lengkap |
| **DLinear tidak masuk base model awal** | Ensemble tidak memanfaatkan DLinear sebagai base model. Jika DLinear meningkat performanya di masa depan, config perlu diperbarui |
| **EnsembleWeightedAverage bukan stacking trainable** | Metode weighted average tidak belajar dari data; hanya membobot berdasarkan performa historis. Jika performa base models berubah, bobot mungkin tidak optimal |
| **Belum mengubah best model** | `best_model_config.json` tetap merujuk ke Ridge; EnsembleWeightedAverage belum menjadi model terbaik sampai evaluasi nanti |
| **Bobot dari leaderboard bersifat statis** | Bobot dihitung dari inverse RMSE leaderboard dan tidak akan berubah kecuali leaderboard di-refresh |
| **Config bukan model binary** | Ensemble config hanyalah JSON, bukan file `.joblib`/`.pt`. Tidak bisa digunakan untuk inference tanpa predictions base models |

---

## 9. Tabel Ringkasan Utama

| Area | Keputusan | Catatan |
|---|---|---|
| **Nama model** | `EnsembleWeightedAverage` | Nama definitif untuk semua artifacts Ensemble |
| **Metode** | `inverse_rmse_weighted_average` | Weighted average berbasis inverse RMSE dari leaderboard |
| **Base models** | Ridge, RandomForestRegressor, XGBRegressor | Tiga base models untuk PV dan WT; DLinear tidak masuk |
| **Predictions artifact** | `ensemble_test_predictions.csv` | 16 kolom (7 wajib + 6 audit base + 3 opsional DLinear) |
| **Metrics artifact** | `ensemble_metrics.json` | 15 metrics (5 per target × 3 target) + 9 metadata + 2 weight objects |
| **Config artifacts** | `pv/ensemble_config.json` + `wt/ensemble_config.json` | JSON config dengan bobot placeholder; bukan model binary |
| **Leaderboard plan** | Row baru `EnsembleWeightedAverage` sebagai model ke-5 | 4 model lama (Ridge, RF, XGB, DLinear) tetap dipertahankan |
| **Manifest plan** | Tambah `EnsembleWeightedAverage` di AVAILABLE_MODELS + 4 artifacts baru + kategori `configs` | Metrics + predictions + 2 configs |

---

## Checklist

| Item | Status |
|---|---|
| Kontrak predictions siap | ✅ |
| Kontrak metrics siap | ✅ |
| Kontrak config siap | ✅ |
| Rencana leaderboard siap | ✅ |
| Rencana manifest siap | ✅ |
| Tidak ada production artifact dibuat | ✅ Hanya dokumen desain |
| Tidak ada Ensemble/training dibuat | ✅ |
| Tidak ada endpoint diubah | ✅ |
| Tidak ada best_model_config.json diubah | ✅ |
| Tidak ada leaderboard/manifest diupdate | ✅ Hanya rencana |

---

## Verdict

**PASS** ✅ — Semua kontrak artifacts untuk `EnsembleWeightedAverage` telah selesai didesain. Aman lanjut ke **Tahap 5A-5: Ringkasan Kesiapan Ensemble/Stacking**.