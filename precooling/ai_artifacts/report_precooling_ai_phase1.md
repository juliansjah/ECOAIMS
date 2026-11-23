# Precooling AI — Phase 1 Training Report
**Date:** 2026-06-01 08:39
**Data:** `demand_canonical_clean.csv` (26,304 test hours)

## Model Performance (Test 2022–2024)

### Trigger Classifier (should_precool)
| Metric | Value |
|--------|-------|
| F1 Score | 0.9713 |
| Precision | 0.9989 |
| Recall | 0.9452 |
| Accuracy | 0.9979 |
| Triggered hours | 916 |

### Setpoint Regressor (target_setpoint_c)
| Metric | Value |
|--------|-------|
| MAE | 0.0648 °C |
| RMSE | 0.2053 °C |
| R² | 0.8032 |
| Samples | 968 |

## Files
- `precooling_trigger_model.joblib`
- `precooling_setpoint_model.joblib`
- `precooling_predictions_test.csv`
- `precooling_ai_metrics.json`

## Engine Integrity
- precooling/contracts.py  : UNCHANGED
- precooling/service.py    : UNCHANGED
- precooling/optimizer.py  : UNCHANGED
- precooling/api.py        : UNCHANGED
- precooling/*.py          : UNCHANGED

---
*Trained by train_precooling_ai.py | Phase 1*
