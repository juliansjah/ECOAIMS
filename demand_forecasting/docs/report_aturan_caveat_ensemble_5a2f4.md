# Tahap 5A-2F-4 — Aturan Implementasi dan Caveat Predictions untuk Ensemble

**Timestamp:** 2026-05-15 08:02 WIB
**Dasar:** Hasil audit 5A-2F-1 (kesiapan file), 5A-2F-2 (alignment tanggal), 5A-2F-3 (format gabungan)

---

## A. Aturan Implementasi Wajib

| No | Aturan | Keterangan |
|---:|---:|---|
| 1 | **Gunakan `date` sebagai join key utama** | Semua operasi alignment/merge harus menggunakan kolom `date` sebagai key referential, bukan indeks baris |
| 2 | **Lakukan inner join antar 4 prediction files** | Hanya tanggal yang ada di keempat file yang disertakan. Outer/left join tidak diperbolehkan karena akan menghasilkan missing values |
| 3 | **Sort by `date` setelah join** | Urutan baris harus strictly ascending berdasarkan `date` untuk menjamin konsistensi kronologis |
| 4 | **Gunakan common range 2022-01-31 s.d. 2024-12-31** | Ini adalah rentang tanggal yang dimiliki oleh keempat model |
| 5 | **Expected rows = 1.066** | Setelah inner join, hanya 1.066 baris yang valid (bukan 1.096) |
| 6 | **Jangan mengandalkan urutan row mentah dari CSV** | Meskipun saat ini urutan file identik, pendekatan robust tidak boleh bergantung pada asumsi ini |
| 7 | **Jangan gunakan raw DLinear predictions** | Kolom `pv_dlinear_pred_raw` dan `wt_dlinear_pred_raw` adalah output sebelum post-processing |
| 8 | **Gunakan DLinear final clipped predictions** | `pv_dlinear_pred` dan `wt_dlinear_pred` — sudah di-post-process dan di-clip ke rentang valid |

---

## B. Caveat

| No | Caveat | Detail |
|---:|---:|---|
| 1 | **Status DLinear belum final** | DLinear boleh dipakai sebagai input Ensemble atau hanya pembanding, tergantung hasil metrics 5A-3 |
| 2 | **WT sMAPE DLinear tidak boleh jadi satu-satunya dasar pemilihan** | Data WT zero-inflated (banyak nilai nol) → sMAPE bisa menyesatkan. Gunakan multiple metrics (MAE, RMSE, R²) + inspeksi visual |
| 3 | **Ridge/RF/XGB kehilangan 30 row pertama** | Saat disejajarkan dengan DLinear, data 2022-01-01 s.d. 2022-01-30 (30 baris) hilang. Jika 30 hari ini kritis, pertimbangkan eksklusi DLinear |
| 4 | **Evaluasi Ensemble harus pakai common aligned dataset 1.066 row** | Semua metrik harus dihitung pada 1.066 baris yang sama, bukan dataset penuh masing-masing model |

---

## C. Risiko Jika Tidak Memakai Inner Join by Date

| Risiko | Dampak |
|---|---|
| **Mismatch baris** | Prediksi model A untuk tanggal X bisa salah dipasangkan dengan aktual/model B untuk tanggal Y |
| **Ukuran dataset tidak konsisten** | Ridge/RF/XGB = 1.096, DLinear = 1.066 → jumlah sampel evaluasi berbeda |
| **Evaluasi tidak fair** | Model dengan lebih banyak baris bisa mendapatkan metrik berbeda karena perbedaan rentang data |
| **Prediksi DLinear tidak sejajar** | 30 hari pertama pada Ridge/RF/XGB tidak memiliki pasangan prediksi dari DLinear |
| **Hasil Ensemble tidak valid** | Input ke meta-learner tidak sinkron secara temporal |

---

## D. Risiko Jika Menggunakan Raw DLinear Predictions

| Risiko | Dampak |
|---|---|
| **Skala tidak sesuai** | `pv_dlinear_pred_raw` / `wt_dlinear_pred_raw` belum di-scaling inverse ke unit kWh asli |
| **Nilai tidak realistis** | Raw predictions bisa bernilai negatif atau di luar rentang fisis (kWh) |
| **Perbandingan tidak fair** | Raw predictions tidak sebanding dengan prediksi Ridge/RF/XGB yang sudah dalam unit kWh |
| **Model Ensemble bias** | Meta-learner akan belajar dari fitur yang belum diproses dengan benar |

---

## E. Matriks Keputusan — Kapan DLinear Dimasukkan ke Ensemble?

| Kondisi | Keputusan |
|---|---|
| PV sMAPE DLinear ≤ Ridge/RF/XGB | ✅ Masukkan DLinear sebagai input Ensemble |
| PV sMAPE DLinear > Ridge/RF/XGB tapi masih kompetitif | ⚠️ Masukkan dengan weight rendah atau sebagai pembanding |
| PV sMAPE DLinear jauh lebih buruk | ❌ Gunakan hanya Ridge/RF/XGB, DLinear sebagai referensi |
| 30 hari pertama (2022-01-01 s.d. 2022-01-30) kritis untuk evaluasi | ❌ Eksklusi DLinear, atau gunakan full 1.096 rows tanpa DLinear |

---

## F. Checklist

| Item | Status |
|---|---|
| Aturan implementasi wajib tercatat (8 aturan) | ✅ Selesai |
| Caveat tercatat (4 poin) | ✅ Selesai |
| Risiko tidak pakai inner join by date tercatat | ✅ Selesai |
| Risiko pakai raw DLinear predictions tercatat | ✅ Selesai |
| Matriks keputusan DLinear untuk Ensemble | ✅ Selesai |
| Tidak ada file/artifact baru dibuat | ✅ Ya — hanya laporan ringkasan |

---

## Verdict

**PARTIAL PASS** ⚠️

- ✅ Aturan implementasi wajib sudah lengkap (8 aturan).
- ⚠️ Ada caveat yang perlu dibawa ke tahap 5A-3:
  - **DLinear** — keputusan inclusion dalam Ensemble tergantung hasil metrics 5A-3.
  - **WT sMAPE zero-inflated** — tidak boleh jadi satu-satunya metrik penentu.
  - **30 baris pertama hilang** — perlu dipertimbangkan dampaknya terhadap evaluasi.
- ✅ Aman lanjut ke **Tahap 5A-2F-5** (ringkasan final kesiapan 5A-2F).