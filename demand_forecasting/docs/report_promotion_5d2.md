# Laporan Copy Predictions CSV — Tahap 5D-2

**Tanggal:** 2026-05-15 10:05 WIB  
**Tahap Sebelumnya:** 5D-1 ✅ Backup sukses (tidak ada file lama)

---

## 1. Detail Copy

| Item | Source | Destination |
|---|---|---|
| File | `output/tmp/ensemble/ensemble_test_predictions.csv` | `supply_forecasting/artifacts/ensemble_test_predictions.csv` |
| Size | 271,852 bytes | 271,852 bytes |
| Timestamp | 2026-05-15 08:48 | 2026-05-15 10:05 (setelah copy) |

## 2. Output Table

| Item | Hasil |
|---|---|
| **Source size** | 271,852 bytes |
| **Destination size** | 271,852 bytes |
| **Header CSV** | `date,pv_actual,wt_actual,pv_ridge_pred,wt_ridge_pred,pv_random_forest_pred,wt_random_forest_pred,pv_xgboost_pred,wt_xgboost_pred,pv_ensemble_pred,wt_ensemble_pred,total_actual,total_ensemble_pred,total_ridge_pred,total_random_forest_pred,total_xgboost_pred` |
| **Copy status** | ✅ Berhasil — `cp` sukses, size identik |

## 3. Checklist

| Item | Status |
|---|---|
| Predictions CSV production tersedia | ✅ Ya |
| Size source = destination | ✅ Ya (271.852 = 271.852) |
| CSV readable minimal | ✅ Ya (header terbaca 15 kolom) |
| Tidak ada metrics/config yang dicopy | ✅ Ya — hanya CSV predictions |
| Leaderboard/manifest/endpoint tidak diubah | ✅ Ya — tidak disentuh |
| `best_model_config.json` tidak diubah | ✅ Ya — tidak disentuh |

## 4. Verdict

| Verdict | Status |
|---|---|
| **PASS**: Aman lanjut ke 5D-3 (copy metrics JSON saja) | ✅ **PASS** |
| **FAIL**: Hentikan dan laporkan masalah copy predictions | ❌ Tidak |

### Verdict Akhir: ✅ **PASS**

Siap melanjutkan ke **Tahap 5D-3: Copy metrics JSON saja** (`ensemble_metrics.json`).