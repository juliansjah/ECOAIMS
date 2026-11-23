# Report Tahap 6D-F3 — Transformer Historical Comparison Closure

## 1. Tujuan

Laporan ini menutup evaluasi Transformer historical baseline untuk PV-WT Supply Forecasting.

Tahap ini tidak melakukan promosi model ke production, endpoint, leaderboard, manifest, atau Frontend.

## 2. Model yang Dibandingkan

Model yang dibandingkan:

- Transformer Historical Baseline
- Bi-LSTM Candidate
- CNN-LSTM
- LSTM
- TCN
- DLinear

Production model tetap:

`EnsembleWeightedAverage`

## 3. Transformer Historical Baseline

Transformer historical baseline menggunakan:

- historical lookback window: 30 hari
- feature count: 35
- tanpa future NWP token
- tanpa weather actual masa depan sebagai input
- native PyTorch TransformerEncoder
- PV dan WT dilatih sebagai model terpisah

Output temporary:

- `output/tmp/transformer_historical_candidate/transformer_historical_candidate_predictions.csv`
- `output/tmp/transformer_historical_candidate/transformer_historical_candidate_metrics.json`
- `output/tmp/transformer_historical_candidate/transformer_historical_candidate_summary.json`

## 4. Validasi Output

Prediction output valid:

- rows: 1.066
- columns: 7
- date_min: 2022-01-31
- date_max: 2024-12-31
- nulls: 0
- duplicate dates: 0

Summary constraints valid:

- production artifacts touched: false
- leaderboard updated: false
- manifest updated: false
- endpoint updated: false
- frontend updated: false
- NWP future token used: false
- historical only: true

## 5. Metrics Transformer Historical

| Target | RMSE | R² | Bias | sMAPE |
|---|---:|---:|---:|---:|
| PV | 27.8182 | 0.2883 | 3.8264 | 13.4338 |
| WT | 4.1053 | 0.5187 | -0.6731 | 178.0134 |
| Total | 27.5797 | 0.2656 | 3.1533 | 12.9906 |

## 6. Perbandingan dengan Bi-LSTM

Bi-LSTM candidate:

| Target | RMSE | R² |
|---|---:|---:|
| PV | 27.0258 | 0.3282 |
| WT | 4.0386 | 0.5342 |
| Total | 26.9164 | 0.3005 |

Transformer Historical belum mengungguli Bi-LSTM pada PV, WT, maupun Total.

## 7. Perbandingan Ringkas Advanced Models

| Model | PV RMSE | PV R² | WT RMSE | WT R² | Total RMSE | Total R² | Status |
|---|---:|---:|---:|---:|---:|---:|---|
| TCN | 28.0683 | 0.2754 | 4.4119 | 0.4441 | 28.1054 | 0.2373 | Evaluated, not promoted |
| LSTM | 27.2677 | 0.3162 | 4.1936 | 0.4978 | 27.1948 | 0.2860 | Promising |
| CNN-LSTM | 27.2602 | 0.3165 | 4.1782 | 0.5014 | 27.1143 | 0.2902 | Evaluated, not promoted |
| Transformer Historical | 27.8182 | 0.2883 | 4.1053 | 0.5187 | 27.5797 | 0.2656 | Evaluated, not promoted |
| Bi-LSTM | 27.0258 | 0.3282 | 4.0386 | 0.5342 | 26.9164 | 0.3005 | Best sequential/hybrid candidate |

## 8. Interpretasi

Transformer historical baseline valid secara teknis dan bebas dari future NWP leakage.

Namun performanya belum lebih baik daripada Bi-LSTM. Oleh karena itu, Transformer historical baseline tidak dipromosikan sebagai candidate comparison resmi, tidak masuk endpoint, dan tidak ditampilkan di Frontend.

## 9. Keputusan Status

Status setelah closure:

- `EnsembleWeightedAverage`: production model
- `Bi-LSTM`: best sequential/hybrid candidate comparison
- `Transformer Historical`: evaluated baseline candidate, not promoted
- `CNN-LSTM`: evaluated but not promoted
- `LSTM`: promising candidate
- `TCN`: evaluated but not promoted
- `DLinear`: archived comparison

## 10. Rekomendasi Lanjutan

Transformer + real NWP tetap HOLD sampai real NWP forecast artifact tersedia.

Tahap lanjutan yang aman:

1. Membuat final closure Tahap 6D, atau
2. Masuk ke Tahap 7: Demand Energy Forecasting advanced models, dimulai dari audit data demand dan kontrak target.

## 11. Verdict

PASS secara teknis — Transformer historical baseline berhasil dievaluasi.

HOLD secara metodologis — tidak dipromosikan karena belum mengungguli Bi-LSTM.
