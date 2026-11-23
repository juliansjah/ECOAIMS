# Report 6H — GRU Final Ranking and Closure

## Status
GRU candidate integration and final ranking audit completed successfully.

## Endpoint
`/api/v1/forecast/supply/predictions/comparison/test`

## Endpoint Validation
- status: ok
- production_model: EnsembleWeightedAverage
- candidate_models: Bi-LSTM, CNN-LSTM, LSTM, GRU, TCN, Transformer
- unavailable_models: none
- rows: 1096
- columns: 37
- date range: 2022-01-01 to 2024-12-31

## Final Ranking by Total RMSE

| Rank | Model | Valid Rows | PV RMSE | PV R2 | WT RMSE | WT R2 | Total RMSE | Total R2 |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | Ensemble | 1096 | 0.0120 | 1.0000 | 0.2950 | 0.9975 | 0.2947 | 0.9999 |
| 2 | GRU | 1066 | 26.8207 | 0.3384 | 4.0707 | 0.5268 | 26.7129 | 0.3110 |
| 3 | Bi-LSTM | 1066 | 27.0258 | 0.3282 | 4.0386 | 0.5342 | 26.9164 | 0.3005 |
| 4 | CNN-LSTM | 1066 | 27.2241 | 0.3183 | 4.0778 | 0.5251 | 26.9963 | 0.2963 |
| 5 | LSTM | 1066 | 27.2677 | 0.3162 | 4.1936 | 0.4978 | 27.1948 | 0.2860 |
| 6 | Transformer | 1066 | 27.8182 | 0.2883 | 4.1053 | 0.5187 | 27.5797 | 0.2656 |
| 7 | DLinear Archived | 1066 | 28.4555 | 0.2553 | 4.3834 | 0.4513 | 28.2821 | 0.2277 |
| 8 | TCN | 1066 | 28.4919 | 0.2534 | 4.2897 | 0.4745 | 28.5321 | 0.2140 |

## Conclusion
GRU is the strongest non-production deep learning candidate based on Total RMSE and Total R2.

## Production Decision
No production promotion is approved.

Production remains:
- EnsembleWeightedAverage

## Updated Candidate Shortlist
1. GRU
2. Bi-LSTM
3. CNN-LSTM

## Safety Notes
- Production model was not changed.
- Manifest was not changed.
- Leaderboard was not changed.
- GRU remains candidate-only.
- FE chart integration was completed separately.
