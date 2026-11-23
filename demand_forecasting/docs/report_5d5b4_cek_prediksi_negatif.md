# Report 5D-5B-4 — Cek Prediksi Negatif Ensemble Predictions Production

**Task:** Memastikan prediksi final EnsembleWeightedAverage tidak mengandung nilai negatif.

**File target:** `supply_forecasting/artifacts/ensemble_test_predictions.csv`

**Kolom prediksi final:** `pv_ensemble_pred`, `wt_ensemble_pred`, `total_ensemble_pred`

---

## Hasil Validasi Prediksi Negatif

| Prediction Column | Negative Count | Minimum Value |
|---|---:|---:|
| `pv_ensemble_pred` | **0** | **31.8488** |
| `wt_ensemble_pred` | **0** | **0.00058** |
| `total_ensemble_pred` | **0** | **32.6614** |

---

## Detail

- **pv_ensemble_pred:** 0 negatif dari 1,096 baris. Nilai minimum: 31.85 (positif).
- **wt_ensemble_pred:** 0 negatif dari 1,096 baris. Nilai minimum: 0.00058 (positif, sangat kecil tapi tidak negatif).
- **total_ensemble_pred:** 0 negatif dari 1,096 baris. Nilai minimum: 32.66 (positif).
- **Kesimpulan:** Semua prediksi final ensemble non-negatif.

---

## Checklist

| Item | Status |
|---|---|
| PV ensemble prediction non-negatif | **Ya** (0 negatif) |
| WT ensemble prediction non-negatif | **Ya** (0 negatif) |
| Total ensemble prediction non-negatif | **Ya** (0 negatif) |
| Tidak ada file diubah | **Ya** (read-only) |
| Leaderboard/manifest/endpoint tidak diubah | **Ya** (tidak disentuh) |

---

## Verdict

**PASS** ✅

- ✅ `pv_ensemble_pred`: 0 negatif, min = 31.85
- ✅ `wt_ensemble_pred`: 0 negatif, min = 0.00058
- ✅ `total_ensemble_pred`: 0 negatif, min = 32.66
- ✅ Tidak ada perubahan file/leaderboard/manifest/endpoint

Aman untuk lanjut ke **5D-5B-5**.