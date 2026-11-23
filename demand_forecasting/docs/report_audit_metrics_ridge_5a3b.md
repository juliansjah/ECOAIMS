# Tahap 5A-3B — Audit Metrics Ridge untuk Ensemble

**Timestamp:** 2026-05-15 08:07 WIB
**Sumber:**
- `supply_forecasting/artifacts/supply_model_leaderboard.csv` (row Ridge)
- `supply_forecasting/artifacts/ridge_metrics.json`

---

## Ridge Metrics (Test Set — 1.096 rows)

### Metrik Utama Leaderboard

| Metric | Ridge |
|---|---:|
| pv_test_rmse | 0.005746 |
| pv_test_r2 | 0.99999997 |
| pv_test_smape | 0.002940 (0.29%) |
| pv_test_bias | -0.001335 |
| wt_test_rmse | 0.499709 |
| wt_test_r2 | 0.992730 |
| wt_test_smape | 52.552618 (52.55%) |
| wt_test_bias | 0.132177 |

### Metrik Tambahan dari ridge_metrics.json (Test Set)

| Metric | PV | WT |
|---|---:|---:|
| MAE | 0.004523 | 0.272040 |
| nRMSE | 3.49e-05 | 0.249201 |
| MAPE_safe | 0.290% | 72.34% |
| Bias | -0.001335 | 0.132177 |

### Metrik Tambahan dari ridge_metrics.json (Validation Set)

| Metric | PV | WT |
|---|---:|---:|
| val_mae | 0.004604 | 0.299178 |
| val_rmse | 0.006098 | 0.542347 |
| val_nrmse | 3.57e-05 | 0.377345 |
| val_smape | 0.296% | 59.80% |
| val_r2 | 0.99999996 | 0.987659 |
| val_bias | -0.000113 | 0.226991 |

---

## Status File

| Item | Status |
|---|---:|
| **supply_model_leaderboard.csv** — row Ridge | ✅ Ada |
| **ridge_metrics.json** — file exists | ✅ Ada |
| **ridge_metrics.json** — valid JSON | ✅ Valid — 39 baris, semua field terbaca |
| **NaN/Inf pada metrik utama** | ✅ Tidak ada — semua nilai finite |

---

## Analisis Kelayakan

### PV Ridge

| Aspek | Nilai | Keterangan |
|---|---:|---:|
| R² test | 0.99999997 | ✅ Hampir sempurna |
| sMAPE test | 0.29% | ✅ Sangat rendah |
| RMSE test | 0.0057 | ✅ Sangat kecil |
| Bias test | -0.0013 | ✅ Mendekati nol (sedikit underestimasi) |
| Train rows | 4.748 | |
| Test rows | 1.096 | |

**Verdict PV: ✅ SANGAT LAYAK** — Ridge menunjukkan performa prediksi PV yang hampir sempurna. Layak sebagai base model Ensemble untuk PV.

### WT Ridge

| Aspek | Nilai | Keterangan |
|---|---:|---:|
| R² test | 0.99273 | ✅ Sangat tinggi |
| sMAPE test | 52.55% | ⚠️ Tinggi, tapi wajar untuk WT zero-inflated |
| MAE test | 0.272 | ✅ Wajar untuk magnitude WT |
| RMSE test | 0.500 | ✅ Wajar |
| Bias test | 0.132 | ⚠️ Overestimasi positif (rata-rata ~0.13 unit) |
| MAPE_safe test | 72.34% | ⚠️ Tinggi, WT banyak nilai nol |

**Verdict WT: ✅ LAYAK (dengan catatan)** — Ridge adalah model dengan WT sMAPE terendah (52.55%) dibanding RF (162.92%), XGB (157.45%), dan DLinear (108.20%). Layak sebagai base model untuk WT, namun perlu diperhatikan:
1. WT sMAPE tinggi adalah karakteristik data zero-inflated, bukan masalah model.
2. Ridge memiliki WT bias positif (overestimasi 0.132) — perlu diwaspadai di Ensemble.
3. Ridge WT metrics paling baik di antara keempat model.

---

## Checklist

| Item | Status |
|---|---|
| Leaderboard Ridge terbaca | ✅ Ya |
| ridge_metrics.json tersedia & valid | ✅ Ya |
| PV metrics Ridge tidak NaN/Inf | ✅ Ya — semua finite |
| WT metrics Ridge tidak NaN/Inf | ✅ Ya — semua finite |
| Ridge layak kandidat base model PV | ✅ Sangat layak |
| Ridge layak kandidat base model WT | ✅ Layak (dengan catatan bias positif) |
| Tidak ada file/artifact baru dibuat | ✅ Ya — hanya laporan audit |

---

## Caveat

| No | Caveat | Detail |
|---:|---:|---:|
| 1 | **Bias WT positif** | Ridge cenderung overestimasi WT rata-rata 0.132 unit. Perlu diwaspadai saat Ensemble. |
| 2 | **sMAPE WT tidak bisa dijadikan satu-satunya metrik** | Data WT zero-inflated menyebabkan sMAPE tinggi secara artifisial. Gunakan MAE, RMSE, R² sebagai metrik utama untuk WT. |
| 3 | **Metrics dihitung pada 1.096 rows** | Jika DLinear di-include dalam Ensemble, metrics perlu dihitung ulang pada common 1.066 rows untuk perbandingan fair. |
| 4 | **Target adalah physical estimate** | Bukan actual production. Namun ini konsisten antar model. |

---

## Verdict

**PASS** ✅

- ✅ Ridge termasuk base model Ensemble yang paling kuat secara metrics, khususnya untuk PV.
- ✅ PV sMAPE 0.29% dan R² 0.99999997 — hampir sempurna.
- ✅ WT metrics paling baik di antara keempat model.
- ✅ ridge_metrics.json valid dan lengkap.
- ✅ Aman lanjut ke **Tahap 5A-3C — Audit Metrics Random Forest**.