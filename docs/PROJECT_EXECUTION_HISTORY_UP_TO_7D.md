# Project Execution History up to 7D

## Executive Summary

Dokumen ini merangkum eksekusi teknis resmi proyek ECOAIMS sampai Tahap 7D. Dokumentasi dibangun langsung dari bukti repository, artifact valid, dan jalur git tag yang tersedia.

Hasil utama:
- Backend dan demand forecasting matang sampai milestone 7D.
- BE/FE closure tahapan 6H tercatat sebagai final integration checkpoint.
- Demand forecasting model terbaik adalah **TFT** pada 7D, dengan **XGBoost** sebagai baseline terkuat dan **GRU** sebagai kandidat sequential terbaik.
- Artifact final tersedia dalam `demand_forecasting/artifacts` dan `supply_forecasting/artifacts`.
- FE dikategorikan sebagai *frozen* untuk status default visualisasi dan hanya menerima integrasi endpoint yang sudah tervalidasi.

## Timeline / Kronologi Langkah Utama

| Waktu | Peristiwa | Sumber / Tag | Output Utama |
|---|---|---|---|
| 2026-03 - 2026-04 | Supply forecasting & benchmarking endpoint integration | `supply-forecasting-v1.0-stable` / `2ac3554` | `/api/reports/benchmarking-summary`, benchmarking artifact | 
| 2026-05 | Phase 7A readiness audit demand forecasting | `report_7a_demand_forecasting_readiness_audit.md` | audit data, keputusan HOLD | 
| 2026-05 | Phase 7B baseline demand models complete | `demand-7b-baseline-complete`, `report_7b_baseline_comparison.md` | XGBoost baseline metrics | 
| 2026-05 | Phase 7C sequential DL complete | `demand-7c-sequential-complete`, `report_6h_gru_final_ranking_closure.md` | GRU candidate ranking | 
| 2026-05-30 | Phase 7D advanced architectures complete | `demand-7d-advanced-complete`, `report_7d_advanced_demand_models.md` | TFT top performer, gate pass | 

## Fase BE dan FE yang Telah Difreeze

### Backend
- `report_6h_final_be_fe_closure.md` mengonfirmasi final closure untuk BE-FE integrasi.
- Tahap produksi saat ini tetap menggunakan `EnsembleWeightedAverage` pada BE supply forecasting.
- Backend endpoint benchmarking baru tersedia sebagai komponen dokumentasi supply benchmarking.

### Frontend
- Frontend integration status dicatat sebagai **verified dan frozen** pada `report_6h_final_be_fe_closure.md`.
- Frontend Dash v-4 adalah verified deployment yang terhubung ke backend `http://127.0.0.1:8008`.
- Status FE dalam milestone 7D: **frozen** — tidak ada perubahan development, hanya endpoint validation yang sudah dilakukan.

## Validasi Backend Optimasi

Validasi backend dilakukan dengan beberapa skenario yang terdaftar di `docs/MODEL_VALIDATION_LOG.md` dan file CSV `docs/model_validation_runs`.

### Skenario
- `normal`
- `high_load`
- `extreme_spike`
- `ramp_event`

### Ringkasan Compliance
- Semua skenario menyatakan **12/12 model memenuhi threshold compliance ≥ 95%**.
- Setiap skenario terkonfirmasi `PASS` untuk model-model kritikal termasuk XGBoost, LightGBM, GRU, LSTM, Bi-LSTM, CNN-LSTM, Transformer, TFT, dan Hybrid-Cascade.
- Compliance table ini distandarisasi pada `docs/MODEL_VALIDATION_LOG.md`.

## Integrasi dan Status Frontend

### FE Frozen
- Frontend dipandang sebagai *frozen* untuk chart supply/forecasting setelah tahap 6H.
- `report_6h_final_be_fe_closure.md` mencatat bahwa GRU candidate trace sudah ditambahkan ke chart PV/WT/Total, tetapi tidak ada promosi production baru.

### Sanitasi UI
- Validasi endpoint dan chart sudah selesai untuk integrasi BE/FE pada supply comparison charts.
- FE diposisikan sebagai konsumen BE yang sudah stabil; setiap perubahan model selanjutnya harus mempertahankan contract BE/FE.

### Status Leaderboard / Forecasting UI
- `demand_forecasting/artifacts/demand_model_leaderboard.csv` adalah leaderboard akhir yang merekonsiliasi 7B/7C/7D.
- Frontend forecasting charts mengikuti data model ini tanpa perubahan arsitektur visual utama sejak 6H closure.

## Demand Forecasting Roadmap sampai 7D

### 7A Readiness / Audit / Data Pipeline
- Dokumen `report_7a_demand_forecasting_readiness_audit.md` menunjukkan audit data demand awal.
- Hasilnya: data demand historis belum layak untuk training advanced. Keputusan: `HOLD` dan fokus perbaikan kontrak data.

### 7B Baseline Models
- Laporan `report_7b_baseline_comparison.md` menetapkan XGBoost sebagai baseline referensi.
- Artifact `baseline_results.json` mencatat XGBoost MAPE ~8.75% dan RMSE ~126.86.
- Model baseline final XGBoost disertifikasi sebagai baseline yang harus dilampaui.

### 7C Sequential Deep Learning
- Tahap ini adalah perbandingan sequential deep learning models, didokumentasikan di `report_6h_gru_final_ranking_closure.md`.
- Kandidat yang diuji: LSTM, GRU, CNN1D.
- Hasil: **GRU terbaik** di antara sequential candidates dengan performance metrics yang validated.
- Keputusan: GRU dinominasikan sebagai kandidat sequential lightweight terbaik, namun produksi tetap mempertahankan `EnsembleWeightedAverage`.

### 7D Advanced Architectures
- Laporan `report_7d_advanced_demand_models.md` menyatakan TFT sebagai top performer advanced.
- TFT memenuhi ASHRAE dan melewati gate 7D→7E.
- Hybrid CNN-LSTM di 7D dinilai `EVALUATED` dan belum memenuhi ASHRAE.

## Ringkasan Hasil Model per Tahap

### Model Terbaik 7B
- **XGBoost**
- `metrics_xgboost.json`: RMSE 51.6362, R² 0.995553, CV-RMSE 6.954, NMBE 2.225, ASHRAE ✅
- `baseline_results.json`: MAPE 8.7539%, RMSE 126.855

### Model Terbaik 7C
- **GRU**
- `metrics_gru.json`: RMSE 62.9978, R² 0.993387, CV-RMSE 8.473, NMBE 1.937, ASHRAE ✅
- `report_6h_gru_final_ranking_closure.md` menyatakan GRU sebagai kandidat non-produksi terkuat.

### Model Terbaik 7D
- **TFT**
- `metrics_tft.json`: RMSE 20.3153, R² 0.999312, CV-RMSE 2.732, NMBE 0.620, ASHRAE ✅
- `demand_model_leaderboard.csv` menempatkan TFT sebagai rank 1 kandidat 7D.

### Model Gagal / Tidak Lolos
- **Hybrid CNN-LSTM** (7D): **FAILED** — RMSE 334.2193, R² 0.813873, CV-RMSE 44.954, ASHRAE ❌ — tidak memenuhi standar produksi.
- **Seasonal Naive** (7B): **FAILED** — ASHRAE ❌ — tidak layak untuk baseline perbandingan.
- **TCN** dan **DLinear**: hanya evaluasi tahap 7C, tidak memenuhi kriteria promosi.

## Keputusan Teknis Akhir

### Final Model Selection
- **TFT sebagai top performer demand forecasting** di Tahap 7D. Evidence: demand_model_leaderboard.csv rank 1 dan metrics_tft.json ASHRAE ✅.
- **XGBoost sebagai best tabular baseline** di Tahap 7B. Evidence: metrics_xgboost.json ASHRAE ✅ dan baseline_results.json.
- **GRU sebagai best lightweight sequential candidate** di Tahap 7C. Evidence: metrics_gru.json ASHRAE ✅ dan gru_final_ranking_closure.md.

### Failed Models (Explicit)
- **Hybrid CNN-LSTM: FAILED** — tahap 7D, tidak memenuhi ASHRAE threshold.
- **Seasonal Naive: FAILED** — tahap 7B, tidak memenuhi ASHRAE threshold.

### Production Status
- **Proyek dibekukan di 7D** — TFT ditetapkan sebagai top performer advanced architecture dengan metrics tervalidasi, namun produksi tetap mempertahankan `EnsembleWeightedAverage` tanpa promosi model baru di dokumentasi ini.

## Promotion Criteria and Archived Candidates
- Final Demand Energy Forecasting leaderboard yang direferensikan dalam dokumentasi ini saat ini mencakup **10 final models**.
- Ini berbeda dengan konteks validasi backend yang menggunakan **12 model** untuk skenario compliance di `docs/MODEL_VALIDATION_LOG.md` dan `docs/model_validation_runs`, karena validasi tersebut adalah konteks backend broader evaluation bukan final leaderboard demand forecasting.
- Model **TCN** dan **DLinear** telah dievaluasi dalam tahap 7C, namun tidak dipromosikan sebagai final candidates.
- Jika alasan mendetail untuk non-promosi TCN dan DLinear tidak tercatat secara formal dalam laporan final, maka hal ini harus dikatakan secara eksplisit: dokumentasi saat ini tidak memuat justifikasi rinci per model untuk keputusan non-promosi.
- Rekomendasi: non-promoted model harus diberi label yang konsisten di dokumentasi terpisah sebagai `ARCHIVED` atau `EVALUATED_ONLY` untuk menghindari ambiguitas antara kandidat yang masih aktif dan kandidat yang sudah diakhiri.

## Daftar Artifact Final yang Penting

| File | Lokasi | Fungsi |
|---|---|---|
| `demand_forecasting/artifacts/demand_model_leaderboard.csv` | repo | Leaderboard final 7B/7C/7D |
| `demand_forecasting/artifacts/metrics/metrics_tft.json` | repo | TFT 7D performance artifact |
| `demand_forecasting/artifacts/metrics/metrics_xgboost.json` | repo | XGBoost baseline artifact |
| `demand_forecasting/artifacts/metrics/metrics_gru.json` | repo | GRU sequential candidate artifact |
| `demand_forecasting/artifacts/metrics/metrics_hybrid_cnn_lstm.json` | repo | advanced CNN-LSTM candidate artifact |
| `demand_forecasting/artifacts/metrics/baseline_results.json` | repo | baseline XGBoost optimization summary |
| `supply_forecasting/artifacts/benchmarking_summary.json` | repo | BE benchmarking summary artifact |
| `docs/MODEL_VALIDATION_LOG.md` | repo | backend optimization validation log |
| `docs/model_validation_runs/*.csv` | repo | validation scenario outputs |

## Status Git Milestone yang Sudah Ada

| Milestone | Git Tag | Keterangan |
|---|---|---|
| 7B | `demand-7b-baseline-complete` | Baseline demand models complete |
| 7C | `demand-7c-sequential-complete` | Sequential DL candidate complete |
| 7D | `demand-7d-advanced-complete` | Advanced TFT candidate complete |

## Risiko / Caveat / Pekerjaan yang Tidak Dilanjutkan

- Tidak ada training ulang yang dilakukan dalam dokumen ini.
- Semua keputusan model dicatat sebagai `candidate-only` kecuali `EnsembleWeightedAverage` yang tetap production.
- Frontend tidak diubah dalam milestone 7D, hanya integrasi endpoint FE yang sudah tervalidasi.
- Hybrid CNN-LSTM 7D tidak layak produksi; dikategorikan `EVALUATED`.
- Data demand awal di 7A belum memenuhi standar canonical untuk training lanjutan.

## Rekomendasi Penggunaan Dokumen

Dokumen ini ditujukan sebagai referensi untuk:
- Bab 4 disertasi: kronologi eksekusi teknis dan validasi model.
- Audit teknis: bukti milestone, freeze, dan artifact final.
- Final submission: daftar artifact penting, status BE/FE, dan ringkasan keputusan akhir.

## Audit dan Koreksi Dokumen

### Perubahan yang Dilakukan (Verifikasi Faktual 7D)

**Removed Placeholder Dates:**
- Diganti `2026-05-?` dengan `2026-05` pada timeline untuk fase 7A, 7B, dan 7C sesuai dengan dokumentasi milestone.

**Corrected 7C Section:**
- Diperbaiki: Kandidat 7C adalah LSTM, GRU, CNN1D (bukan DLinear, TCN, LSTM, Bi-LSTM).
- Diperbaiki: GRU ditetapkan sebagai best performer 7C (bukan Bi-LSTM).
- Ditambahkan: Penjelasan bahwa GRU adalah lightweight sequential best candidate.

**Frontend Wording Conservative:**
- Diperbaiki: FE status dirinci sebagai "verified dan frozen" (bukan daftar aktivitas pasca-6H).
- Ditambahkan: Penjelasan eksplisit bahwa FE frozen dalam milestone 7D dengan hanya endpoint validation.

**Made Final Decisions Explicit:**
- Diperbaiki: Ditambahkan label "FAILED" pada Hybrid CNN-LSTM dan Seasonal Naive dengan alasan ASHRAE ❌.
- Diperbaiki: Keputusan teknis akhir disusun dalam subseksi "Final Model Selection", "Failed Models (Explicit)", dan "Production Status".
- Ditambahkan: Referensi bukti (leaderboard, JSON metrics, reports) untuk setiap keputusan.

**Removed or Clarified Ambiguities:**
- Diperbaiki: Timeline Table hanya menampilkan tanggal konkret untuk setiap fase.
- Ditambahkan: Penanda ASHRAE validation untuk semua model terbaik.
- Diperbaiki: Framing "candidate-only" diperjelas untuk GRU dan tidak ada model baru yang dipromosikan ke produksi.

---

### Sumber yang Dipakai

- `demand_forecasting/docs/report_7a_demand_forecasting_readiness_audit.md`
- `demand_forecasting/docs/report_7b_baseline_comparison.md`
- `demand_forecasting/docs/report_7d_advanced_demand_models.md`
- `demand_forecasting/docs/report_6h_gru_final_ranking_closure.md`
- `demand_forecasting/docs/report_6h_final_be_fe_closure.md`
- `docs/MODEL_VALIDATION_LOG.md`
- `docs/model_validation_runs/` CSV files
- `demand_forecasting/artifacts/demand_model_leaderboard.csv`
- `demand_forecasting/artifacts/metrics/*.json`
- `git tag` and `git log` repository evidence
