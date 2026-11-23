# Tahap 5A-2F-3 — Desain Format Gabungan Predictions untuk Ensemble

**Timestamp:** 2026-05-15 08:01 WIB
**Dasar:** Hasil audit 5A-2F-1 (kesiapan file), 5A-2F-2 (alignment tanggal)

---

## 1. Kolom Minimal Format Gabungan

| # | Kolom | Sumber | Tipe | Deskripsi |
|---:|---:|---:|---:|---|
| 1 | `date` | Common key (inner join) | date | Tanggal prediksi, format YYYY-MM-DD |
| 2 | `pv_actual` | Ridge/RF/XGB → `pv_actual_or_target`, DLinear → `pv_actual` | float | Nilai aktual PV (sama di semua file) |
| 3 | `wt_actual` | Ridge/RF/XGB → `wt_actual_or_target`, DLinear → `wt_actual` | float | Nilai aktual WT (sama di semua file) |
| 4 | `pv_ridge_pred` | Ridge → `pv_ridge_pred` | float | Prediksi PV dari Ridge |
| 5 | `pv_random_forest_pred` | Random Forest → `pv_rf_pred` | float | Prediksi PV dari Random Forest |
| 6 | `pv_xgboost_pred` | XGBoost → `pv_xgb_pred` | float | Prediksi PV dari XGBoost |
| 7 | `pv_dlinear_pred` | DLinear → `pv_dlinear_pred` | float | Prediksi PV dari DLinear (final, bukan raw) |
| 8 | `wt_ridge_pred` | Ridge → `wt_ridge_pred` | float | Prediksi WT dari Ridge |
| 9 | `wt_random_forest_pred` | Random Forest → `wt_rf_pred` | float | Prediksi WT dari Random Forest |
| 10 | `wt_xgboost_pred` | XGBoost → `wt_xgb_pred` | float | Prediksi WT dari XGBoost |
| 11 | `wt_dlinear_pred` | DLinear → `wt_dlinear_pred` | float | Prediksi WT dari DLinear (final, bukan raw) |

**Total kolom minimal: 11 kolom**

---

## 2. Kolom Tambahan Opsional (Total Aggregates)

Jika total actual/prediction per hari dibutuhkan untuk evaluasi atau sebagai fitur Ensemble, rekomendasikan kolom tambahan berikut:

| # | Kolom | Sumber | Tipe | Deskripsi |
|---:|---:|---:|---:|---|
| 12 | `total_actual` | `pv_actual` + `wt_actual` | float | Total aktual PV + WT |
| 13 | `total_ridge_pred` | `pv_ridge_pred` + `wt_ridge_pred` | float | Total prediksi Ridge |
| 14 | `total_random_forest_pred` | `pv_random_forest_pred` + `wt_random_forest_pred` | float | Total prediksi Random Forest |
| 15 | `total_xgboost_pred` | `pv_xgboost_pred` + `wt_xgboost_pred` | float | Total prediksi XGBoost |
| 16 | `total_dlinear_pred` | `pv_dlinear_pred` + `wt_dlinear_pred` | float | Total prediksi DLinear |

**Total kolom dengan opsional: 16 kolom**

> 📌 **Catatan:** Kolom total dapat dihitung ulang saat runtime dari kolom PV + WT, sehingga penyimpanan bersifat opsional. Disarankan tetap disertakan untuk kemudahan akses dan debugging.

---

## 3. Spesifikasi Join & Alignment

| Parameter | Nilai |
|---:|---|
| **Join key** | `date` |
| **Join method** | Inner join (hanya tanggal yang ada di keempat file) |
| **Expected row count** | **1.066 baris** |
| **Expected date range** | **2022-01-31** s.d. **2024-12-31** |
| **Sort order** | Ascending by `date` (wajib untuk konsistensi urutan kronologis) |

### Diagram Alur Pembuatan File Gabungan

```
ridge_test_predictions.csv  ──┐
random_forest_test_predictions.csv  ──┤
xgboost_test_predictions.csv  ──┤──► inner join on date ──► sort by date ──► ensemble_input.csv
dlinear_test_predictions.csv  ──┘        (1.066 rows)
```

---

## 4. Catatan Penting

### 4.1. Raw DLinear Predictions Tidak Digunakan
- DLinear memiliki dua kolom prediksi: `pv_dlinear_pred_raw` dan `pv_dlinear_pred` (setelah scaling inverse / post-processing).
- **Kolom yang digunakan untuk Ensemble adalah `pv_dlinear_pred` dan `wt_dlinear_pred`** (final predictions yang sudah di-post-process).
- Kolom `pv_dlinear_pred_raw` dan `wt_dlinear_pred_raw` **tidak perlu** disertakan dalam file gabungan.

### 4.2. Naming Convention
- Ridge: `pv_ridge_pred`, `wt_ridge_pred`
- Random Forest: `pv_random_forest_pred`, `wt_random_forest_pred` (menggunakan nama panjang untuk konsistensi di kode)
- XGBoost: `pv_xgboost_pred`, `wt_xgboost_pred`
- DLinear: `pv_dlinear_pred`, `wt_dlinear_pred`

> ⚠️ **Catatan:** Kolom sumber di file Random Forest menggunakan prefix `rf` (`pv_rf_pred`, `wt_rf_pred`), tetapi pada file gabungan direkomendasikan menggunakan nama panjang `random_forest` untuk kejelasan.

### 4.3. Kolom Actual
- Ridge, Random Forest, XGBoost menggunakan nama kolom `pv_actual_or_target` dan `wt_actual_or_target`.
- DLinear menggunakan `pv_actual` dan `wt_actual`.
- Pada file gabungan, diseragamkan menjadi `pv_actual` dan `wt_actual` (nilainya identik antar file pada tanggal yang sama).

### 4.4. Pengecekan Pasca-Join
Setelah inner join dan sort, lakukan validasi:
1. Row count == 1.066 ✅
2. Date range: min == 2022-01-31, max == 2024-12-31 ✅
3. Tidak ada null/NaN di kolom prediksi ✅
4. Urutan date strictly ascending ✅
5. Setiap baris memiliki representasi dari keempat model ✅

---

## 5. Contoh Struktur File Gabungan (Desain)

```
date,pv_actual,wt_actual,pv_ridge_pred,pv_random_forest_pred,pv_xgboost_pred,pv_dlinear_pred,wt_ridge_pred,wt_random_forest_pred,wt_xgboost_pred,wt_dlinear_pred,total_actual,total_ridge_pred,total_random_forest_pred,total_xgboost_pred,total_dlinear_pred
2022-01-31,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0
...
2024-12-31,...
```

---

## Checklist

| Item | Status |
|---|---|
| Daftar kolom minimal (11 kolom) | ✅ Selesai |
| Daftar kolom tambahan opsional (5 kolom total) | ✅ Selesai |
| Join key = `date` | ✅ Selesai |
| Expected row count = 1.066 | ✅ Selesai |
| Expected date range = 2022-01-31 s.d. 2024-12-31 | ✅ Selesai |
| Raw DLinear predictions tidak digunakan | ✅ Selesai — hanya `pv_dlinear_pred` / `wt_dlinear_pred` |
| Tidak ada file/artifact baru dibuat | ✅ Ya — hanya laporan desain |
| Tidak ada model training | ✅ Ya |
| Tidak ada ensemble dibuat | ✅ Ya |

---

## Verdict

**PASS** ✅

- ✅ Format gabungan 11 kolom minimal sudah siap.
- ✅ Kolom tambahan opsional (5 kolom total) sudah direkomendasikan.
- ✅ Inner join by `date`, sort by `date`, 1.066 rows, rentang 2022-01-31 s.d. 2024-12-31.
- ✅ Raw DLinear predictions (`_raw`) tidak digunakan.
- ✅ Aman lanjut ke **Tahap 5A-2F-4** (implementasi pembuatan file gabungan inner join).