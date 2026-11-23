# Laporan Keputusan Row Count Ensemble Candidate — Tahap 5C-3E

**Tanggal:** 2026-05-15 09:52 WIB  
**Audit Ref:** 5C-3B (row/date audit), 5C-3D-5 (DLinear status), 5A-2E (alignment), 5A-2F (readiness)  
**Metode:** EnsembleWeightedAverage v1  
**Status:** Keputusan final row count untuk production candidate

---

## 1. Latar Belakang

EnsembleWeightedAverage v1 memiliki **1.096 rows** predictions, sementara DLinear (comparator independen) memiliki **1.066 rows**. Perbedaan 30 rows ini terjadi karena DLinear menggunakan `window_size=30` sehingga tidak menghasilkan prediksi untuk 30 hari pertama (2022-01-01 s.d. 2022-01-30).

Pertanyaan yang perlu diputuskan: **Apakah 1.096 rows valid untuk EnsembleWeightedAverage v1?**

---

## 2. Komposisi Base Models EnsembleWeightedAverage v1

| Aspek | Detail |
|---|---|
| **Method** | inverse_rmse_weighted_average |
| **Base models** | Ridge, RandomForestRegressor, XGBRegressor |
| **DLinear included as base** | ❌ **Tidak** |
| **DLinear in weights** | ❌ Tidak |
| **DLinear in prediction_columns** | ❌ Tidak |
| **DLinear in CSV** | ❌ Tidak ada kolom DLinear sama sekali |
| **Jumlah base models** | 3 (Ridge, RF, XGB) |

> **Sumber:** Laporan 5C-3D-2 (Config PV), 5C-3D-3 (Config WT), 5C-3D-4 (Status DLinear)

---

## 3. Row Count per Model

| Model | Row Count | Date Min | Date Max | Unique Dates |
|---|---|---|---:|---:|---:|
| Ridge | **1.096** | 2022-01-01 | 2024-12-31 | 1.096 |
| RandomForestRegressor | **1.096** | 2022-01-01 | 2024-12-31 | 1.096 |
| XGBRegressor | **1.096** | 2022-01-01 | 2024-12-31 | 1.096 |
| **Ensemble (gabungan 3 base)** | **1.096** | **2022-01-01** | **2024-12-31** | **1.096** |
| DLinear (comparator) | 1.066 | 2022-01-31 | 2024-12-31 | 1.066 |
| Common alignment 4 model | 1.066 | 2022-01-31 | 2024-12-31 | 1.066 |

> **Sumber:** Laporan 5A-2E-5 (Alignment Ringkasan), 5C-1 (Audit Candidate)

---

## 4. Analisis

### 4.1 Apakah 1.096 rows valid untuk Ensemble?

**Ya, 1.096 rows valid** dengan alasan:

1. **Ketiga base models (Ridge, RF, XGB) memiliki 1.096 rows identik** — tidak ada perbedaan tanggal, tidak ada duplikasi, urutan sorted by date konsisten.
2. **DLinear bukan bagian dari EnsembleWeightedAverage v1** — DLinear tidak masuk base_models, weights, prediction_columns, atau config ensemble. DLinear adalah model independen yang sudah dipromosikan ke production secara terpisah (Tahap 4f3a).
3. **Tidak ada alasan teknis untuk memotong 30 rows** — Ketiga base models memiliki prediksi lengkap sejak 2022-01-01. Memotong ke 1.066 hanya akan membuang 30 data point valid tanpa manfaat.

### 4.2 Apakah DLinear menjadi blocker row count?

**Tidak.** DLinear tidak menjadi blocker karena:
- DLinear tidak diikutsertakan dalam perhitungan ensemble.
- DLinear tidak ada di weights, config, maupun prediction columns.
- Flag eksplisit `dlinear_included: false` pada weights file.

### 4.3 Bagaimana jika ingin membandingkan Ensemble vs DLinear secara fair?

Jika laporan atau evaluasi membandingkan EnsembleWeightedAverage v1 dengan DLinear, maka **wajib menggunakan common subset 1.066 rows** (2022-01-31 s.d. 2024-12-31) untuk perbandingan yang fair.

Metrik Ensemble saat ini (1.096 rows) **tidak dapat langsung dibandingkan 1:1** dengan metrik DLinear (1.066 rows).

---

## 5. Tabel Keputusan

| Item | Keputusan |
|---|---|
| Ensemble base models | Ridge, RandomForestRegressor, XGBRegressor |
| DLinear included as base | ❌ **Tidak** — DLinear adalah comparator/model independen |
| Candidate rows | **1.096** |
| Candidate date range | **2022-01-01 s.d. 2024-12-31** |
| Production row count valid | ✅ **Ya** — 1.096 rows valid untuk 3-base Ensemble |
| Fair comparison with DLinear rows | **1.066** (common subset) |
| Fair comparison date range | **2022-01-31 s.d. 2024-12-31** |
| Need extra fair comparison metrics | ✅ **Ya** — perlu evaluasi ulang metrik Ensemble pada subset 1.066 rows untuk perbandingan fair dengan DLinear |

---

## 6. Checklist

| Item | Status |
|---|---|
| 1.096 rows valid untuk 3-base Ensemble | ✅ **Ya** — Ridge, RF, XGB semuanya 1.096 rows |
| DLinear tidak menjadi blocker row count | ✅ **Ya** — DLinear tidak masuk perhitungan ensemble |
| Perbandingan fair dengan DLinear perlu 1.066 rows | ✅ **Ya** — common subset untuk fair comparison |
| Metrics 1.096 rows tidak diklaim langsung fair vs DLinear | ✅ **Ya** — wajib caveat jika dibandingkan |
| Tidak ada file/artifact production diubah | ✅ **Ya** — read-only audit, tidak ada perubahan |
| Tidak ada candidate file diubah | ✅ **Ya** — tidak menyentuh file di `output/tmp/ensemble/` |
| Tidak ada Ensemble dibuat ulang | ✅ **Ya** — murni keputusan, tidak ada regenerasi |

---

## 7. Caveat untuk Perbandingan dengan DLinear

1. **Metrics Ensemble candidate (1.096 rows) tidak langsung sebanding 1:1 dengan metrics DLinear (1.066 rows).**
2. **Untuk klaim perbandingan fair dengan DLinear**, perlu evaluasi tambahan pada common subset 1.066 rows (2022-01-31 s.d. 2024-12-31).
3. **Untuk production inference/evaluation 3-base Ensemble**, 1.096 rows tetap valid dan tidak perlu dipotong.
4. **DLinear tidak perlu dipaksa masuk** ke dalam pipeline Ensemble hanya untuk menyamakan row count.

---

## 8. Verdict

| Verdict | Status |
|---|---|
| PASS: 1.096 rows valid untuk candidate production, lanjut ke 5C-3F | ✅ **PASS** |
| PARTIAL PASS: valid, tetapi wajib caveat perbandingan DLinear | ✅ **PARTIAL PASS** — caveat telah dicatat di atas |
| FAIL: row count belum valid | ❌ Tidak |

### **Verdict Akhir: ✅ PASS + ✅ PARTIAL PASS**

1. ✅ **PASS** — 1.096 rows valid untuk production EnsembleWeightedAverage v1 (3 base models: Ridge, RF, XGB). Tidak ada alasan untuk memotong ke 1.066 rows.
2. ✅ **PARTIAL PASS** — Jika ada perbandingan dengan DLinear, wajib menggunakan subset 1.066 rows dan mencatat caveat bahwa metrik 1.096 rows tidak sebanding langsung dengan metrik 1.066 rows.

**Rekomendasi:** Lanjut ke **Tahap 5C-3F** (promotion preparation) dengan row count 1.096 untuk EnsembleWeightedAverage v1.