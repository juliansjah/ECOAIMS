# Report 6D — Candidate Model Ranking Audit

## Status
Final candidate comparison audit completed using `/api/v1/forecast/supply/predictions/comparison/test`.

## Data
- Rows: 1096
- Date range: 2022-01-01 to 2024-12-31
- Candidate models: Bi-LSTM, CNN-LSTM, LSTM, TCN, Transformer
- Unavailable model: GRU

## Ranking by Total RMSE

| Rank | Model | Valid Rows | PV RMSE | PV R2 | WT RMSE | WT R2 | Total RMSE | Total R2 |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | Ensemble | 1096 | 0.0120 | 1.0000 | 0.2950 | 0.9975 | 0.2947 | 0.9999 |
| 2 | Bi-LSTM | 1066 | 27.0258 | 0.3282 | 4.0386 | 0.5342 | 26.9164 | 0.3005 |
| 3 | CNN-LSTM | 1066 | 27.2241 | 0.3183 | 4.0778 | 0.5251 | 26.9963 | 0.2963 |
| 4 | LSTM | 1066 | 27.2677 | 0.3162 | 4.1936 | 0.4978 | 27.1948 | 0.2860 |
| 5 | Transformer | 1066 | 27.8182 | 0.2883 | 4.1053 | 0.5187 | 27.5797 | 0.2656 |
| 6 | DLinear Archived | 1066 | 28.4555 | 0.2553 | 4.3834 | 0.4513 | 28.2821 | 0.2277 |
| 7 | TCN | 1066 | 28.4919 | 0.2534 | 4.2897 | 0.4745 | 28.5321 | 0.2140 |

## Conclusion
CNN-LSTM is valid as a candidate model and improves over DLinear Archived and TCN, but it does not outperform Bi-LSTM.

## Recommendation
- Keep production model as EnsembleWeightedAverage.
- Do not promote CNN-LSTM to production.
- Keep CNN-LSTM available in comparison charts as candidate trace.
- Candidate shortlist: Bi-LSTM rank #1, CNN-LSTM rank #2.
