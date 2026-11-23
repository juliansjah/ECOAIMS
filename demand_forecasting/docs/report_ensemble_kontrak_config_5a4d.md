# Tahap 5A-4D — Desain Kontrak Config Artifacts Ensemble

**Timestamp:** 2026-05-15 08:16 WIB
**Sumber:**
- `docs/report_ensemble_nama_metode_5a4a.md` (5A-4A: nama & metode)
- `docs/report_ensemble_kontrak_csv_5a4b.md` (5A-4B: kontrak CSV)
- `docs/report_ensemble_kontrak_metrics_5a4c.md` (5A-4C: kontrak metrics)

**Artifact targets (akan dibuat di tahap implementasi):**
- `supply_forecasting/artifacts/model_artifacts/pv/ensemble_config.json`
- `supply_forecasting/artifacts/model_artifacts/wt/ensemble_config.json`

---

## 1. Struktur Config untuk PV

**File:** `supply_forecasting/artifacts/model_artifacts/pv/ensemble_config.json`

```json
{
  "model_name": "EnsembleWeightedAverage",
  "target": "pv",
  "method": "inverse_rmse_weighted_average",
  "base_models": ["Ridge", "RandomForestRegressor", "XGBRegressor"],
  "weights": {
    "Ridge": 0.0,
    "RandomForestRegressor": 0.0,
    "XGBRegressor": 0.0
  },
  "prediction_columns": {
    "ensemble_prediction": "pv_ensemble_pred",
    "base_model_predictions": [
      "pv_ridge_pred",
      "pv_random_forest_pred",
      "pv_xgboost_pred"
    ]
  },
  "actual_column": "pv_actual",
  "date_column": "date",
  "alignment_strategy": {
    "method": "inner_join",
    "key": "date",
    "sort": "ascending",
    "expected_rows": 1066,
    "date_min": "2022-01-31",
    "date_max": "2024-12-31"
  },
  "created_at": ""
}
```

---

## 2. Struktur Config untuk WT

**File:** `supply_forecasting/artifacts/model_artifacts/wt/ensemble_config.json`

```json
{
  "model_name": "EnsembleWeightedAverage",
  "target": "wt",
  "method": "inverse_rmse_weighted_average",
  "base_models": ["Ridge", "RandomForestRegressor", "XGBRegressor"],
  "weights": {
    "Ridge": 0.0,
    "RandomForestRegressor": 0.0,
    "XGBRegressor": 0.0
  },
  "prediction_columns": {
    "ensemble_prediction": "wt_ensemble_pred",
    "base_model_predictions": [
      "wt_ridge_pred",
      "wt_random_forest_pred",
      "wt_xgboost_pred"
    ]
  },
  "actual_column": "wt_actual",
  "date_column": "date",
  "alignment_strategy": {
    "method": "inner_join",
    "key": "date",
    "sort": "ascending",
    "expected_rows": 1066,
    "date_min": "2022-01-31",
    "date_max": "2024-12-31"
  },
  "created_at": ""
}
```

---

## 3. Detail Field Config

| Field | Tipe | Wajib | Deskripsi |
|---|---|---|---|
| `model_name` | string | ✅ | Nama model Ensemble (`EnsembleWeightedAverage`) |
| `target` | string | ✅ | Target prediksi (`pv` atau `wt`) |
| `method` | string | ✅ | Metode Ensemble (`inverse_rmse_weighted_average`) |
| `base_models` | array of strings | ✅ | Daftar base models yang digunakan dalam Ensemble |
| `weights` | object | ✅ | Bobot masing-masing base model (akan diisi saat implementasi) |
| `prediction_columns.ensemble_prediction` | string | ✅ | Nama kolom prediksi Ensemble di CSV |
| `prediction_columns.base_model_predictions` | array of strings | ✅ | Nama kolom prediksi masing-masing base model di CSV |
| `actual_column` | string | ✅ | Nama kolom aktual di CSV |
| `date_column` | string | ✅ | Nama kolom date di CSV |
| `alignment_strategy` | object | ✅ | Detail strategi alignment |
| `created_at` | string | ✅ | Timestamp pembuatan (ISO 8601, akan diisi saat implementasi) |

---

## 4. Base Models

| Target | Base Models | Keterangan |
|---|---|---|
| PV | `Ridge`, `RandomForestRegressor`, `XGBRegressor` | Ridge dominan (RMSE 0.0057), XGB sMAPE terbaik (0.25%), RF untuk diversitas |
| WT | `Ridge`, `RandomForestRegressor`, `XGBRegressor` | XGB dominan (MAE 0.058), Ridge sMAPE terendah (52.55%), RF untuk diversitas |

> DLinear **tidak** tercantum di `base_models` untuk PV maupun WT.

---

## 5. Prediction Columns

| Target | Ensemble Column | Base Model Columns |
|---|---|---|
| PV | `pv_ensemble_pred` | `pv_ridge_pred`, `pv_random_forest_pred`, `pv_xgboost_pred` |
| WT | `wt_ensemble_pred` | `wt_ridge_pred`, `wt_random_forest_pred`, `wt_xgboost_pred` |

---

## 6. Alignment Strategy

| Parameter | Nilai |
|---|---|
| **Method** | Inner join by `date` |
| **Join key** | `date` |
| **Sort order** | Ascending by `date` |
| **Expected rows** | 1.066 |
| **Date range** | `2022-01-31` s.d. `2024-12-31` |

---

## 7. Status DLinear

| Item | Status |
|---|---|
| **Masuk base models config?** | ❌ Tidak |
| **Masuk weights?** | ❌ Tidak |
| **Comparator di CSV?** | ✅ Ya (kolom opsional) |
| **Perubahan di masa depan?** | Jika DLinear layak, tambahkan ke `base_models` dan `weights` di config |

---

## 8. Catatan Penting

1. **Config ini bukan model binary** — hanya JSON config. Tidak ada file `.joblib`, `.pkl`, atau `.pt` yang terkait.
2. **Nilai bobot aktual belum diisi** — semua weights = `0.0` sebagai placeholder. Bobot aktual akan dihitung dari inverse RMSE leaderboard saat implementasi.
3. **DLinear tidak masuk base models awal** — tidak tercantum di `base_models` maupun `weights`. Jika di masa depan DLinear layak menjadi base model, config perlu ditambahi.
4. **`created_at` akan diisi saat implementasi** — menggunakan format ISO 8601.
5. **Dua file config terpisah** — satu untuk PV, satu untuk WT. Hal ini memungkinkan bobot yang berbeda untuk tiap target (Ridge dominan PV, XGB dominan WT).

---

## 9. Ringkasan Perbandingan Config PV vs WT

| Field | Config PV | Config WT |
|---|---|---|
| `target` | `pv` | `wt` |
| `prediction_columns.ensemble_prediction` | `pv_ensemble_pred` | `wt_ensemble_pred` |
| `prediction_columns.base_model_predictions` | `pv_ridge_pred`, `pv_random_forest_pred`, `pv_xgboost_pred` | `wt_ridge_pred`, `wt_random_forest_pred`, `wt_xgboost_pred` |
| `actual_column` | `pv_actual` | `wt_actual` |
| Sisa field | Sama | Sama |

---

## Checklist

| Item | Status |
|---|---|
| Struktur config PV ditentukan | ✅ `model_name`, `target`, `method`, `base_models`, `weights`, `prediction_columns`, `actual_column`, `date_column`, `alignment_strategy`, `created_at` |
| Struktur config WT ditentukan | ✅ Sama seperti PV dengan target dan kolom disesuaikan |
| Base models PV = Ridge, RF, XGB | ✅ Tercantum |
| Base models WT = Ridge, RF, XGB | ✅ Tercantum |
| Prediction columns sesuai CSV kontrak | ✅ PV: `pv_ensemble_pred` + 3 base cols; WT: `wt_ensemble_pred` + 3 base cols |
| Alignment strategy sesuai 5A-2F | ✅ Inner join by date, sort ascending, 1.066 rows, 2022-01-31 s.d. 2024-12-31 |
| DLinear tidak masuk base models | ✅ Tidak tercantum |
| DLinear tetap sebagai comparator | ✅ Tercatat di catatan |
| Config bukan model binary | ✅ Hanya JSON, tidak ada `.joblib`/`.pkl`/`.pt` |
| Tidak ada config dibuat | ✅ Hanya dokumen desain |
| Tidak ada training/predictions Ensemble | ✅ |
| Tidak ada artifacts baru dibuat | ✅ |
| Tidak ada leaderboard/manifest/endpoint diubah | ✅ |

---

## Verdict

**PASS** ✅ — Kontrak config artifacts untuk `EnsembleWeightedAverage` siap. Aman lanjut ke **Tahap 5A-4E**.