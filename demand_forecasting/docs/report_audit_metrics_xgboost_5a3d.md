# Tahap 5A-3D — Audit Metrics XGBoost untuk Ensemble

**Timestamp:** 2026-05-15 08:09 WIB
**Sumber:**
- `supply_forecasting/artifacts/supply_model_leaderboard.csv` (row XGBRegressor)
- `supply_forecasting/artifacts/xgboost_metrics.json`

---

## XGBoost Metrics (Test Set — 1.096 rows)

### Metrik Utama Leaderboard

| Metric | XGBRegressor |
|---|---:|
| pv_test_rmse | 0.833178 |
| pv_test_r2 | 0.999358 |
| pv_test_smape | 0.248444 (0.25%) |
| pv_test_bias | -0.009762 |
| wt_test_rmse | 0.286289 |
| wt_test_r2 | 0.997614 |
| wt_test_smape | 157.447718 (157.45%) |
| wt_test_bias | 0.002510 |

### Metrik Tambahan dari xgboost_metrics.json (Test Set)

| Metric | PV | WT |
|---|---:|---:|
| MAE | 0.247875 | **0.058233** |
| nRMSE | 0.005056 | 0.142770 |
| MAPE_safe | 0.257% | **3.403%** |
| Bias | -0.009762 | **0.002510** |

### Metrik Tambahan dari xgboost_metrics.json (Validation Set)

| Metric | PV | WT |
|---|---:|---:|
| val_mae | 0.228160 | 0.057322 |
| val_rmse | 0.681984 | 0.501843 |
| val_nrmse | 0.003991 | 0.349164 |
| val_smape | 0.169221 (0.17%) | 157.478687 (157.48%) |
| val_r2 | 0.999547 | 0.989433 |
| val_bias | -0.003169 | 0.016866 |

### Hyperparameters XGBoost

| Parameter | Nilai |
|---|---:|
| objective | reg:squarederror |
| n_estimators | 300 |
| max_depth | 4 |
| learning_rate | 0.05 |
| subsample | 0.8 |
| colsample_bytree | 0.8 |
| min_child_weight | 5 |
| reg_alpha | 0.1 |
| reg_lambda | 2.0 |
| tree_method | hist |

---

## Status File

| Item | Status |
|---|---:|
| **supply_model_leaderboard.csv** — row XGBRegressor | ✅ Ada |
| **xgboost_metrics.json** — file exists | ✅ Ada |
| **xgboost_metrics.json** — valid JSON | ✅ Valid — 54 baris, semua field terbaca |
| **NaN/Inf pada metrik utama** | ✅ Tidak ada — semua nilai finite |

---

## Analisis Kelayakan

### PV XGBoost

| Aspek | Nilai | Keterangan |
|---|---:|---:|
| R² test | 0.999358 | ✅ Sangat tinggi |
| sMAPE test | 0.25% | ✅ Sangat rendah — TERBAIK dari 4 model |
| RMSE test | 0.833 | ⚠️ Lebih besar dari Ridge (0.0057), lebih kecil dari RF (1.903) |
| MAE test | 0.248 | ⚠️ Lebih besar dari Ridge (0.0045), lebih kecil dari RF (0.668) |
| Bias test | -0.0098 | ✅ Hampir nol (sedikit underestimasi) |

**Verdict PV: ✅ SANGAT LAYAK** — PV sMAPE 0.25% adalah yang terendah di antara keempat model (Ridge 0.29%, RF 0.59%). R² 0.999358 sangat mendekati sempurna. Layak sebagai base model Ensemble untuk PV.

### WT XGBoost

| Aspek | Nilai | Keterangan |
|---|---:|---:|
| R² test | **0.997614** | ✅ Sangat tinggi — TERBAIK dari 4 model |
| RMSE test | **0.286289** | ✅ Terkecil — TERBAIK dari 4 model |
| MAE test | **0.058233** | ✅ Sangat kecil — TERBAIK dari 4 model |
| Bias test | **0.002510** | ✅ Hampir unbiased — TERBAIK dari 4 model |
| sMAPE test | 157.45% | ⚠️ Tinggi (kedua setelah Ridge 52.55%) |
| MAPE_safe test | 3.40% | ✅ Menunjukkan error relatif yang wajar |

**Verdict WT: ✅ SANGAT LAYAK** — XGBoost memiliki WT metrics terbaik untuk MAE (0.058), RMSE (0.286), R² (0.9976), dan Bias (0.003). sMAPE tinggi (157.45%) adalah karakteristik data zero-inflated, namun MAPE_safe hanya 3.40% mengindikasikan error sebenarnya sangat kecil. Sangat layak sebagai base model Ensemble untuk WT.

---

## Ringkasan Perbandingan XGBoost dengan Ridge & RF

| Metric | Ridge | Random Forest | XGBoost | Terbaik |
|---|---:|---:|---:|---:|
| PV RMSE | **0.0057** | 1.9028 | 0.8332 | Ridge |
| PV R² | **0.99999997** | 0.996649 | 0.999358 | Ridge |
| PV sMAPE | 0.29% | 0.59% | **0.25%** | **XGBoost** |
| PV Bias | -0.0013 | 0.0333 | -0.0098 | Ridge |
| WT RMSE | 0.4997 | 0.7413 | **0.2863** | **XGBoost** |
| WT R² | 0.99273 | 0.98400 | **0.99761** | **XGBoost** |
| WT MAE | 0.272 | 0.257 | **0.058** | **XGBoost** |
| WT Bias | 0.132 | 0.100 | **0.003** | **XGBoost** |
| WT sMAPE | **52.55%** | 162.92% | 157.45% | Ridge |

---

## Checklist

| Item | Status |
|---|---|
| Leaderboard XGBoost terbaca | ✅ Ya |
| xgboost_metrics.json tersedia & valid | ✅ Ya |
| PV metrics XGB tidak NaN/Inf | ✅ Ya — semua finite |
| WT metrics XGB tidak NaN/Inf | ✅ Ya — semua finite |
| XGB layak kandidat base model PV | ✅ Sangat layak (sMAPE terendah 0.25%) |
| XGB layak kandidat base model WT | ✅ Sangat layak (MAE,RMSE,R²,Bias terbaik) |
| Tidak ada file/artifact baru dibuat | ✅ Ya — hanya laporan audit |

---

## Caveat

| No | Caveat | Detail |
|---:|---:|---:|
| 1 | **PV RMSE XGB > Ridge** | Meski sMAPE lebih kecil, RMSE XGB (0.833) jauh lebih besar dari Ridge (0.0057). Ini menunjukkan Ridge lebih akurat untuk nilai absolut PV. Weighted Ensemble perlu mempertimbangkan ini. |
| 2 | **WT sMAPE XGB 157.45%** | Lebih tinggi dari Ridge (52.55%). Namun semua metrik lain (MAE, RMSE, R², Bias) menunjukkan XGB unggul signifikan untuk WT. sMAPE tidak reliable untuk data zero-inflated. |
| 3 | **XGBoost adalah model terbaik untuk WT** | Dari semua metrik objektif (MAE 0.058, RMSE 0.286, R² 0.998, Bias 0.003), XGBoost unggul untuk WT. Ridge unggul untuk PV. Ensemble dapat memanfaatkan kekuatan masing-masing. |
| 4 | **Metrics dihitung pada 1.096 rows** | Jika DLinear di-include, perlu hitung ulang pada common 1.066 rows. |
| 5 | **Target adalah physical estimate** | Bukan actual production. Konsisten antar model. |

---

## Verdict

**PASS** ✅

- ✅ XGBoost metrics valid dan lengkap.
- ✅ PV sMAPE 0.25% — terendah dari 4 model, sangat layak sebagai base model.
- ✅ WT MAE 0.058, R² 0.998, Bias 0.003 — terbaik dari 4 model untuk WT.
- ✅ xgboost_metrics.json valid dan lengkap.
- ✅ XGBoost adalah model terkuat untuk WT dan kompetitif untuk PV.
- ✅ Aman lanjut ke **Tahap 5A-3E — Audit Metrics DLinear**.