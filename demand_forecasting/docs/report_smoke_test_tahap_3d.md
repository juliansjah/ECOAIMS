# Laporan Smoke Test Tahap 3D — Endpoint Baseline Backend

**Tanggal:** 2026-05-14  
**Server:** http://127.0.0.1:8008  
**Base Path:** `/api/v1/forecast/supply/baseline`

---

## 1. Hasil Smoke Test per Endpoint

| Endpoint | Status Code | Valid JSON | Model/Data yang Muncul | Masalah | Rekomendasi |
|---|---|---|---:|---|---|
| `/status` | 200 | ✅ Ya | `{"status":"ok","timestamp":"...","version":"..."}` | Tidak ada | - |
| `/leaderboard` | 200 | ✅ Ya | Ridge_PV, Ridge_WT, RandomForest_PV, RandomForest_WT; metrik: MAE, RMSE, R2, MAPE untuk target pv dan wt | ❌ **XGBoost tidak muncul** — hanya 4 model baseline | Integrasikan XGBoost ke leaderboard setelah pipeline supply model siap |
| `/predictions/test` | 200 | ✅ Ya (array 1096 baris) | ridge_pv_pred, ridge_wt_pred, random_forest_pv_pred, random_forest_wt_pred, ridge_total_pred, random_forest_total_pred | ❌ **Tidak ada prediksi XGBoost**; belum ada kolom xgboost_pv_pred / xgboost_wt_pred | Tambahkan prediksi XGBoost setelah model XGBoost di-load di route |
| `/manifest` | 200 | ✅ Ya | Ridge, RandomForest (flat path); 25 fitur; split train/val/test; output ke `baseline_model_leaderboard.csv` dan `test_predictions_baseline.csv` | ❌ **XGBoost tidak disebut** — manifest hanya mencerminkan model baseline flat structure | Perluas manifest untuk mencakup nested structure (pv/, wt/) bila XGBoost diintegrasikan |

---

## 2. Detail Analisis

### 2.1 `/leaderboard`
- **Model muncul:** Ridge_PV, Ridge_WT, RandomForest_PV, RandomForest_WT
- **Model hilang:** XGBoost (tidak ada)
- **Jumlah:** 4 dari 4 baseline model — sesuai `baseline_model_leaderboard.csv`
- **Metrik:** MAE (pv, wt), RMSE (pv, wt), R2 (pv, wt), MAPE (pv, wt)
- **Target:** physical_estimate (pv_physical_kWh_day, wt_physical_kWh_day)
- **Kesesuaian file:** Sesuai dengan `baseline_model_leaderboard.csv` (hanya baseline, belum supply model)

### 2.2 `/predictions/test`
- **Sumber data:** `supply_forecasting/artifacts/test_predictions_baseline.csv`
- **Kolom prediksi:** ridge_pv_pred, random_forest_pv_pred, ridge_wt_pred, random_forest_wt_pred, ridge_total_pred, random_forest_total_pred
- **Kolom aktual:** pv_physical_kWh_day, wt_physical_kWh_day, total_physical_supply_kWh_day
- **XGBoost:** ❌ Belum muncul — tidak ada kolom xgboost_pv_pred / xgboost_wt_pred
- **Jumlah data:** 1096 baris test (2022-01-01 s.d. 2024-12-31)

### 2.3 `/manifest`
- **Model terdaftar:**
  - Ridge_PV → `supply_forecasting/artifacts/model_artifacts/ridge_pv.joblib`
  - Ridge_WT → `supply_forecasting/artifacts/model_artifacts/ridge_wt.joblib`
  - RandomForest_PV → `supply_forecasting/artifacts/model_artifacts/random_forest_pv.joblib`
  - RandomForest_WT → `supply_forecasting/artifacts/model_artifacts/random_forest_wt.joblib`
- **Struktur:** Flat (tidak nested)
- **XGBoost:** ❌ Tidak disebut — nested path `pv/xgboost.joblib` dan `wt/xgboost.joblib` tidak termuat
- **Fitur:** 25 fitur (GHI, suhu, kelembaban, kecepatan angin + rolling window + siklus waktu)
- **Split:** Train 4748 baris, Validation 1096 baris, Test 1096 baris

---

## 3. Verdict

**PARTIAL PASS** ✅⚠️

| Aspek | Status | Keterangan |
|---|---|---|
| Server hidup & stabil | ✅ PASS | Semua endpoint merespons HTTP 200 |
| Valid JSON | ✅ PASS | Semua response valid |
| Tidak ada stack trace | ✅ PASS | Tidak ada error mentah |
| Baseline model lengkap | ✅ PASS | Ridge + Random Forest untuk PV dan WT |
| XGBoost muncul | ❌ FAIL | XGBoost tidak muncul di leaderboard, predictions, maupun manifest |
| Dual structure flat/nested | ❌ FAIL | Manifest hanya mencerminkan flat structure |
| Supply model leaderboard | ⏳ N/A | Belum ada endpoint untuk supply_model_leaderboard.csv |

**Kesimpulan:**  
Endpoint baseline sudah stabil dan siap digunakan. Namun XGBoost belum diintegrasikan ke route baseline. XGBoost adalah bagian dari pipeline supply model (nested), bukan baseline. Perlu endpoint terpisah atau perluasan route baseline untuk memuat model XGBoost dari nested path.

**Langkah selanjutnya:**
1. Buat route terpisah untuk supply model (termasuk XGBoost) — atau perluas manifest untuk nested structure
2. Pastikan `/predictions/test` bisa menyertakan prediksi XGBoost dari `best_model_test_predictions.csv`
3. Pastikan `/leaderboard` bisa memuat supply model dari `supply_model_leaderboard.csv`
4. Verifikasi XGBoost artifact di `supply_forecasting/artifacts/model_artifacts/pv/xgboost.joblib` dan `wt/xgboost.joblib`