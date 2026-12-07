# Audit kebocoran data -- 2026-11-25 15:19

Hasil: **12 lulus, 0 gagal, 0 dilewati** (berkas tidak ada).

| Lapisan | Pemeriksaan | Status | Rincian |
|---|---|---|---|
| L7 | Pembacaan logger <= t (l0/l0_replay) | LULUS | 52 baris, 0 baris memakai pembacaan sesudah t |
| L7 | Pembacaan logger <= t (l0_aws_ft/l0_replay) | LULUS | 52 baris, 0 baris memakai pembacaan sesudah t |
| L7 | Pembacaan logger <= t (l0_live_krke/l0_live) | LULUS | 91 baris, 0 baris memakai pembacaan sesudah t |
| L9 | Periode data model model5_mlp terbaca | LULUS | latih 2006-01-01 00:00:00 -> 2021-12-30 23:00:00 (140,232 baris); validasi 2022-01-01 00:00:00 -> 2022-12-30 23:00:00 (8,736 baris); uji 2023-01-01 00:00:00 -> 2024-12-31 22:00:00 (17,543 baris) |
| L9 | Berkas NASA L0 terpisah dari data latih, validasi, dan uji model | LULUS | nasa_l0_live_krke.csv (2025-01-01 s.d. 2026-11-21 23); data model S_2006_2024.csv s.d. 2024-12-31; 0 jam tumpang tindih |
| L9 | Periode rekomendasi l0_live_krke sesudah semua data model | LULUS | rekomendasi 2026-11-10 s.d. 2026-11-19; data model berakhir 2024-12-31 |
| L9 | Peramal suhu luar yang dipakai l0_live_krke | LULUS | 91 dari 91 langkah memakai model NASA |
| L9 | Jeda ketersediaan cuaca NASA pada l0_live_krke | LULUS | weather_delay_h = 1.0 (minimal 1 jam karena nilai NASA per jam adalah rata-rata jam itu) |
| L9 | Ramalan model NASA tidak memakai data sesudah t0 - jeda | LULUS | 3 titik (16 Nov 11:00, 17 Nov 09:00, 18 Nov 14:00), data sesudah batas diacak +5: ramalan identik |
| L9 | Rekomendasi setpoint di t0 tidak memakai logger sesudah t0 dan cuaca sesudah t0 - jeda | LULUS | 3 titik, cuaca dan logger masa depan diacak: setpoint, energi, dan suhu prediksi identik |
| L9 | Prediksi kondisi nyata (suhu, RH, CO2) tidak memakai data sesudah t0 | LULUS | 9 prediksi (suhu, RH, CO2) pada 3 titik, logger dan cuaca masa depan diacak: identik |
| L9 | Formulir OB tidak menjadi masukan rekomendasi | LULUS | setpoint OB hanya disimpan di kolom setpoint_aktual sebagai pembanding |
