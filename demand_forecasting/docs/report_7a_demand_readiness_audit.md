# Data Readiness Audit Report — ECOAIMS Tahap 7A

| Metadata | Detail |
|---|---|
| **Generated** | 2026-05-28T14:18:54.744556 |
| **Dataset** | D_2006_2024.csv |
| **Gate Status** | 🟢 **PASS** |
| **Tahap** | 7A → 7B |

---

## 1. Ringkasan Dataset

- **File sumber:** `D_2006_2024.csv`
- **Periode data:** 2006-01-01 00:00:00 hingga 2024-12-31 23:00:00
- **Total records:** 166,560 baris (hourly)
- **Gap timestamp:** 0 (0.0%) → Status: `PASS`
- **Duplikat timestamp:** 0

---

## 2. Statistik Deskriptif

| Variabel | Mean | Std | Min | Max | Skewness |
|---|---|---|---|---|---|
| `kWh_per_jam` | 900.7924 | 947.5079 | 129.2619 | 4127.8217 | 1.1988 |
| `suhu_jam` | 29.2363 | 2.423 | 20.0467 | 39.7563 | 0.0075 |
| `fraksi_beban_normalisasi` | 0.0417 | 0.0301 | 0.008 | 0.097 | 0.5224 |

---

## 3. Analisis Missing Values

| Variabel | Missing (N) | Missing (%) | Pola | Status |
|---|---|---|---|---|
| `kWh_per_jam` | 0 | 0.0% | N/A (no missing) | `PASS` |
| `suhu_jam` | 0 | 0.0% | N/A (no missing) | `PASS` |
| `fraksi_beban_normalisasi` | 0 | 0.0% | N/A (no missing) | `PASS` |

---

## 4. Uji Stasionaritas

| Uji | Statistik | p-value | Stasioner? |
|---|---|---|---|
| ADF  | -4.5686 | 0.000148 | Ya ✅ |
| KPSS | 9.2147 | 0.01 | Tidak ⚠️ |

**Verdict:** `AMBIGUOUS_further_analysis_needed`

---

## 5. Chronological Split

| Subset | Start | End | Baris |
|---|---|---|---|
| Train | 2006-01-01 | 2018-12-31 | 113,929 |
| Val   | 2019-01-01   | 2021-12-31   | 26,281 |
| Test  | 2022-01-01  | 2024-12-31  | 26,281 |

---

## 6. Gate Condition: 7A → 7B

**Status: 🟢 **PASS****

Semua kriteria gate terpenuhi. Pipeline Tahap 7B dapat diinisiasi.

```bash
git tag demand-7a-audit-passed
```

---

*Laporan ini dihasilkan secara otomatis oleh `scripts/audit/run_audit_7a.py`*  
*ECOAIMS — Demand Energy Forecasting Tahap 7A*