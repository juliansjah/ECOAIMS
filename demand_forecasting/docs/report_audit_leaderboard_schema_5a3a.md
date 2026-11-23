# Tahap 5A-3A — Audit Schema supply_model_leaderboard.csv untuk Ensemble

**Timestamp:** 2026-05-15 08:06 WIB
**File:** `supply_forecasting/artifacts/supply_model_leaderboard.csv`
**Dasar:** 5A-2F-5 (verdict akhir kesiapan predictions)

---

## Hasil Audit Schema

| Item | Hasil |
|---|---:|
| **File exists** | ✅ Ya — `supply_forecasting/artifacts/supply_model_leaderboard.csv` |
| **File size > 0** | ✅ Ya — 5 baris (1 header + 4 data) |
| **Row count** | **4** (Ridge, RandomForestRegressor, XGBRegressor, DLinear) |
| **Column count** | **10** |
| **Models** | Ridge, RandomForestRegressor, XGBRegressor, DLinear |

---

## Daftar Kolom

| # | Kolom | Tipe | Termasuk Metrics |
|---:|---:|---:|
| 1 | `model` | string | ❌ Identifier |
| 2 | `target_source` | string | ❌ Konfigurasi |
| 3 | `pv_test_rmse` | float | ✅ PV Metrics |
| 4 | `pv_test_r2` | float | ✅ PV Metrics |
| 5 | `pv_test_smape` | float | ✅ PV Metrics |
| 6 | `pv_test_bias` | float | ✅ PV Metrics |
| 7 | `wt_test_rmse` | float | ✅ WT Metrics |
| 8 | `wt_test_r2` | float | ✅ WT Metrics |
| 9 | `wt_test_smape` | float | ✅ WT Metrics |
| 10 | `wt_test_bias` | float | ✅ WT Metrics |

---

## Metrics Tersedia per Model

| Model | PV RMSE | PV R² | PV sMAPE | PV Bias | WT RMSE | WT R² | WT sMAPE | WT Bias |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Ridge | 0.0057 | 0.99999 | 0.0029 | -0.0013 | 0.4997 | 0.99273 | 52.55 | 0.1322 |
| RandomForestRegressor | 1.9028 | 0.99665 | 0.5898 | 0.0333 | 0.7413 | 0.98399 | 162.92 | 0.1004 |
| XGBRegressor | 0.8332 | 0.99936 | 0.2484 | -0.0098 | 0.2863 | 0.99761 | 157.45 | 0.0025 |
| DLinear | 28.4555 | 0.25529 | 14.3070 | -2.5835 | 4.3834 | 0.45128 | 108.20 | 0.7214 |

---

## Catatan Penting

1. **Keempat model target terdaftar** ✅ — Ridge, RandomForestRegressor, XGBRegressor, DLinear.
2. **Semua 8 metrics column tersedia** ✅ — PV (rmse, r2, smape, bias) dan WT (rmse, r2, smape, bias).
3. **DLinear memiliki metrics yang jauh lebih lemah** dari model lain, khususnya untuk PV:
   - PV sMAPE DLinear = 14.31% vs Ridge = 0.29%, XGB = 0.25%, RF = 0.59%
   - PV R² DLinear = 0.255 vs model lain > 0.996
   - Hal ini memperkuat caveat dari 5A-2F-5 bahwa DLinear mungkin hanya layak sebagai pembanding, bukan input Ensemble.
4. **WT sMAPE tinggi untuk semua model** — Ridge (52.55%), XGB (157.45%), RF (162.92%), DLinear (108.20%) — mengonfirmasi WT zero-inflated.
5. **Semua model menggunakan `target_source = physical_estimate`** — konsisten.

---

## Checklist

| Item | Status |
|---|---|
| Leaderboard readable | ✅ Ya — file CSV valid, 4 baris data |
| 4 model tersedia | ✅ Ya — Ridge, RandomForestRegressor, XGBRegressor, DLinear |
| Metrics PV tersedia | ✅ Ya — `pv_test_rmse`, `pv_test_r2`, `pv_test_smape`, `pv_test_bias` |
| Metrics WT tersedia | ✅ Ya — `wt_test_rmse`, `wt_test_r2`, `wt_test_smape`, `wt_test_bias` |
| Tidak ada file/artifact baru dibuat | ✅ Ya — hanya laporan audit |

---

## Verdict

**PASS** ✅

- ✅ Schema leaderboard lengkap dan readable.
- ✅ Keempat model target terdaftar.
- ✅ Semua 8 metrics column (PV + WT) tersedia.
- ✅ Aman lanjut ke **Tahap 5A-3B** (audit metrics individu / hitung ulang metrics pada common dataset).

### Catatan untuk 5A-3B

Meskipun leaderboard sudah menyediakan metrics, perlu dipertimbangkan bahwa metrics saat ini dihitung pada dataset penuh masing-masing model (Ridge/RF/XGB = 1.096 rows, DLinear = 1.066 rows), bukan pada common aligned dataset 1.066 rows. Untuk perbandingan yang fair, **hitung ulang metrics pada common 1.066 rows** di 5A-3B.