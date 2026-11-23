# Laporan Validasi Model Artifacts — Tahap 3C-3

**Waktu Validasi:** 14 Mei 2026 19:36 WIB  
**Task:** Validasi metadata file model tanpa load berat

---

## 1. Model Artifacts Flat (`model_artifacts/`)

| File | Size | Modified | Target | Content Type (load test) |
|---|---|---|---|---|
| `ridge_pv.joblib` | 1.689 KB | 14 Mei 07:56 | PV | `dict` (parameter dict) |
| `ridge_wt.joblib` | 1.689 KB | 14 Mei 07:56 | WT | `dict` (parameter dict) |
| `random_forest_pv.joblib` | 9,896,850 B (~9.9 MB) | 14 Mei 07:56 | PV | Random Forest (tidak di-load) |
| `random_forest_wt.joblib` | 2,731,986 B (~2.7 MB) | 14 Mei 07:56 | WT | Random Forest (tidak di-load) |

> **Flat Ridge** → tipe `dict` (bukan `Pipeline`), kemungkinan hanya berisi parameter / koefisien model.

---

## 2. Model Artifacts Nested (`model_artifacts/pv/` & `model_artifacts/wt/`)

### `pv/`

| File | Size | Modified | Content Type (load test) |
|---|---|---|---|
| `ridge.joblib` | 2.105 KB | 13 Mei 19:46 | `Pipeline` (sklearn Pipeline) |
| `random_forest.joblib` | 12,988,806 B (~13.0 MB) | 13 Mei 20:15 | Random Forest (tidak di-load) |
| `xgboost.joblib` | 453,920 B (~454 KB) | 13 Mei 20:37 | XGBoost (tidak di-load) |

### `wt/`

| File | Size | Modified | Content Type (load test) |
|---|---|---|---|
| `ridge.joblib` | 2.105 KB | 13 Mei 19:46 | `Pipeline` (sklearn Pipeline) |
| `random_forest.joblib` | 4,160,454 B (~4.2 MB) | 13 Mei 20:15 | Random Forest (tidak di-load) |
| `xgboost.joblib` | 389,728 B (~390 KB) | 13 Mei 20:37 | XGBoost (tidak di-load) |

> **Nested Ridge** → tipe `Pipeline` (sklearn Pipeline lengkap dengan preprocessing).

---

## 3. Duplikasi Flat vs Nested

| Model | Flat | Nested | Duplikasi? | Catatan |
|---|---|---|---|---|
| Ridge PV | ✅ `ridge_pv.joblib` (dict) | ✅ `pv/ridge.joblib` (Pipeline) | ✅ YA — beda tipe! | Flat = dict, Nested = Pipeline |
| Ridge WT | ✅ `ridge_wt.joblib` (dict) | ✅ `wt/ridge.joblib` (Pipeline) | ✅ YA — beda tipe! | Flat = dict, Nested = Pipeline |
| RF PV | ✅ `random_forest_pv.joblib` (9.9 MB) | ✅ `pv/random_forest.joblib` (13.0 MB) | ✅ YA — beda ukuran! | Berbeda ukuran → kemungkinan training berbeda |
| RF WT | ✅ `random_forest_wt.joblib` (2.7 MB) | ✅ `wt/random_forest.joblib` (4.2 MB) | ✅ YA — beda ukuran! | Berbeda ukuran → kemungkinan training berbeda |
| XGBoost PV | ❌ Tidak ada | ✅ `pv/xgboost.joblib` | ❌ Tidak | Hanya di nested |
| XGBoost WT | ❌ Tidak ada | ✅ `wt/xgboost.joblib` | ❌ Tidak | Hanya di nested |

---

## 4. Model yang Sudah Lengkap PV dan WT

| Model | Flat PV | Flat WT | Nested PV | Nested WT |
|---|---|---|---|---|
| **Ridge** | ✅ `ridge_pv.joblib` | ✅ `ridge_wt.joblib` | ✅ `pv/ridge.joblib` | ✅ `wt/ridge.joblib` |
| **Random Forest** | ✅ `random_forest_pv.joblib` | ✅ `random_forest_wt.joblib` | ✅ `pv/random_forest.joblib` | ✅ `wt/random_forest.joblib` |
| **XGBoost** | ❌ | ❌ | ✅ `pv/xgboost.joblib` | ✅ `wt/xgboost.joblib` |

---

## 5. Model yang Belum Lengkap PV dan WT

| Model | Kekurangan |
|---|---|
| XGBoost (flat) | Tidak ada file XGBoost di struktur flat sama sekali |

---

## 6. Apakah XGBoost Siap Dipakai dari Sisi File Artifact?

**YA — untuk struktur nested.**  
- `pv/xgboost.joblib` (454 KB) ✅ tersedia  
- `wt/xgboost.joblib` (390 KB) ✅ tersedia  

**TIDAK — untuk struktur flat.**  
- Tidak ada file `xgboost_pv.joblib` atau `xgboost_wt.joblib` di `model_artifacts/`.

> **Rekomendasi:** Jika loader endpoint menggunakan path nested (`pv/xgboost.joblib`, `wt/xgboost.joblib`), XGBoost siap pakai.

---

## 7. Apakah Aman Lanjut ke Smoke Test Endpoint?

### ✅ Aman, dengan catatan:

1. **Ridge** — aman di-load. Terbukti sukses load:
   - `ridge_pv.joblib` → dict ✅
   - `ridge_wt.joblib` → dict ✅
   - `pv/ridge.joblib` → Pipeline ✅
   - `wt/ridge.joblib` → Pipeline ✅

2. **Random Forest** — JANGAN di-load penuh di smoke test. Cukup validasi keberadaan file saja.

3. **XGBoost** — Siap di-load jika menggunakan path nested.

4. **Hal yang perlu diverifikasi sebelum smoke test:**
   - [ ] Path mana yang digunakan loader endpoint? Flat (`ridge_pv.joblib`) atau nested (`pv/ridge.joblib`)?
   - [ ] Apakah loader mengharapkan `dict` atau `Pipeline` untuk Ridge?
   - [ ] Apakah XGBoost diakses via path nested?
   - [ ] Perbedaan ukuran RF flat vs nested (9.9 MB vs 13.0 MB untuk PV) menandakan ada dua versi RF — pastikan loader menggunakan yang benar.

### ⚠️ Risiko Rendah:

| Risiko | Severity | Mitigasi |
|---|---|---|
| Load RF besar di smoke test | Medium | Gunakan Ridge saja untuk smoke test |
| Path mismatch flat vs nested | Medium | Verifikasi path di loader endpoint |
| Dua versi RF berbeda | Low | Tentukan versi mana yang dipakai di produksi |

---

## 8. Kesimpulan

- **Total file:** 10 file `.joblib` (4 flat + 3 nested pv + 3 nested wt)
- **Duplikasi:** Semua model kecuali XGBoost terduplikasi di flat dan nested dengan ukuran/tipe berbeda
- **XGBoost:** Hanya di nested, siap pakai
- **Smoke test:** Aman dilakukan dengan Ridge sebagai lightweight test. RF cukup diverifikasi keberadaan file tanpa di-load.
- **Action item:** Perlu konfirmasi path mana yang dipakai loader endpoint untuk finalisasi smoke test.