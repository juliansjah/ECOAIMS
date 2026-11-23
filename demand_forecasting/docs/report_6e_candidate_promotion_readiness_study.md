# Report 6E — Candidate Promotion Readiness Study

## Purpose
This report evaluates whether current candidate forecasting models are ready for promotion to production.

This stage is an analytical readiness study only. No production model, manifest, leaderboard, API contract, or frontend default view is changed.

## Current Production Model
The current production model remains:

- EnsembleWeightedAverage

## Candidate Models Evaluated
The available candidate models are:

- Bi-LSTM
- CNN-LSTM
- LSTM
- TCN
- Transformer

GRU is unavailable and excluded from promotion assessment.

## Evidence Base
The candidate ranking audit from Stage 6D showed the following ranking by Total RMSE:

| Rank | Model | Valid Rows | Total RMSE | Total R2 |
|---:|---|---:|---:|---:|
| 1 | Ensemble | 1096 | 0.2947 | 0.9999 |
| 2 | Bi-LSTM | 1066 | 26.9164 | 0.3005 |
| 3 | CNN-LSTM | 1066 | 26.9963 | 0.2963 |
| 4 | LSTM | 1066 | 27.1948 | 0.2860 |
| 5 | Transformer | 1066 | 27.5797 | 0.2656 |
| 6 | DLinear Archived | 1066 | 28.2821 | 0.2277 |
| 7 | TCN | 1066 | 28.5321 | 0.2140 |

## Promotion Readiness Assessment

### 1. Bi-LSTM
Bi-LSTM is the strongest non-production candidate based on Total RMSE and Total R2.

Strengths:
- Best deep learning candidate by Total RMSE.
- Better than CNN-LSTM, LSTM, Transformer, DLinear Archived, and TCN.
- Available in comparison endpoint and frontend comparison charts.

Risks:
- Still far weaker than the current EnsembleWeightedAverage production model.
- Valid rows are 1066, while Ensemble has 1096 rows.
- Promotion would reduce apparent production accuracy if compared directly against Ensemble.

Readiness:
Bi-LSTM is suitable as the primary promotion candidate for further validation, but not yet suitable for production replacement.

### 2. CNN-LSTM
CNN-LSTM is the second strongest deep learning candidate.

Strengths:
- Better than LSTM, Transformer, DLinear Archived, and TCN by Total RMSE.
- Successfully integrated into backend comparison endpoint.
- Successfully integrated into frontend comparison charts.
- Valid as a candidate model.

Risks:
- Does not outperform Bi-LSTM.
- Does not outperform current EnsembleWeightedAverage.
- Should not be promoted before Bi-LSTM unless new validation shows stronger robustness.

Readiness:
CNN-LSTM should remain as a comparison candidate and backup candidate, not production.

### 3. LSTM
LSTM is valid but ranked below Bi-LSTM and CNN-LSTM.

Readiness:
Not recommended for production promotion.

### 4. Transformer
Transformer is valid but weaker than Bi-LSTM, CNN-LSTM, and LSTM.

Readiness:
Not recommended for production promotion.

### 5. TCN
TCN performs below DLinear Archived by Total RMSE.

Readiness:
Not recommended for production promotion.

## Production Promotion Decision
No candidate model should be promoted to production at this stage.

The production model should remain:

- EnsembleWeightedAverage

## Candidate Shortlist
The candidate shortlist for further study is:

1. Bi-LSTM
2. CNN-LSTM

## Required Conditions Before Any Future Promotion
Before any candidate can be promoted, the following conditions should be met:

1. Candidate model must outperform the current production model or provide a justified scientific advantage.
2. Candidate model must have complete artifact coverage and stable row alignment.
3. Candidate model must pass endpoint validation.
4. Candidate model must pass frontend visualization validation.
5. Candidate model must be documented with reproducible metrics.
6. Candidate model must not introduce data leakage.
7. Candidate model must be validated on the same date range and target definition as production.
8. Candidate model must pass rollback readiness checks.

## Recommended Next Step
Do not promote any model yet.

Proceed with a promotion-readiness checklist and rollback-plan design for Bi-LSTM and CNN-LSTM, while keeping EnsembleWeightedAverage as production.

## Final Conclusion
Stage 6E concludes that Bi-LSTM is the strongest candidate for future promotion study, CNN-LSTM is a valid secondary candidate, and EnsembleWeightedAverage should remain the production model.
