# Tahap 5A-4C — Desain Kontrak Metrics JSON Ensemble

**Timestamp:** 2026-05-15 08:16 WIB
**Sumber:**
- `docs/report_ensemble_nama_metode_5a4a.md` (5A-4A: nama & metode)
- `docs/report_ensemble_kontrak_csv_5a4b.md` (5A-4B: kontrak CSV)

**Artifact target (akan dibuat di tahap implementasi):**
`supply_forecasting/artifacts/ensemble_metrics.json`

---

## 1. Struktur JSON yang Direkomendasikan

```json
{
  "model_name": "EnsembleWeightedAverage",
  "method": "inverse_rmse_weighted_average",
  "base_models": ["Ridge", "RandomForestRegressor", "XGBRegressor"],
  "weighting_strategy": "Inverse RMSE — bobot proporsional terhadap 1/RMSE masing-masing base model",
  "alignment_strategy": "Inner join by date, sort ascending by date",
  "date_min": "2022-01-31",
  "date_max": "2024-12-31",
  "n_rows": 1066,
  "created_at": "",
  "pv_metrics": {
    "pv_test_mae": null,
    "pv_test_rmse": null,
    "pv_test_nrmse": null,
    "pv_test_smape": null,
    "pv_test_r2": null,
    "pv_test_bias": null
  },
  "wt_metrics": {
    "wt_test_mae": null,
    "wt_test_rmse": null,
    "wt_test_nrmse": null,
    "wt_test_smape": null,
    "wt_test_r2": null,
    "wt_test_bias": null
  },
  "total_metrics": {
    "total_test_mae": null,
    "total_test_rmse": null,
    "total_test_bias": null
  },
  "pv_weights": {
    "Ridge": 0.0,
    "RandomForestRegressor": 0.0,
    "XGBRegressor": 0.0
  },
  "wt_weights": {
    "Ridge": 0.0,
    "RandomForestRegressor": 0.0,
    "XGBRegressor": 0.0
  }
}
```

---

## 2. Daftar Metrics Wajib

### Metrics PV (6 metrics)
| Field | Deskripsi |
|---|---|
| `pv_test_mae` | Mean Absolute Error PV |
| `pv_test_rmse` | Root Mean Square Error PV |
| `pv_test_nrmse` | Normalized RMSE PV (RMSE / (max - min)) |
| `pv_test_smape` | Symmetric Mean Absolute Percentage Error PV |
| `pv_test_r2` | R² Score PV |
| `pv_test_bias` | Bias PV (mean prediction - mean actual) |

### Metrics WT (6 metrics)
| Field | Deskripsi |
|---|---|
| `wt_test_mae` | Mean Absolute Error WT |
| `wt_test_rmse` | Root Mean Square Error WT |
| `wt_test_nrmse` | Normalized RMSE WT |
| `wt_test_smape` | Symmetric Mean Absolute Percentage Error WT |
| `wt_test_r2` | R² Score WT |
| `wt_test_bias` | Bias WT |

### Metrics Total Supply (3 metrics)
| Field | Deskripsi |
|---|---|
| `total_test_mae` | Mean Absolute Error total supply (PV + WT) |
| `total_test_rmse` | Root Mean Square Error total supply |
| `total_test_bias` | Bias total supply |

**Total metrics: 15 fields** (6 PV + 6 WT + 3 total)

---

## 3. Daftar Metadata Wajib

| Field | Tipe | Contoh Nilai | Deskripsi |
|---|---|---|---|
| `model_name` | string | `EnsembleWeightedAverage` | Nama model Ensemble |
| `method` | string | `inverse_rmse_weighted_average` | Metode Ensemble |
| `base_models` | array of strings | `["Ridge", "RandomForestRegressor", "XGBRegressor"]` | Daftar base models |
| `weighting_strategy` | string | `Inverse RMSE — ...` | Penjelasan strategi bobot |
| `alignment_strategy` | string | `Inner join by date, sort ascending by date` | Strategi alignment |
| `date_min` | string | `2022-01-31` | Tanggal minimum data |
| `date_max` | string | `2024-12-31` | Tanggal maksimum data |
| `n_rows` | integer | `1066` | Jumlah baris data |
| `created_at` | string (ISO 8601) | `""` (akan diisi saat implementasi) | Timestamp pembuatan |

**Total metadata: 9 fields**

---

## 4. Daftar Weights Wajib

| Field | Tipe | Contoh | Deskripsi |
|---|---|---|---|
| `pv_weights` | object | `{"Ridge": 0.0, "RandomForestRegressor": 0.0, "XGBRegressor": 0.0}` | Bobot base models untuk PV |
| `wt_weights` | object | `{"Ridge": 0.0, "RandomForestRegressor": 0.0, "XGBRegressor": 0.0}` | Bobot base models untuk WT |

> ⚠️ **Catatan:** Nilai bobot aktual **belum dihitung** pada tahap ini. Semua bobot diisi `0.0` sebagai placeholder. Bobot aktual akan dihitung saat implementasi Ensemble (Tahap 5A-5) berdasarkan inverse RMSE dari leaderboard.

---

## 5. Catatan Penting

1. **Nilai aktual metrics belum dibuat** — semua metrics diisi `null` pada desain ini. Nilai aktual akan diisi saat implementasi Ensemble.
2. **Nilai bobot aktual belum dihitung** — semua weights diisi `0.0` sebagai placeholder.
3. **DLinear tidak masuk base models** — DLinear tidak tercantum di `base_models`, `pv_weights`, maupun `wt_weights`. Jika di masa depan DLinear dijadikan base model, struktur JSON perlu ditambahi field `dlinear` di weights.
4. **Format konsisten dengan base models** — struktur metrics PV/WT mengikuti format yang sama dengan metrics base models (MAE, RMSE, NRMSE, sMAPE, R², Bias) untuk memudahkan perbandingan di leaderboard.
5. **`created_at` akan diisi saat implementasi** — menggunakan format ISO 8601 (contoh: `2026-05-15T08:16:00+07:00`).

---

## Checklist

| Item | Status |
|---|---|
| Struktur JSON direkomendasikan | ✅ 1 file mencakup metadata, metrics, weights |
| Metrics PV (6) ditentukan | ✅ `mae`, `rmse`, `nrmse`, `smape`, `r2`, `bias` |
| Metrics WT (6) ditentukan | ✅ `mae`, `rmse`, `nrmse`, `smape`, `r2`, `bias` |
| Metrics total (3) ditentukan | ✅ `mae`, `rmse`, `bias` |
| Metadata wajib (9) ditentukan | ✅ `model_name` s.d. `created_at` |
| Weights wajib (2 objek) ditentukan | ✅ `pv_weights` + `wt_weights` dengan 3 base model |
| Nilai aktual belum dibuat | ✅ Semua metrics = `null`, weights = `0.0` |
| DLinear tidak masuk base models | ✅ Tidak tercantum di weights |
| Tidak ada metrics JSON dibuat | ✅ Hanya dokumen desain |
| Tidak ada training/predictions Ensemble | ✅ |
| Tidak ada artifacts baru dibuat | ✅ |
| Tidak ada leaderboard/manifest/endpoint diubah | ✅ |

---

## Verdict

**PASS** ✅ — Kontrak metrics JSON untuk `EnsembleWeightedAverage` siap. Aman lanjut ke **Tahap 5A-4D: Desain Kontrak Config Artifacts Ensemble**.