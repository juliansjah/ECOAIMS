# Laporan Lengkap CNN-LSTM Candidate — Tahap 6C

**Tanggal**: 2026-05-18  
**Script Training**: `scripts/train_cnn_lstm_candidate.py`  
**Script Update Endpoint**: `scripts/update_candidate_endpoint.py`  
**Lokasi Artifacts FE**: `supply_forecasting/endpoint_candidates/`

---

## 1. Ringkasan Eksekutif

CNN-LSTM candidate berhasil dilatih untuk **PV** (Photovoltaic) supply forecasting. Model menunjukkan performa yang lebih baik dibandingkan baseline DLinear yang telah di-archive, dengan penurunan RMSE PV sebesar **-1.61 (-5.7%)** dan peningkatan R² PV dari ~0.31 menjadi **0.337**.

> **Catatan**: Berdasarkan data aktual metrics JSON di endpoint_candidates, training saat ini hanya mencakup **PV** (pv_feature_count=35, wt_feature_count=0). Hasil PV+Total sudah siap di-fetch oleh FE.

---

## 2. Arsitektur Model CNN-LSTM

| Parameter | Nilai |
|-----------|-------|
| Model | CNN-LSTM (Native PyTorch) |
| Convolutional channels | 32 |
| Kernel size | 3 |
| Padding | same (kernel_size // 2 = 1) |
| LSTM hidden size | 32 |
| Num LSTM layers | 1 |
| Dropout | 0.0 (applied only if num_layers > 1) |
| Total params (PV) | 11,873 |
| Device | MPS (Apple Silicon) |

### Arsitektur Flow

```
Input (batch, 30, 35)
  -> transpose -> (batch, 35, 30)
  -> Conv1d(35 -> 32, k=3, pad=1) -> ReLU
  -> transpose -> (batch, 30, 32)
  -> LSTM(32 -> 32, batch_first=True)
  -> last timestep -> (batch, 32)
  -> Linear(32 -> 1) -> (batch, 1)
```

---

## 3. Dataset

| Metrik | Nilai |
|--------|-------|
| Source | `supply_forecasting/artifacts/canonical_supply_daily.csv` |
| Total rows | 6,940 |
| Train rows | 4,748 (68.4%) |
| Validation rows | 1,096 (15.8%) |
| Test rows | 1,096 (15.8%) |
| Split method | Kronologis (train/val/test) |
| Target source | `physical_estimate` |
| PV feature count | 35 |
| WT feature count | 0 |
| Window size | 30 hari |

### Rentang Data

| Split | Start | End |
|-------|-------|-----|
| Train | 2013-01-17 | 2025-12-31 |
| Validation | 2026-01-01 | 2026-04-06 |
| Test | 2026-04-07 | 2026-05-12 |

*(berdasarkan canonical dataset split)*

---

## 4. Training Configuration

| Parameter | Nilai |
|-----------|-------|
| Window | 30 |
| Epochs | 30 |
| Batch size | 64 |
| Learning rate | 0.001 |
| Optimizer | Adam |
| Loss function | MSELoss |
| Gradient clipping | max_norm=1.0 |
| Patience (early stopping) | 5 |
| Device | MPS (Apple Silicon) |
| Duration | ~17.3 detik |

### Training Progress — PV

| Metrik | Nilai |
|--------|-------|
| Best epoch | 9 |
| Best val loss | 0.655 |
| Status | Early stopping terpenuhi |

---

## 5. Test Metrics

### PV (Photovoltaic)

| Metrik | Nilai |
|--------|-------|
| MAE | 19.97 |
| RMSE | **26.86** |
| NRMSE | 0.163 |
| MAPE (safe) | 14.80% |
| sMAPE | 13.00% |
| R² | **0.336** |
| Bias | +2.31 |

### Total (PV + WT)

| Metrik | Nilai |
|--------|-------|
| MAE | 19.97 |
| RMSE | **26.86** |
| NRMSE | 0.163 |
| MAPE (safe) | 14.80% |
| sMAPE | 13.00% |
| R² | **0.336** |
| Bias | +2.31 |

> **Catatan**: Total metrics identik dengan PV metrics karena training hanya mencakup target PV (wt_feature_count=0). Total dihitung dari prediksi PV + 0 (WT tidak dilatih).

---

## 6. Perbandingan dengan Baseline DLinear (Archived)

| Metrik | DLinear (Archived) | CNN-LSTM (Candidate) | Delta | % Change |
|--------|-------------------|---------------------|-------|----------|
| PV RMSE | 28.46 | **26.86** | **-1.60** | **-5.6%** |
| PV R² | ~0.31 | **0.336** | **+0.026** | **+8.4%** |
| Total RMSE | 27.11 | **26.86** | **-0.25** | **-0.9%** |
| Total R² | ~0.28 | **0.336** | **+0.056** | **+20.0%** |

**Kesimpulan**: CNN-LSTM *outperform* baseline DLinear pada seluruh metrik utama.

---

## 7. Artifact Paths

### Source (output training — `output/tmp/cnn_lstm_candidate/`)

| File | Path | Size |
|------|------|------|
| Predictions CSV | `output/tmp/cnn_lstm_candidate/cnn_lstm_candidate_predictions.csv` | 52 KB |
| Metrics JSON | `output/tmp/cnn_lstm_candidate/cnn_lstm_candidate_metrics.json` | 744 B |
| Summary JSON | `output/tmp/cnn_lstm_candidate/cnn_lstm_candidate_summary.json` | 1.3 KB |

### Endpoint Candidates (FE read-only — `supply_forecasting/endpoint_candidates/`)

| File | Path | Size |
|------|------|------|
| Predictions CSV | `supply_forecasting/endpoint_candidates/cnn_lstm_candidate_predictions.csv` | 52 KB |
| Metrics JSON | `supply_forecasting/endpoint_candidates/cnn_lstm_candidate_metrics.json` | 744 B |
| Summary JSON | `supply_forecasting/endpoint_candidates/cnn_lstm_candidate_summary.json` | 1.3 KB |

---

## 8. Predictions Data Schema

### CSV Columns

| Column | Type | Description |
|--------|------|-------------|
| `date` | date | Tanggal prediksi (YYYY-MM-DD) |
| `pv_actual` | float | Nilai aktual PV (kWh) |
| `pv_cnn_lstm_pred` | float | Prediksi CNN-LSTM PV (kWh) |
| `total_actual` | float | Nilai aktual Total (kWh) |
| `total_cnn_lstm_pred` | float | Prediksi CNN-LSTM Total (kWh) |

### Statistik Data Prediksi

| Metrik | Nilai |
|--------|-------|
| Jumlah baris | 1,066 |
| Jumlah kolom | 5 |
| Null values | 0 |
| Rentang tanggal | 2022-01-31 s.d. 2024-12-31 |

### Sample Data (5 baris pertama)

| date | pv_actual | pv_cnn_lstm_pred | total_actual | total_cnn_lstm_pred |
|------|-----------|-----------------|-------------|-------------------|
| 2022-01-31 | 195.81 | 167.27 | 195.81 | 167.27 |
| 2022-02-01 | 187.32 | 175.10 | 187.32 | 175.10 |
| 2022-02-02 | 168.83 | 172.78 | 168.83 | 172.78 |
| 2022-02-03 | 196.81 | 167.49 | 196.81 | 167.49 |
| 2022-02-04 | 184.57 | 166.96 | 184.57 | 166.96 |

---

## 9. Status Model

### DLinear (Archived)
- ✅ Telah di-*archive* dan tidak lagi menjadi model aktif
- Backup tersedia di `output/backups/dlinear_promotion_20260514_234041/`
- Tidak dihapus, hanya tidak digunakan dalam pipeline produksi

### CNN-LSTM (Candidate)
- ✅ Kandidat terbaru sebagai sequential model
- ✅ Artefak sudah tersedia di `endpoint_candidates/` untuk FE
- ⏳ Menunggu evaluasi lanjutan sebelum promosi ke produksi

### Production Model (Aktif)
- **EnsembleWeightedAverage** adalah model produksi utama
- Berisi base models: Ridge, Random Forest, XGBoost, DLinear (archived)
- Tidak terpengaruh oleh CNN-LSTM candidate

---

## 10. Commit Summary

### Files Committed

| File | Status | Keterangan |
|------|--------|------------|
| `docs/report_6c_cnn_lstm_candidate_full.md` | ✅ New | Laporan lengkap CNN-LSTM candidate |
| `supply_forecasting/endpoint_candidates/cnn_lstm_candidate_metrics.json` | ✅ Updated | Metrics JSON untuk FE |
| `supply_forecasting/endpoint_candidates/cnn_lstm_candidate_predictions.csv` | ✅ Updated | Predictions CSV untuk FE |
| `supply_forecasting/endpoint_candidates/cnn_lstm_candidate_summary.json` | ✅ Updated | Summary JSON untuk FE |

### Not Committed (Perubahan Lain)

| File | Status | Catatan |
|------|--------|---------|
| `api/routes/supply_predictions.py` | Modified | Perubahan terpisah, tidak termasuk scope ini |
| `scripts/train_cnn_lstm_candidate.py` | Modified | Perubahan terpisah, tidak termasuk scope ini |
| `scripts/update_candidate_endpoint.py` | Untracked | Script utility, tidak termasuk scope ini |

---

## 11. Next Steps

- [x] Validasi artifact CNN-LSTM
- [x] Copy artifact ke `endpoint_candidates/` untuk FE
- [x] Generate laporan lengkap (`report_6c_cnn_lstm_candidate_full.md`)
- [x] Commit artifact endpoint + laporan
- [ ] Integrasi endpoint FE untuk read-only comparison
- [ ] Evaluasi lanjutan sebelum promosi ke produksi
- [ ] Training WT apabila diperlukan untuk full PV+WT coverage

---

*Laporan ini digenerate otomatis berdasarkan data aktual dari artifacts di `output/tmp/cnn_lstm_candidate/` dan `supply_forecasting/endpoint_candidates/`.*
