# Report 5D-5C-4B — Cek WT Metrics (RMSE, R2, sMAPE, Bias, MAE)

**Tahap:** 5D-5C-4B  
**Sub-tahap:**  
- 5D-5C-4B-1 (RMSE/R2) ✅ PASS  
- 5D-5C-4B-2 (sMAPE/Bias) ✅ PASS  
- 5D-5C-4B-3 (MAE opsional + Basic Check) ✅ PASS  
- 5D-5C-4B-4 (Ringkasan Finite Check) ✅ PASS  

**Deskripsi:** Validasi numerik, finite, dan basic check seluruh WT metrics dari `supply_forecasting/artifacts/ensemble_metrics.json`. Ringkasan final finite check.

---

## Sumber Data

**File:** `supply_forecasting/artifacts/ensemble_metrics.json`

**Object `wt`:**
```json
{
  "rmse": 0.294967,
  "r2": 0.997467,
  "smape": 162.268768,
  "bias": 2.978821
}
```

**Catatan:** Key `mae` tidak tersedia di object `wt`.

---

# Sub-tahap 5D-5C-4B-1: RMSE & R2

| WT Metric | Value | Numeric | Finite | Basic Check |
|---|---:|---|---|---|
| rmse | 0.294967 | ✅ ya | ✅ ya | ✅ rmse ≥ 0 |
| r2 | 0.997467 | ✅ ya | ✅ ya | ✅ finite |

# Sub-tahap 5D-5C-4B-2: sMAPE & Bias

| WT Metric | Value | Numeric | Finite | Basic Check |
|---|---:|---|---|---|
| smape | 162.268768 | ✅ ya | ✅ ya | ✅ smape ≥ 0 |
| bias | 2.978821 | ✅ ya | ✅ ya | ✅ finite |

# Sub-tahap 5D-5C-4B-3: MAE & Basic Check

| WT Metric | Value | Numeric | Finite | Basic Check | Required |
|---|---:|---|---|---|---|
| mae | N/A | N/A | N/A | N/A — tidak ada | optional |

# Sub-tahap 5D-5C-4B-4: Ringkasan Finite Check WT Metrics

## Output Table Ringkasan

| WT Metric | Value | Status | Catatan |
|---|---:|---|---|
| rmse | 0.294967 | ✅ PASS | numeric, finite, non-negatif |
| r2 | 0.997467 | ✅ PASS | numeric, finite |
| smape | 162.268768 | ✅ PASS | numeric, finite, non-negatif; caveat detail di 5D-5C-4C |
| bias | 2.978821 | ✅ PASS | numeric, finite |
| mae | N/A | ⚠️ optional | tidak tersedia, non-blocker |

## Ringkasan Status per Metric

### rmse = 0.294967
| Check | Status |
|---|---|
| Tersedia | ✅ ya |
| Numeric | ✅ ya (float) |
| Finite | ✅ ya |
| NaN/Inf/-Inf | ❌ bukan |
| Tidak negatif | ✅ ya (0.294967 ≥ 0) |

### r2 = 0.997467
| Check | Status |
|---|---|
| Tersedia | ✅ ya |
| Numeric | ✅ ya (float) |
| Finite | ✅ ya |
| NaN/Inf/-Inf | ❌ bukan |

### smape = 162.268768
| Check | Status |
|---|---|
| Tersedia | ✅ ya |
| Numeric | ✅ ya (float) |
| Finite | ✅ ya |
| NaN/Inf/-Inf | ❌ bukan |
| Tidak negatif | ✅ ya (162.268768 ≥ 0) |
| Caveat interpretasi | ⏭️ di 5D-5C-4C |

### bias = 2.978821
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

---

## Checklist Final (5D-5C-4B-4)

| Item | Hasil |
|---|---|
| WT RMSE finite | ✅ ya |
| WT R2 finite | ✅ ya |
| WT sMAPE finite | ✅ ya |
| WT Bias finite | ✅ ya |
| Tidak ada NaN/Inf pada metrics utama WT | ✅ ya |
| Basic check WT lulus | ✅ ya |
| MAE absence non-blocker | ✅ ya |
| Tidak ada file diubah | ✅ ya |
| Leaderboard/manifest/endpoint tidak diubah | ✅ ya |
| `best_model_config.json` tidak diubah | ✅ ya |

---

## Verdict Final (5D-5C-4B-4)

**✅ PASS — Seluruh WT metrics utama (rmse, r2, smape, bias) valid, numeric, finite, tidak mengandung NaN/Inf. RMSE dan sMAPE non-negatif. MAE tidak tersedia (opsional, non-blocker). Basic check WT lulus. Caveat sMAPE tinggi ditunda ke 5D-5C-4C. Aman lanjut ke 5D-5C-4C untuk pencatatan caveat.**


# Tahap 5D-5C-4C: Catat Caveat WT sMAPE Ensemble Production

## Ringkasan Metrics WT

| Metric | Value |
|---|---|
| WT sMAPE | 162.268768 |
| WT RMSE | 0.294967 |
| WT R2 | 0.997467 |
| WT Bias | 2.978821 |
| WT MAE | tidak tersedia (opsional, non-blocker) |

## Output Table (5D-5C-4C)

| Item | Hasil |
|---|---|
| WT sMAPE | 162.268768 |
| WT sMAPE finite | ✅ ya |
| WT RMSE | 0.294967 |
| WT R2 | 0.997467 |
| WT Bias | 2.978821 |
| MAE available | ❌ tidak tersedia (opsional) |
| Zero-inflated caveat needed | ✅ ya |
| Production blocker | ❌ tidak |
| Documentation caveat | ✅ ya |

## Catatan Interpretasi sMAPE WT

WT sMAPE mencapai 162.27% karena sifat target (actual) yang zero-inflated — sering bernilai 0 atau mendekati 0. Dalam kondisi tersebut, denominator pada formula sMAPE menjadi sangat kecil, menyebabkan persentase error melonjak drastis secara matematis meskipun absolute error (RMSE = 0.295) tetap rendah. Oleh karena itu, sMAPE tinggi pada WT bukan merupakan indikator kegagalan model dan bukan production blocker. Untuk menilai kualitas model WT, metrics yang lebih relevan adalah RMSE, R2 (0.997 — sangat baik), dan Bias (2.979). MAE belum tersedia saat ini dan dicatat sebagai optional missing metric, bukan blocker. Caveat ini akan dibawa ke laporan final 5D-5C-4D dan 5D-5F.

## Checklist (5D-5C-4C)

| Item | Hasil |
|---|---|
| WT sMAPE tersedia | ✅ ya |
| WT sMAPE finite | ✅ ya |
| Caveat zero-inflated dicatat | ✅ ya |
| WT sMAPE bukan satu-satunya dasar keputusan | ✅ ya |
| Production blocker = tidak | ✅ ya |
| Caveat dibawa ke laporan final | ✅ ya |
| Tidak ada file diubah | ✅ ya |
| Leaderboard/manifest/endpoint tidak diubah | ✅ ya |
| `best_model_config.json` tidak diubah | ✅ ya |

## Verdict (5D-5C-4C)

**✅ PASS — Caveat WT sMAPE tercatat. sMAPE tinggi (162.27%) disebabkan sifat zero-inflated target WT, bukan indikator kegagalan model. RMSE (0.295) dan R2 (0.997) menunjukkan performa baik. Bukan production blocker. Caveat akan dibawa ke laporan final 5D-5C-4D dan 5D-5F. Aman lanjut ke 5D-5C-4D.**


# Tahap 5D-5C-4D: Ringkasan Metrics WT Ensemble Production

## Status Object WT

| Item | Status |
|---|---|
| Object `wt` tersedia | ✅ ya |
| Keys metrics utama tersedia | ✅ ya (rmse, r2, smape, bias) |
| Nilai metrics utama numeric | ✅ ya |
| Nilai metrics utama finite | ✅ ya |
| Tidak ada NaN/Inf | ✅ ya (tidak ada) |
| Basic check lulus | ✅ ya |

## Output Table Ringkasan Final (5D-5C-4D)

| WT Metric | Value | Status | Catatan |
|---|---:|---|---|
| rmse | 0.294967 | ✅ PASS | numeric, finite, non-negatif |
| r2 | 0.997467 | ✅ PASS | numeric, finite |
| smape | 162.268768 | ⚠️ caveat | zero-inflated caveat — detail di 5D-5C-4C |
| bias | 2.978821 | ✅ PASS | numeric, finite |
| mae | N/A | ⚠️ optional | tidak tersedia, non-blocker |

## Ringkasan Caveat WT sMAPE

WT sMAPE tinggi (162.27%) bukan production blocker. Hal ini disebabkan target WT bersifat zero-inflated — sering bernilai 0 atau mendekati 0 — yang membuat denominator pada formula sMAPE sangat kecil, sehingga persentase error membesar secara matematis meskipun absolute error rendah (RMSE = 0.295). Untuk menilai kualitas model WT, keputusan lebih tepat didasarkan pada RMSE, R2 (0.997 — sangat baik), Bias (2.979), serta MAE jika tersedia di masa depan. Caveat ini akan dibawa ke laporan final 5D-5F.

## Ringkasan Metrics WT (per Sub-tahap)

| Sub-tahap | Fokus | Status |
|---|---|---|
| 5D-5C-4B-1 | RMSE & R2 | ✅ PASS |
| 5D-5C-4B-2 | sMAPE & Bias | ✅ PASS |
| 5D-5C-4B-3 | MAE (opsional) | ✅ PASS (non-blocker) |
| 5D-5C-4B-4 | Finite check | ✅ PASS |
| 5D-5C-4C | Caveat sMAPE | ✅ PASS |
| **5D-5C-4D** | **Ringkasan final** | **✅ PASS** |

## Checklist (5D-5C-4D)

| Item | Hasil |
|---|---|
| Object WT tersedia | ✅ ya |
| WT metrics utama tersedia | ✅ ya |
| WT metrics finite | ✅ ya |
| Tidak ada NaN/Inf | ✅ ya |
| Basic check WT lulus | ✅ ya |
| MAE absence non-blocker | ✅ ya |
| WT sMAPE caveat tercatat | ✅ ya |
| WT sMAPE bukan production blocker | ✅ ya |
| Tidak ada file diubah | ✅ ya |
| Leaderboard/manifest/endpoint tidak diubah | ✅ ya |
| `best_model_config.json` tidak diubah | ✅ ya |

## Verdict (5D-5C-4D)

**✅ PASS — Metrics WT EnsembleWeightedAverage production valid. RMSE (0.295) dan R2 (0.997) menunjukkan performa sangat baik. sMAPE tinggi (162.27%) dengan caveat zero-inflated tercatat dan bukan production blocker. Bias (2.979) finite. MAE tidak tersedia (opsional, non-blocker). Aman lanjut ke 5D-5C-5.**

---

*Laporan 5D-5C-4B/4C/4D — validasi numerik, finite, caveat interpretasi, dan ringkasan final WT metrics.*
