# Catatan 24 Nov 2026 — arahan pembimbing dan model termal empiris

## Arahan pembimbing (24 Nov 2026)
1. Pembagian data NASA: latih 2006-2021, validasi 2022, uji 2023-2024 (kode sebelumnya latih <=2018,
   validasi 2019-2021, uji 2022-2024). Diubah di ai_forecast/features/split.py. SEMUA MODEL HARUS DILATIH ULANG.
   Rencana berikutnya: AWS 2025 untuk validasi/fine-tuning, AWS 2026 untuk uji (data sedang diminta).
2. Batas laju setpoint 1,0-1,5 °C/jam (cegah thermal shock). Dipasang 1,5 °C/jam: dibatasi di MPC (opsi per
   langkah) dan GA (ramp_limit), diperiksa di check_schedule_constraints dan cek keselamatan L0.
3. Parameter termal engine memakai nilai empiris logger.
4. Jumat tidak ada yang masuk (kebijakan tidak WFO K/L untuk penghematan energi): Jumat bukan hari kerja
   (ai_forecast.mpc_adapter.NON_WORKING_WEEKDAYS = Jumat, Sabtu, Minggu). Logger cocok: semua Jumat tanpa AC.

## Temuan saat memasang parameter empiris
- Model satu simpul engine dengan tau empiris 1,7 jam memprediksi suhu 13 °C. Penyebab: penguatan AC
  proporsional 8 kW/K melebihi C/dt, sehingga loop diskrit berosilasi (pole z < 0). Perbaikan:
  penguatan dibatasi 0,8*C/dt (hvac_p_gain_kw_per_k); kelas massa bawaan tidak berubah.
- Walau stabil, model satu simpul tetap meleset 2,2-2,7 K. Data akhir pekan menunjukkan ayunan suhu dalam
  hanya 0,56 K saat ayunan suhu luar 8,7 K: ruang hampir tidak terpengaruh suhu luar, ada massa bangunan besar.
- Model dua simpul (udara + massa) dikalibrasi pada logger 12 Okt-5 Nov dengan NASA:
  tau udara 2,4 jam, C massa 20,8 kWh/K, R massa-luar 5,24 K/kW (tau ±109 jam), porsi panas ke udara 0,49.
  RMSE 0,53 K (latih s.d. 28 Okt: uji 0,72 K). Satu simpul terbaik: uji 0,97 K dengan tau 95 jam yang tidak fisik.
- Replay 2-5 Nov: galat prediksi suhu 1 jam turun dari 1,03 K (bawaan) menjadi 0,53 K (KRKE dua simpul),
  0 pelanggaran batas dan batas laju. Rekomendasi kini hampir selalu 26 °C: precooling kecil manfaatnya
  karena udara ruang cepat kembali ke suhu massa.
- Statistik ulang tanpa Jumat (jam kerja Sen-Kam): suhu 26,1 °C, 48 % waktu di 23-26 °C, RH 40-60 % 99,7 %,
  CO2 rata-rata 981 ppm, 48 % waktu > 1000 ppm. Tau transisi 1,72 / 1,64 jam (tidak berubah).

## Keterbatasan
- R absolut tidak teridentifikasi (R udara-massa tetap 1,2 K/kW); energi prediksi belum tervalidasi
  sampai submeter AC terpasang.
- Suhu massa awal = suhu ruang awal. Untuk langkah sore setelah AC mati ini kurang tepat (perlu pengamat).
- Jam AC sebenarnya tidak diketahui; kalibrasi memakai jadwal 06-16 Senin-Kamis.

## Cara pakai
python -m shadow.run_l0 ... --params krke   (bawaan; --params bawaan untuk nilai engine lama)
Parameter ada di precooling/krke_params.py. Tes: test_rh_calibrated.py, test_mpc_schedule_constraints.py,
test_e2e_l0_pipeline.py, test_ai_forecast_targets_split.py.
