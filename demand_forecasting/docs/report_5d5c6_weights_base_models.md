# Tahap 5D-5C-5C: Cek Object Weights dan Base Models

**Tahap:** 5D-5C-5C  
**Deskripsi:** Mengecek object `weights` dan memastikan base models sesuai dengan EnsembleWeightedAverage v1.

---

## Sumber Data

**File:** `supply_forecasting/artifacts/ensemble_metrics.json`

**Object `weights`:**
```json
{
  "pv": {
    "Ridge": 0.9901806143294534,
    "RandomForestRegressor": 0.0029902659033966793,
    "XGBRegressor": 0.0068291197671498955
  },
  "wt": {
    "Ridge": 0.2924377620846869,
    "RandomForestRegressor": 0.19712158167935284,
    "XGBRegressor": 0.5104406562359601
  }
}
```

**Object `base_models`:**
```json
["Ridge", "RandomForestRegressor", "XGBRegressor"]
```

---

## Status Object Weights

| Item | Status |
|---|---|
| Object `weights` tersedia | ✅ ya |
| PV weights tersedia | ✅ ya |
| WT weights tersedia | ✅ ya |

---

## Output Table — Base Models per Target

| Target | Base Models in Weights | DLinear Included | Unexpected Model |
|---|---|---|---|
| PV | Ridge, RandomForestRegressor, XGBRegressor | ❌ tidak | ❌ tidak ada |
| WT | Ridge, RandomForestRegressor, XGBRegressor | ❌ tidak | ❌ tidak ada |

---

## Detail Pengecekan

### Expected Base Models
- Ridge ✅
- RandomForestRegressor ✅
- XGBRegressor ✅

### Models yang Harus Excluded
- DLinear: ❌ tidak muncul ✅

### Pengecekan per Target

**PV weights — 3 models:**
| Model | Ada di weights? | Diharapkan? |
|---|---|---|
| Ridge | ✅ ya | ✅ diharapkan |
| RandomForestRegressor | ✅ ya | ✅ diharapkan |
| XGBRegressor | ✅ ya | ✅ diharapkan |
| DLinear | ❌ tidak | ✅ excluded |

**WT weights — 3 models:**
| Model | Ada di weights? | Diharapkan? |
|---|---|---|
| Ridge | ✅ ya | ✅ diharapkan |
| RandomForestRegressor | ✅ ya | ✅ diharapkan |
| XGBRegressor | ✅ ya | ✅ diharapkan |
| DLinear | ❌ tidak | ✅ excluded |

---

## Checklist

| Item | Hasil |
|---|---|
| Object `weights` tersedia | ✅ ya |
| PV weights tersedia | ✅ ya |
| WT weights tersedia | ✅ ya |
| Base models PV benar | ✅ ya (Ridge, RandomForestRegressor, XGBRegressor) |
| Base models WT benar | ✅ ya (Ridge, RandomForestRegressor, XGBRegressor) |
| DLinear excluded dari weights | ✅ ya |
| Tidak ada model tak terduga | ✅ ya |
| Tidak ada file diubah | ✅ ya |
| Leaderboard/manifest/endpoint tidak diubah | ✅ ya |
| `best_model_config.json` tidak diubah | ✅ ya |

---

## Verdict

**✅ PASS — Object `weights` tersedia untuk PV dan WT. Base models sesuai (Ridge, RandomForestRegressor, XGBRegressor). DLinear tidak muncul di weights. Tidak ada model tak terduga. Aman lanjut ke 5D-5C-5D untuk validasi total bobot weights.**