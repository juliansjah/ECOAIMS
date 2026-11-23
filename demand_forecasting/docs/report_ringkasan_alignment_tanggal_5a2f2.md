# Tahap 5A-2F-2 — Ringkasan Alignment Tanggal Predictions

**Timestamp:** 2026-05-15 08:01 WIB
**Dasar:** Hasil audit 5A-2E-1 (date column & row count), 5A-2E-5 (alignment ringkasan), 5A-2F-1 (kesiapan file)

---

## Ringkasan per Model

| Model | Row Count | Date Min | Date Max | Duplicate Date | Failed Parse |
|---|---:|---:|---:|---:|---:|
| Ridge | 1.096 | 2022-01-01 | 2024-12-31 | 0 | 0 |
| Random Forest | 1.096 | 2022-01-01 | 2024-12-31 | 0 | 0 |
| XGBoost | 1.096 | 2022-01-01 | 2024-12-31 | 0 | 0 |
| DLinear | 1.066 | 2022-01-31 | 2024-12-31 | 0 | 0 |

### Catatan Penyebab Mismatch

| No | Penyebab | Detail |
|---|---:|---|
| 1 | DLinear hilang 30 hari pertama | window_size=30 pada arsitektur DLinear menyebabkan tidak ada prediksi untuk 30 hari pertama (2022-01-01 s.d. 2022-01-30) |
| 2 | Ridge, RF, XGBoost memiliki 1.096 row | Ketiga model mencakup seluruh rentang 2022-01-01 s.d. 2024-12-31 |
| 3 | DLinear memiliki 1.066 row | Hanya mencakup 2022-01-31 s.d. 2024-12-31 |
| 4 | Common aligned dataset = 1.066 row | Setelah inner join by date, hanya 1.066 tanggal yang dimiliki oleh keempat model |

---

## Ringkasan Alignment

| Item | Hasil |
|---|---|
| Semua file punya date column | ✅ Ya — keempat file memiliki kolom `date` |
| Semua tanggal parseable | ✅ Ya — 0 failed parse pada semua model |
| Set tanggal 4 model sama | ❌ Tidak — DLinear kehilangan 30 hari pertama (2022-01-01 s.d. 2022-01-30) |
| Common rows after inner join | 1.066 baris (2022-01-31 s.d. 2024-12-31) |
| Common date min | 2022-01-31 |
| Common date max | 2024-12-31 |
| Sort by date required | ✅ Ya — wajib untuk menjamin urutan kronologis yang konsisten |

---

## Checklist

| Item | Status |
|---|---|
| Tanggal antar model bisa disejajarkan | ✅ Ya — dengan inner join by date |
| Inner join by date wajib | ✅ Ya — DLinear memiliki 30 hari lebih sedikit |
| Common aligned rows = 1.066 | ✅ Ya — tepat 1.066 baris |
| Tidak ada file/artifact baru dibuat | ✅ Ya — hanya laporan ringkasan |

---

## Verdict

**PARTIAL PASS** ⚠️

- ✅ Ridge, Random Forest, XGBoost — alignment siap, semua 1.096 tanggal sama persis.
- ⚠️ DLinear — kehilangan 30 hari pertama (2022-01-01 s.d. 2022-01-30) karena window_size=30.
- ✅ Setelah inner join by date + sort by date, alignment aman untuk Ensemble dengan **1.066 common rows** pada rentang **2022-01-31 s.d. 2024-12-31**.
- ✅ Aman lanjut ke **Tahap 5A-2F-3** (implementasi alignment / join).

> ⚠️ **Catatan penting:** Ridge, Random Forest, dan XGBoost akan kehilangan 30 baris pertama (2022-01-01 s.d. 2022-01-30) saat di-inner-join dengan DLinear. Pastikan inner join dan sort by date diimplementasikan pada tahap berikutnya.