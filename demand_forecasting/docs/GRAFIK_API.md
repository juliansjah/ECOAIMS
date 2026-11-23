# GRAFIK API — Dokumentasi Endpoint untuk Chart PV, WT, dan Total Supply

Dokumen ini berisi daftar lengkap endpoint BE (port 8008) yang digunakan untuk
menampilkan grafik "Prediksi PV", "Prediksi WT", dan "Prediksi Total Supply"
di Frontend.

---

## DAFTAR ISI

1. [Endpoint Utama — Produksi Ensemble](#1-production-ensemble-predictions)
2. [Endpoint Perbandingan Multi-Model](#2-model-comparison-predictions)
3. [Endpoint Baseline ML (Ridge/RF)](#3-baseline-ml-predictions)
4. [Endpoint Physical Estimate](#4-physical-supply-estimate)
5. [Endpoint Leaderboard](#5-leaderboard)
6. [Endpoint Benchmarking Summary](#6-benchmarking-summary)
7. [Endpoint Benchmarking Tables](#7-benchmarking-tables)

---

## 1. PRODUCTION ENSEMBLE PREDICTIONS

**Endpoint:** `GET /api/v1/forecast/supply/predictions/test`

**Deskripsi:** Mengembalikan prediksi produksi dari model
EnsembleWeightedAverage (operational reference). Data ini adalah sumber utama
untuk grafik garis (line chart) PV, WT, dan Total Supply.

### Request
Tidak ada parameter. Tidak ada request body.

### Response (200 OK)
```json
{
  "status": "ok",
  "source": "supply_forecasting/artifacts/ensemble_test_predictions.csv",
  "model": "EnsembleWeightedAverage",
  "target_source": "physical_estimate",
  "rows": 366,
  "columns": [
    "date",
    "pv_actual",
    "pv_ensemble_pred",
    "wt_actual",
    "wt_ensemble_pred",
    "total_actual",
    "total_ensemble_pred"
  ],
  "records": [
    {
      "date": "2022-01-01",
      "pv_actual": 102.5,
      "pv_ensemble_pred": 100.3,
      "wt_actual": 45.2,
      "wt_ensemble_pred": 44.8,
      "total_actual": 147.7,
      "total_ensemble_pred": 145.1
    }
  ]
}
```

### Contoh Penggunaan Fetch
```javascript
const res = await fetch('http://127.0.0.1:8008/api/v1/forecast/supply/predictions/test');
const data = await res.json();
// data.records[] untuk grafik
```

### Mapping untuk Grafik
| Grafik          | X-Axis | Y-Axis Actual        | Y-Axis Predicted       |
|-----------------|--------|----------------------|------------------------|
| Prediksi PV     | date   | records[i].pv_actual | records[i].pv_ensemble_pred |
| Prediksi WT     | date   | records[i].wt_actual | records[i].wt_ensemble_pred |
| Prediksi Total  | date   | records[i].total_actual | records[i].total_ensemble_pred |

---

## 2. MODEL COMPARISON PREDICTIONS

**Endpoint:** `GET /api/v1/forecast/supply/predictions/comparison/test`

**Deskripsi:** Mengembalikan prediksi gabungan dari ensemble (produksi) +
archived (DLinear) + candidate (BiLSTM). Cocok untuk grafik perbandingan
multi-model.

### Request
Tidak ada parameter. Tidak ada request body.

### Response (200 OK)
```json
{
  "status": "ok",
  "purpose": "model_comparison",
  "production_model": "EnsembleWeightedAverage",
  "archived_models": ["dlinear"],
  "candidate_models": ["bilstm"],
  "unavailable_models": [],
  "source": {
    "ensemble": "supply_forecasting/artifacts/ensemble_test_predictions.csv",
    "dlinear": "supply_forecasting/artifacts/dlinear_test_predictions.csv",
    "bilstm": "supply_forecasting/artifacts/bilstm_test_predictions.csv"
  },
  "rows": 366,
  "columns": [
    "date",
    "pv_actual",
    "pv_ensemble_pred",
    "wt_actual",
    "wt_ensemble_pred",
    "total_actual",
    "total_ensemble_pred",
    "pv_dlinear_pred",
    "wt_dlinear_pred",
    "total_dlinear_pred",
    "pv_bilstm_pred",
    "wt_bilstm_pred",
    "total_bilstm_pred"
  ],
  "records": [
    {
      "date": "2022-01-01",
      "pv_actual": 102.5,
      "pv_ensemble_pred": 100.3,
      "wt_actual": 45.2,
      "wt_ensemble_pred": 44.8,
      "total_actual": 147.7,
      "total_ensemble_pred": 145.1,
      "pv_dlinear_pred": 98.2,
      "wt_dlinear_pred": 43.5,
      "total_dlinear_pred": 141.7,
      "pv_bilstm_pred": 101.1,
      "wt_bilstm_pred": 45.0,
      "total_bilstm_pred": 146.1
    }
  ],
  "dlinear_available": true,
  "dlinear_status": "archived_removed",
  "dlinear_first_valid_date": "2022-01-01",
  "dlinear_last_valid_date": "2024-12-31",
  "dlinear_null_rows": 0,
  "bilstm_available": true,
  "bilstm_status": "candidate_comparison",
  "bilstm_first_valid_date": "2022-01-01",
  "bilstm_last_valid_date": "2024-12-31",
  "bilstm_null_rows": 0
}
```

### Kolom Per Model
| Model       | Status             | Prefix Columns                     |
|-------------|--------------------|------------------------------------|
| Ensemble    | production         | pv_ensemble_pred, wt_ensemble_pred, total_ensemble_pred |
| DLinear     | archived_removed   | pv_dlinear_pred, wt_dlinear_pred, total_dlinear_pred |
| BiLSTM      | candidate_comparison | pv_bilstm_pred, wt_bilstm_pred, total_bilstm_pred |

---

## 3. BASELINE ML PREDICTIONS

**Endpoint:** `GET /api/v1/forecast/supply/baseline/predictions/test`

**Deskripsi:** Mengembalikan test-set predictions dari model baseline
(Ridge, RandomForestRegressor). Baseline menggunakan physical-estimate targets.

### Request
Tidak ada parameter. Tidak ada request body.

### Response (200 OK)
```json
[
  {
    "date": "2022-01-01",
    "pv_actual": 102.5,
    "pv_ridge_pred": 100.1,
    "pv_random_forest_pred": 99.8,
    "wt_actual": 45.2,
    "wt_ridge_pred": 44.5,
    "wt_random_forest_pred": 44.2,
    "total_actual": 147.7,
    "total_ridge_pred": 144.6,
    "total_random_forest_pred": 144.0
  }
]
```

**Catatan:** Kolom aktual bergantung pada isi CSV
`baseline_test_predictions.csv`. Struktur di atas adalah tipikal.

### Endpoint Pendukung Baseline Lainnya

| Endpoint | Method | Deskripsi |
|----------|--------|-----------|
| `/api/v1/forecast/supply/baseline/status` | GET | Status ketersediaan artifact baseline |
| `/api/v1/forecast/supply/baseline/leaderboard` | GET | Leaderboard perbandingan model baseline |
| `/api/v1/forecast/supply/baseline/manifest` | GET | Training manifest baseline |

---

## 4. PHYSICAL SUPPLY ESTIMATE

**Endpoint:** `POST /api/v1/forecast/supply/physical/estimate`

**Deskripsi:** Menghitung estimasi energi harian PV dan WT berdasarkan
input cuaca (GHI dan kecepatan angin). Model fisik murni (tanpa ML).

### Request Body
```json
{
  "ghi_daily_kWh_m2": 5.2,
  "wind_speed_mean": 6.8,
  "day_status": "complete_day"
}
```

| Field | Tipe | Wajib | Deskripsi |
|-------|------|-------|-----------|
| ghi_daily_kWh_m2 | float | Ya | Daily GHI irradiance (kWh/m²), ≥ 0 |
| wind_speed_mean | float | Ya | Mean wind speed (m/s), ≥ 0 |
| day_status | string/null | Tidak | Opsional: "complete_day", "partial_day", "no_data", atau null |

### Response (200 OK)
```json
{
  "estimated_pv_kWh_day": 120.45,
  "estimated_wt_kWh_day": 55.32,
  "estimated_total_supply_kWh_day": 175.77,
  "confidence": "normal"
}
```

### Field Response
| Field | Tipe | Deskripsi |
|-------|------|-----------|
| estimated_pv_kWh_day | float | Estimasi energi PV harian (kWh) |
| estimated_wt_kWh_day | float | Estimasi energi WT harian (kWh) |
| estimated_total_supply_kWh_day | float | Total estimasi suplai (PV+WT) dalam kWh |
| confidence | string | Label: "normal", "low", "none", atau "unknown" |

---

## 5. LEADERBOARD

**Endpoint:** `GET /api/v1/forecast/supply/leaderboard`

**Deskripsi:** Mengembalikan leaderboard model untuk tab Supply Forecasting.

### Request
Tidak ada parameter. Tidak ada request body.

### Response (200 OK)
```json
[
  {
    "rank": 1,
    "model": "GRU",
    "category": "sequential",
    "pv_rmse": 26.71,
    "wt_rmse": 28.15,
    "total_rmse": 26.71,
    "interpretation": "Best non-production sequential candidate"
  },
  {
    "rank": 2,
    "model": "BiLSTM",
    "category": "sequential",
    "pv_rmse": 27.19,
    "wt_rmse": 28.53,
    "total_rmse": 26.92,
    "interpretation": "Best non-production sequential candidate"
  }
]
```

**Catatan:** Response aktual tergantung implementasi `load_supply_leaderboard()`.

---

## 6. BENCHMARKING SUMMARY

**Endpoint:** `GET /api/reports/benchmarking-summary`

**Deskripsi:** Mengembalikan ringkasan benchmarking semua model (11 model:
1 operational reference + 10 candidates) dalam format yang siap ditampilkan
di tab Reports.

### Request
Tidak ada parameter. Tidak ada request body.

### Response (200 OK)
```json
{
  "generated_at": "2026-05-24T14:51:29.472531",
  "total_models_processed": 11,
  "models_with_metrics": 11,
  "models_not_found": 0,
  "operational_reference": [
    {
      "model": "EnsembleWeightedAverage",
      "category": "Operational Reference",
      "interpretation": "Production reference for endpoint comparison",
      "pv_rmse": 0.012,
      "pv_mae": null,
      "pv_smape": 0.0054,
      "pv_r2": 1.0,
      "pv_bias": -0.0008,
      "wt_rmse": 0.295,
      "wt_mae": null,
      "wt_smape": 162.27,
      "wt_r2": 0.997,
      "wt_bias": 2.979,
      "total_rmse": 0.295,
      "total_mae": null,
      "total_smape": 0.088,
      "total_r2": 1.0,
      "total_bias": 0.035
    }
  ],
  "candidate_models": [
    {
      "model": "GRU",
      "category": "Candidate Model",
      "interpretation": "Best non-production sequential candidate",
      "pv_rmse": 26.71,
      "wt_rmse": 28.15,
      "total_rmse": 26.71,
      "pv_mae": ...,
      "wt_mae": ...,
      ...
    }
  ]
}
```

### Mapping untuk Tabel Benchmarking
| Tabel              | Data Source                          |
|--------------------|--------------------------------------|
| PV Performance     | operational_reference[0].pv_* + candidate_models[*].pv_* |
| WT Performance     | operational_reference[0].wt_* + candidate_models[*].wt_* |
| Total Performance  | operational_reference[0].total_* + candidate_models[*].total_* |
| Ranking            | candidate_models[] (sorted by total_rmse ASC) |

---

## 7. BENCHMARKING TABLES

**Endpoint:** `GET /api/reports/benchmarking-tables`

**Deskripsi:** Endpoint khusus yang mengembalikan 4 tabel siap-pakai
untuk tab Reports (PV, WT, Total, Ranking).

### Request
Tidak ada parameter. Tidak ada request body.

### Response (200 OK)
```json
{
  "pv": { "table_title": "...", "target": "pv", "rows": [...] },
  "wt": { "table_title": "...", "target": "wt", "rows": [...] },
  "total": { "table_title": "...", "target": "total", "rows": [...] },
  "ranking": { "table_title": "...", "rows": [...] }
}
```

---

## 8. ARTIFACT MANIFEST

**Endpoint:** `GET /api/v1/forecast/supply/manifest`

**Deskripsi:** Mengembalikan inventaris artifact supply forecasting
(Ridge, RandomForestRegressor, XGBRegressor).

### Response (200 OK)
```json
{
  "status": "ok",
  "artifacts_root": "supply_forecasting/artifacts/",
  "target_source": "physical_estimate",
  "available_models": ["Ridge", "RandomForestRegressor", "XGBRegressor"],
  "artifacts": {
    "leaderboard": [...],
    "metrics": [...],
    "predictions": [...],
    "models": [...]
  }
}
```

---

## REKOMENDASI PENGGUNAAN FE

### Grafik "Prediksi PV" — Gunakan Endpoint #1 atau #2
- **Sumber:** `GET /api/v1/forecast/supply/predictions/test`
- **Kolom:** `date` (X), `pv_actual` & `pv_ensemble_pred` (Y)
- **Tipe grafik:** Line chart dengan 2 garis (actual vs prediksi)

### Grafik "Prediksi WT" — Gunakan Endpoint #1 atau #2
- **Sumber:** `GET /api/v1/forecast/supply/predictions/test`
- **Kolom:** `date` (X), `wt_actual` & `wt_ensemble_pred` (Y)
- **Tipe grafik:** Line chart dengan 2 garis (actual vs prediksi)

### Grafik "Prediksi Total Supply" — Gunakan Endpoint #1 atau #2
- **Sumber:** `GET /api/v1/forecast/supply/predictions/test`
- **Kolom:** `date` (X), `total_actual` & `total_ensemble_pred` (Y)
- **Tipe grafik:** Line chart dengan 2 garis (actual vs prediksi)

### Tabel Ringkasan di Tab Reports
- **Sumber:** `GET /api/reports/benchmarking-summary`
- **Menampilkan:** Semua metrik (RMSE, MAE, SMAPE, R², BIAS) untuk 11 model

### Grafik Perbandingan Multi-Model
- **Sumber:** `GET /api/v1/forecast/supply/predictions/comparison/test`
- **Mapping dinamis:** Gunakan `columns[]` + `dlinear_available` /
  `bilstm_available` untuk menentukan kolom mana yang akan di-plot

---

## RIWAYAT DOKUMEN

| Tanggal | Versi | Perubahan |
|---------|-------|-----------|
| 2026-05-24 | v1.0 | Dokumentasi awal — 8 endpoint untuk grafik PV, WT, Total Supply |
