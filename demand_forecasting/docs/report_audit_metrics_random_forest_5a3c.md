# Tahap 5A-3C — Audit Metrics Random Forest untuk Ensemble

**Timestamp:** 2026-05-15 08:08 WIB
**Sumber:**
- `supply_forecasting/artifacts/supply_model_leaderboard.csv` (row RandomForestRegressor)
- `supply_forecasting/artifacts/random_forest_metrics.json`

---

## Random Forest Metrics (Test Set — 1.096 rows)

### Metrik Utama Leaderboard

| Metric | RandomForestRegressor |
|---|---:|
| pv_test_rmse | 1.902798 |
| pv_test_r2 | 0.996649 |
| pv_test_smape | 0.589767 (0.59%) |
| pv_test_bias | 0.033290 |
| wt_test_rmse | 0.741338 |
| wt_test_r2 | 0.984000 |
| wt_test_smape | 162.916381 (162.92%) |
| wt_test_bias | 0.100436 |

### Metrik Tambahan dari random_forest_metrics.json (Test Set)

| Metric | PV | WT |
|---|---:|---:|
| MAE | 0.667757 | 0.257331 |
| nRMSE | 0.011547 | 0.369699 |
| MAPE_safe | 0.647% | 21.177% |
| Bias | 0.033290 | 0.100436 |

### Metrik Tambahan dari random_forest_metrics.json (Validation Set)

| Metric | PV | WT |
|---|---:|---:|
| val_mae | 0.643087 | 0.208419 |
| val_rmse | 1.522587 | 0.663708 |
| val_nrmse | 0.008911 | 0.461784 |
| val_smape | 0.463552 (0.46%) | 162.502772 (162.50%) |
| val_r2 | 0.997740 | 0.981517 |
| val_bias | 0.030531 | 0.058346 |

### Hyperparameters RF

| Parameter | Nilai |
|---|---:|
| n_estimators | 200 |
| max_depth | 12 |
| min_samples_split | 10 |
| min_samples_leaf | 5 |
| max_features | sqrt |
| bootstrap | true |
| oob_score | true |

---

## Status File

| Item | Status |
|---|---:|
| **supply_model_leaderboard.csv** — row RandomForestRegressor | ✅ Ada |
| **random_forest_metrics.json** — file exists | ✅ Ada |
| **random_forest_metrics.json** — valid JSON | ✅ Valid — 49 baris, semua field terbaca |
| **NaN/Inf pada metrik utama** | ✅ Tidak ada — semua nilai finite |

---

## Analisis Kelayakan

### PV Random Forest

| Aspek | Nilai | Keterangan |
|---|---:|---:|
| R² test | 0.996649 | ✅ Sangat tinggi |
| sMAPE test | 0.59% | ✅ Sangat rendah |
| RMSE test | 1.903 | ⚠️ Lebih besar dari Ridge (0.0057) — RMSE RF ~333× Ridge |
| MAE test | 0.668 | ⚠️ Lebih besar dari Ridge (0.0045) |
| Bias test | 0.033 | ✅ Kecil positif (overestimasi ringan) |

**Verdict PV: ✅ LAYAK (dengan catatan)** — PV metrics Random Forest sangat baik (R² 0.997, sMAPE 0.59%). Namun Ridge unggul signifikan untuk PV (sMAPE 0.29%, RMSE 0.0057). RF tetap layak sebagai base model untuk PV karena memiliki diversitas yang baik untuk Ensemble.

### WT Random Forest

| Aspek | Nilai | Keterangan |
|---|---:|---:|
| R² test | 0.984000 | ✅ Tinggi |
| sMAPE test | 162.92% | ⚠️ Tinggi (tertinggi dari 4 model) |
| MAE test | 0.257 | ✅ Wajar |
| RMSE test | 0.741 | ⚠️ Lebih besar dari Ridge (0.500) dan XGB (0.286) |
| Bias test | 0.100 | ✅ Positif kecil |
| MAPE_safe test | 21.18% | ⚠️ Tinggi karena WT zero-inflated |

**Verdict WT: ✅ LAYAK (dengan catatan)** — RF memiliki MAE WT lebih kecil dari Ridge (0.257 vs 0.272), namun sMAPE dan RMSE lebih besar. R² WT 0.984 masih sangat baik. Layak sebagai base model untuk WT karena diversitas, namun sMAPE WT 162.92% perlu diwaspadai.

---

## Ringkasan Perbandingan dengan Ridge

| Metric | Ridge | Random Forest | Keterangan |
|---|---:|---:|---:|
| PV RMSE | **0.0057** | 1.9028 | Ridge unggul |
| PV R² | **0.99999997** | 0.996649 | Ridge unggul |
| PV sMAPE | **0.29%** | 0.59% | Ridge unggul |
| PV Bias | -0.0013 | **0.0333** | Ridge unbiased, RF overestimasi |
| WT RMSE | **0.4997** | 0.7413 | Ridge unggul |
| WT R² | **0.99273** | 0.98400 | Ridge unggul |
| WT sMAPE | **52.55%** | 162.92% | Ridge unggul |
| WT MAE | 0.272 | **0.257** | RF unggul tipis |

---

## Checklist

| Item | Status |
|---|---|
| Leaderboard Random Forest terbaca | ✅ Ya |
| random_forest_metrics.json tersedia & valid | ✅ Ya |
| PV metrics RF tidak NaN/Inf | ✅ Ya — semua finite |
| WT metrics RF tidak NaN/Inf | ✅ Ya — semua finite |
| RF layak kandidat base model PV | ✅ Layak (Ridge lebih unggul, RF untuk diversitas) |
| RF layak kandidat base model WT | ✅ Layak (MAE lebih kecil dari Ridge, R² 0.984) |
| Tidak ada file/artifact baru dibuat | ✅ Ya — hanya laporan audit |

---

## Caveat

| No | Caveat | Detail |
|---:|---:|---:|
| 1 | **PV RMSE RF 333× Ridge** | RF memiliki varian error yang lebih besar, meski R² masih 0.997. Ini bisa mempengaruhi Ensemble jika weighting tidak proporsional. |
| 2 | **WT sMAPE tertinggi (162.92%)** | RF memiliki WT sMAPE tertinggi di antara 4 model. Namun MAE WT lebih rendah dari Ridge (0.257 vs 0.272). sMAPE tinggi adalah karakteristik zero-inflated, bukan indikasi model gagal. |
| 3 | **Bobot Ensemble perlu dipertimbangkan** | Jika menggunakan average Ensemble, Ridge akan mendominasi. Weighted Ensemble mungkin diperlukan. |
| 4 | **Metrics dihitung pada 1.096 rows** | Jika DLinear di-include, perlu hitung ulang pada common 1.066 rows. |
| 5 | **Target adalah physical estimate** | Bukan actual production. Konsisten antar model. |

---

## Verdict

**PASS** ✅

- ✅ Random Forest metrics valid dan lengkap.
- ✅ PV sMAPE 0.59%, R² 0.997 — sangat baik sebagai base model.
- ✅ WT R² 0.984, MAE 0.257 — layak sebagai base model dengan diversitas.
- ✅ random_forest_metrics.json valid dan lengkap.
- ✅ Aman lanjut ke **Tahap 5A-3D — Audit Metrics XGBoost**.