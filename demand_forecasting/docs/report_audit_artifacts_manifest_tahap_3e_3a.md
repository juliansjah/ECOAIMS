# Laporan Audit Artifact Supply Manifest — Tahap 3E-3A

**Tanggal:** 2026-05-14 20:05 WIB  
**Tujuan:** Audit ketersediaan artifact untuk endpoint supply manifest baru (`/api/v1/forecast/supply/manifest`)  
**Aturan:** Tidak ada perubahan kode, tidak ada file baru, tidak ada training/load model

---

## 1. Ringkasan Ketersediaan Artifact

### 1.1 Leaderboard

| Artifact | Status | Size (bytes) | Role | Model | Target |
|---|---|---|---|---|---|
| `supply_model_leaderboard.csv` | ✅ ADA | 686 | leaderboard | semua | both |

### 1.2 Metrics

| Artifact | Status | Size (bytes) | Role | Model | Target |
|---|---|---|---|---|---|
| `ridge_metrics.json` | ✅ ADA | 1.379 | metrics | Ridge | both |
| `random_forest_metrics.json` | ✅ ADA | 1.593 | metrics | RandomForestRegressor | both |
| `xgboost_metrics.json` | ✅ ADA | 1.732 | metrics | XGBRegressor | both |

### 1.3 Predictions

| Artifact | Status | Size (bytes) | Role | Model | Target |
|---|---|---|---|---|---|
| `ridge_test_predictions.csv` | ✅ ADA | 107.699 | predictions | Ridge | both |
| `random_forest_test_predictions.csv` | ✅ ADA | 118.703 | predictions | RandomForestRegressor | both |
| `xgboost_test_predictions.csv` | ✅ ADA | 90.073 | predictions | XGBRegressor | both |
| `best_model_test_predictions.csv` | ✅ ADA | 106.968 | predictions | BestModel | both |

### 1.4 Model Artifacts (nested: `model_artifacts/pv/` dan `model_artifacts/wt/`)

| Artifact | Status | Size (bytes) | Role | Model | Target |
|---|---|---|---|---|---|
| `model_artifacts/pv/ridge.joblib` | ✅ ADA | 2.105 | model | Ridge | pv |
| `model_artifacts/pv/random_forest.joblib` | ✅ ADA | 12.988.806 | model | RandomForestRegressor | pv |
| `model_artifacts/pv/xgboost.joblib` | ✅ ADA | 453.920 | model | XGBRegressor | pv |
| `model_artifacts/wt/ridge.joblib` | ✅ ADA | 2.105 | model | Ridge | wt |
| `model_artifacts/wt/random_forest.joblib` | ✅ ADA | 4.160.454 | model | RandomForestRegressor | wt |
| `model_artifacts/wt/xgboost.joblib` | ✅ ADA | 389.728 | model | XGBRegressor | wt |

---

## 2. Temuan Lain

### 2.1 File tambahan di `supply_forecasting/artifacts/` (tidak termasuk scope audit, tapi tercatat)

| File | Size | Catatan |
|---|---|---|
| `baseline_model_leaderboard.csv` | 1.5K | Baseline (di luar scope manifest baru) |
| `baseline_training_manifest.json` | 2.6K | Baseline (di luar scope manifest baru) |
| `batch_supply_predictions_smoke.csv` | 661K | Batch predictions, tidak termasuk scope |
| `best_model_config.json` | 423B | Config best model |
| `canonical_supply_daily.csv` | 3.8M | Data harian, bukan artifact model |
| `canonical_supply_daily.parquet` | 1.5M | Data harian, bukan artifact model |
| `random_forest_feature_importance_pv.csv` | 1.4K | Feature importance, opsional |
| `random_forest_feature_importance_wt.csv` | 1.4K | Feature importance, opsional |
| `supply_data_manifest.json` | 3.2K | Manifest data, bukan artifact model |
| `test_predictions_baseline.csv` | 160K | Baseline predictions, di luar scope |
| `training_data_manifest.json` | 1.8K | Manifest training data |
| `xgboost_feature_importance_pv.csv` | 1.4K | Feature importance, opsional |
| `xgboost_feature_importance_wt.csv` | 1.4K | Feature importance, opsional |

### 2.2 File `.joblib` di `model_artifacts/` (level atas, tidak nested)

Terdapat 4 file `.joblib` di `model_artifacts/` (bukan di subfolder `pv/`/`wt/`):
- `model_artifacts/random_forest_pv.joblib` (9.4M)
- `model_artifacts/random_forest_wt.joblib` (2.6M)
- `model_artifacts/ridge_pv.joblib` (1.6K)
- `model_artifacts/ridge_wt.joblib` (1.6K)

File-file ini kemungkinan merupakan duplikat atau hasil baseline training. **Tidak perlu dimasukkan ke manifest** karena path yang konsisten adalah `model_artifacts/{target}/{model}.joblib`.

---

## 3. Analisis

### 3.1 Artifact yang tersedia (14/14) ✅
**Semua 14 artifact yang diaudit tersedia dengan baik.**

### 3.2 Artifact yang tidak tersedia ❌
Tidak ada. Semua artifact yang diperiksa ada.

### 3.3 Artifact ukuran 0 byte
Tidak ada. Semua artifact memiliki ukuran > 0.

### 3.4 Daftar model lengkap PV dan WT

| Model | PV (path) | WT (path) |
|---|---|---|
| Ridge | `model_artifacts/pv/ridge.joblib` (2,1K) | `model_artifacts/wt/ridge.joblib` (2,1K) |
| RandomForestRegressor | `model_artifacts/pv/random_forest.joblib` (12,9M) | `model_artifacts/wt/random_forest.joblib` (4,2M) |
| XGBRegressor | `model_artifacts/pv/xgboost.joblib` (454K) | `model_artifacts/wt/xgboost.joblib` (390K) |

### 3.5 Apakah aman membuat loader manifest ringan?

**Ya, sangat aman.** Alasan:

1. **Kelengkapan 100%** — seluruh 14 artifact yang dibutuhkan tersedia.
2. **Konsistensi path** — semua artifact mengikuti pola path yang konsisten dan dapat diprediksi.
3. **Tidak ada ukuran 0** — semua file memiliki konten.
4. **Data pendukung lengkap** — leaderboard, metrics, predictions, dan model artifacts semuanya tersedia untuk ketiga model (Ridge, RandomForest, XGBoost) dan kedua target (PV, WT).
5. **Best model predictions tersedia** — `best_model_test_predictions.csv` (107KB) bisa digunakan untuk validasi output.

### 3.6 Rekomendasi untuk loader manifest

Loader manifest ringan (file `supply_forecasting/loader_manifest.py`) yang sudah ada perlu:
- Membaca daftar file di `model_artifacts/` secara dinamis, atau
- Menggunakan konfigurasi statis yang mencantumkan ketiga model × 2 target = 6 path `.joblib`
- Menyediakan endpoint REST yang mengembalikan daftar artifact dengan metadata (path, size, role, model_name, target)

Structural path pattern:
```
artifacts/
├── supply_model_leaderboard.csv         # leaderboard
├── ridge_metrics.json                    # metrics: Ridge
├── random_forest_metrics.json            # metrics: RF
├── xgboost_metrics.json                  # metrics: XGB
├── ridge_test_predictions.csv            # predictions: Ridge
├── random_forest_test_predictions.csv    # predictions: RF
├── xgboost_test_predictions.csv          # predictions: XGB
├── best_model_test_predictions.csv       # predictions: BestModel
└── model_artifacts/
    ├── pv/
    │   ├── ridge.joblib                  # model: Ridge, PV
    │   ├── random_forest.joblib          # model: RF, PV
    │   └── xgboost.joblib               # model: XGB, PV
    └── wt/
        ├── ridge.joblib                  # model: Ridge, WT
        ├── random_forest.joblib          # model: RF, WT
        └── xgboost.joblib               # model: XGB, WT
```

---

## 4. Kesimpulan

| Kriteria | Hasil |
|---|---|
| Total artifact diaudit | 14 |
| Tersedia | **14 (100%)** ✅ |
| Tidak tersedia | **0** ❌ |
| Ukuran 0 byte | **0** ❌ |
| Model PV lengkap | ✅ Ridge, RF, XGB |
| Model WT lengkap | ✅ Ridge, RF, XGB |
| Aman lanjut loader manifest | ✅ **Ya, aman** |

**Status: SIAP melanjutkan ke tahap implementasi loader manifest ringan.**