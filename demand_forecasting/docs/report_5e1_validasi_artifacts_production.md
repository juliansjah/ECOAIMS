# Report Tahap 5E-1 — Validasi Artifacts Production Supply Forecasting

**Generated:** 2026-05-15 15:25:08 WIB  
**Sumber validasi:** `scripts/validate_artifacts.py`  
**Status:** PASS  
**Konteks:** Validasi artifact production setelah Ensemble Production dinyatakan valid dan sebelum smoke test endpoint supply API.

---

## Ringkasan Audit

Script `scripts/validate_artifacts.py` berhasil dijalankan. Seluruh artifact CSV dan JSON yang diperiksa berada dalam kondisi tersedia, terbaca, dan valid.

**Verdict:** PASS — Semua artifact valid dan aman dilanjutkan ke smoke test endpoint.

---

============================================================
CSV VALIDATION
============================================================

### 📄 `baseline_model_leaderboard.csv`
- **Exists:** True
- **Readable:** True
- **Rows:** 8
- **Columns:** 11
- **Col names:** `['model_name', 'target_name', 'mae', 'rmse', 'nrmse', 'mape_safe', 'smape', 'r2', 'bias', 'dataset', 'target_label']`
- **First row (sample):** `{'model_name': 'Ridge', 'target_name': 'pv_physical_kWh_day', 'mae': 0.0092199501307024, 'rmse': 0.0121773533200622, 'nrmse': 7.126951391510163e-05, 'mape_safe': 0.0059193546702501, 'smape': 0.0059191939502873, 'r2': 0.99999985546468, 'bias': -0.0002127988470785, 'dataset': 'validation', 'target_label': 'PV'}`
- **Has timestamp col:** False
- **Has actual/target/pred col:** True

### 📄 `supply_model_leaderboard.csv`
- **Exists:** True
- **Readable:** True
- **Rows:** 4
- **Columns:** 10
- **Col names:** `['model', 'target_source', 'pv_test_rmse', 'pv_test_r2', 'pv_test_smape', 'pv_test_bias', 'wt_test_rmse', 'wt_test_r2', 'wt_test_smape', 'wt_test_bias']`
- **First row (sample):** `{'model': 'Ridge', 'target_source': 'physical_estimate', 'pv_test_rmse': 0.005746296209491, 'pv_test_r2': 0.999999969439461, 'pv_test_smape': 0.0029401848749823, 'pv_test_bias': -0.0013349876029382, 'wt_test_rmse': 0.4997085813274806, 'wt_test_r2': 0.992730008916096, 'wt_test_smape': 52.55261831135393, 'wt_test_bias': 0.132176588896725}`
- **Has timestamp col:** False
- **Has actual/target/pred col:** True

### 📄 `ridge_test_predictions.csv`
- **Exists:** True
- **Readable:** True
- **Rows:** 1,096
- **Columns:** 7
- **Col names:** `['date', 'pv_actual_or_target', 'pv_ridge_pred', 'wt_actual_or_target', 'wt_ridge_pred', 'total_target_kWh_day', 'total_ridge_pred']`
- **First row (sample):** `{'date': '2022-01-01', 'pv_actual_or_target': 182.917332, 'pv_ridge_pred': 182.91524914118415, 'wt_actual_or_target': 5.603959716181761, 'wt_ridge_pred': 5.594746554154641, 'total_target_kWh_day': 188.52129171618176, 'total_ridge_pred': 188.50999569533883}`
- **Has timestamp col:** True
- **Has actual/target/pred col:** True

### 📄 `random_forest_test_predictions.csv`
- **Exists:** True
- **Readable:** True
- **Rows:** 1,096
- **Columns:** 7
- **Col names:** `['date', 'pv_actual_or_target', 'pv_rf_pred', 'wt_actual_or_target', 'wt_rf_pred', 'total_target_kWh_day', 'total_rf_pred']`
- **First row (sample):** `{'date': '2022-01-01', 'pv_actual_or_target': 182.917332, 'pv_rf_pred': 183.06529256780416, 'wt_actual_or_target': 5.603959716181761, 'wt_rf_pred': 5.586058757355132, 'total_target_kWh_day': 188.52129171618176, 'total_rf_pred': 188.65135132515925}`
- **Has timestamp col:** True
- **Has actual/target/pred col:** True

### 📄 `xgboost_test_predictions.csv`
- **Exists:** True
- **Readable:** True
- **Rows:** 1,096
- **Columns:** 7
- **Col names:** `['date', 'pv_actual_or_target', 'pv_xgb_pred', 'wt_actual_or_target', 'wt_xgb_pred', 'total_target_kWh_day', 'total_xgb_pred']`
- **First row (sample):** `{'date': '2022-01-01', 'pv_actual_or_target': 182.917332, 'pv_xgb_pred': 182.82861, 'wt_actual_or_target': 5.603959716181761, 'wt_xgb_pred': 5.526589, 'total_target_kWh_day': 188.52129171618176, 'total_xgb_pred': 188.35521}`
- **Has timestamp col:** True
- **Has actual/target/pred col:** True

### 📄 `best_model_test_predictions.csv`
- **Exists:** True
- **Readable:** True
- **Rows:** 1,096
- **Columns:** 7
- **Col names:** `['date', 'pv_supply_kWh_day', 'wt_supply_kWh_day', 'total_supply_kWh_day', 'pv_model', 'wt_model', 'target_source']`
- **First row (sample):** `{'date': '2022-01-01', 'pv_supply_kWh_day': 182.91524914118415, 'wt_supply_kWh_day': 5.526589, 'total_supply_kWh_day': 188.4418380579627, 'pv_model': 'Ridge', 'wt_model': 'XGBRegressor', 'target_source': 'physical_estimate'}`
- **Has timestamp col:** True
- **Has actual/target/pred col:** True

### 📄 `test_predictions_baseline.csv`
- **Exists:** True
- **Readable:** True
- **Rows:** 1,096
- **Columns:** 10
- **Col names:** `['date', 'pv_physical_kWh_day', 'wt_physical_kWh_day', 'total_physical_supply_kWh_day', 'ridge_pv_pred', 'random_forest_pv_pred', 'ridge_wt_pred', 'random_forest_wt_pred', 'ridge_total_pred', 'random_forest_total_pred']`
- **First row (sample):** `{'date': '2022-01-01', 'pv_physical_kWh_day': 182.917332, 'wt_physical_kWh_day': 5.603959716181761, 'total_physical_supply_kWh_day': 188.52129171618176, 'ridge_pv_pred': 182.912737873698, 'random_forest_pv_pred': 182.9083597500425, 'ridge_wt_pred': 6.5799717730448455, 'random_forest_wt_pred': 5.585254610122061, 'ridge_total_pred': 189.49270964674284, 'random_forest_total_pred': 188.49361436016457}`
- **Has timestamp col:** True
- **Has actual/target/pred col:** True

============================================================
JSON VALIDATION
============================================================

### 📄 `ridge_metrics.json`
- **Exists:** True
- **Valid JSON:** True
- **Top-level type:** `dict`
- **Top-level keys:** `['model', 'alpha', 'target_source', 'pv_feature_count', 'wt_feature_count', 'train_rows', 'validation_rows', 'test_rows', 'note', 'pv_val_mae', 'pv_val_rmse', 'pv_val_nrmse', 'pv_val_mape_safe', 'pv_val_smape', 'pv_val_r2', 'pv_val_bias', 'wt_val_mae', 'wt_val_rmse', 'wt_val_nrmse', 'wt_val_mape_safe', 'wt_val_smape', 'wt_val_r2', 'wt_val_bias', 'pv_test_mae', 'pv_test_rmse', 'pv_test_nrmse', 'pv_test_mape_safe', 'pv_test_smape', 'pv_test_r2', 'pv_test_bias', 'wt_test_mae', 'wt_test_rmse', 'wt_test_nrmse', 'wt_test_mape_safe', 'wt_test_smape', 'wt_test_r2', 'wt_test_bias']`
- **Metrics available:** `['pv_val_mae', 'pv_val_rmse', 'pv_val_nrmse', 'pv_val_mape_safe', 'pv_val_smape', 'pv_val_r2', 'pv_val_bias', 'wt_val_mae', 'wt_val_rmse', 'wt_val_nrmse', 'wt_val_mape_safe', 'wt_val_smape', 'wt_val_r2', 'wt_val_bias', 'pv_test_mae', 'pv_test_rmse', 'pv_test_nrmse', 'pv_test_mape_safe', 'pv_test_smape', 'pv_test_r2', 'pv_test_bias', 'wt_test_mae', 'wt_test_rmse', 'wt_test_nrmse', 'wt_test_mape_safe', 'wt_test_smape', 'wt_test_r2', 'wt_test_bias']`

### 📄 `random_forest_metrics.json`
- **Exists:** True
- **Valid JSON:** True
- **Top-level type:** `dict`
- **Top-level keys:** `['model', 'rf_params', 'target_source', 'pv_feature_count', 'wt_feature_count', 'train_rows', 'validation_rows', 'test_rows', 'note', 'pv_val_mae', 'pv_val_rmse', 'pv_val_nrmse', 'pv_val_mape_safe', 'pv_val_smape', 'pv_val_r2', 'pv_val_bias', 'wt_val_mae', 'wt_val_rmse', 'wt_val_nrmse', 'wt_val_mape_safe', 'wt_val_smape', 'wt_val_r2', 'wt_val_bias', 'pv_test_mae', 'pv_test_rmse', 'pv_test_nrmse', 'pv_test_mape_safe', 'pv_test_smape', 'pv_test_r2', 'pv_test_bias', 'wt_test_mae', 'wt_test_rmse', 'wt_test_nrmse', 'wt_test_mape_safe', 'wt_test_smape', 'wt_test_r2', 'wt_test_bias']`
- **Metrics available:** `['pv_val_mae', 'pv_val_rmse', 'pv_val_nrmse', 'pv_val_mape_safe', 'pv_val_smape', 'pv_val_r2', 'pv_val_bias', 'wt_val_mae', 'wt_val_rmse', 'wt_val_nrmse', 'wt_val_mape_safe', 'wt_val_smape', 'wt_val_r2', 'wt_val_bias', 'pv_test_mae', 'pv_test_rmse', 'pv_test_nrmse', 'pv_test_mape_safe', 'pv_test_smape', 'pv_test_r2', 'pv_test_bias', 'wt_test_mae', 'wt_test_rmse', 'wt_test_nrmse', 'wt_test_mape_safe', 'wt_test_smape', 'wt_test_r2', 'wt_test_bias']`

### 📄 `xgboost_metrics.json`
- **Exists:** True
- **Valid JSON:** True
- **Top-level type:** `dict`
- **Top-level keys:** `['model', 'xgboost_params', 'target_source', 'pv_feature_count', 'wt_feature_count', 'train_rows', 'validation_rows', 'test_rows', 'note', 'pv_val_mae', 'pv_val_rmse', 'pv_val_nrmse', 'pv_val_mape_safe', 'pv_val_smape', 'pv_val_r2', 'pv_val_bias', 'wt_val_mae', 'wt_val_rmse', 'wt_val_nrmse', 'wt_val_mape_safe', 'wt_val_smape', 'wt_val_r2', 'wt_val_bias', 'pv_test_mae', 'pv_test_rmse', 'pv_test_nrmse', 'pv_test_mape_safe', 'pv_test_smape', 'pv_test_r2', 'pv_test_bias', 'wt_test_mae', 'wt_test_rmse', 'wt_test_nrmse', 'wt_test_mape_safe', 'wt_test_smape', 'wt_test_r2', 'wt_test_bias']`
- **Metrics available:** `['pv_val_mae', 'pv_val_rmse', 'pv_val_nrmse', 'pv_val_mape_safe', 'pv_val_smape', 'pv_val_r2', 'pv_val_bias', 'wt_val_mae', 'wt_val_rmse', 'wt_val_nrmse', 'wt_val_mape_safe', 'wt_val_smape', 'wt_val_r2', 'wt_val_bias', 'pv_test_mae', 'pv_test_rmse', 'pv_test_nrmse', 'pv_test_mape_safe', 'pv_test_smape', 'pv_test_r2', 'pv_test_bias', 'wt_test_mae', 'wt_test_rmse', 'wt_test_nrmse', 'wt_test_mape_safe', 'wt_test_smape', 'wt_test_r2', 'wt_test_bias']`

### 📄 `baseline_training_manifest.json`
- **Exists:** True
- **Valid JSON:** True
- **Top-level type:** `dict`
- **Top-level keys:** `['metadata', 'splits', 'features', 'models', 'outputs']`

### 📄 `supply_data_manifest.json`
- **Exists:** True
- **Valid JSON:** True
- **Top-level type:** `dict`
- **Top-level keys:** `['pipeline', 'generated_at', 'config', 'validation', 'physical_estimate_note', 'ghi_assumption', 'ghi_daily', 'ghi_daily_kWh_m2', 'pv_physical', 'wt_physical', 'total_physical', 'pv_formula_note', 'output_columns']`

### 📄 `training_data_manifest.json`
- **Exists:** True
- **Valid JSON:** True
- **Top-level type:** `dict`
- **Top-level keys:** `['target_source', 'train_rows', 'validation_rows', 'test_rows', 'train_start_date', 'train_end_date', 'validation_start_date', 'validation_end_date', 'test_start_date', 'test_end_date', 'pv_feature_count', 'wt_feature_count', 'pv_excluded_leakage_columns', 'wt_excluded_leakage_columns', 'leakage_check_status', 'note']`

### 📄 `best_model_config.json`
- **Exists:** True
- **Valid JSON:** True
- **Top-level type:** `dict`
- **Top-level keys:** `['target_source', 'selection_metric', 'best_pv_model', 'best_wt_model', 'best_pv_test_rmse', 'best_wt_test_rmse', 'note']`
- **Metrics available:** `['best_pv_test_rmse', 'best_wt_test_rmse']`

============================================================
SUMMARY / DECISION
============================================================

### Metrics per Model
| Model | Available Metrics |
|-------|-------------------|
| Ridge | `['pv_val_mae', 'pv_val_rmse', 'pv_val_nrmse', 'pv_val_mape_safe', 'pv_val_smape', 'pv_val_r2', 'pv_val_bias', 'wt_val_mae', 'wt_val_rmse', 'wt_val_nrmse', 'wt_val_mape_safe', 'wt_val_smape', 'wt_val_r2', 'wt_val_bias', 'pv_test_mae', 'pv_test_rmse', 'pv_test_nrmse', 'pv_test_mape_safe', 'pv_test_smape', 'pv_test_r2', 'pv_test_bias', 'wt_test_mae', 'wt_test_rmse', 'wt_test_nrmse', 'wt_test_mape_safe', 'wt_test_smape', 'wt_test_r2', 'wt_test_bias']` |
| Random_Forest | `['pv_val_mae', 'pv_val_rmse', 'pv_val_nrmse', 'pv_val_mape_safe', 'pv_val_smape', 'pv_val_r2', 'pv_val_bias', 'wt_val_mae', 'wt_val_rmse', 'wt_val_nrmse', 'wt_val_mape_safe', 'wt_val_smape', 'wt_val_r2', 'wt_val_bias', 'pv_test_mae', 'pv_test_rmse', 'pv_test_nrmse', 'pv_test_mape_safe', 'pv_test_smape', 'pv_test_r2', 'pv_test_bias', 'wt_test_mae', 'wt_test_rmse', 'wt_test_nrmse', 'wt_test_mape_safe', 'wt_test_smape', 'wt_test_r2', 'wt_test_bias']` |
| Xgboost | `['pv_val_mae', 'pv_val_rmse', 'pv_val_nrmse', 'pv_val_mape_safe', 'pv_val_smape', 'pv_val_r2', 'pv_val_bias', 'wt_val_mae', 'wt_val_rmse', 'wt_val_nrmse', 'wt_val_mape_safe', 'wt_val_smape', 'wt_val_r2', 'wt_val_bias', 'pv_test_mae', 'pv_test_rmse', 'pv_test_nrmse', 'pv_test_mape_safe', 'pv_test_smape', 'pv_test_r2', 'pv_test_bias', 'wt_test_mae', 'wt_test_rmse', 'wt_test_nrmse', 'wt_test_mape_safe', 'wt_test_smape', 'wt_test_r2', 'wt_test_bias']` |

### Prediction Columns Available
- **ridge_test_predictions.csv:** cols=`['date', 'pv_actual_or_target', 'pv_ridge_pred', 'wt_actual_or_target', 'wt_ridge_pred', 'total_target_kWh_day', 'total_ridge_pred']`
- **random_forest_test_predictions.csv:** cols=`['date', 'pv_actual_or_target', 'pv_rf_pred', 'wt_actual_or_target', 'wt_rf_pred', 'total_target_kWh_day', 'total_rf_pred']`
- **xgboost_test_predictions.csv:** cols=`['date', 'pv_actual_or_target', 'pv_xgb_pred', 'wt_actual_or_target', 'wt_xgb_pred', 'total_target_kWh_day', 'total_xgb_pred']`
- **best_model_test_predictions.csv:** cols=`['date', 'pv_supply_kWh_day', 'wt_supply_kWh_day', 'total_supply_kWh_day', 'pv_model', 'wt_model', 'target_source']`
- **test_predictions_baseline.csv:** cols=`['date', 'pv_physical_kWh_day', 'wt_physical_kWh_day', 'total_physical_supply_kWh_day', 'ridge_pv_pred', 'random_forest_pv_pred', 'ridge_wt_pred', 'random_forest_wt_pred', 'ridge_total_pred', 'random_forest_total_pred']`

### Path Mismatch Check (Manifest/Config)
- ⏭️  baseline_training_manifest.json: no paths referenced or invalid
- ⏭️  supply_data_manifest.json: no paths referenced or invalid
- ⏭️  training_data_manifest.json: no paths referenced or invalid
- ⏭️  best_model_config.json: no paths referenced or invalid
- ✅ **No path mismatch detected** — all referenced paths exist.

### 🔎 Final Verdict — Aman lanjut Smoke Test?
✅ **YES — Semua CSV readable dan JSON valid. Aman lanjut ke smoke test endpoint.**

---
*Report generated by `validate_artifacts.py`*