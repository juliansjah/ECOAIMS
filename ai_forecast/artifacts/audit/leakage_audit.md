# Audit kebocoran data -- 2026-11-24 15:29

Hasil: **85 lulus, 0 gagal, 0 dilewati** (berkas tidak ada).

| Lapisan | Pemeriksaan | Status | Rincian |
|---|---|---|---|
| L1 | Urutan dan embargo temp/nowcast | LULUS | train 2006-01-01 00..2021-12-31 17, val 2022-01-01 00..2022-12-31 17, test 2023-01-01 00..2024-12-31 22; target terjauh train 2021-12-31 23, target terjauh val 2022-12-31 23 |
| L1 | Tidak ada t0 ganda antar fold temp/nowcast | LULUS | 0 t0 dipakai di lebih dari satu fold |
| L2 | Target = nilai sumber di t0+h temp/nowcast | LULUS | 999,267 pasangan dibandingkan, selisih terbesar 0 |
| L3 | Fitur hanya dari data <= t0 temp/nowcast | LULUS | fitur 500 baris terakhir sebelum tiap titik potong identik |
| L4 | Fit hanya dari train model1_xgboost temp/nowcast | LULUS | periode latih bundle 2006-01-01..2021-12-31 17 |
| L5 | Ramalan tidak memakai masa depan model1_xgboost temp/nowcast | LULUS | 48 ramalan sebelum 2024-01-01 11 identik |
| L5 | Berkas prediksi hanya fold uji model1_xgboost temp/nowcast | LULUS | 105,243 baris, 0 baris t0 di periode latih/validasi |
| L4 | Fit hanya dari train model2_lightgbm temp/nowcast | LULUS | periode latih bundle 2006-01-01..2021-12-31 17 |
| L5 | Ramalan tidak memakai masa depan model2_lightgbm temp/nowcast | LULUS | 48 ramalan sebelum 2024-01-01 11 identik |
| L5 | Berkas prediksi hanya fold uji model2_lightgbm temp/nowcast | LULUS | 105,243 baris, 0 baris t0 di periode latih/validasi |
| L4 | Fit hanya dari train model3_lstm temp/nowcast | LULUS | periode latih bundle 2006-01-01..2021-12-31 17 |
| L5 | Ramalan tidak memakai masa depan model3_lstm temp/nowcast | LULUS | 48 ramalan sebelum 2024-01-01 11 identik |
| L5 | Berkas prediksi hanya fold uji model3_lstm temp/nowcast | LULUS | 105,243 baris, 0 baris t0 di periode latih/validasi |
| L4 | Fit hanya dari train model4_prophet temp/nowcast | LULUS | periode latih bundle 2006-01-01..2021-12-31 17 |
| L5 | Ramalan tidak memakai masa depan model4_prophet temp/nowcast | LULUS | 48 ramalan sebelum 2024-01-01 11 identik |
| L5 | Berkas prediksi hanya fold uji model4_prophet temp/nowcast | LULUS | 105,243 baris, 0 baris t0 di periode latih/validasi |
| L4 | Fit hanya dari train model5_mlp temp/nowcast | LULUS | periode latih bundle 2006-01-01..2021-12-31 17; scaler/imputer = hasil fit ulang dari train |
| L5 | Ramalan tidak memakai masa depan model5_mlp temp/nowcast | LULUS | 48 ramalan sebelum 2024-01-01 11 identik |
| L5 | Berkas prediksi hanya fold uji model5_mlp temp/nowcast | LULUS | 105,243 baris, 0 baris t0 di periode latih/validasi |
| L1 | Urutan dan embargo temp/dayahead | LULUS | train 2006-01-01 00..2021-12-30 23, val 2022-01-01 00..2022-12-30 23, test 2023-01-01 00..2024-12-31 22; target terjauh train 2021-12-31 23, target terjauh val 2022-12-31 23 |
| L1 | Tidak ada t0 ganda antar fold temp/dayahead | LULUS | 0 t0 dipakai di lebih dari satu fold |
| L2 | Target = nilai sumber di t0+h temp/dayahead | LULUS | 3,995,988 pasangan dibandingkan, selisih terbesar 0 |
| L3 | Fitur hanya dari data <= t0 temp/dayahead | LULUS | fitur 500 baris terakhir sebelum tiap titik potong identik |
| L4 | Fit hanya dari train model1_xgboost temp/dayahead | LULUS | periode latih bundle 2006-01-01..2021-12-30 23 |
| L5 | Ramalan tidak memakai masa depan model1_xgboost temp/dayahead | LULUS | 48 ramalan sebelum 2024-01-01 11 identik |
| L5 | Berkas prediksi hanya fold uji model1_xgboost temp/dayahead | LULUS | 420,756 baris, 0 baris t0 di periode latih/validasi |
| L4 | Fit hanya dari train model2_lightgbm temp/dayahead | LULUS | periode latih bundle 2006-01-01..2021-12-30 23 |
| L5 | Ramalan tidak memakai masa depan model2_lightgbm temp/dayahead | LULUS | 48 ramalan sebelum 2024-01-01 11 identik |
| L5 | Berkas prediksi hanya fold uji model2_lightgbm temp/dayahead | LULUS | 420,756 baris, 0 baris t0 di periode latih/validasi |
| L4 | Fit hanya dari train model3_lstm temp/dayahead | LULUS | periode latih bundle 2006-01-01..2021-12-30 23 |
| L5 | Ramalan tidak memakai masa depan model3_lstm temp/dayahead | LULUS | 48 ramalan sebelum 2024-01-01 11 identik |
| L5 | Berkas prediksi hanya fold uji model3_lstm temp/dayahead | LULUS | 420,756 baris, 0 baris t0 di periode latih/validasi |
| L4 | Fit hanya dari train model4_prophet temp/dayahead | LULUS | periode latih bundle 2006-01-01..2021-12-30 23 |
| L5 | Ramalan tidak memakai masa depan model4_prophet temp/dayahead | LULUS | 48 ramalan sebelum 2024-01-01 11 identik |
| L5 | Berkas prediksi hanya fold uji model4_prophet temp/dayahead | LULUS | 420,756 baris, 0 baris t0 di periode latih/validasi |
| L4 | Fit hanya dari train model5_mlp temp/dayahead | LULUS | periode latih bundle 2006-01-01..2021-12-30 23; scaler/imputer = hasil fit ulang dari train |
| L5 | Ramalan tidak memakai masa depan model5_mlp temp/dayahead | LULUS | 48 ramalan sebelum 2024-01-01 11 identik |
| L5 | Berkas prediksi hanya fold uji model5_mlp temp/dayahead | LULUS | 420,756 baris, 0 baris t0 di periode latih/validasi |
| L1 | Urutan dan embargo load/nowcast | LULUS | train 2026-04-21 10..2026-06-08 09, val 2026-06-08 16..2026-06-18 17, test 2026-06-19 00..2026-06-29 07; target terjauh train 2026-06-08 15, target terjauh val 2026-06-18 23 |
| L1 | Tidak ada t0 ganda antar fold load/nowcast | LULUS | 0 t0 dipakai di lebih dari satu fold |
| L2 | Target = nilai sumber di t0+h load/nowcast | LULUS | 6,741 pasangan dibandingkan, selisih terbesar 0 |
| L3 | Fitur hanya dari data <= t0 load/nowcast | LULUS | fitur 500 baris terakhir sebelum tiap titik potong identik |
| L4 | Fit hanya dari train model1_xgboost load/nowcast | LULUS | periode latih bundle 2026-04-21..2026-06-08 09 |
| L5 | Ramalan tidak memakai masa depan model1_xgboost load/nowcast | LULUS | 48 ramalan sebelum 2026-06-24 06 identik |
| L5 | Berkas prediksi hanya fold uji model1_xgboost load/nowcast | LULUS | 921 baris, 0 baris t0 di periode latih/validasi |
| L4 | Fit hanya dari train model2_lightgbm load/nowcast | LULUS | periode latih bundle 2026-04-21..2026-06-08 09 |
| L5 | Ramalan tidak memakai masa depan model2_lightgbm load/nowcast | LULUS | 48 ramalan sebelum 2026-06-24 06 identik |
| L5 | Berkas prediksi hanya fold uji model2_lightgbm load/nowcast | LULUS | 921 baris, 0 baris t0 di periode latih/validasi |
| L4 | Fit hanya dari train model3_lstm load/nowcast | LULUS | periode latih bundle 2026-04-21..2026-06-08 09 |
| L5 | Ramalan tidak memakai masa depan model3_lstm load/nowcast | LULUS | 48 ramalan sebelum 2026-06-24 06 identik |
| L5 | Berkas prediksi hanya fold uji model3_lstm load/nowcast | LULUS | 921 baris, 0 baris t0 di periode latih/validasi |
| L4 | Fit hanya dari train model4_prophet load/nowcast | LULUS | periode latih bundle 2026-04-21..2026-06-08 09 |
| L5 | Ramalan tidak memakai masa depan model4_prophet load/nowcast | LULUS | 48 ramalan sebelum 2026-06-24 06 identik |
| L5 | Berkas prediksi hanya fold uji model4_prophet load/nowcast | LULUS | 921 baris, 0 baris t0 di periode latih/validasi |
| L4 | Fit hanya dari train model5_mlp load/nowcast | LULUS | periode latih bundle 2026-04-21..2026-06-08 09; scaler/imputer = hasil fit ulang dari train |
| L5 | Ramalan tidak memakai masa depan model5_mlp load/nowcast | LULUS | 48 ramalan sebelum 2026-06-24 06 identik |
| L5 | Berkas prediksi hanya fold uji model5_mlp load/nowcast | LULUS | 921 baris, 0 baris t0 di periode latih/validasi |
| L1 | Urutan dan embargo load/dayahead | LULUS | train 2026-04-21 10..2026-06-07 15, val 2026-06-08 16..2026-06-17 23, test 2026-06-19 00..2026-06-29 07; target terjauh train 2026-06-08 15, target terjauh val 2026-06-18 23 |
| L1 | Tidak ada t0 ganda antar fold load/dayahead | LULUS | 0 t0 dipakai di lebih dari satu fold |
| L2 | Target = nilai sumber di t0+h load/dayahead | LULUS | 26,150 pasangan dibandingkan, selisih terbesar 0 |
| L3 | Fitur hanya dari data <= t0 load/dayahead | LULUS | fitur 500 baris terakhir sebelum tiap titik potong identik |
| L4 | Fit hanya dari train model1_xgboost load/dayahead | LULUS | periode latih bundle 2026-04-21..2026-06-07 15 |
| L5 | Ramalan tidak memakai masa depan model1_xgboost load/dayahead | LULUS | 48 ramalan sebelum 2026-06-24 04 identik |
| L5 | Berkas prediksi hanya fold uji model1_xgboost load/dayahead | LULUS | 3,639 baris, 0 baris t0 di periode latih/validasi |
| L4 | Fit hanya dari train model2_lightgbm load/dayahead | LULUS | periode latih bundle 2026-04-21..2026-06-07 15 |
| L5 | Ramalan tidak memakai masa depan model2_lightgbm load/dayahead | LULUS | 48 ramalan sebelum 2026-06-24 04 identik |
| L5 | Berkas prediksi hanya fold uji model2_lightgbm load/dayahead | LULUS | 3,639 baris, 0 baris t0 di periode latih/validasi |
| L4 | Fit hanya dari train model3_lstm load/dayahead | LULUS | periode latih bundle 2026-04-21..2026-06-07 15 |
| L5 | Ramalan tidak memakai masa depan model3_lstm load/dayahead | LULUS | 48 ramalan sebelum 2026-06-24 04 identik |
| L5 | Berkas prediksi hanya fold uji model3_lstm load/dayahead | LULUS | 3,639 baris, 0 baris t0 di periode latih/validasi |
| L4 | Fit hanya dari train model4_prophet load/dayahead | LULUS | periode latih bundle 2026-04-21..2026-06-07 15 |
| L5 | Ramalan tidak memakai masa depan model4_prophet load/dayahead | LULUS | 48 ramalan sebelum 2026-06-24 04 identik |
| L5 | Berkas prediksi hanya fold uji model4_prophet load/dayahead | LULUS | 3,639 baris, 0 baris t0 di periode latih/validasi |
| L4 | Fit hanya dari train model5_mlp load/dayahead | LULUS | periode latih bundle 2026-04-21..2026-06-07 15; scaler/imputer = hasil fit ulang dari train |
| L5 | Ramalan tidak memakai masa depan model5_mlp load/dayahead | LULUS | 48 ramalan sebelum 2026-06-24 04 identik |
| L5 | Berkas prediksi hanya fold uji model5_mlp load/dayahead | LULUS | 3,639 baris, 0 baris t0 di periode latih/validasi |
| L6 | Fold fine-tuning AWS nowcast | LULUS | train s.d. 2025-10-31 17 -> val mulai 2025-11-01 00; val s.d. 2025-11-30 17 -> select mulai 2025-12-01 00; select s.d. 2025-12-31 17 -> test mulai 2026-01-01 00 |
| L6 | Fold fine-tuning AWS dayahead | LULUS | train s.d. 2025-10-30 23 -> val mulai 2025-11-01 00; val s.d. 2025-11-29 23 -> select mulai 2025-12-01 00; select s.d. 2025-12-30 23 -> test mulai 2026-01-01 00 |
| L6 | Offset tekanan NASA-AWS hanya dari 2025 | LULUS | offset dipakai -3.340 kPa, hitung ulang 2025 -3.340 kPa |
| L6 | Hasil fine-tuning tersimpan dengan tahun yang benar | LULUS | tahun fine-tuning 2025, uji 2026 |
| L6 | Hasil fine-tuning dibuat dengan embargo antar fold | LULUS | embargo horizon maksimum task jam |
| L7 | Pembacaan logger <= t (l0) | LULUS | 52 baris, 0 baris memakai pembacaan sesudah t |
| L7 | Pembacaan logger <= t (l0_aws_ft) | LULUS | 52 baris, 0 baris memakai pembacaan sesudah t |
| L7 | Ramalan AWS di t0 tidak memakai data sesudah t0 (model5_mlp) | LULUS | t0 2026-06-05 20, ramalan 24 jam identik |
| L8 | Kalibrasi hari D hanya dari data sebelum D | LULUS | hari 2026-11-07: parameter identik |
