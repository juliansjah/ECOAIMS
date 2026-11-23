# Laporan Tahap 5D-3: Copy Ensemble Metrics JSON ke Production

**Tanggal:** 2026-05-15 10:08 WIB
**Status:** SELESAI

## Ringkasan

Copy file metrics JSON `ensemble_metrics_5b3.json` dari staging ke production artifacts.

## Detail Hasil

| Item | Hasil |
|---|---|
| Source | `output/tmp/ensemble/ensemble_metrics_5b3.json` |
| Destination | `supply_forecasting/artifacts/ensemble_metrics.json` |
| Source size | 949 bytes |
| Destination size | 949 bytes |
| Size match | ✅ Ya (949 == 949) |
| Valid JSON | ✅ Ya |
| Top-level keys | model, version, timestamp, duration_days, date_range, pv, wt, total, weights, base_models, method |
| Metrics pv (rmse/r2/smape/bias) | ✅ Tersedia di nested dict `pv`: rmse=0.0120, r2=1.0000, smape=0.0054, bias=-0.0008 |
| Metrics wt (rmse/r2/smape/bias) | ✅ Tersedia di nested dict `wt`: rmse=0.2950, r2=0.9975, smape=162.2688, bias=2.9788 |
| Copy status | ✅ Sukses |

## Metadata Metrics JSON

- **Model:** EnsembleWeightedAverage
- **Version:** v1
- **Weights PV:** Ridge=0.990, RandomForest=0.003, XGBoost=0.007
- **Weights WT:** Ridge=0.292, RandomForest=0.197, XGBoost=0.510
- **Base models:** Ridge, RandomForestRegressor, XGBRegressor

## Checklist

- [x] Metrics JSON production tersedia: **ya**
- [x] Size source = destination: **ya** (949 == 949)
- [x] JSON valid: **ya**
- [x] Metrics utama tersedia: **ya** (pv: rmse/r2/smape/bias, wt: rmse/r2/smape/bias via nested dicts)
- [x] Tidak ada config yang dicopy: **ya**
- [x] Leaderboard tidak diubah: **ya**
- [x] Manifest tidak diubah: **ya**
- [x] Endpoint tidak diubah: **ya**
- [x] `best_model_config.json` tidak diubah: **ya**
- [x] Tidak ada training/Ensemble ulang: **ya**

## Verdict

**PASS** ✅ — Aman lanjut ke Tahap 5D-4: Copy config PV/WT saja.