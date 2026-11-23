# Tahap 5A-4E — Desain Rencana Update Leaderboard dan Manifest untuk Ensemble

**Timestamp:** 2026-05-15 08:17 WIB
**Sumber:**
- `docs/report_ensemble_nama_metode_5a4a.md` (5A-4A: nama & metode)
- `docs/report_ensemble_kontrak_csv_5a4b.md` (5A-4B: kontrak CSV)
- `docs/report_ensemble_kontrak_metrics_5a4c.md` (5A-4C: kontrak metrics)
- `docs/report_ensemble_kontrak_config_5a4d.md` (5A-4D: kontrak config)
- `supply_forecasting/artifacts/supply_model_leaderboard.csv` (existing leaderboard)
- `supply_forecasting/loader_manifest.py` (existing manifest loader)

---

## 1. Rencana Update Leaderboard

### 1.1. Existing Leaderboard (5 Baris)

| model | target_source | pv_test_rmse | pv_test_r2 | pv_test_smape | pv_test_bias | wt_test_rmse | wt_test_r2 | wt_test_smape | wt_test_bias |
|---|---|---|---|---|---|---|---|---|---|
| Ridge | physical_estimate | 0.0057 | 0.9999... | 0.0029 | -0.0013 | 0.4997 | 0.9927 | 52.55 | 0.1321 |
| RandomForestRegressor | physical_estimate | 1.9027 | 0.9966 | 0.5897 | 0.0332 | 0.7413 | 0.9839 | 162.91 | 0.1004 |
| XGBRegressor | physical_estimate | 0.8331 | 0.9993 | 0.2484 | -0.0097 | 0.2862 | 0.9976 | 157.44 | 0.0025 |
| DLinear | physical_estimate | 28.4555 | 0.2552 | 14.3069 | -2.5834 | 4.3833 | 0.4512 | 108.20 | 0.7214 |

### 1.2. Row Baru yang Akan Ditambahkan (Nanti)

| Field | Value (placeholder) |
|---|---|
| `model` | `EnsembleWeightedAverage` |
| `target_source` | `physical_estimate` |
| `pv_test_rmse` | Akan dihitung saat implementasi |
| `pv_test_r2` | Akan dihitung saat implementasi |
| `pv_test_smape` | Akan dihitung saat implementasi |
| `pv_test_bias` | Akan dihitung saat implementasi |
| `wt_test_rmse` | Akan dihitung saat implementasi |
| `wt_test_r2` | Akan dihitung saat implementasi |
| `wt_test_smape` | Akan dihitung saat implementasi |
| `wt_test_bias` | Akan dihitung saat implementasi |

### 1.3. Struktur CSV Setelah Update (Nanti)

```
model,target_source,pv_test_rmse,pv_test_r2,pv_test_smape,pv_test_bias,wt_test_rmse,wt_test_r2,wt_test_smape,wt_test_bias
Ridge,physical_estimate,0.005746296209491005,0.999999969439461,0.002940184874982333,-0.001334987602938224,0.4997085813274806,0.9927300089160961,52.55261831135393,0.13217658889672504
RandomForestRegressor,physical_estimate,1.9027977091835273,0.9966490323849385,0.5897671303589003,0.03328988414421163,0.741337696121118,0.9839995413687882,162.91638078581994,0.10043630686667403
XGBRegressor,physical_estimate,0.8331778186411067,0.9993575188508872,0.24844378821931704,-0.009761572342743809,0.2862892236984535,0.9976137811886924,157.4477175196595,0.0025098125037623666
DLinear,physical_estimate,28.455549044145737,0.25528580702542436,14.306984301050935,-2.5834753813036833,4.383354962352975,0.4512808797288249,108.20488747820671,0.7214288548278093
EnsembleWeightedAverage,physical_estimate,<actual>,<actual>,<actual>,<actual>,<actual>,<actual>,<actual>,<actual>
```

> ⚠️ **Catatan:** 4 model lama tetap dipertahankan. EnsembleWeightedAverage menjadi **model ke-5** di leaderboard.

---

## 2. Rencana Update Manifest (loader_manifest.py)

### 2.1. Perubahan pada `AVAILABLE_MODELS`

**Saat ini:**
```python
AVAILABLE_MODELS = ["Ridge", "RandomForestRegressor", "XGBRegressor", "DLinear"]
```

**Setelah update:**
```python
AVAILABLE_MODELS = ["Ridge", "RandomForestRegressor", "XGBRegressor", "DLinear", "EnsembleWeightedAverage"]
```

### 2.2. Perubahan pada `MODEL_NAME_MAP`

**Saat ini:**
```python
MODEL_NAME_MAP: dict[str, str] = {
    "ridge": "Ridge",
    "random_forest": "RandomForestRegressor",
    "xgboost": "XGBRegressor",
    "dlinear": "DLinear",
}
```

**Setelah update:**
```python
MODEL_NAME_MAP: dict[str, str] = {
    "ridge": "Ridge",
    "random_forest": "RandomForestRegressor",
    "xgboost": "XGBRegressor",
    "dlinear": "DLinear",
    "ensemble": "EnsembleWeightedAverage",
}
```

### 2.3. Penambahan pada `METRICS_ARTIFACTS`

**Tambahkan entry baru (nanti):**
```python
METRICS_ARTIFACTS: list[dict[str, Any]] = [
    # ... existing entries ...
    {
        "model_name": "EnsembleWeightedAverage",
        "relative_path": "ensemble_metrics.json",
    },
]
```

### 2.4. Penambahan pada `PREDICTION_ARTIFACTS`

**Tambahkan entry baru (nanti):**
```python
PREDICTION_ARTIFACTS: list[dict[str, Any]] = [
    # ... existing entries ...
    {
        "model_name": "EnsembleWeightedAverage",
        "relative_path": "ensemble_test_predictions.csv",
    },
]
```

### 2.5. Penambahan Kategori Baru: `CONFIG_ARTIFACTS`

Karena ensemble config adalah file JSON (bukan model binary `.joblib`/`.pt`), diperlukan kategori artifacts baru.

```python
# Config artifacts (JSON) — EnsembleWeightedAverage
CONFIG_ARTIFACTS: list[dict[str, Any]] = [
    {
        "model_name": "EnsembleWeightedAverage",
        "target": "pv",
        "relative_path": "model_artifacts/pv/ensemble_config.json",
    },
    {
        "model_name": "EnsembleWeightedAverage",
        "target": "wt",
        "relative_path": "model_artifacts/wt/ensemble_config.json",
    },
]
```

### 2.6. Update Fungsi `load_supply_manifest()`

Pada fungsi `load_supply_manifest()`, perlu ditambahkan:

```python
response["artifacts"]["configs"] = []

# ── Config artifacts (JSON) — Ensemble ──────────────────────────
for meta in CONFIG_ARTIFACTS:
    path = artifacts_root / meta["relative_path"]
    entry = _check_artifact(path, meta)
    response["artifacts"]["configs"].append(entry)
```

Serta update log di akhir:
```python
logger.info(
    "Supply manifest: leaderboard=%d metrics=%d predictions=%d scalers=%d models=%d configs=%d",
    len(response["artifacts"]["leaderboard"]),
    len(response["artifacts"]["metrics"]),
    len(response["artifacts"]["predictions"]),
    len(response["artifacts"]["scalers"]),
    len(response["artifacts"]["models"]),
    len(response["artifacts"]["configs"]),
)
```

---

## 3. Ringkasan Semua Artifacts Ensemble di Manifest

| Role | Model Name | Target | Relative Path |
|---|---|---|---|
| metrics | EnsembleWeightedAverage | — | `ensemble_metrics.json` |
| predictions | EnsembleWeightedAverage | — | `ensemble_test_predictions.csv` |
| configs | EnsembleWeightedAverage | pv | `model_artifacts/pv/ensemble_config.json` |
| configs | EnsembleWeightedAverage | wt | `model_artifacts/wt/ensemble_config.json` |

---

## 4. Status `best_model_config.json`

**Tidak berubah.** EnsembleWeightedAverage menjadi model ke-5, namun tidak mengubah `best_model_config.json` pada tahap ini.
`best_model_config.json` saat ini merujuk ke Ridge (best model sebelum Ensemble), dan keputusan apakah Ensemble akan menggantikannya akan ditentukan di tahap evaluasi nanti.

---

## 5. Kategori Manifest

| Kategori | Contoh | Ensemble Masuk? |
|---|---|---|
| `leaderboard` | `supply_model_leaderboard.csv` | ✅ (1 row baru) |
| `metrics` | `ridge_metrics.json` | ✅ `ensemble_metrics.json` |
| `predictions` | `ridge_test_predictions.csv` | ✅ `ensemble_test_predictions.csv` |
| `scalers` | `dlinear_x_scaler.joblib` | ❌ Tidak ada scaler untuk Ensemble |
| `models` | `ridge.joblib`, `dlinear.pt` | ❌ Ensemble tidak punya model binary |
| **`configs`** (baru) | `ensemble_config.json` | ✅ 2 file config (PV + WT) |

> **Keputusan:** Kategori `configs` merupakan kategori baru yang diperlukan karena ensemble config adalah file JSON, bukan model binary.

---

## Checklist

| Item | Status |
|---|---|
| Leaderboard update plan siap | ✅ |
| Manifest update plan siap | ✅ |
| 4 model lama tetap dipertahankan | ✅ Ridge, RF, XGB, DLinear tetap |
| `EnsembleWeightedAverage` menjadi model ke-5 | ✅ |
| `best_model_config.json` tidak diubah | ✅ |
| Metrics artifact: `ensemble_metrics.json` | ✅ |
| Predictions artifact: `ensemble_test_predictions.csv` | ✅ |
| Config artifacts: `pv/ensemble_config.json` + `wt/ensemble_config.json` | ✅ |
| Kategori `configs` ditambahkan di manifest | ✅ |
| Tidak ada leaderboard/manifest diubah sekarang | ✅ — hanya rencana desain |
| Tidak ada Ensemble dibuat | ✅ |
| Tidak ada training/predictions Ensemble | ✅ |

---

## Verdict

**PASS** ✅ — Rencana update leaderboard dan manifest untuk `EnsembleWeightedAverage` siap. Aman lanjut ke **Tahap 5A-4F**.