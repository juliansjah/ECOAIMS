# Modul kendali tambahan (24 Nov 2026)

Mendukung mata kuliah konversi Kontrol Adaptif dan Sistem Kontrol.

## control/adaptive_rls.py — estimasi rekursif (RLS) konstanta waktu ruang
Model T[k+1] = a T[k] + b u[k] + c, diperbarui tiap pembacaan logger, dengan faktor lupa.
Pada data sintetis RLS menemukan tau dengan galat < 2 % dan mengikuti perubahan tau.
Pada logger KRKE (12 Okt-23 Nov, 30 menit) suhu kesetimbangan cocok dengan analisis 3.40
(tanpa AC 27,9 °C, dengan AC 25,5 °C), tetapi tau RLS ±5-6 jam, jauh dari tau transisi ±1,7 jam.
Artinya ruang punya dua skala waktu, udara cepat dan massa bangunan lambat. Model orde satu tidak cukup,
dan ini alasan kuat untuk model dua simpul serta eksperimen akhir pekan (3.22).

## control/stability.py — kestabilan dan tanggapan undak
Pole kontinu -1/tau. Euler maju stabil bila dt < 2 tau (osilasi bila dt > tau).
Kelas massa engine pada dt 15 menit stabil tanpa osilasi (z 0,92-0,97).
Kendali proporsional mempercepat loop menjadi tau/(1 + Kp R) dan memperkecil galat tunak dengan faktor yang sama.

## Menjalankan
    python -m control.scripts.run_control_analysis --logger "ai_forecast/data/raw/indoor_logger/CHA01001_bagian 4.XLS"
Hasil di results/control/. Tes di tests/test_control_modules.py (14).

## control/auto_calibration.py — kalibrasi otomatis (24 Nov 2026)
Mode `--calibration manual` memakai parameter tetap (precooling/krke_params.py). Mode `--calibration auto`
menyetel ulang parameter model dua simpul setiap hari dari 14 hari data logger SEBELUM hari itu.
Pengaman: perubahan maksimum 20 % per kalibrasi, ditarik ke nilai lama (regularisasi), dan diterima hanya
bila galat pada 2 hari terakhir jendela (tidak ikut disetel) turun minimal 0,01 K dan di bawah 1 K.
Riwayat keputusan disimpan di `calibration_history_replay.json`.
Kalibrasi hanya mengubah parameter model untuk rekomendasi. Tidak ada perintah langsung ke AC (L2 di luar lingkup).

Uji pada replay 2-12 Nov 2026 (8 hari kerja):
- Versi awal tanpa pengaman: parameter melompat (tau menempel 6 jam, porsi panas 0 lalu 0,99).
- Dengan regularisasi saja: tau hanyut naik 20 % per hari (1,9 -> 5,7 jam) dan galat prediksi 1 jam memburuk
  dari 0,53 menjadi 0,68 K.
- Dengan validasi tertahan (versi final): 1 dari 8 kalibrasi diterima, parameter stabil, galat 0,53 K
  (sama dengan manual), 0 pelanggaran batas dan laju. Artinya parameter KRKE saat ini sudah baik; mode
  otomatis menjaga model tetap sesuai bila kondisi ruang berubah (musim, okupansi, penggantian AC).
Tes: tests/test_auto_calibration.py (5).
