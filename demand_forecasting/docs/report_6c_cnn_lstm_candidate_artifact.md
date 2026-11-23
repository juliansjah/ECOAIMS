# Laporan Artifact CNN-LSTM Candidate — Tahap 6C-C3

**Tanggal**: 2026-05-18  
**Script Training**: `scripts/train_cnn_lstm_candidate.py`  
**Script Update Endpoint**: `scripts/update_candidate_endpoint.py`

---

## 1. Ringkasan

CNN-LSTM candidate berhasil dilatih dan artifact siap untuk integrasi FE read-only comparison. Model menunjukkan performa lebih baik dari baseline DLinear.

---

## 2. Arsitektur Model

| Parameter | Nilai |
|-----------|-------|
| Model | CNN-LSTM |
| Convolutional channels | 32 |
| Kernel size | 3 |
| LSTM hidden size | 32 |
| Num LSTM layers | 1 |
| Dropout | 0.0 |
| Total params (PV) | 11,873 |
| Total params (WT) | 11,873 |

---

## 3. Dataset

| Metrik | Nilai |
|--------|-------|
| Source | `supply_forecasting/artifacts/canonical_supply_daily.csv` |
| Total rows | 6,940 |
| Train rows | 4,748 |
| Validation rows | 1,096 |
| Test rows | 1,096 |
| Target source | `physical_estimate` |
| PV feature count | 35 |
| WT feature count | 35 |

---

## 4. Training Configuration

| Parameter | Nilai |
|-----------|-------|
| Window | 30 |
| Epochs | 30 |
| Batch size | 64 |
| Learning rate | 0.001 |
| Patience (early stopping) | 5 |
| Device | MPS (Apple Silicon) |
| Duration | 25.02 detik |

### Training Progress

- **PV**: Best epoch = 5, Best val loss = 0.657
- **WT**: Best epoch = 6, Best val loss = 0.210

---

## 5. Test Metrics

### PV (Photovoltaic)

| Metrik | Nilai |
|--------|-------|
| MAE | 19.96 |
| RMSE | **26.85** |
| NRMSE | 0.163 |
| MAPE (safe) | 14.81% |
| sMAPE | 13.01% |
| R² | **0.337** |
| Bias | +2.46 |

### WT (Wind Turbine)

| Metrik | Nilai |
|--------|-------|
| MAE | 1.62 |
| RMSE | **4.26** |
| NRMSE | 2.134 |
| MAPE (safe) | 126.66% |
| sMAPE | 177.58% |
| R² | **0.482** |
| Bias | -0.15 |

### Total (PV + WT)

| Metrik | Nilai |
|--------|-------|
| MAE | 19.79 |
| RMSE | **26.73** |
| NRMSE | 0.160 |
| MAPE (safe) | 14.25% |
| sMAPE | 12.61% |
| R² | **0.310** |
| Bias | +2.31 |

---

## 6. Perbandingan dengan Baseline DLinear

| Metrik | DLinear (Archived) | CNN-LSTM (Candidate) | Delta |
|--------|-------------------|---------------------|-------|
| PV RMSE | 28.46 | **26.85** | **-1.61 (-5.7%)** |
| Total RMSE | 27.11 | **26.73** | **-0.38 (-1.4%)** |
| PV R² | ~0.31 | **0.337** | **+0.027** |
| Total R² | ~0.28 | **0.310** | **+0.030** |

**Kesimpulan**: CNN-LSTM _outperform_ baseline DLinear pada seluruh metrik utama.

---

## 7. Artifact Paths

### Source (output training)
| File | Path |
|------|------|
| Predictions CSV | `output/tmp/cnn_lstm_candidate/cnn_lstm_candidate_predictions.csv` |
| Metrics JSON | `output/tmp/cnn_lstm_candidate/cnn_lstm_candidate_metrics.json` |
| Summary JSON | `output/tmp/cnn_lstm_candidate/cnn_lstm_candidate_summary.json` |

### Artifacts (production-ready)
| File | Path |
|------|------|
| Predictions CSV | `supply_forecasting/artifacts/cnn_lstm_candidate_predictions.csv` |
| Metrics JSON | `supply_forecasting/artifacts/cnn_lstm_candidate_metrics.json` |
| Summary JSON | `supply_forecasting/artifacts/cnn_lstm_candidate_summary.json` |

### Endpoint Candidates (FE read-only)
| File | Path |
|------|------|
| Predictions CSV | `supply_forecasting/endpoint_candidates/cnn_lstm_candidate_predictions.csv` |
| Metrics JSON | `supply_forecasting/endpoint_candidates/cnn_lstm_candidate_metrics.json` |
| Summary JSON | `supply_forecasting/endpoint_candidates/cnn_lstm_candidate_summary.json` |

---

## 8. Status DLinear

- **DLinear** telah di-*archive* dan tidak lagi menjadi model aktif.
- **CNN-LSTM** adalah kandidat terbaru yang menggantikan DLinear sebagai baseline sequential model.
- Seluruh pipeline produksi saat ini menggunakan **Ensemble** sebagai model utama.

---

## 9. Predictions Data

| Metrik | Nilai |
|--------|-------|
| Jumlah baris prediksi | 1,066 |
| Jumlah kolom | 7 |
| Null values | 0 |
| Rentang tanggal | 2022-01-31 s.d. 2024-12-31 |

### Columns
- `date`
- `pv_actual`
- `pv_cnn_lstm_pred`
- `wt_actual`
- `wt_cnn_lstm_pred`
- `total_actual`
- `total_cnn_lstm_pred`

---

## 10. Next Steps

- [x] Validasi artifact CNN-LSTM
- [x] Copy artifact ke `endpoint_candidates/` untuk FE
- [x] Buat `scripts/update_candidate_endpoint.py`
- [ ] Integrasi endpoint FE untuk read-only comparison
- [ ] Evaluasi lanjutan sebelum promosi ke produksi
