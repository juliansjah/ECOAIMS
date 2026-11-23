# Audit Route & File — Tahap 3E-1 (Baseline Pra-Perubahan)

## 1. File Route Baseline

| Endpoint | File | Function Router | Baris |
|---|---|---|---|
| `GET /api/v1/forecast/supply/baseline/status` | `api/routes/supply_baseline.py` | `get_baseline_status()` | 105-157 |
| `GET /api/v1/forecast/supply/baseline/leaderboard` | `api/routes/supply_baseline.py` | `get_baseline_leaderboard()` | 160-202 |
| `GET /api/v1/forecast/supply/baseline/predictions/test` | `api/routes/supply_baseline.py` | `get_baseline_test_predictions()` | 205-247 |
| `GET /api/v1/forecast/supply/baseline/manifest` | `api/routes/supply_baseline.py` | `get_baseline_manifest()` | 250-282 |

**Router prefix**: `prefix="/api/v1/forecast/supply/baseline"` (baris 29-32)

**Registrasi**: Di `api/routes/__init__.py` melalui `app_factory.py` — router di-include dengan `app.include_router(supply_baseline.router)`.

---

## 2. Function/Loader Artifacts Baseline

Semua pembacaan artifact dilakukan **inline di route file** (`supply_baseline.py`), tanpa loader terpisah:

### `baseline_model_leaderboard.csv`
- **Path**: `artifacts/supply/baseline_model_leaderboard.csv` (via `DEFAULT_CONFIG.output_path`)
- **Lokasi sebenarnya**: `supply_forecasting/artifacts/baseline_model_leaderboard.csv` — ada di `DEFAULT_CONFIG.output_path.resolve()`?
- **Function**: `get_baseline_leaderboard()` baris 191-202 — `pd.read_csv(LEADERBOARD_PATH)` lalu `to_dict(orient="records")`
- **Fallback**: HTTP 404 jika file tidak ada

### `test_predictions_baseline.csv`
- **Path**: `artifacts/supply/test_predictions_baseline.csv` (via `DEFAULT_CONFIG.output_path`)
- **Function**: `get_baseline_test_predictions()` baris 236-247 — `pd.read_csv(TEST_PRED_PATH)` lalu `to_dict(orient="records")`
- **Fallback**: HTTP 404 jika file tidak ada

### `baseline_training_manifest.json`
- **Path**: `artifacts/supply/baseline_training_manifest.json`
- **Function**: `_load_manifest()` baris 82-97 — `json.load()` langsung
- **Fallback**: return `None`, endpoint manifest return HTTP 404

### Model flat artifacts (`.joblib`)
- **Path**: `artifacts/supply/model_artifacts/ridge_pv.joblib`, `ridge_wt.joblib`, `random_forest_pv.joblib`, `random_forest_wt.joblib`
- **Function**: Hanya dicek keberadaannya via `_check_artifact()` di endpoint `/status`
- **Tidak ada endpoint yang melayani download/prediction via API dari flat artifacts ini**

### Fungsi pembantu
- `_check_artifact(name, path)` — baris 62-79: `path.is_file()`
- `_load_manifest()` — baris 82-97: `json.load()` with OSError handling

### Catatan penting
- File `supply_forecasting/loader.py` yang sudah dibaca adalah **weather CSV loader** (S_2006_2024.csv), **bukan** loader untuk baseline artifacts.
- Model artifact (XGBoost) di nested path (`model_artifacts/xgboost_*.json`) sudah ada secara fisik tetapi **tidak di-load** oleh endpoint baseline — `REQUIRED_ARTIFACTS` (baris 40-48) hanya mencantumkan Ridge dan Random Forest.

---

## 3. Endpoint Supply Non-Baseline

### Hasil pencarian route registry

| Route | Ada/Belum | File |
|---|---|---|
| `GET /api/v1/forecast/supply/leaderboard` | **Belum ada** | — |
| `GET /api/v1/forecast/supply/models/leaderboard` | **Belum ada** | — |
| `GET /api/v1/forecast/supply/manifest` | **Belum ada** | — |
| Route supply lain yang standalone | **Belum ada** | — |

### Route supply lain yang sudah ada (di luar baseline)
- `GET /api/v1/forecast/physical/verify` — di `api/routes/supply_physical.py` (endpoint untuk physical estimate, non-ML)
- `GET /api/v1/forecast/physical/estimate` — di `api/routes/supply_physical.py` (sama, non-ML)

**Kesimpulan**: Belum ada satupun endpoint supply non-baseline yang melayani `supply_model_leaderboard.csv` atau model artifacts XGBoost.

---

## 4. Format Response Baseline Leaderboard

Response adalah **list of JSON objects** (dari `pd.read_csv().to_dict(orient="records")`).

### Field yang dikembalikan

```json
{
  "model_name": "Ridge",
  "target_name": "pv_physical_kWh_day",
  "mae": 0.0092199,
  "rmse": 0.0121773,
  "nrmse": 7.1269e-05,
  "mape_safe": 0.0059193,
  "smape": 0.0059191,
  "r2": 0.9999998,
  "bias": -0.0002127,
  "dataset": "validation",
  "target_label": "PV"
}
```

### Struktur lengkap (8 baris data dari CSV):
- 4 baris Ridge (PV validation, PV test, WT validation, WT test)
- 4 baris Random Forest (PV validation, PV test, WT validation, WT test)

### Karakteristik
- **Model level**: 2 model — Ridge, RandomForest
- **Target level**: Per-target (PV/WT) dan per-dataset (validation/test) dalam baris terpisah
- **Metrik**: mae, rmse, nrmse, mape_safe, smape, r2, bias
- **Tidak ada**: XGBoost — XGBoost tidak tercantum di CSV baseline ini

---

## 5. Isi `supply_model_leaderboard.csv`

### Lokasi file
`supply_forecasting/artifacts/supply_model_leaderboard.csv`

### Isi
```
model,target_source,pv_test_rmse,pv_test_r2,pv_test_smape,pv_test_bias,wt_test_rmse,wt_test_r2,wt_test_smape,wt_test_bias
Ridge,physical_estimate,0.005746,0.999999,0.002940,-0.001334,0.499708,0.992730,52.55,0.132176
RandomForestRegressor,physical_estimate,1.902797,0.996649,0.589767,0.033289,0.741337,0.983999,162.91,0.100436
XGBRegressor,physical_estimate,0.833177,0.999357,0.248443,-0.009761,0.286289,0.997613,157.44,0.002509
```

### Analisis
| Aspek | Temuan |
|---|---|
| **Nama model** | Ridge, RandomForestRegressor, XGBRegressor |
| **Kolom metrik** | rmse, r2, smape, bias (masing-masing untuk PV dan WT) |
| **Apakah Ridge ada?** | ✅ Ya |
| **Apakah Random Forest ada?** | ✅ Ya |
| **Apakah XGBoost ada?** | ✅ Ya |
| **Format** | **Model-level** (1 baris per model, PV/WT metrics dalam kolom terpisah dengan prefix `pv_` dan `wt_`) |
| **Target source** | Semua `physical_estimate` |
| **Dataset** | Hanya `test` (tidak ada validation split) |

### Perbedaan dengan `baseline_model_leaderboard.csv`

| Aspek | `baseline_model_leaderboard.csv` | `supply_model_leaderboard.csv` |
|---|---|---|
| Format | Target-level (PV/WT dalam baris terpisah) | Model-level (PV/WT dalam kolom terpisah) |
| Models | Ridge, RandomForest | Ridge, RandomForest, **XGBoost** |
| Split | validation + test | test only |
| Metrik | mae, rmse, nrmse, mape_safe, smape, r2, bias | rmse, r2, smape, bias |
| Ada endpoint? | ✅ `/baseline/leaderboard` | ❌ **Tidak ada** |

---

## 6. Rekomendasi Endpoint Baru (Paling Aman)

Berdasarkan temuan di atas, endpoint baru yang paling aman (tanpa mengubah yang sudah stabil):

### Prioritas 1: `GET /api/v1/forecast/supply/leaderboard`
- **File baru**: `api/routes/supply_leaderboard.py` (terpisah dari `supply_baseline.py`)
- **Data source**: `supply_model_leaderboard.csv`
- **Alasan**: 
  - CSV sudah ada, tinggal dibaca
  - Format response bisa langsung `pd.read_csv().to_dict(orient="records")` — identik dengan endpoint baseline
  - Tidak mengubah endpoint baseline sama sekali
  - XGBoost langsung muncul di response
  - Risiko sangat rendah (read-only, file-based)

### Prioritas 2: `GET /api/v1/forecast/supply/manifest`
- **File baru**: Bisa di `supply_leaderboard.py` atau file terpisah
- **Data source**: Dari `artifact-path` metadata atau dari training script yang menghasilkan `supply_model_leaderboard.csv`
- **Alasan**: Memberikan metadata training untuk model-level

### Prioritas 3: `GET /api/v1/forecast/supply/models/status`
- **Data source**: Scan `model_artifacts/` folder termasuk sub-folder XGBoost
- **Alasan**: Memberikan status ketersediaan artifact model-level (termasuk XGBoost)

### Tidak direkomendasikan saat ini
- Endpoint `/predictions/test` untuk model-level → belum ada file test predictions untuk XGBoost
- Endpoint /predictions/live → butuh integrasi model predict yang belum ada
- Refactor endpoint baseline yang sudah ada

---

## Ringkasan Kesimpulan

| Item | Status |
|---|---|
| File route baseline | ✅ 1 file: `api/routes/supply_baseline.py` (4 endpoints) |
| Loader artifacts baseline | ✅ Inline di route file (read_csv + json.load), tidak ada loader terpisah |
| Endpoint supply non-baseline | ❌ Belum ada satupun |
| `supply_model_leaderboard.csv` ada endpoint? | ❌ Belum |
| Format baseline leaderboard | ✅ JSON list, 11 field per row, target-level |
| `supply_model_leaderboard.csv` berisi XGBoost? | ✅ Ya, bersama Ridge dan RandomForest |
| Format `supply_model_leaderboard.csv` | ✅ Model-level (1 baris/model, kolom PV/WT terpisah) |
| Endpoint paling aman ditambahkan | ✅ `/api/v1/forecast/supply/leaderboard` (file-based, read-only, risiko rendah) |