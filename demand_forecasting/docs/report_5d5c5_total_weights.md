, # Tahap 5D-5C-5D: Cek Total Bobot PV/WT dan DLinear Exclusion

**Tahap:** 5D-5C-5D  
**Deskripsi:** Menghitung total bobot PV dan WT serta memastikan DLinear benar-benar tidak masuk weights.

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

---

## Detail Bobot per Target

### PV Weights

| Target | Base Model | Weight |
|---|---|---:|
| PV | Ridge | 0.9901806143294534 |
| PV | RandomForestRegressor | 0.0029902659033966793 |
| PV | XGBRegressor | 0.0068291197671498955 |
| **PV** | **Total** | **1.0000000000000000** |

### WT Weights

| Target | Base Model | Weight |
|---|---|---:|
| WT | Ridge | 0.2924377620846869 |
| WT | RandomForestRegressor | 0.19712158167935284 |
| WT | XGBRegressor | 0.5104406562359601 |
| **WT** | **Total** | **1.0000000000000000** |

---

## Perhitungan

### PV Total = 0.9901806143294534 + 0.0029902659033966793 + 0.0068291197671498955 = 1.0000000000000000

### WT Total = 0.2924377620846869 + 0.19712158167935284 + 0.5104406562359601 = 1.0000000000000000

---

## Summary

| Item | Hasil |
|---|---|
| PV weights total | 1.0000000000000000 |
| WT weights total | 1.0000000000000000 |
| PV weights total ≈ 1.0 | ✅ ya |
| WT weights total ≈ 1.0 | ✅ ya |
| DLinear in PV weights | ❌ tidak ada |
| DLinear in WT weights | ❌ tidak ada |

---

## Checklist

| Item | Hasil |
|---|---|
| PV weights total ≈ 1.0 | ✅ ya |
| WT weights total ≈ 1.0 | ✅ ya |
| DLinear excluded dari PV weights | ✅ ya |
| DLinear excluded dari WT weights | ✅ ya |
| Tidak ada file diubah | ✅ ya |
| Leaderboard/manifest/endpoint tidak diubah | ✅ ya |
| `best_model_config.json` tidak diubah | ✅ ya |

---


## Verdict

**✅ PASS — Total bobot PV = 1.0 dan total bobot WT = 1.0 (keduanya tepat 1.0). DLinear tidak ada di PV maupun WT weights. Aman lanjut ke 5D-5C-5E.**

---

---

# Tahap 5D-5C-5E: Ringkasan Total Metrics dan Weights

**Tahap:** 5D-5C-5E  
**Deskripsi:** Ringkasan final bahwa metrics total dan weights pada `ensemble_metrics.json` valid.

---

## Sumber Data

**File:** `supply_forecasting/artifacts/ensemble_metrics.json`

---

## Total Metrics — Ringkasan

| Total Metric | Value | Status | Catatan |
|---|---:|---|---|
| rmse | 0.294678 | ✅ lulus | non-negatif, finite |
| bias | 0.035041 | ✅ lulus | finite |
| mae | N/A | ⚠️ tidak ada | optional, non-blocker |
| r2 | 0.999916 | ✅ lulus | finite (bonus) |
| smape | 0.087681 | ✅ lulus | non-negatif, finite (bonus) |

---

## Weights — Ringkasan

| Target | Weight Total | Base Models | DLinear Included | Status |
|---|---:|---|---|---|
| PV | 1.0000000000000000 | Ridge, RandomForestRegressor, XGBRegressor | ❌ tidak | ✅ valid |
| WT | 1.0000000000000000 | Ridge, RandomForestRegressor, XGBRegressor | ❌ tidak | ✅ valid |

---

## Checklist Final

| Item | Hasil |
|---|---|
| Object total tersedia | ✅ ya |
| Total metrics finite (tidak ada NaN/Inf) | ✅ ya |
| Object weights tersedia | ✅ ya |
| PV weights valid (total ≈ 1.0, base models benar) | ✅ ya |
| WT weights valid (total ≈ 1.0, base models benar) | ✅ ya |
| Base models benar (Ridge, RandomForestRegressor, XGBRegressor) | ✅ ya |
| DLinear excluded | ✅ ya |
| Tidak ada NaN/Inf pada total metrics | ✅ ya |
| Tidak ada file diubah | ✅ ya |
| Leaderboard/manifest/endpoint tidak diubah | ✅ ya |
| `best_model_config.json` tidak diubah | ✅ ya |

---

## Verdict Final

**✅ PASS — Total metrics dan weights valid. Object `total` tersedia dengan 4 metrics (rmse, r2, smape, bias) semuanya finite dan non-negatif. MAE tidak tersedia (opsional, non-blocker). Weights PV dan WT masing-masing ≈ 1.0 dengan base models yang benar (Ridge, RandomForestRegressor, XGBRegressor). DLinear tidak ada di weights. Aman lanjut ke 5D-5C-6.**

---

*Laporan 5D-5C-5 (A s.d. E) — validasi total metrics dan weights ensemble production.*
