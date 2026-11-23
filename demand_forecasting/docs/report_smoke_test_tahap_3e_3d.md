# Smoke Test Report – Tahap 3E-3D: Register Router & Test Endpoint Manifest

**Task:** Register router manifest (verify only) and test `GET /api/v1/forecast/supply/manifest`

---

## 1. File Changes

| File | Action |
|---|---|
| `api/routes/__init__.py` | **No change needed** — `supply_manifest_router` already imported and exported |
| `api/app_factory.py` | **No change needed** — `app.include_router(supply_manifest_router)` already present at line 352 |

Route registration was complete from prior Tahap 3E-3C.

---

## 2. Test Result

### Endpoint
```
GET /api/v1/forecast/supply/manifest
```

| Metric | Value |
|---|---|
| **HTTP Status Code** | `200 OK` |
| **Valid JSON** | ✅ Yes |
| **Response `status`** | `"ok"` |
| **Response time** | 5 ms |

### Stack Trace / Raw Error
**None.** Clean response with no exceptions logged.

---

## 3. Artifacts Detected

| Category | Count | Details |
|---|---|---|
| **Leaderboard** | 1 | `supply_model_leaderboard.csv` (686 B) |
| **Metrics** | 3 | `ridge_metrics.json` (1,379 B), `random_forest_metrics.json` (1,593 B), `xgboost_metrics.json` (1,732 B) |
| **Predictions** | 4 | `ridge_test_predictions.csv` (107,699 B), `random_forest_test_predictions.csv` (118,703 B), `xgboost_test_predictions.csv` (90,073 B), `best_model_test_predictions.csv` (106,968 B) |
| **Models** | 6 | Ridge (pv, wt), RandomForestRegressor (pv, wt), XGBRegressor (pv, wt) |

### Model Detection

| Model | Detected? |
|---|---|
| **Ridge** | ✅ Yes (2 artifacts: pv + wt) |
| **RandomForestRegressor** | ✅ Yes (2 artifacts: pv + wt) |
| **XGBRegressor** | ✅ Yes (2 artifacts: pv + wt) |

---

## 4. Concise Response JSON

```json
{
    "status": "ok",
    "artifacts_root": "supply_forecasting/artifacts",
    "target_source": "physical_estimate",
    "generated_from": "non-baseline",
    "available_models": ["Ridge", "RandomForestRegressor", "XGBRegressor"],
    "artifacts": {
        "leaderboard": [{"role": "leaderboard", "relative_path": "supply_model_leaderboard.csv", "exists": true, "size_bytes": 686}],
        "metrics": [
            {"model_name": "Ridge", "relative_path": "ridge_metrics.json", "exists": true, "size_bytes": 1379},
            {"model_name": "RandomForestRegressor", "relative_path": "random_forest_metrics.json", "exists": true, "size_bytes": 1593},
            {"model_name": "XGBRegressor", "relative_path": "xgboost_metrics.json", "exists": true, "size_bytes": 1732}
        ],
        "predictions": [
            {"model_name": "Ridge", "relative_path": "ridge_test_predictions.csv", "exists": true, "size_bytes": 107699},
            {"model_name": "RandomForestRegressor", "relative_path": "random_forest_test_predictions.csv", "exists": true, "size_bytes": 118703},
            {"model_name": "XGBRegressor", "relative_path": "xgboost_test_predictions.csv", "exists": true, "size_bytes": 90073},
            {"model_name": "BestModel", "relative_path": "best_model_test_predictions.csv", "exists": true, "size_bytes": 106968}
        ],
        "models": [
            {"model_name": "Ridge", "target": "pv", "relative_path": "model_artifacts/pv/ridge.joblib", "exists": true, "size_bytes": 2105},
            {"model_name": "Ridge", "target": "wt", "relative_path": "model_artifacts/wt/ridge.joblib", "exists": true, "size_bytes": 2105},
            {"model_name": "RandomForestRegressor", "target": "pv", "relative_path": "model_artifacts/pv/random_forest.joblib", "exists": true, "size_bytes": 12988806},
            {"model_name": "RandomForestRegressor", "target": "wt", "relative_path": "model_artifacts/wt/random_forest.joblib", "exists": true, "size_bytes": 4160454},
            {"model_name": "XGBRegressor", "target": "pv", "relative_path": "model_artifacts/pv/xgboost.joblib", "exists": true, "size_bytes": 453920},
            {"model_name": "XGBRegressor", "target": "wt", "relative_path": "model_artifacts/wt/xgboost.joblib", "exists": true, "size_bytes": 389728}
        ]
    }
}
```

---

## 5. Verdict

**PASS** ✅

- Route already registered (no file changes required).
- Endpoint responds HTTP 200 with valid JSON.
- All 14 artifacts (1 leaderboard + 3 metrics + 4 predictions + 6 models) detected correctly.
- Ridge, RandomForestRegressor, and XGBRegressor all present with dual-target (pv, wt) models.
- No stack traces or errors.