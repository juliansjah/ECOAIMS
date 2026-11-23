# Tahap 4F-5A-2 — Test Baseline Leaderboard Saja

## Laporan Ringkas

| Item | Hasil |
|---|---|
| Endpoint | `/api/v1/forecast/supply/baseline/leaderboard` |
| HTTP status code | `200` |
| Valid JSON | ✅ Ya |
| Response kosong | ❌ Tidak (8 item) |
| Jumlah item | **8 baris** |
| Model yang muncul | **Ridge** (4 entri: PV val, PV test, WT val, WT test) dan **RandomForest** (4 entri: PV val, PV test, WT val, WT test) |
| Target/dataset | `pv_physical_kWh_day` dan `wt_physical_kWh_day` untuk dataset `validation` dan `test` |
| Baseline model lama muncul | ✅ Ridge dan RandomForest sesuai desain baseline |
| DLinear mengganggu baseline | ❌ Tidak (DLinear tidak muncul di baseline leaderboard) |
| Stack trace/error | ✅ Tidak ada |

## Detail Item

| # | Model | Target | Dataset | MAE | RMSE | R² |
|---|---|---|---|---|---|---|
| 1 | Ridge | PV | validation | 0.0092 | 0.0122 | 0.9999999 |
| 2 | Ridge | PV | test | 0.0090 | 0.0115 | 0.9999999 |
| 3 | RandomForest | PV | validation | 0.0323 | 0.1382 | 0.9999814 |
| 4 | RandomForest | PV | test | 0.0459 | 0.4159 | 0.9998399 |
| 5 | Ridge | WT | validation | 2.7091 | 3.5247 | 0.4787 |
| 6 | Ridge | WT | test | 2.6925 | 3.5084 | 0.6416 |
| 7 | RandomForest | WT | validation | 0.0142 | 0.3239 | 0.9956 |
| 8 | RandomForest | WT | test | 0.0067 | 0.0393 | 0.99996 |

## Checklist

| Item | Status |
|---|---|
| Baseline leaderboard tetap 200 | ✅ ya |
| Response valid JSON | ✅ ya |
| Model baseline lama tetap muncul (Ridge, RandomForest) | ✅ ya |
| DLinear tidak merusak baseline leaderboard | ✅ ya (DLinear tidak muncul) |
| Tidak ada kode/artifact yang diubah | ✅ ya (tidak ada perubahan file) |
| Tidak ada training ulang | ✅ ya |
| Tidak ada Ensemble/Stacking | ✅ ya |

## Verdict

**PASS** — Baseline leaderboard endpoint sehat. Semua model baseline lama (Ridge, RandomForest) tetap muncul dengan 8 baris lengkap. DLinear tidak mengganggu baseline leaderboard. Aman lanjut ke **4F-5A-3**.