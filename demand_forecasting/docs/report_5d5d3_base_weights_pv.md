# Report 5D-5D-3 — Cek Base Models, Weights, dan DLinear Exclusion Config PV

**Tahap:** 5D-5D-3
**Status:** ✅ PASS
**Deskripsi:** Validasi base models, weights, dan DLinear exclusion pada config PV EnsembleWeightedAverage production.

---

## Sumber Data

**File:** `supply_forecasting/artifacts/model_artifacts/pv/ensemble_config.json`

---

## Hasil Pengecekan

| Item | Hasil |
|---|---|
| base_models | Ridge, RandomForestRegressor, XGBRegressor |
| weights | Ridge: 0.9901806143294534, RandomForestRegressor: 0.0029902659033966793, XGBRegressor: 0.0068291197671498955 |
| weight total | 1.0000000000000000 |
| DLinear in base_models | ❌ tidak |
| DLinear in weights | ❌ tidak |
| Unexpected model | tidak ada |

### Detail Weight Calculation:

| Model | Weight |
|---|---:|
| Ridge | 0.9901806143294534 |
| RandomForestRegressor | 0.0029902659033966793 |
| XGBRegressor | 0.0068291197671498955 |
| **Total** | **0.9999999999999999 ≈ 1.0** ✅ |

### DLinear Exclusion Check:
- `base_models` berisi [Ridge, RandomForestRegressor, XGBRegressor] — DLinear ✅ tidak ada
- `weights` hanya berisi (Ridge, RandomForestRegressor, XGBRegressor) — DLinear ✅ tidak ada
- Tidak ada unexpected models (diluar Ridge, RF, XGB) ditemukan ✅

---

## Checklist

| Item | Hasil |
|---|---|
| Base models tersedia | ✅ ya |
| Base models benar (Ridge, RF, XGB) | ✅ ya |
| Weights tersedia | ✅ ya |
| Weight total ≈ 1.0 | ✅ ya (0.9999999999999999) |
| DLinear excluded (base_models) | ✅ ya |
| DLinear excluded (weights) | ✅ ya |
| Tidak ada model tak terduga | ✅ ya |
| Tidak ada file diubah | ✅ ya |
| Leaderboard/manifest/endpoint tidak diubah | ✅ ya |
| `best_model_config.json` tidak diubah | ✅ ya |

---

## Verdict

**✅ PASS — Base models, weights, dan DLinear exclusion pada config PV valid. Base models: Ridge, RandomForestRegressor, XGBRegressor. Weight total ≈ 1.0. DLinear tidak masuk ensemble. Aman lanjut ke 5D-5D-4.**

---

*Laporan 5D-5D-3 — validasi base models, weights, dan DLinear exclusion config PV.*