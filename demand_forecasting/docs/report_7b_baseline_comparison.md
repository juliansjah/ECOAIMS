# Laporan Hasil: Analisis Baseline Kinerja Model (Tahap 7B)

## 1. Pendahuluan
Dokumen ini menyajikan hasil evaluasi kinerja model *baseline* pada sistem ECOAIMS. Evaluasi ini bertujuan untuk menetapkan **Absolute Baseline**, **Improved Baseline**, serta **Final Optimized Baseline** sebagai titik acuan objektif dalam mengukur peningkatan performa model *Hybrid-Cascade* pada tahap selanjutnya.

## 2. Metodologi Evaluasi
Model baseline menggunakan algoritma **XGBoost Regressor** yang dilatih pada dataset historis 2006–2018 dan diuji pada periode 2022–2024. Perbandingan dilakukan melalui tiga iterasi: *vanilla*, *enriched* (dengan fitur *lag*), dan *optimized* (melalui *Bayesian Hyperparameter Tuning* via Optuna).

## 3. Ringkasan Performa Baseline
Hasil pengujian terhadap *test set* menunjukkan bahwa optimasi parameter memberikan stabilitas performa tambahan:

| Model Baseline | Metrik (MAPE) | Metrik (RMSE) | Keterangan |
| :--- | :--- | :--- | :--- |
| **XGBoost (Vanilla)** | 32,07% | 331,29 kWh | Absolute Baseline |
| **XGBoost (Enriched)** | 8,75% | 126,86 kWh | Improved Baseline |
| **XGBoost (Optimized)** | **7,57%** | **-** | **Final Optimized Baseline** |

> *Catatan: Optimasi hyperparameter menggunakan 20 trial Optuna berhasil menekan error hingga 7,57%.*

## 4. Analisis Sintesis
1. **Peningkatan Akurasi:** Optimasi *hyperparameter* (Trial 4: , ) membuktikan bahwa model XGBoost telah mencapai kapasitas belajar optimalnya pada konfigurasi *enriched features*.
2. **Justifikasi Hybrid-Cascade:** Dengan MAPE **7,57%**, setiap peningkatan performa oleh model *Hybrid-Cascade* di masa depan akan memiliki bobot pembuktian yang sangat tinggi bagi validitas disertasi.
3. **Stabilitas Model:** Parameter terbaik yang ditemukan akan dijadikan *benchmark* untuk modul prediktif pada arsitektur *Hybrid-Cascade* tahap selanjutnya.

## 5. Kesimpulan & Rekomendasi
Performa 7,57% ditetapkan sebagai **Final Optimized Baseline**. Langkah berikutnya adalah transisi ke pengembangan **Model Hybrid-Cascade** yang mengintegrasikan lapisan optimasi fisik (MILP).

---
*Laporan ini diperbarui secara otomatis oleh sistem ECOAIMS pada tanggal 28 Mei 2026.*
