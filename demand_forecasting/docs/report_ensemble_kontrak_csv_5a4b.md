# Tahap 5A-4B — Desain Kontrak Predictions CSV Ensemble

**Timestamp:** 2026-05-15 08:15 WIB
**Sumber:**
- `docs/report_ensemble_nama_metode_5a4a.md` (5A-4A: nama & metode)
- `docs/report_format_gabungan_ensemble_5a2f3.md` (5A-2F-3: format gabungan)
- `docs/report_alignment_ringkasan_5a2e5.md` (5A-2E-5: alignment tanggal)

**Artifact target (akan dibuat di tahap implementasi):**
`supply_forecasting/artifacts/ensemble_test_predictions.csv`

---

## 1. Kolom Wajib (Minimal)

| Kolom | Wajib/Opsional | Sumber | Catatan |
|---|---|---|---|
| `date` | Wajib | Inner join keempat base model | Format YYYY-MM-DD, key utama alignment |
| `pv_actual` | Wajib | Ridge/RF/XGB → `pv_actual_or_target` | Diseragamkan jadi `pv_actual`; nilai sama di semua file |
| `wt_actual` | Wajib | Ridge/RF/XGB → `wt_actual_or_target` | Diseragamkan jadi `wt_actual`; nilai sama di semua file |
| `total_actual` | Wajib | `pv_actual` + `wt_actual` | Dihitung langsung dari dua kolom actual |
| `pv_ensemble_pred` | Wajib | Inverse RMSE weighted average dari base models PV | Output Ensemble untuk PV |
| `wt_ensemble_pred` | Wajib | Inverse RMSE weighted average dari base models WT | Output Ensemble untuk WT |
| `total_ensemble_pred` | Wajib | `pv_ensemble_pred` + `wt_ensemble_pred` | Total supply = PV Ensemble + WT Ensemble |

**Total kolom wajib: 7 kolom**

---

## 2. Kolom Audit/Debug (Base Model Predictions)

| Kolom | Wajib/Opsional | Sumber | Catatan |
|---|---|---|---|
| `pv_ridge_pred` | Disarankan | Ridge → `pv_ridge_pred` | Ridge PV prediction |
| `pv_random_forest_pred` | Disarankan | Random Forest → `pv_rf_pred` | Dinamai ulang dari `pv_rf_pred` ke `pv_random_forest_pred` untuk konsistensi |
| `pv_xgboost_pred` | Disarankan | XGBoost → `pv_xgb_pred` | Dinamai ulang dari `pv_xgb_pred` ke `pv_xgboost_pred` untuk konsistensi |
| `wt_ridge_pred` | Disarankan | Ridge → `wt_ridge_pred` | Ridge WT prediction |
| `wt_random_forest_pred` | Disarankan | Random Forest → `wt_rf_pred` | Dinamai ulang dari `wt_rf_pred` ke `wt_random_forest_pred` |
| `wt_xgboost_pred` | Disarankan | XGBoost → `wt_xgb_pred` | Dinamai ulang dari `wt_xgb_pred` ke `wt_xgboost_pred` |

**Total kolom audit/debug: 6 kolom**

> Kolom audit memungkinkan verifikasi bahwa weighted average dihitung dengan benar, debugging bobot, dan analisis kontribusi tiap base model.

---

## 3. Kolom Opsional DLinear Comparator

| Kolom | Wajib/Opsional | Sumber | Catatan |
|---|---|---|---|
| `pv_dlinear_pred` | Opsional | DLinear → `pv_dlinear_pred` | Hanya final prediction (bukan raw) |
| `wt_dlinear_pred` | Opsional | DLinear → `wt_dlinear_pred` | Hanya final prediction (bukan raw) |
| `total_dlinear_pred` | Opsional | `pv_dlinear_pred` + `wt_dlinear_pred` | Total DLinear supply |

**Total kolom opsional DLinear: 3 kolom**

---

## 4. Status DLinear

| Item | Keputusan |
|---|---|
| **Masuk base model?** | ❌ Tidak — DLinear tidak masuk perhitungan bobot Ensemble tahap awal |
| **Masuk file CSV?** | ✅ Ya, opsional — sebagai comparator di kolom terpisah |
| **Bobot ensemble?** | ❌ Tidak dihitung — bobot hanya dari Ridge, XGBRegressor, RandomForestRegressor |
| **Perubahan status di masa depan?** | Mungkin — jika nanti diputuskan DLinear layak, kontrak CSV tidak perlu berubah karena kolom sudah tersedia |

---

## 5. Spesifikasi Alignment

| Parameter | Nilai |
|---|---|
| **File artifact** | `supply_forecasting/artifacts/ensemble_test_predictions.csv` |
| **Join key** | `date` |
| **Join method** | Inner join by `date` |
| **Expected row count** | **1.066 baris** |
| **Expected date min** | **2022-01-31** |
| **Expected date max** | **2024-12-31** |
| **Sort strategy** | **Ascending by `date`** (wajib, jangan andalkan urutan row mentah) |

### Diagram Alur

```
ridge_test_predictions.csv  ──┐
random_forest_test_predictions.csv  ──┤──► inner join on date ──► sort by date ──►
xgboost_test_predictions.csv  ──┤                              ensemble_test_predictions.csv
                               │                              (1.066 rows, 7+6+3 = 16 kolom)
dlinear_test_predictions.csv  ──┘
```

---

## 6. Caveat Penting

### 6.1. DLinear Tidak Masuk Bobot Awal
- DLinear disertakan dalam CSV **hanya untuk keperluan komparasi** di leaderboard/report.
- Bobot Ensemble (`pv_ensemble_pred`, `wt_ensemble_pred`) dihitung **tanpa** DLinear.
- Jika di masa depan DLinear dinilai layak menjadi base model, perubahan hanya pada kalkulasi bobot — struktur CSV sudah siap menampungnya.

### 6.2. Raw DLinear Predictions Tidak Digunakan
- Hanya final predictions (`pv_dlinear_pred`, `wt_dlinear_pred`) yang disertakan.
- Kolom `pv_dlinear_pred_raw` dan `wt_dlinear_pred_raw` **tidak perlu** dimasukkan.

### 6.3. Naming Convention
- Semua kolom menggunakan **snake_case**.
- Nama model ditulis panjang untuk kejelasan: `random_forest` (bukan `rf`), `xgboost` (bukan `xgb`).
- Konsisten dengan format yang sudah ditetapkan di 5A-2F-3.

### 6.4. Validasi Pasca-Pembuatan
Setelah file dibuat, wajib divalidasi:
1. ✅ Row count == 1.066
2. ✅ Date range: min == 2022-01-31, max == 2024-12-31
3. ✅ Tidak ada null/NaN di kolom prediksi base model
4. ✅ Urutan date strictly ascending
5. ✅ Total actual = pv_actual + wt_actual (tidak ada mismatch)

---

## 7. Ringkasan Semua Kolom

| # | Kolom | Wajib/Opsional | Kategori |
|---|---|---|---|
| 1 | `date` | Wajib | Minimal |
| 2 | `pv_actual` | Wajib | Minimal |
| 3 | `wt_actual` | Wajib | Minimal |
| 4 | `total_actual` | Wajib | Minimal |
| 5 | `pv_ensemble_pred` | Wajib | Minimal |
| 6 | `wt_ensemble_pred` | Wajib | Minimal |
| 7 | `total_ensemble_pred` | Wajib | Minimal |
| 8 | `pv_ridge_pred` | Disarankan | Audit/Debug |
| 9 | `pv_random_forest_pred` | Disarankan | Audit/Debug |
| 10 | `pv_xgboost_pred` | Disarankan | Audit/Debug |
| 11 | `wt_ridge_pred` | Disarankan | Audit/Debug |
| 12 | `wt_random_forest_pred` | Disarankan | Audit/Debug |
| 13 | `wt_xgboost_pred` | Disarankan | Audit/Debug |
| 14 | `pv_dlinear_pred` | Opsional | DLinear Comparator |
| 15 | `wt_dlinear_pred` | Opsional | DLinear Comparator |
| 16 | `total_dlinear_pred` | Opsional | DLinear Comparator |

**Total maksimal: 16 kolom** (7 wajib + 6 disarankan + 3 opsional)

---

## 8. Contoh Baris CSV (Desain)

```
date,pv_actual,wt_actual,total_actual,pv_ensemble_pred,wt_ensemble_pred,total_ensemble_pred,pv_ridge_pred,pv_random_forest_pred,pv_xgboost_pred,wt_ridge_pred,wt_random_forest_pred,wt_xgboost_pred,pv_dlinear_pred,wt_dlinear_pred,total_dlinear_pred
2022-01-31,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0
...
2024-12-31,...
```

---

## Checklist

| Item | Status |
|---|---|
| Kolom minimal (7) ditentukan | ✅ `date`, `pv_actual`, `wt_actual`, `total_actual`, `pv_ensemble_pred`, `wt_ensemble_pred`, `total_ensemble_pred` |
| Kolom audit/debug (6) ditentukan | ✅ 3 PV + 3 WT predictions dari Ridge, RF, XGB |
| Kolom opsional DLinear (3) ditentukan | ✅ `pv_dlinear_pred`, `wt_dlinear_pred`, `total_dlinear_pred` |
| Expected row count = 1.066 | ✅ |
| Expected date range = 2022-01-31 s.d. 2024-12-31 | ✅ |
| Join strategy = inner join by date | ✅ |
| Sort strategy = ascending by date | ✅ |
| DLinear tidak masuk perhitungan bobot | ✅ Tercatat |
| DLinear tetap sebagai comparator | ✅ Kolom opsional tersedia |
| Tidak ada file CSV Ensemble dibuat | ✅ Hanya dokumen desain |
| Tidak ada training/predictions Ensemble | ✅ |
| Tidak ada artifacts baru dibuat | ✅ |
| Tidak ada leaderboard/manifest/endpoint diubah | ✅ |

---

## Verdict

**PASS** ✅ — Kontrak predictions CSV untuk `EnsembleWeightedAverage` siap. Aman lanjut ke **Tahap 5A-4C**.