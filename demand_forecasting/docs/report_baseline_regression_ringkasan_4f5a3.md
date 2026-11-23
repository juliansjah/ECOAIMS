# Tahap 4F-5A-3 — Ringkasan Regression Baseline Status + Leaderboard

## Ringkasan Dua Endpoint

| Endpoint | Status Code | Valid JSON | Ringkasan Isi | Catatan |
|---|---|---|---:|---|
| `/api/v1/forecast/supply/baseline/status` | 200 | ✅ Ya | 7/7 artifacts available, `missing_artifacts: []`, `manifest_available: true`, `leakage_guard: passed` | Tidak ada artifact hilang. Warning hanya soal target type physical estimate (informasional). |
| `/api/v1/forecast/supply/baseline/leaderboard` | 200 | ✅ Ya | 8 baris: Ridge (PV val/test, WT val/test) dan RandomForest (PV val/test, WT val/test) | DLinear **tidak muncul** di baseline leaderboard. Baseline lama utuh. |

## Detail Ringkasan

### 1. Baseline Status (`4F-5A-1`)
- HTTP 200 ✅
- Valid JSON ✅
- 7 top-level keys: `artifacts_available`, `total_artifacts`, `missing_artifacts`, `artifact_dir`, `target_type`, `warning`, `manifest_available`, `leakage_guard`
- Semua 7/7 artifacts tersedia, tidak ada missing
- Manifest tersedia, leakage guard passed
- Tidak ada stack trace/error

### 2. Baseline Leaderboard (`4F-5A-2`)
- HTTP 200 ✅
- Valid JSON ✅
- 8 baris lengkap dengan metrik MAE, RMSE, NRMSE, MAPE_safe, SMAPE, R², bias
- Model baseline lama tetap muncul: Ridge (4 entri) dan RandomForest (4 entri)
- DLinear tidak muncul di baseline leaderboard → baseline tidak terkontaminasi
- Tidak ada stack trace/error

## Checklist Akhir

| Item | Status |
|---|---|
| Baseline status PASS | ✅ ya |
| Baseline leaderboard PASS | ✅ ya |
| Baseline tidak terpengaruh DLinear | ✅ ya (DLinear tidak muncul di baseline mana pun) |
| Tidak ada kode/artifact yang diubah | ✅ ya |
| Tidak ada training ulang | ✅ ya |
| Tidak ada Ensemble/Stacking | ✅ ya |

## Verdict

**PASS** — Kedua endpoint baseline tetap sehat setelah DLinear masuk endpoint supply. Baseline tidak terpengaruh. Aman lanjut ke **4F-5B** (pecah lagi: baseline predictions saja + baseline manifest saja).