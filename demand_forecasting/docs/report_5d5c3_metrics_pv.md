# Report 5D-5C-3C — Ringkasan Metrics PV Ensemble Production

**Timestamp**: 2026-05-15 12:52 WIB
**File**: `supply_forecasting/artifacts/ensemble_metrics.json`

---

## 1. Ketersediaan Object `pv`

Object `pv` ditemukan di `ensemble_metrics.json` pada baris 10–15. Tidak ada error akses.

---

## 2. Keys Metrics PV

| Key     | Value      | Tipe     |
|---------|------------|----------|
| rmse    | 0.011999   | float    |
| r2      | 1.0        | float    |
| smape   | 0.005398   | float    |
| bias    | -0.000782  | float    |

**MAE**: Tidak tersedia (key `mae` tidak ada di objek `pv`). Sesuai kontrak metrics PV ensemble yang hanya mencakup 4 metrics utama.

---

## 3. Nilai Metrics PV Finite

Semua nilai PV telah diperiksa:

| Metric | Value      | Finite | NaN | Inf |
|--------|-----------:|:------:|:---:|:---:|
| rmse   | 0.011999   | ✓      | ✗   | ✗   |
| r2     | 1.0        | ✓      | ✗   | ✗   |
| smape  | 0.005398   | ✓      | ✗   | ✗   |
| bias   | -0.000782  | ✓      | ✗   | ✗   |

**Kesimpulan**: Semua finite, tidak ada NaN atau Inf.

---

## 4. Basic Check PV

- [x] Object `pv` tersedia
- [x] Semua keys metrics utama (rmse, r2, smape, bias) tersedia
- [x] Semua nilai finite
- [x] Tidak ada NaN
- [x] Tidak ada Inf
- [x] Tipe data float valid

**Verdict**: **PASS** — basic check PV lulus.

---

## 5. Tabel Ringkasan Metrics PV

| PV Metric | Value         | Status |
|-----------|--------------:|:------:|
| rmse      | 0.011999      | ✅ OK  |
| r2        | 1.0           | ✅ OK  |
| smape     | 0.005398      | ✅ OK  |
| bias      | -0.000782     | ✅ OK  |
| mae       | N/A           | ℹ️ Tidak ada dalam kontrak metrics |

---

## 6. Final Checklist

| Item                                              | Status |
|---------------------------------------------------|:------:|
| Object PV tersedia                                | ✅ Ya  |
| PV metrics utama tersedia (rmse, r2, smape, bias) | ✅ Ya  |
| PV metrics finite                                 | ✅ Ya  |
| Tidak ada NaN/Inf                                 | ✅ Ya  |
| Basic check PV lulus                              | ✅ Ya  |
| Tidak ada file diubah                             | ✅ Ya  |
| Leaderboard/manifest/endpoint tidak diubah        | ✅ Ya  |

---

## Verdict

**PASS** ✅ — Metrics PV `EnsembleWeightedAverage` di production valid, aman lanjut ke **5D-5C-4**.

> Catatan: MAE tidak tersedia di kontrak metrics PV ensemble. Hanya 4 metrics (rmse, r2, smape, bias) yang menjadi standar.