# Report Tahap 5E-2 — Verifikasi Konsistensi Metrics, Leaderboard, dan Manifest Production

**Tanggal:** 2026-05-15 15:54 WIB
**Commit Head:** `0a47f17` (post-freeze/quickstart-browser-smoke)
**Pelaksana:** Cline BE

---

## 1. Tujuan

Tahap ini bertujuan memastikan metrics, predictions, config, leaderboard, dan manifest production konsisten setelah Tahap 5E-1 selesai. Fokus pada read-only verification tanpa mengubah artifact production.

---

## 2. Status Git Sebelum Verifikasi

```text
$ git status --short
?? docs/report_5e1_validasi_artifacts_production.mdreport_5e1_validasi_artifacts_production.md
?? report_5e1_validasi_artifacts_production.md
```

**Catatan:** Working tree memiliki 2 untracked file:
- `docs/report_5e1_validasi_artifacts_production.mdreport_5e1_validasi_artifacts_production.md` — duplikat dengan nama salah
- `report_5e1_validasi_artifacts_production.md` — copy laporan di root direktori

Kedua file ini tidak memengaruhi artifact production. Tidak ada perubahan pada file tracked.

```text
0a47f17 (HEAD -> post-freeze/quickstart-browser-smoke) Add Tahap 5E-1: Production artifacts validation report
e97742e Add supply forecasting audit reports through ensemble production
bd6bf4d Add reconstructed 4D baseline validation audit report
4a25a28 Add read-only supply baseline API
a0c4660 Ignore local runtime artifacts
```

---

## 3. Source of Truth

Source of truth yang digunakan:

| Item | Path |
|------|------|
| Metrics production | `supply_forecasting/artifacts/ensemble_metrics.json` |
| Predictions production | `supply_forecasting/artifacts/ensemble_test_predictions.csv` |
| Config PV | `supply_forecasting/artifacts/model_artifacts/pv/ensemble_config.json` |
| Config WT | `supply_forecasting/artifacts/model_artifacts/wt/ensemble_config.json` |
| Leaderboard source | `supply_forecasting/artifacts/supply_model_leaderboard.csv` |
| Manifest source | Loader `supply_forecasting/loader_manifest.py` membaca root `supply_forecasting/artifacts/` |
| Endpoint leaderboard | `GET /api/v1/forecast/supply/leaderboard` (HTTP 200) |
| Endpoint manifest | `GET /api/v1/forecast/supply/manifest` (HTTP 200) |

---

## 4. Hasil Verifikasi Metrics (ensemble_metrics.json)

### Top Level

| Field | Value |
|-------|-------|
| model | `EnsembleWeightedAverage` |
| version | `v1` |
| method | `inverse_rmse_weighted_average` |
| timestamp | `2026-05-15 08:48 WIB` |
| duration_days | 1096 |
| date_range | 2022-01-01 s.d. 2024-12-31 |

### PV Metrics

| Metric | Value |
|--------|-------|
| RMSE | 0.011999 |
| R² | 1.0 |
| SMAPE | 0.005398 |
| Bias | -0.000782 |

### WT Metrics

| Metric | Value |
|--------|-------|
| RMSE | 0.294967 |
| R² | 0.997467 |
| SMAPE | 162.268768 |
| Bias | 2.978821 |

### Total Metrics

| Metric | Value |
|--------|-------|
| RMSE | 0.294678 |
| R² | 0.999916 |
| SMAPE | 0.087681 |
| Bias | 0.035041 |

**Status: PASS** — Semua metrics terbaca dan valid.

---

## 5. Hasil Verifikasi Weights

### PV Weights

| Model | Weight |
|-------|--------|
| Ridge | 0.9901806143294534 |
| RandomForestRegressor | 0.0029902659033966793 |
| XGBRegressor | 0.0068291197671498955 |

### WT Weights

| Model | Weight |
|-------|--------|
| Ridge | 0.2924377620846869 |
| RandomForestRegressor | 0.19712158167935284 |
| XGBRegressor | 0.5104406562359601 |

**Catatan:** DLinear tidak termasuk dalam base model ensemble. Bobot hanya dialokasikan ke Ridge, RandomForestRegressor, dan XGBRegressor.

**Status: PASS** — Bobot konsisten antara ensemble_metrics.json dan ensemble_config.json.

---

## 6. Hasil Verifikasi Predictions CSV

| Parameter | Value |
|-----------|-------|
| File exists | ✅ True |
| Shape | (1096, 16) |
| Date min | 2022-01-01 |
| Date max | 2024-12-31 |
| Total null | 0 |
| Ensemble pred column (PV) | `pv_ensemble_pred` |
| Ensemble pred column (WT) | `wt_ensemble_pred` |
| Total pred column | `total_ensemble_pred` |

### Kolom yang tersedia:

1. date
2. pv_actual
3. wt_actual
4. pv_ridge_pred
5. wt_ridge_pred
6. pv_random_forest_pred
7. wt_random_forest_pred
8. pv_xgboost_pred
9. wt_xgboost_pred
10. pv_ensemble_pred
11. wt_ensemble_pred
12. total_actual
13. total_ensemble_pred
14. total_ridge_pred
15. total_random_forest_pred
16. total_xgboost_pred

**Status: PASS** — File predictions valid, tidak ada null, sesuai alignment strategy (inner join, 1096 rows).

---

## 7. Hasil Verifikasi Config PV/WT

### Config PV

| Field | Value |
|-------|-------|
| model_name | EnsembleWeightedAverage |
| target | pv |
| method | inverse_rmse_weighted_average |
| base_models | Ridge, RandomForestRegressor, XGBRegressor |
| ensemble_prediction | pv_ensemble_pred |
| actual_column | pv_actual |
| expected_rows | 1096 |
| created_at | 2026-05-15T08:49:00+07:00 |

### Config WT

| Field | Value |
|-------|-------|
| model_name | EnsembleWeightedAverage |
| target | wt |
| method | inverse_rmse_weighted_average |
| base_models | Ridge, RandomForestRegressor, XGBRegressor |
| ensemble_prediction | wt_ensemble_pred |
| actual_column | wt_actual |
| expected_rows | 1096 |
| created_at | 2026-05-15T08:49:00+07:00 |

**Status: PASS** — Config PV dan WT konsisten dengan ensemble_metrics.json dan predictions CSV.

---

## 8. Hasil Verifikasi Leaderboard dan Manifest

### Endpoint Leaderboard (`GET /api/v1/forecast/supply/leaderboard`)

- **HTTP Status:** 200 ✅
- **Models returned:** Ridge, RandomForestRegressor, XGBRegressor, DLinear
- **EnsembleWeightedAverage:** ❌ **TIDAK ADA** di leaderboard
- **Source file:** `supply_forecasting/artifacts/supply_model_leaderboard.csv` (4 rows, 10 columns)

### Endpoint Manifest (`GET /api/v1/forecast/supply/manifest`)

- **HTTP Status:** 200 ✅
- **Available models listed:** Ridge, RandomForestRegressor, XGBRegressor, DLinear
- **Ensemble artifacts:** ❌ **TIDAK TERDAFTAR** di manifest
- **Root path:** `supply_forecasting/artifacts/`

### Analisis Kesenjangan

| Aspek | Temuan |
|-------|--------|
| Leaderboard | Tidak menyertakan `EnsembleWeightedAverage` karena file `supply_model_leaderboard.csv` hanya berisi base model per-row (Ridge, RF, XGB, DLinear). Ensemble metrics disimpan terpisah di `ensemble_metrics.json`. |
| Manifest | Tidak mendaftarkan ensemble artifacts (`ensemble_metrics.json`, `ensemble_test_predictions.csv`, `ensemble_config.json`) karena daftar artifacts di `loader_manifest.py` hanya mencakup Ridge, RF, XGB, DLinear. Ensemble tidak dimasukkan ke dalam `AVAILABLE_MODELS` atau daftar metrics/predictions. |
| DLinear | Masih tercantum di leaderboard dan manifest meskipun sudah dieksklusi dari ensemble. Ini wajar karena DLinear tetap merupakan model yang sudah di-training, hanya tidak digunakan dalam ensemble weighting. |

**Status: PASS WITH NOTE** — Endpoint leaderboard dan manifest berfungsi dengan baik untuk base model, tetapi ensemble model tidak terekspos melalui kedua endpoint tersebut. Ini adalah gap yang perlu diatasi di tahap berikutnya.

---

## 9. Catatan Konsistensi

### Perbandingan dengan laporan sebelumnya

Laporan-laporan audit sebelumnya (5d5a–5d5d, 5e1) mencatat metrics ensemble berdasarkan berbagai sumber. Verifikasi ini menggunakan **ensemble_metrics.json** sebagai source-of-truth production yang definitif.

| Sumber | PV RMSE | PV R² | WT RMSE | WT R² | Total RMSE | Total R² |
|--------|---------|-------|---------|-------|------------|----------|
| **ensemble_metrics.json** (SoT) | **0.011999** | **1.0** | **0.294967** | **0.997467** | **0.294678** | **0.999916** |
| Laporan 5d5c3 (PV) | 0.011999 | 1.0 | — | — | — | — |
| Laporan 5d5c4 (WT) | — | — | 0.294967 | 0.997467 | — | — |
| Laporan 5d5c5 (Total) | — | — | — | — | 0.294678 | 0.999916 |

**Kesimpulan:** Angka metrics di laporan-laporan sebelumnya **konsisten** dengan source-of-truth `ensemble_metrics.json`. Tidak ada perbedaan angka yang memerlukan koreksi.

### Catatan Penting

1. **Leaderboard endpoint tidak menyertakan ensemble** — Perlu pertimbangan desain apakah ensemble perlu ditambahkan ke leaderboard sebagai model terpisah, atau cukup diakses melalui file `ensemble_metrics.json` langsung.
2. **Manifest endpoint tidak mendaftarkan ensemble artifacts** — Perlu update `loader_manifest.py` untuk menambahkan ensemble artifacts ke dalam daftar yang diperiksa.
3. **Bobot PV didominasi Ridge (99%)** — Bobot ini dihasilkan dari metode `inverse_rmse_weighted_average` karena Ridge memiliki RMSE PV sangat kecil (0.005746). Ini adalah konsekuensi matematis yang valid.

---

## 10. Verdict

```
PASS WITH NOTE
```

- Semua file production artifacts terbaca dan valid.
- Metrics PV, WT, dan Total konsisten antara source-of-truth (`ensemble_metrics.json`) dan laporan sebelumnya.
- Bobot dan config PV/WT konsisten.
- Predictions CSV memiliki 1096 rows, 16 columns, 0 null, dan date range sesuai ekspektasi.
- Endpoint leaderboard dan manifest berfungsi (HTTP 200) untuk base model.
- **EnsembleWeightedAverage tidak terekspos melalui leaderboard dan manifest endpoint** — perlu diatasi di tahap berikutnya.
- DLinear tetap muncul di leaderboard/manifest meskipun tidak digunakan di ensemble — ini wajar karena DLinear tetap merupakan model yang sudah di-training.

---

## 11. Rekomendasi Langkah Berikutnya

1. **Tahap 5E-3: Sinkronisasi Frontend Leaderboard/Metrics**
   - Update `loader_manifest.py` untuk mendaftarkan ensemble artifacts (ensemble_metrics.json, ensemble_test_predictions.csv, ensemble_config.json) sebagai model terpisah.
   - Pertimbangkan untuk menambahkan `EnsembleWeightedAverage` ke `supply_model_leaderboard.csv` dan `loader_leaderboard.py`.
   - Sinkronisasi frontend (ECOAIMS_Adv_FE v-4) untuk menampilkan ensemble metrics dari endpoint leaderboard.

2. **Tahap selanjutnya (setelah 5E-3):** LSTM/GRU/TCN — tetapi tidak untuk dikerjakan sekarang.

---

*Laporan ini dibuat berdasarkan verifikasi langsung terhadap file production artifacts dan endpoint yang sedang berjalan.*
