# Advanced Architecture Report — ECOAIMS Tahap 7D

| Metadata | Detail |
|---|---|
| **Generated** | 2026-05-30T17:01:18.556872 |
| **Model** | `tft`, `hybrid_cnn_lstm` |
| **ASHRAE Compliant** | 1/2 |
| **Referensi TFT** | Lim et al. (2021), Int. J. Forecasting, 37(4), 1748–1764 |

---

## TFT — Komponen Arsitektur yang Diimplementasikan

| Komponen | Referensi Paper | Status |
|---|---|---|
| Gated Linear Unit (GLU) | Eq. 2 | ✅ Implemented |
| Gated Residual Network (GRN) | Eq. 3–6 | ✅ Implemented |
| Variable Selection Network (VSN) | Eq. 7–9 | ✅ Implemented |
| LSTM Encoder | Section 4.2 | ✅ Implemented |
| Interpretable Multi-Head Attention | Eq. 14–17 | ✅ Implemented |
| Quantile Output (P10/P50/P90) | Section 4.4 | ✅ Implemented |

---

## Leaderboard Gabungan (7B + 7C + 7D)

| Rank | Model | Tahap | RMSE | R² | CV-RMSE% | NMBE% | ASHRAE |
|---|---|---|---|---|---|---|---|
| 1 | `tft` | 7D | 20.3153 | 0.999312 | 2.732 | 0.62 | ✅ |
| 2 | `xgboost` | 7B | 51.6362 | 0.995553 | 6.954 | 2.225 | ✅ |
| 3 | `random_forest` | 7B | 53.2007 | 0.995279 | 7.165 | 1.29 | ✅ |
| 4 | `lightgbm` | 7B | 54.0865 | 0.995121 | 7.284 | 2.492 | ✅ |
| 5 | `gru` | 7C | 62.9978 | 0.993387 | 8.473 | 1.937 | ✅ |
| 6 | `cnn1d` | 7C | 82.2894 | 0.988717 | 11.068 | 4.234 | ✅ |
| 7 | `lstm` | 7C | 123.0151 | 0.974785 | 16.546 | 4.566 | ✅ |
| 8 | `ridge` | 7B | 171.6922 | 0.950833 | 23.123 | 0.556 | ✅ |
| 9 | `seasonal_naive` | 7B | 307.407 | 0.842383 | 41.401 | 0.118 | ⚠️ |
| 10 | `hybrid_cnn_lstm` | 7D | 334.2193 | 0.813873 | 44.954 | -14.61 | ⚠️ |

---

## Gate Condition: 7D → 7E (Ensemble)

**🟢 PASS**

---

## Referensi

- Lim, B., Arık, S.Ö., Loeff, N. & Pfister, T. (2021). Temporal Fusion Transformers for Interpretable Multi-horizon Time Series Forecasting. *International Journal of Forecasting*, 37(4), 1748–1764. https://doi.org/10.1016/j.ijforecast.2021.03.012

---

*Laporan dihasilkan otomatis oleh `scripts/train/train_advanced_7d.py`*  
*ECOAIMS — Demand Energy Forecasting Tahap 7D*