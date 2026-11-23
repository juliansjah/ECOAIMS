# Report Promosi 5D-4A — Copy Config PV Ensemble

**Tanggal:** 2026-05-15 10:13 WIB  
**Task:** Copy `ensemble_config_pv_candidate.json` → `pv/ensemble_config.json`  
**Hanya config PV — config WT tidak disentuh**

## Hasil

| Item | Hasil |
|---|---|
| Source size | 825 bytes |
| Destination size | 825 bytes |
| Size match | ✅ Ya (825 = 825) |
| Valid JSON | ✅ Ya |
| Target | ✅ `pv` |
| Model name | ✅ `EnsembleWeightedAverage` |
| Base models | ✅ Ridge, RandomForestRegressor, XGBRegressor |
| DLinear included | ✅ Tidak |
| Copy status | ✅ Sukses |

## Checklist

| Check | Status |
|---|---|
| Config PV production tersedia | ✅ ya |
| Size source = destination | ✅ ya |
| JSON valid | ✅ ya |
| Target PV benar | ✅ ya (`pv`) |
| Base models benar | ✅ (Ridge, RF, XGB — tanpa DLinear) |
| DLinear tidak masuk config PV | ✅ ya |
| Config WT belum dicopy pada tahap ini | ✅ ya (tidak disentuh) |
| Leaderboard tidak diubah | ✅ ya |
| Manifest tidak diubah | ✅ ya |
| Endpoint tidak diubah | ✅ ya |
| `best_model_config.json` tidak diubah | ✅ ya |

## Detail Isi JSON Destination

```json
{
  "model_name": "EnsembleWeightedAverage",
  "target": "pv",
  "method": "inverse_rmse_weighted_average",
  "base_models": ["Ridge", "RandomForestRegressor", "XGBRegressor"],
  "weights": {
    "Ridge": 0.9901806143294534,
    "RandomForestRegressor": 0.0029902659033966793,
    "XGBRegressor": 0.0068291197671498955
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
  "alignment_strategy": { "method": "inner_join", "key": "date", "sort": "ascending", "expected_rows": 1096, "date_min": "2022-01-01", "date_max": "2024-12-31" },
  "created_at": "2026-05-15T08:49:00+07:00"
}
```

## Verdict

**✅ PASS — Aman lanjut ke 5D-4B copy config WT saja**