# Tahap 5D-5C-5A: Cek Object Total dan Keys Metrics Total

**Tahap:** 5D-5C-5A  
**Deskripsi:** Mengecek object `total` dan keys metrics total dari `supply_forecasting/artifacts/ensemble_metrics.json`.

---

## Sumber Data

**File:** `supply_forecasting/artifacts/ensemble_metrics.json`

**Object `total`:**
```json
{
  "rmse": 0.294678,
  "r2": 0.999916,
  "smape": 0.087681,
  "bias": 0.035041
}
```

---

## Status Object Total

| Item | Status |
|---|---|
| File JSON valid | ✅ ya |
| Object `total` tersedia | ✅ ya |
| Keys lain dalam object `total` | tidak ada (hanya metrics) |

---

## Output Table — Keys Metrics Total

| Total Metric Key | Exists |
|---|---|
| rmse | ✅ ya |
| bias | ✅ ya |
| mae | ❌ tidak ada (opsional) |
| r2 | ✅ ya |
| smape | ✅ ya |

---

## Ringkasan Keys yang Tersedia

**Keys tersedia (4):** `rmse`, `r2`, `smape`, `bias`  
**Keys tidak tersedia (1):** `mae` (opsional, non-blocker)

---

## Checklist

| Item | Hasil |
|---|---|
| Metrics JSON valid | ✅ ya |
| Object `total` tersedia | ✅ ya |
| Total RMSE key tersedia | ✅ ya |
| Total Bias key tersedia | ✅ ya |
| Total MAE key tersedia jika ada | ❌ tidak ada (opsional) |
| Total R2 key tersedia jika ada | ✅ ya |
| Total sMAPE key tersedia jika ada | ✅ ya |
| Tidak ada file diubah | ✅ ya |
| Leaderboard/manifest/endpoint tidak diubah | ✅ ya |
| `best_model_config.json` tidak diubah | ✅ ya |

---


---

# Tahap 5D-5C-5B: Cek Nilai Metrics Total Finite

**Deskripsi:** Validasi numeric, finite, dan basic check seluruh total metrics dari `ensemble_metrics.json`.

## Sumber Data

**Object `total`:**
```json
{
  "rmse": 0.294678,
  "r2": 0.999916,
  "smape": 0.087681,
  "bias": 0.035041
}
```

## Detail Finite Check per Metric

### rmse = 0.294678
| Check | Status |
|---|---|
| Tersedia | ✅ ya |
| Numeric | ✅ ya (float) |
| Finite | ✅ ya |
| NaN/Inf/-Inf | ❌ bukan |
| Tidak negatif | ✅ ya (0.294678 ≥ 0) |

### r2 = 0.999916
| Check | Status |
|---|---|
| Tersedia | ✅ ya |
| Numeric | ✅ ya (float) |
| Finite | ✅ ya |
| NaN/Inf/-Inf | ❌ bukan |

### smape = 0.087681
| Check | Status |
|---|---|
| Tersedia | ✅ ya |
| Numeric | ✅ ya (float) |
| Finite | ✅ ya |
| NaN/Inf/-Inf | ❌ bukan |
| Tidak negatif | ✅ ya (0.087681 ≥ 0) |

### bias = 0.035041
| Check | Status |
|---|---|
| Tersedia | ✅ ya |
| Numeric | ✅ ya (float) |
| Finite | ✅ ya |
| NaN/Inf/-Inf | ❌ bukan |

### mae
| Check | Status |
|---|---|
| Tersedia | ❌ tidak ada |
| Status | ⚠️ optional, non-blocker |

## Output Table Ringkasan

| Total Metric | Value | Numeric | Finite | Basic Check | Required |
|---|---:|---|---|---|---|
| rmse | 0.294678 | ✅ ya | ✅ ya | ✅ rmse ≥ 0 | yes |
| bias | 0.035041 | ✅ ya | ✅ ya | ✅ finite | yes |
| mae | N/A | N/A | N/A | N/A — tidak ada | optional |
| r2 | 0.999916 | ✅ ya | ✅ ya | ✅ finite | optional |
| smape | 0.087681 | ✅ ya | ✅ ya | ✅ smape ≥ 0 | optional |

## Checklist

| Item | Hasil |
|---|---|
| Total RMSE tersedia dan finite | ✅ ya |
| Total RMSE tidak negatif | ✅ ya |
| Total Bias tersedia dan finite | ✅ ya |
| Total MAE tersedia dan finite jika ada | ❌ tidak ada (opsional) |
| Total R2 finite jika ada | ✅ ya |
| Total sMAPE finite dan tidak negatif jika ada | ✅ ya |
| Tidak ada NaN/Inf pada total metrics | ✅ ya |
| Basic check total lulus | ✅ ya |
| Tidak ada file diubah | ✅ ya |
| Leaderboard/manifest/endpoint tidak diubah | ✅ ya |
| `best_model_config.json` tidak diubah | ✅ ya |

## Verdict

**✅ PASS — Seluruh total metrics (rmse, r2, smape, bias) valid, numeric, finite, tidak mengandung NaN/Inf. RMSE dan sMAPE non-negatif. MAE tidak tersedia (opsional, non-blocker). Basic check total lulus. Aman lanjut ke 5D-5C-5C.**

---

*Laporan 5D-5C-5A/5B — validasi object total, keys metrics total, dan numeric/finite check total metrics.*
