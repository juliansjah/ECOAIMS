# Report 6H — GRU Candidate Training Result

## Status
GRU candidate training completed successfully.

## Scope
This stage adds GRU as a supply renewable energy forecasting candidate model. No production model, manifest, leaderboard, endpoint behavior, or frontend chart is changed in this step.

## Training Result
- Model: GRU
- Train rows: 4748
- Validation rows: 1096
- Test rows: 1096
- Test prediction rows: 1066
- Date range: 2022-01-31 to 2024-12-31
- PV features: 35
- WT features: 35

## Metrics
- PV RMSE: 26.8207
- PV R2: 0.3384
- WT RMSE: 4.0707
- WT R2: 0.5268
- Total RMSE: 26.7129
- Total R2: 0.3110

## Artifacts
- supply_forecasting/artifacts/gru_candidate_predictions.csv
- supply_forecasting/artifacts/gru_candidate_metrics.json
- supply_forecasting/artifacts/gru_candidate_summary.json

## Safety Notes
- Production remains EnsembleWeightedAverage.
- Leaderboard is not updated.
- Manifest is not updated.
- Endpoint is not updated yet.
- Frontend is not updated yet.

## Preliminary Conclusion
GRU is a valid candidate and appears stronger than previous non-production sequential candidates based on Total RMSE. Final ranking must be repeated after endpoint integration.
