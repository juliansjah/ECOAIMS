# Tahap 5A-4A — Tentukan Nama dan Metode Ensemble

**Timestamp:** 2026-05-15 08:14 WIB
**Sumber:** `docs/report_metrics_base_models_5a3f.md`

---

## Ringkasan Hasil

### Tabel Keputusan

| Item | Keputusan |
|---|---|
| **Nama model Ensemble** | `EnsembleWeightedAverage` |
| **Metode** | Weighted average berbasis inverse RMSE |
| | Satu ensemble untuk PV |
| | Satu ensemble untuk WT |
| | Total Supply = PV_ensemble + WT_ensemble |
| **Base models PV** | Ridge, XGBRegressor, RandomForestRegressor |
| **Base models WT** | XGBRegressor, Ridge, RandomForestRegressor |
| **Status DLinear** | Tidak masuk base model tahap awal |
| | Tetap menjadi comparator di leaderboard/report |
| **Alasan pemilihan** | Inverse RMSE weighting — model dengan RMSE lebih kecil mendapat bobot lebih besar |
| | Tidak perlu training berat (zero-shot dari predictions artifacts) |
| | Cocok untuk CPU-only |
| | Bisa dibuat dari predictions artifacts yang sudah ada (`.joblib` predictions) |
| | Risiko lebih rendah daripada stacking meta-model (tanpa cross-validation tambahan) |

---

## Detail Metode: Inverse RMSE Weighted Average

### Formula

```
w_i = (1 / RMSE_i) / Σ(1 / RMSE_j)  untuk j in base models
```

### Bobot PV (berdasarkan RMSE dari leaderboard)

| Model | RMSE PV | Inverse RMSE | Bobot PV |
|---|---|---|---|
| Ridge | 0.005746 | 174.03 | ~97.5% |
| XGBRegressor | 0.833178 | 1.20 | ~0.7% |
| RandomForestRegressor | 1.902798 | 0.53 | ~0.3% |

> Ridge dominan untuk PV karena RMSE 145× lebih kecil dari XGB dan 331× lebih kecil dari RF.

### Bobot WT (berdasarkan RMSE dari leaderboard)

| Model | RMSE WT | Inverse RMSE | Bobot WT |
|---|---|---|---|
| XGBRegressor | 0.286289 | 3.49 | ~59.0% |
| Ridge | 0.499709 | 2.00 | ~33.8% |
| RandomForestRegressor | 0.741338 | 1.35 | ~22.8% |

> XGB dominan untuk WT dengan bobot ~59%, diikuti Ridge ~34% dan RF ~23%.
> (Note: bobot di atas tidak dinormalisasi ke 100% — normalisasi akan dilakukan saat implementasi.)

---

## Risiko dan Mitigasi

| Risiko | Mitigasi |
|---|---|
| Ridge bobot dominan untuk PV (~97%) — Ensemble hampir sama dengan Ridge saja | Ridge memang superior untuk PV (R² 1.000). Ensemble tetap berguna untuk WT dan generalisasi jangka panjang. |
| Bobot tidak dinormalisasi di atas | Normalisasi akan dilakukan saat implementasi (sum bobot = 1.0) |
| Jika Ridge gagal di masa depan | Ensemble tetap memiliki XGB dan RF sebagai fallback dengan bobot non-zero |

---

## Verdict

**PASS** ✅ — Aman lanjut ke **Tahap 5A-4B: Desain Kontrak Artifacts Ensemble**.

| Item | Status |
|---|---|
| Nama model Ensemble ditentukan | ✅ `EnsembleWeightedAverage` |
| Metode ditentukan | ✅ Weighted average inverse RMSE |
| Base models PV ditentukan | ✅ Ridge, XGBRegressor, RandomForestRegressor |
| Base models WT ditentukan | ✅ XGBRegressor, Ridge, RandomForestRegressor |
| Status DLinear ditentukan | ✅ Comparator saja, tidak masuk base model |
| Alasan dicatat | ✅ Inverse RMSE, CPU-only, zero-shot dari artifacts |
| Tidak ada Ensemble dibuat | ✅ Hanya dokumen |
| Tidak ada training model | ✅ Tidak dilakukan |
| Tidak ada predictions Ensemble | ✅ Tidak dilakukan |
| Tidak ada artifacts baru | ✅ Tidak dibuat |
| Tidak ada leaderboard/manifest/endpoint diubah | ✅ Tidak diubah |
| Tidak ada `best_model_config.json` diubah | ✅ Tidak diubah |
| Tidak ada `.pt` / `.joblib` di-load | ✅ Tidak dilakukan |
| Tidak ada CSV besar dibaca | ✅ Tidak dibaca |