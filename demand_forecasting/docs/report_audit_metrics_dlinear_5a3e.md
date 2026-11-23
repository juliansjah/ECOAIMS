# Tahap 5A-3E — Audit Metrics DLinear untuk Ensemble

**Timestamp:** 2026-05-15 08:10 WIB
**Sumber:**
- `supply_forecasting/artifacts/supply_model_leaderboard.csv` (row DLinear)
- `supply_forecasting/artifacts/dlinear_metrics.json`

---

## DLinear Metrics (Test Set — 1.066 rows)

**Catatan:** DLinear dihitung pada 1.066 rows (hilang 30 hari pertama karena window_size=30). Ridge/RF/XGB dihitung pada 1.096 rows.

### Metrik Utama Leaderboard

| Metric | DLinear |
|---|---:|
| pv_test_rmse | 28.455549 |
| pv_test_r2 | 0.255286 |
| pv_test_smape | 14.306984 (14.31%) |
| pv_test_bias | -2.583475 |
| wt_test_rmse | 4.383355 |
| wt_test_r2 | 0.451281 |
| wt_test_smape | 108.204887 (108.20%) |
| wt_test_bias | 0.721429 |

### Metrik Lengkap dari dlinear_metrics.json

| Metric | PV | WT |
|---|---:|---:|
| MAE | 21.931417 | 2.242695 |
| RMSE | 28.455549 | 4.383355 |
| nRMSE | 0.172814 | 2.196036 |
| sMAPE | 14.31% | 108.20% |
| R² | 0.255286 | 0.451281 |
| Bias | -2.583475 | 0.721429 |
| **Negative Raw Count** | **0** | **383** |
| **Total MAE** | **21.711502** | |
| **Total RMSE** | **28.282115** | |
| **Total Bias** | **-1.862047** | |

---

## Status File

| Item | Status |
|---|---:|
| **supply_model_leaderboard.csv** — row DLinear | ✅ Ada |
| **dlinear_metrics.json** — file exists | ✅ Ada |
| **dlinear_metrics.json** — valid JSON | ✅ Valid — 19 baris, semua field terbaca |
| **NaN/Inf pada metrik utama** | ✅ Tidak ada — semua nilai finite |

---

## Perbandingan DLinear dengan Model Lain

| Metric | Ridge | RF | XGB | DLinear |
|---|---:|---:|---:|---:|
| PV RMSE | **0.006** | 1.903 | 0.833 | 28.456 |
| PV R² | **1.000** | 0.997 | 0.999 | 0.255 |
| PV sMAPE | **0.29%** | 0.59% | 0.25% | 14.31% |
| PV Bias | **-0.001** | 0.033 | -0.010 | -2.583 |
| WT RMSE | 0.500 | 0.741 | **0.286** | 4.383 |
| WT R² | 0.993 | 0.984 | **0.998** | 0.451 |
| WT MAE | 0.272 | 0.257 | **0.058** | 2.243 |
| WT Bias | 0.132 | 0.100 | **0.003** | 0.721 |

---

## Analisis Kelayakan

### PV DLinear

| Aspek | Nilai | Keterangan |
|---|---:|---:|
| R² test | 0.255 | ❌ Sangat rendah — Ridge (1.000), XGB (0.999), RF (0.997) |
| sMAPE test | 14.31% | ❌ Sangat tinggi — Ridge (0.29%), XGB (0.25%), RF (0.59%) |
| RMSE test | 28.456 | ❌ Sangat besar — Ridge (0.006), XGB (0.833), RF (1.903) |
| Bias test | -2.58 | ❌ Underestimasi sistematis — Ridge (-0.001), XGB (-0.01) |
| Negative Raw | 0 | ✅ Tidak ada prediksi PV negatif |

**Verdict PV: ❌ TIDAK LAYAK** — DLinear memiliki performa PV terburuk dari semua model. R² hanya 0.255, sMAPE 14.31%, dan underestimasi sistematis -2.58. Tidak layak sebagai base model Ensemble untuk PV.

### WT DLinear

| Aspek | Nilai | Keterangan |
|---|---:|---:|
| R² test | 0.451 | ❌ Rendah — Ridge (0.993), XGB (0.998), RF (0.984) |
| sMAPE test | 108.20% | ⚠️ Terendah dari semua model untuk WT (Ridge 52.55%, RF 162.92%, XGB 157.45%) |
| RMSE test | 4.383 | ❌ Sangat besar — XGB (0.286), Ridge (0.500), RF (0.741) |
| MAE test | 2.243 | ❌ Sangat besar — XGB (0.058), RF (0.257), Ridge (0.272) |
| Bias test | 0.721 | ❌ Overestimasi sistematis — XGB (0.003), RF (0.100), Ridge (0.132) |
| Negative Raw | **383** | ❌ 383 prediksi WT negatif (35.9% dari total) |

**Verdict WT: ❌ TIDAK LAYAK** — Meski sMAPE WT (108.20%) lebih rendah dari RF (162.92%) dan XGB (157.45%), semua metrik objektif lainnya (R², RMSE, MAE, Bias) menunjukkan DLinear sangat inferior. 383 prediksi WT negatif (35.9%) adalah masalah serius yang memerlukan clipping. Tidak layak sebagai base model Ensemble untuk WT.

---

## Caveat Wajib

| No | Caveat | Detail |
|---:|---:|---:|
| 1 | **DLinear adalah model pembanding** | DLinear dimasukkan sebagai baseline/deep learning comparator, bukan best model. Ridge, XGBoost, dan Random Forest unggul signifikan. |
| 2 | **PV R² hanya 0.255** | Hampir tidak ada korelasi dengan target. Ridge (R²=1.000) dan XGB (R²=0.999) jauh lebih unggul. |
| 3 | **WT Negative Raw = 383 (35.9%)** | Model menghasilkan prediksi WT negatif pada sepertiga data. Clipping diperlukan jika digunakan, namun metrik MAE/RMSE tetap buruk. |
| 4 | **WT sMAPE lebih rendah (108.20%)** | sMAPE DLinear untuk WT lebih rendah dari RF dan XGB, tapi metrik lain (R² 0.451, MAE 2.24, RMSE 4.38) menunjukkan model tidak akurat. |
| 5 | **1.066 vs 1.096 rows** | DLinear dihitung pada 1.066 rows karena window_size=30. Ridge/RF/XGB di 1.096 rows. Perbandingan langsung perlu hati-hati. |
| 6 | **Total test metrics** | total_test_mae=21.71, total_test_rmse=28.28, total_test_bias=-1.86 — semua sangat besar dibanding model lain. |
| 7 | **Gunakan final clipped predictions** | DLinear predictions sudah di-clip di [0, ∞) untuk metrik. Raw predictions memiliki 383 WT negatif. |
| 8 | **Keputusan masuk Ensemble** | Setelah ranking PV/WT, DLinear tidak direkomendasikan masuk Ensemble karena performa jauh di bawah 3 model lain. |

---

## Checklist

| Item | Status |
|---|---|
| Leaderboard DLinear terbaca | ✅ Ya |
| dlinear_metrics.json tersedia & valid | ✅ Ya |
| PV metrics DLinear tidak NaN/Inf | ✅ Ya — semua finite |
| WT metrics DLinear tidak NaN/Inf | ✅ Ya — semua finite |
| DLinear layak kandidat base model PV | ❌ Tidak layak (R² 0.255, sMAPE 14.31%, bias -2.58) |
| DLinear layak kandidat base model WT | ❌ Tidak layak (R² 0.451, 383 negatif raw, MAE 2.24) |
| Tidak ada file/artifact baru dibuat | ✅ Ya — hanya laporan audit |

---

## Ringkasan Peringkat DLinear vs 3 Model Lain

| Aspek | Peringkat DLinear (dari 4 model) | Terbaik |
|---|---:|---:|
| PV R² | **4** (terakhir) | Ridge |
| PV sMAPE | **4** (terakhir) | XGBoost |
| PV RMSE | **4** (terakhir) | Ridge |
| PV Bias | **4** (terakhir) | Ridge |
| WT R² | **4** (terakhir) | XGBoost |
| WT RMSE | **4** (terakhir) | XGBoost |
| WT MAE | **4** (terakhir) | XGBoost |
| WT Bias | **4** (terakhir) | XGBoost |
| WT sMAPE | **2** (kedua setelah Ridge 52.55%) | Ridge |

**Kesimpulan:** DLinear berada di peringkat ke-4 (terakhir) untuk 8 dari 9 metrik. Hanya WT sMAPE yang lebih baik dari RF dan XGB, namun Ridge tetap unggul.

---

## Verdict

**PARTIAL PASS** ⚠️

- ✅ DLinear metrics valid dan lengkap (19 field di JSON, 9 field di leaderboard).
- ✅ dlinear_metrics.json valid dengan semua metrik terbaca.
- ✅ Tidak ada NaN/Inf pada metrik utama.
- ✅ PV negative_raw_count = 0 (tidak ada PV negatif).
- ⚠️ WT negative_raw_count = 383 (35.9% data) — memerlukan clipping.
- ❌ **DLinear tidak layak sebagai base model Ensemble** untuk PV maupun WT.
- ❌ Performa DLinear jauh di bawah Ridge, XGBoost, dan Random Forest.
- ✅ DLinear tetap berguna sebagai **pembanding/deep learning comparator** dalam laporan.

**Rekomendasi:**
- DLinear hanya digunakan sebagai pembanding dalam laporan final Ensemble.
- Jangan masukkan DLinear sebagai base model dalam Ensemble.
- Ensemble cukup menggunakan Ridge + XGBoost + Random Forest (3 model terbaik).
- Lanjut ke **Tahap 5A-3F — Ringkasan Semua Metrics & Kandidat Base Model** untuk ranking final.