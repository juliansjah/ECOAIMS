# Report Tahap 6 — Advanced AI Modeling Roadmap

## 1. Tujuan

Dokumen ini menetapkan roadmap model AI lanjutan untuk sistem ECOAIMS setelah evaluasi TCN pada Tahap 6A.

Tahap 6A menutup evaluasi TCN dengan status `evaluated but not promoted`. Production model Supply Forecasting tetap `EnsembleWeightedAverage`, sedangkan DLinear tetap dipertahankan sebagai Archived/Removed comparison.

## 2. Status Model Saat Ini

Status model Supply Forecasting saat ini:

- `EnsembleWeightedAverage`: production model
- `Ridge`: active comparison/base model
- `RandomForestRegressor`: active comparison/base model
- `XGBRegressor`: active comparison/base model
- `DLinear`: archived/removed comparison
- `TCN`: evaluated experimental candidate, not promoted

## 3. Roadmap Supply Forecasting PV-WT

Model yang direncanakan untuk PV dan Wind Forecasting:

- LSTM / Bi-LSTM
- CNN-LSTM
- Transformer + NWP

Prioritas implementasi:

1. LSTM / Bi-LSTM sebagai model sequential baseline.
2. CNN-LSTM sebagai hybrid spatial-temporal/feature-temporal model.
3. Transformer + NWP setelah data NWP tersedia.

Catatan:

Transformer + NWP tidak boleh dimulai sebelum kontrak data NWP jelas. Model ini membutuhkan prediksi cuaca masa depan, bukan hanya historical actual weather.

## 4. Roadmap Demand Energy Gedung

Model yang direncanakan untuk Demand Energy Forecasting:

- LSTM / Bi-LSTM
- CNN-BiLSTM
- Transformer

Prioritas implementasi:

1. Audit data demand gedung dan target forecasting.
2. LSTM / Bi-LSTM untuk sequential baseline.
3. CNN-BiLSTM untuk menangkap pola lokal-temporal.
4. Transformer untuk long-range dependency setelah dataset demand siap dan cukup stabil.

## 5. Roadmap Optimization PV-WT-Grid PLN

Model/pendekatan yang direncanakan:

- AI-based MPC
- Deep Reinforcement Learning: DQN / PPO
- Hybrid RL-MPC

Prioritas implementasi:

1. Definisikan state, action, reward, dan constraints.
2. Buat simulator/staging environment agar RL tidak langsung memengaruhi production.
3. Implementasi AI-based MPC sebagai baseline optimization.
4. Evaluasi DQN/PPO di environment simulasi.
5. Hybrid RL-MPC hanya setelah baseline MPC dan RL stabil.

## 6. Roadmap Battery Management System

Model yang direncanakan untuk BMS:

- DNN / LSTM
- Ensemble RF/XGB
- VAE untuk anomaly/health monitoring

Fokus BMS:

- SoC monitoring
- SoH estimation
- anomaly detection
- battery operation health monitoring

Prioritas implementasi:

1. Audit data BMS dan kualitas label SoC/SoH.
2. DNN/LSTM untuk sequential battery behavior.
3. RF/XGB ensemble sebagai robust tabular baseline.
4. VAE untuk anomaly detection jika data normal cukup tersedia.

## 7. Prinsip Implementasi

Semua model advanced wajib mengikuti prinsip berikut:

1. Tidak langsung masuk production.
2. Output awal selalu ke `output/tmp/`.
3. Harus memiliki prediction CSV dan metrics JSON.
4. Harus melewati validasi baris, tanggal, kolom, null, dan duplicate.
5. Harus dibandingkan dengan model baseline yang sudah ada.
6. Harus didokumentasikan sebelum promosi.
7. Tidak mengubah endpoint/Frontend sebelum artifact tervalidasi.
8. Production model hanya berubah jika bukti performa kuat dan konsisten.

## 8. Prioritas Tahap Lanjutan

Urutan tahap yang direkomendasikan:

- Tahap 6B: LSTM / Bi-LSTM untuk PV-WT Supply Forecasting
- Tahap 6C: CNN-LSTM untuk PV-WT Supply Forecasting
- Tahap 6D: Transformer + NWP readiness dan kontrak data NWP
- Tahap 7: Demand Energy Forecasting advanced models
- Tahap 8: AI-MPC dan RL-based optimization
- Tahap 9: BMS AI model pipeline

## 9. Keputusan Metodologis

TCN tidak dipromosikan bukan karena model temporal tidak relevan, tetapi karena pada konfigurasi dan dataset saat ini TCN belum mengungguli baseline secara konsisten.

Model sequential berikutnya tetap layak dievaluasi, terutama LSTM/Bi-LSTM dan CNN-LSTM, karena model tersebut memiliki karakteristik berbeda dari TCN.

## 10. Verdict

PASS — Roadmap advanced AI modeling ditetapkan. Tahap berikutnya yang direkomendasikan adalah Tahap 6B: LSTM / Bi-LSTM untuk PV-WT Supply Forecasting.
