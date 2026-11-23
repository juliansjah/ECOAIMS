# Laporan Audit File Candidate Ensemble — Tahap 5C-1

**Audit Date:** 2026-05-15 08:55 WIB  
**Location:** `output/tmp/ensemble/`  
**Method:** EnsembleWeightedAverage v1 (candidate)  
**Status:** Audit file candidate (tahap 5B → input 5C-2)

---

## 1. Daftar File Candidate

| File | Role | Exists | Size (bytes) | Modified Time | Valid/Readable | Catatan |
|---|---|---|---|---:|---|---|---|
| `ensemble_test_predictions.csv` | predictions | Ya | 271,852 | 2026-05-15 08:48:17 | Ya | 16 kolom, 1,096 baris data; header terbaca sempurna |
| `ensemble_metrics_5b3.json` | metrics | Ya | 949 | 2026-05-15 08:49:08 | Ya | JSON valid; berisi metrik PV, WT, total + weights |
| `ensemble_config_pv_candidate.json` | config (PV) | Ya | 825 | 2026-05-15 08:49:59 | Ya | JSON valid; method: weighted_average |
| `ensemble_config_wt_candidate.json` | config (WT) | Ya | 820 | 2026-05-15 08:49:59 | Ya | JSON valid; method: weighted_average |
| `ensemble_weights_5b1.json` | weights | Ya | 512 | 2026-05-15 08:47:24 | Ya | JSON valid; berisi bobot base models tanpa dlinear |
| `ensemble_predictions_summary_5b2.json` | predictions summary | Ya | 1,628 | 2026-05-15 08:48:17 | Ya | JSON valid; rangkuman prediksi |
| `report_implementasi_5b5.md` | report dokumentasi | Ya | 6,156 | 2026-05-15 08:50:24 | Ya | Laporan implementasi lengkap |

### File pendukung (bukan candidate artifact)

| File | Role | Size (bytes) | Catatan |
|---|---|---|---|
| `audit_source_columns_5b1.py` | script | 11,321 | Script audit sumber kolom |
| `generate_ensemble_predictions_5b2.py` | script | 12,111 | Script generate prediksi |
| `compute_ensemble_metrics_5b3.py` | script | 11,160 | Script hitung metrik |
| `generate_config_artifacts_5b4.py` | script | 7,918 | Script generate config |
| `report_audit_source_columns_5b1.md` | report | 4,562 | Laporan audit sumber kolom |
| `report_ensemble_predictions_5b2.md` | report | 5,532 | Laporan prediksi |
| `report_ensemble_metrics_5b3.md` | report | 3,523 | Laporan metrik |
| `report_config_artifacts_5b4.md` | report | 3,816 | Laporan config artifacts |

---

## 2. Detail Validasi per File Wajib

### 2.1 Predictions CSV — `ensemble_test_predictions.csv`
- **Header (16 kolom):**
  `date, pv_actual, wt_actual, pv_ridge_pred, wt_ridge_pred, pv_random_forest_pred, wt_random_forest_pred, pv_xgboost_pred, wt_xgboost_pred, pv_ensemble_pred, wt_ensemble_pred, total_actual, total_ensemble_pred, total_ridge_pred, total_random_forest_pred, total_xgboost_pred`
- **Jumlah baris data:** 1,096
- **Rentang tanggal:** 2022-01-01 s.d. 2024-12-31
- **Kolom prediksi ensemble:** `pv_ensemble_pred`, `wt_ensemble_pred`, `total_ensemble_pred` ✅
- **Status:** Valid dan readable

### 2.2 Metrics JSON — `ensemble_metrics_5b3.json`
- **Struktur:** Dictionary dengan keys: `model`, `version`, `timestamp`, `duration_days`, `date_range`, `pv`, `wt`, `total`, `weights`, `base_models`, `method`
- **Sub-metrics PV/WT/Total:** mencakup MAE, RMSE, MAPE, R²
- **Status:** JSON valid ✅

### 2.3 Config PV — `ensemble_config_pv_candidate.json`
- **Method:** `weighted_average`
- **Base models:** ridge, random_forest, xgboost
- **Target:** pv
- **Status:** JSON valid ✅

### 2.4 Config WT — `ensemble_config_wt_candidate.json`
- **Method:** `weighted_average`
- **Base models:** ridge, random_forest, xgboost
- **Target:** wt
- **Status:** JSON valid ✅

### 2.5 Weights — `ensemble_weights_5b1.json`
- **Source:** ensemble_5b1_weighted_average
- **dlinear_included:** false
- **Base models:** ridge, random_forest, xgboost
- **Status:** JSON valid ✅

### 2.6 Report Dokumentasi — `report_implementasi_5b5.md`
- **Ukuran:** 6,156 bytes
- **Status:** File tersedia dengan konten laporan implementasi lengkap ✅

---

## 3. Checklist

| Item | Status |
|---|---|
| Folder candidate tersedia | ✅ Ya |
| Predictions candidate tersedia | ✅ Ya |
| Metrics candidate tersedia | ✅ Ya |
| Config PV tersedia | ✅ Ya |
| Config WT tersedia | ✅ Ya |
| Weights tersedia | ✅ Ya |
| Tidak ada production artifact yang diubah | ✅ Ya (semua file di `output/tmp/ensemble/`) |

---

## 4. Verdict

**PASS** ✅ — Semua file candidate EnsembleWeightedAverage v1 tersedia dan valid.  
Aman untuk lanjut ke **Tahap 5C-2**.

Tidak ada pelanggaran batasan:
- ❌ Tidak training model
- ❌ Tidak membuat ulang ensemble
- ❌ Tidak menulis production artifacts
- ❌ Tidak update leaderboard
- ❌ Tidak update manifest
- ❌ Tidak mengubah endpoint
- ❌ Tidak mengubah `best_model_config.json`
- ❌ Tidak load `.joblib` atau `.pt`
- ❌ Tidak menjalankan proses berat