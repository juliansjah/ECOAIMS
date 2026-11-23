# Baseline Demand Model Report — ECOAIMS Tahap 7B

| Metadata | Detail |
|---|---|
| **Generated** | 2026-05-30T10:20:16.802736 |
| **Split Evaluasi** | Test: 2022–2024 (hold-out) |
| **Target** | `kWh_per_jam` (kWh/jam) |
| **Gate 7B → 7C** | 🟢 **PASS** |
| **Model ASHRAE Compliant** | 4/5 |

---

## Leaderboard

| Rank | Model | RMSE | R² | CV-RMSE (%) | NMBE (%) | ASHRAE |
|---|---|---|---|---|---|---|
| 1 | `xgboost` | 51.6362 | 0.995553 | 6.954 | 2.225 | ✅ |
| 2 | `random_forest` | 53.2007 | 0.995279 | 7.165 | 1.29 | ✅ |
| 3 | `lightgbm` | 54.0865 | 0.995121 | 7.284 | 2.492 | ✅ |
| 4 | `ridge` | 171.6922 | 0.950833 | 23.123 | 0.556 | ✅ |
| 5 | `seasonal_naive` | 307.407 | 0.842383 | 41.401 | 0.118 | ⚠️ |

---

## ASHRAE Guideline 14 Thresholds

| Metrik | Threshold | Referensi |
|---|---|---|
| CV(RMSE) | ≤ 30.0% | ASHRAE G14 §4.1.2 |
| \|NMBE\| | ≤ 10.0% | ASHRAE G14 §4.1.2 |
| PLE | ≤ 20.0% | IPMVP Option C |
| R² | ≥ 0.8 | Target internal |

---

## Gate Condition: 7B → 7C

**🟢 **PASS**** — Minimal satu model baseline ASHRAE compliant. Lanjut ke Tahap 7C (Deep Learning).

```bash
# Jika PASS:
git tag demand-7b-baseline-complete
python scripts/train/train_sequential_7c.py
```

---

*Laporan dihasilkan otomatis oleh `scripts/train/train_baselines_7b.py`*  
*ECOAIMS — Demand Energy Forecasting Tahap 7B*