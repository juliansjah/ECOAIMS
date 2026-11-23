# Report 6C — CNN-LSTM Candidate Endpoint Integration

## Status
CNN-LSTM candidate berhasil diintegrasikan ke endpoint comparison test.

## Backend Validation
- `/api/startup-info`: backend_ready = true
- comparison capability: ready = true
- `/api/v1/forecast/supply/predictions/comparison/test`: status = ok
- candidate_models mencakup CNN-LSTM
- unavailable_models: GRU
- total columns: 34

## CNN-LSTM Columns
- pv_cnn_lstm_pred
- wt_cnn_lstm_pred
- total_cnn_lstm_pred

## Artifact Status
CNN-LSTM candidate artifacts tersedia di:
- supply_forecasting/endpoint_candidates/cnn_lstm_candidate_predictions.csv
- supply_forecasting/endpoint_candidates/cnn_lstm_candidate_metrics.json
- supply_forecasting/endpoint_candidates/cnn_lstm_candidate_summary.json

## Safety Notes
- Belum ada promosi production model.
- Leaderboard dan manifest production tidak diubah.
- CNN-LSTM hanya tersedia sebagai candidate comparison.
