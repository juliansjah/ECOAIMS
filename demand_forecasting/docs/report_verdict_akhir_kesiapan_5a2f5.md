# Tahap 5A-2F-5 — Verdict Akhir Kesiapan Predictions untuk Ensemble

**Timestamp:** 2026-05-15 08:04 WIB
**Dasar:** 5A-2F-1 (kesiapan file), 5A-2F-2 (alignment tanggal), 5A-2F-3 (format gabungan), 5A-2F-4 (aturan & caveat)

---

## Ringkasan Kesiapan Prediction Files

| Model | File | Row Count | Date Range | PV Pred Column | WT Pred Column | NaN Issue | Negative Final Pred | Status |
|---|---|---|---|---|---|---|---|---|
| **Ridge** | `ridge_test_predictions.csv` | 1.096 | 2022-01-01 — 2024-12-31 | `pv_ridge_pred` | `wt_ridge_pred` | ✅ None | ✅ None | ✅ **Siap** |
| **Random Forest** | `random_forest_test_predictions.csv` | 1.096 | 2022-01-01 — 2024-12-31 | `pv_rf_pred` | `wt_rf_pred` | ✅ None | ✅ None | ✅ **Siap** |
| **XGBoost** | `xgboost_test_predictions.csv` | 1.096 | 2022-01-01 — 2024-12-31 | `pv_xgb_pred` | `wt_xgb_pred` | ✅ None | ✅ None | ✅ **Siap** |
| **DLinear** | `dlinear_test_predictions.csv` | 1.066 | 2022-01-31 — 2024-12-31 | `pv_dlinear_pred` | `wt_dlinear_pred` | ✅ None | ✅ None | ⚠️ **Siap dgn caveat** |

---

## Ringkasan Alignment Tanggal

| Aspek | Nilai |
|---|---|
| Ridge/RF/XGB row count | 1.096 rows (2022-01-01 s.d. 2024-12-31) |
| DLinear row count | 1.066 rows (2022-01-31 s.d. 2024-12-31) |
| Penyebab selisih 30 rows | DLinear window_size=30, tidak bisa memprediksi 30 hari pertama |
| Common aligned dataset | **1.066 rows** |
| Common date range | **2022-01-31 s.d. 2024-12-31** |
| Inner join by date | ✅ **Wajib** |
| Sort by date | ✅ **Wajib** |

---

## Ringkasan Format Gabungan yang Direkomendasikan

### Kolom Minimal (11 kolom)

| # | Kolom | Sumber |
|---:|---:|---|
| 1 | `date` | Join key |
| 2 | `pv_actual` | Ridge/RF/XGB → `pv_actual_or_target`, DLinear → `pv_actual` |
| 3 | `wt_actual` | Ridge/RF/XGB → `wt_actual_or_target`, DLinear → `wt_actual` |
| 4 | `pv_ridge_pred` | Ridge |
| 5 | `pv_random_forest_pred` | Random Forest (dari `pv_rf_pred`) |
| 6 | `pv_xgboost_pred` | XGBoost |
| 7 | `pv_dlinear_pred` | DLinear (final clipped) |
| 8 | `wt_ridge_pred` | Ridge |
| 9 | `wt_random_forest_pred` | Random Forest (dari `wt_rf_pred`) |
| 10 | `wt_xgboost_pred` | XGBoost |
| 11 | `wt_dlinear_pred` | DLinear (final clipped) |

### Kolom Opsional (5 kolom total)

| # | Kolom | Formula |
|---:|---:|---|
| 12 | `total_actual` | `pv_actual` + `wt_actual` |
| 13 | `total_ridge_pred` | `pv_ridge_pred` + `wt_ridge_pred` |
| 14 | `total_random_forest_pred` | `pv_random_forest_pred` + `wt_random_forest_pred` |
| 15 | `total_xgboost_pred` | `pv_xgboost_pred` + `wt_xgboost_pred` |
| 16 | `total_dlinear_pred` | `pv_dlinear_pred` + `wt_dlinear_pred` |

---

## Ringkasan Aturan Wajib

| No | Aturan | Keterangan |
|---:|---:|---|
| 1 | Gunakan `date` sebagai join key utama | Bukan indeks baris |
| 2 | Inner join antar 4 prediction files | Hanya tanggal yang ada di semua file |
| 3 | Sort by `date` setelah join | Strictly ascending |
| 4 | Jangan andalkan urutan row mentah CSV | Urutan bisa berubah di masa depan |
| 5 | Jangan gunakan raw DLinear predictions | `pv_dlinear_pred_raw` dan `wt_dlinear_pred_raw` belum di-post-process |
| 6 | Hanya pakai DLinear final clipped predictions | `pv_dlinear_pred` dan `wt_dlinear_pred` |
| 7 | Evaluasi Ensemble pakai common 1.066 rows | Agar fair untuk semua model |

---

## Ringkasan Caveat untuk 5A-3

| No | Caveat | Dampak |
|---:|---:|---|
| 1 | **DLinear belum otomatis jadi input Ensemble** | Keputusan final tergantung metrics di 5A-3. Jika PV sMAPE DLinear kompetitif → masukkan; jika lemah → hanya sebagai pembanding |
| 2 | **WT sMAPE DLinear tidak boleh jadi satu-satunya dasar** | Data WT zero-inflated → sMAPE bisa menyesatkan. Gunakan MAE, RMSE, R², inspeksi visual |
| 3 | **Ridge/RF/XGB kehilangan 30 rows pertama** | Jika Ensemble menyertakan DLinear, data 2022-01-01 s.d. 2022-01-30 hilang. Jika rentang ini kritis, pertimbangkan eksklusi DLinear |
| 4 | **Jika DLinear metrics terlalu lemah** | Opsi aman: DLinear hanya sebagai pembanding, bukan input Ensemble. Ensemble hanya dari Ridge/RF/XGB dengan 1.096 rows penuh |

---

## Tabel Status Akhir

| Area | Status | Catatan |
|---|---|---:|---:|
| **Prediction files** | ✅ **Siap** | Keempat file tersedia, memiliki kolom `date`, tanpa NaN, tanpa negatif |
| **Alignment tanggal** | ✅ **Siap dengan catatan** | DLinear kehilangan 30 hari pertama, common 1.066 rows, inner join + sort wajib |
| **Format gabungan** | ✅ **Siap** | 11 kolom minimal + 5 opsional sudah dirancang |
| **Aturan implementasi** | ✅ **Siap** | 8 aturan wajib tercatat |
| **Caveat** | ⚠️ **Ada (4 poin)** | Semua caveat harus dibawa ke tahap 5A-3 |

---

## Checklist Akhir

| Item | Status |
|---|---|
| Ridge predictions siap | ✅ Ya |
| Random Forest predictions siap | ✅ Ya |
| XGBoost predictions siap | ✅ Ya |
| DLinear predictions siap | ✅ Ya, dengan caveat (metrics 5A-3 menentukan inclusion) |
| Common aligned rows = 1.066 | ✅ Ya |
| Inner join by date wajib | ✅ Ya |
| Sort by date wajib | ✅ Ya |
| Format gabungan siap | ✅ Ya |
| Tidak ada file/artifact baru dibuat | ✅ Ya |
| Tidak ada Ensemble/training dilakukan | ✅ Ya |
| Caveat dibawa ke 5A-3 | ✅ Ya (4 caveat) |

---

## Verdict Akhir

**PARTIAL PASS** ⚠️

- ✅ Prediction files dari Ridge, Random Forest, XGBoost, dan DLinear **siap digunakan** untuk tahap berikutnya.
- ⚠️ **DLinear statusnya conditional** — keputusan inclusion sebagai input Ensemble akan ditentukan pada **Tahap 5A-3** berdasarkan audit metrics dan evaluasi kandidat base models.
- ✅ Alignment, format gabungan, dan aturan implementasi sudah terdokumentasi lengkap.

### Rekomendasi Lanjut ke 5A-3

**LANJUT ke Tahap 5A-3 — Audit Metrics dan Kandidat Base Models** ✅

Dengan keputusan khusus:
1. **Evaluasi individual metrics** untuk keempat model pada common 1.066 dataset.
2. **Tentukan status DLinear**: apakah layak sebagai input Ensemble atau hanya pembanding.
3. **Gunakan multiple metrics** (sMAPE, MAE, RMSE, R²) — jangan hanya sMAPE, khususnya untuk WT yang zero-inflated.
4. **Jika DLinear di-eksklusi** dari Ensemble, maka:
   - Ridge/RF/XGB dapat menggunakan full 1.096 rows tanpa perlu inner join dengan DLinear.
   - Format gabungan cukup dengan 3 model (8 kolom minimal + 4 total opsional).
5. **Jika DLinear di-include** dalam Ensemble, patuhi aturan alignment: inner join, sort, 1.066 rows.