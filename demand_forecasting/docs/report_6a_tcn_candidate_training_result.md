# Report Tahap 6A-E — TCN Candidate Controlled Training Result

## 1. Tujuan

Tahap ini menjalankan controlled lightweight training untuk Temporal Convolutional Network (TCN) native PyTorch sebagai experimental advanced temporal model candidate pada Supply Forecasting.

Tahap ini belum mempromosikan TCN ke leaderboard, endpoint comparison, manifest, atau Frontend.

## 2. Script

Script training:

`scripts/train_tcn_candidate.py`

Output sementara disimpan ke:

`output/tmp/tcn_candidate/`

Output ini tidak dianggap sebagai production artifact.

## 3. Konfigurasi Model

Model menggunakan native PyTorch TCN ringan:

- Conv1d residual blocks
- dilation: 1, 2, 4
- hidden channels: 32
- dropout: 0.1
- window: 30 hari
- PV dan WT dilatih terpisah
- scaler X dan y fit hanya pada train split
- validation split digunakan untuk early stopping

## 4. Output Sementara

File output sementara:

- `output/tmp/tcn_candidate/tcn_candidate_predictions.csv`
- `output/tmp/tcn_candidate/tcn_candidate_metrics.json`
- `output/tmp/tcn_candidate/tcn_candidate_summary.json`

Prediction CSV berisi 1.066 baris test sequence dengan tanggal target 2022-01-31 s.d. 2024-12-31.

## 5. Hasil Training

Hasil training controlled:

| Target | Best Epoch | Best Val Loss | Test RMSE | Test R² | sMAPE |
|---|---:|---:|---:|---:|---:|
| PV | 16 | 0.697 | 28.49 | 0.253 | 13.91% |
| WT | 10 | 0.279 | 4.29 | 0.475 | 176.65% |

Training selesai menggunakan MPS acceleration dalam sekitar 57.70 detik.

## 6. Interpretasi

TCN berhasil dilatih dan menghasilkan predictions serta metrics sementara. Namun performanya belum cukup kuat untuk menggantikan model production atau masuk active comparison.

Dibandingkan DLinear Archived, TCN:

- sedikit lebih buruk pada PV
- sedikit lebih baik pada WT
- belum menunjukkan peningkatan besar yang cukup untuk promosi

Dibandingkan Ridge, RandomForestRegressor, XGBRegressor, dan EnsembleWeightedAverage, performa TCN masih jauh lebih lemah.

## 7. Keputusan Status

Status TCN setelah tahap ini:

`Experimental Candidate`

TCN belum dipromosikan ke:

- production model
- endpoint comparison
- leaderboard
- manifest
- Frontend chart

DLinear tetap dipertahankan sebagai Archived/Removed comparison.

## 8. Rekomendasi Lanjutan

Sebelum memutuskan TCN final, dapat dilakukan controlled tuning ringan:

- hidden channels 16/32/64
- dropout 0.0/0.1/0.2
- learning rate 1e-3 dan 5e-4
- epochs maksimal 50 dengan early stopping

Jika setelah tuning TCN tetap tidak mengungguli DLinear secara signifikan, TCN tetap dicatat sebagai experimental candidate yang tidak dipromosikan.

## 9. Verdict

PASS secara teknis — TCN native PyTorch berhasil dilatih dan menghasilkan artifact sementara.

HOLD secara metodologis — TCN belum layak dipromosikan ke comparison endpoint atau production workflow karena performanya belum lebih baik secara signifikan.
