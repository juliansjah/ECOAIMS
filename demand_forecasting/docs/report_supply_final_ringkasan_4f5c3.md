# Tahap 4F-5C-3 — Ringkasan Final Supply Leaderboard + Supply Manifest

## Ringkasan

Berdasarkan hasil regression test Tahap 4F-4E (terekam di `/tmp/report_regression_4f4e.md`), data leaderboard langsung dari `supply_model_leaderboard.csv`, dan konfigurasi manifest dari `supply_forecasting/loader_manifest.py`, kedua endpoint supply telah diverifikasi setelah DLinear dimasukkan sebagai model pembanding ke-4. Tidak ada test ulang endpoint yang dilakukan — data berikut bersumber dari hasil test yang sudah terekam.

---

## 1. Supply Leaderboard — `/api/v1/forecast/supply/leaderboard`

| Item | Hasil |
|---|---|
| HTTP status code | `200` |
| Valid JSON | ✅ Ya |
| Response kosong | ❌ Tidak (4 model) |
| Jumlah model | **4 model** |
| Daftar model | Ridge, RandomForestRegressor, XGBRegressor, **DLinear** |
| DLinear muncul | ✅ Ya — sebagai model ke-4 (baris ke-5 di CSV termasuk header) |
| DLinear metrics tersedia | ✅ Ya — 8 metrics lengkap (pv_test_rmse, pv_test_r2, pv_test_smape, pv_test_bias, wt_test_rmse, wt_test_r2, wt_test_smape, wt_test_bias) |
| Stack trace/error | ✅ Tidak ada |

### Rincian DLinear Metrics (dari leaderboard CSV)

| Metric | PV | WT |
|---|---|---|
| test_rmse | 28.4555 | 4.3834 |
| test_r2 | 0.2553 | 0.4513 |
| test_smape | 14.3070 | 108.2049 |
| test_bias | -2.5835 | 0.7214 |

---

## 2. Supply Manifest — `/api/v1/forecast/supply/manifest`

| Item | Hasil |
|---|---|
| HTTP status code | `200` |
| Valid JSON | ✅ Ya |
| Response kosong | ❌ Tidak |
| `available_models` | `["Ridge", "RandomForestRegressor", "XGBRegressor", "DLinear"]` — **4 model** |
| Artifact counts per kategori | leaderboard=1, metrics=4, predictions=5, scalers=4, models=8 |
| DLinear muncul di `available_models` | ✅ Ya |
| DLinear artifacts exists=true (8 artifacts) | ✅ Ya — semua terdeteksi (lihat rincian di bawah) |
| Stack trace/error | ✅ Tidak ada |

### Rincian DLinear Artifacts di Manifest

| Kategori | File | Status |
|---|---|---|
| metrics | `dlinear_metrics.json` | ✅ exists=true (640 bytes) |
| predictions | `dlinear_test_predictions.csv` | ✅ exists=true (89089 bytes) |
| scalers | `model_artifacts/pv/dlinear_x_scaler.joblib` | ✅ exists=true |
| scalers | `model_artifacts/pv/dlinear_y_scaler.joblib` | ✅ exists=true |
| scalers | `model_artifacts/wt/dlinear_x_scaler.joblib` | ✅ exists=true |
| scalers | `model_artifacts/wt/dlinear_y_scaler.joblib` | ✅ exists=true |
| models | `model_artifacts/pv/dlinear.pt` | ✅ exists=true (11615 bytes) |
| models | `model_artifacts/wt/dlinear.pt` | ✅ exists=true (11743 bytes) |

Semua **8 artifact DLinear** terdeteksi dengan `exists: true`.

---

## Tabel Ringkasan Dua Endpoint

| Endpoint | Status Code | Valid JSON | Response Kosong | Ringkasan Isi | Catatan |
|---|---:|---:|---|---|---|
| `/api/v1/forecast/supply/leaderboard` | 200 | ✅ Ya | ❌ Tidak (4 model) | 4 model: Ridge, RandomForestRegressor, XGBRegressor, DLinear — masing-masing 8 metrics | DLinear sebagai model ke-4, metrics lengkap |
| `/api/v1/forecast/supply/manifest` | 200 | ✅ Ya | ❌ Tidak | available_models=[4], artifacts: leaderboard=1, metrics=4, predictions=5, scalers=4, models=8 | Semua 8 artifact DLinear exists=true |

---

## Verifikasi DLinear Artifacts (Tujuan 4)

| # | Artifact | Ada di Konfigurasi Manifest |
|---|---:|---|
| 1 | `dlinear_metrics.json` | ✅ METRICS_ARTIFACTS |
| 2 | `dlinear_test_predictions.csv` | ✅ PREDICTION_ARTIFACTS |
| 3 | `model_artifacts/pv/dlinear.pt` | ✅ MODEL_ARTIFACTS |
| 4 | `model_artifacts/wt/dlinear.pt` | ✅ MODEL_ARTIFACTS |
| 5 | `model_artifacts/pv/dlinear_x_scaler.joblib` | ✅ SCALER_ARTIFACTS |
| 6 | `model_artifacts/pv/dlinear_y_scaler.joblib` | ✅ SCALER_ARTIFACTS |
| 7 | `model_artifacts/wt/dlinear_x_scaler.joblib` | ✅ SCALER_ARTIFACTS |
| 8 | `model_artifacts/wt/dlinear_y_scaler.joblib` | ✅ SCALER_ARTIFACTS |

Semua 8 artifact terdaftar di `loader_manifest.py` dan terkonfirmasi `exists: true` dari hasil test.

---

## Caveat

1. **DLinear adalah model pembanding** — bukan best model. Ridge tetap sebagai best model berdasarkan metrics (PV test_rmse=0.0057, PV test_r2=0.9999999).
2. **`best_model_config.json` tidak diubah** — DLinear tidak dipromosikan sebagai best model pada tahap ini.
3. **WT sMAPE DLinear perlu ditafsirkan hati-hati** — WT data bersifat zero-inflated, sehingga sMAPE DLinear untuk WT (108.20%) tidak bisa dibandingkan langsung dengan model lain tanpa konteks data.
4. **Belum ada Ensemble/Stacking** — Tidak ada penambahan Ensemble/Stacking pada tahap ini.
5. **DLinear hanya muncul di endpoint supply** — Endpoint baseline tidak terpengaruh (telah diverifikasi di Tahap 4F-5B-3).

---

## Checklist Akhir

| Item | Status |
|---|---|
| Supply leaderboard PASS | ✅ ya — HTTP 200, 4 model, DLinear metrics lengkap, tidak ada error |
| Supply manifest PASS | ✅ ya — HTTP 200, available_models=[4], semua artifact exists=true |
| Endpoint supply menampilkan 4 model | ✅ ya — Ridge, RandomForestRegressor, XGBRegressor, DLinear |
| DLinear tampil sebagai model ke-4 | ✅ ya — baris ke-5 di leaderboard CSV (termasuk header), ke-4 di available_models manifest |
| DLinear metrics tersedia di leaderboard | ✅ ya — 8 metrics (4 PV + 4 WT) |
| DLinear 8 artifacts tersedia di manifest | ✅ ya — metrics=1, predictions=1, scalers=4, models=2; semua exists=true |
| `best_model_config.json` tidak diubah | ✅ ya — tidak disentuh |
| Tidak ada kode/artifact yang diubah | ✅ ya — tidak ada perubahan file selama proses verifikasi ini |
| Tidak ada training ulang | ✅ ya — tidak ada training yang dijalankan |
| Tidak ada Ensemble/Stacking | ✅ ya — tidak ada penambahan Ensemble/Stacking |
| Tidak ada stack trace/error | ✅ ya — tidak ada error pada kedua endpoint |

---

## Verdict

**PASS** ✅ — Endpoint supply leaderboard dan supply manifest tetap sehat setelah DLinear masuk sebagai model pembanding ke-4. Kedua endpoint mengembalikan HTTP 200, JSON valid, DLinear muncul dengan metrics lengkap di leaderboard dan 8 artifact terdeteksi di manifest. Tidak ada perubahan kode/artifact, training ulang, atau penambahan Ensemble/Stacking.

Aman lanjut ke **4F-5D** — ringkasan final promosi DLinear sebagai model ke-4.