# Laporan 5D-5C-2C: Cek Base Models dan DLinear Exclusion

**File:** `supply_forecasting/artifacts/ensemble_metrics.json`
**Waktu:** 2026-05-15 12:49 WIB
**Metode:** EnsembleWeightedAverage (production)

---

## Hasil Pengecekan Base Models

| Check | Result | Catatan |
|---|---|---|
| base_models exists | ✅ Ya | Array dengan 3 entries |
| Ridge included | ✅ Ya | index[0]: `Ridge` |
| RandomForestRegressor included | ✅ Ya | index[1]: `RandomForestRegressor` |
| XGBRegressor included | ✅ Ya | index[2]: `XGBRegressor` |
| DLinear in base_models | ✅ Tidak | DLinear tidak ditemukan |
| Unexpected model found | ✅ Tidak | Hanya 3 model expected |

**Isi `base_models`:** `["Ridge", "RandomForestRegressor", "XGBRegressor"]`

**Field `dlinear_included`:** Tidak ada di JSON — tidak perlu dicek lebih lanjut.

---

## Checklist

| Item | Status |
|---|---|
| Base models tersedia | ✅ Ya — array 3 model |
| Base models benar (Ridge, RF, XGB) | ✅ Ya — tepat 3 expected |
| DLinear excluded | ✅ Ya — tidak ada di `base_models` |
| Tidak ada model tak terduga | ✅ Ya — hanya 3 model |
| Tidak ada file diubah | ✅ Ya — read-only |
| Leaderboard/manifest/endpoint tidak diubah | ✅ Ya |

---

## Verdict

**PASS** ✅ — `base_models` berisi Ridge, RandomForestRegressor, XGBRegressor tanpa DLinear. Aman lanjut ke **5D-5C-2D**.