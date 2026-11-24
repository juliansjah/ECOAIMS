# Neraca panas zona tiga sumber (tracker 3.11)

## Masalah
Simulator engine hanya memakai beban dalam konstan `internal_gain_w` = 800 W sepanjang hari. Kolom `ghi_w_m2`,
`shgc`, jumlah penghuni dan peralatan tidak dipakai sama sekali.

## Perubahan
- `precooling/heat_gains.py` menghitung beban sensibel tambahan per langkah dari
  1. surya lewat jendela = luas jendela x SHGC x faktor peneduh x radiasi pada bidang vertikal,
     radiasi dari GHI dengan posisi matahari, pemisahan langsung-difus Erbs dkk. (1982) dan langit isotropik;
  2. penghuni = jumlah orang x 75 W sensibel per orang (kerja kantor ringan, ASHRAE Fundamentals bab 18);
  3. peralatan dan lampu = W/m2 x luas lantai, 20 % di luar jam kerja.
- Field baru di `BuildingParams` dan setelan bangunan (`config_models.py`, `config_service.py`):
  `window_area_m2`, `window_azimuth_deg`, `window_shading_factor`, `people_count`,
  `sensible_w_per_person`, `equipment_w_m2`, `equipment_offhours_fraction`.
- Semua default nol, jadi hasil lama tidak berubah sampai setelan zona diisi.
  Jumlah orang dari adaptor/L0 (`occupancy_level`) dipakai bila `people_count` > 0.
- Catatan penting: lapisan konfigurasi menimpa `building` di payload dengan setelan zona.
  Parameter KRKE harus diisi lewat setelan zona (floor2_a), bukan lewat payload.

## Usulan nilai ruang KRKE (dugaan literatur, perlu persetujuan pembimbing)
| Parameter | Nilai | Sumber |
|---|---|---|
| Luas lantai | 100,8 m2 (12 x 8,4) | survei 2 Nov |
| Luas jendela | 3,08 m2 (10 x 0,75 x 0,41) | survei 2 Nov |
| Arah jendela | 270° (barat) | survei |
| SHGC kaca bening 5 mm | 0,8 | ASHRAE Fundamentals, kaca bening tunggal |
| Orang | 10 saat jam kerja | keterangan pengguna |
| Peralatan + lampu | 15 W/m2 (uji 10-25) | dugaan kantor |

## Hasil profil (iklim Oktober 2025 dari NASA, karena GHI 2026 hanya valid sampai 30 Agu)
Hari kerja, rata-rata per jam
- Puncak total ±3,0 kW sekitar pukul 12-13, rata-rata 08-15 ±2,8 kW, di luar jam kerja ±0,3 kW.
- Porsi jam kerja 08-15 kira-kira surya 20 %, orang 26 %, peralatan 53 %.
- Surya maksimum satu jam di Oktober 2025 ±1,0 kW.
- Energi panas per hari kerja ±30 kWh.
- Peralatan 10 / 15 / 25 W/m2 memberi 1,0 / 1,5 / 2,5 kW, jadi peralatan adalah ketidakpastian terbesar.

Dibanding asumsi lama 0,8 kW konstan, beban jam kerja sekitar 3,5 kali lebih besar dan malam
sekitar 2,5 kali lebih kecil. Model termal engine (R, C) tetap belum dikalibrasi (3.15, 3.40), jadi
angka ini belum boleh dipakai untuk klaim penghematan.

## Tes
`tests/test_heat_gains.py` (5 tes): default nol, jendela barat terkena matahari sore bukan pagi,
jumlah tiga sumber, jumlah orang terukur menggantikan nilai rancangan, dan simulator butuh
pendinginan lebih besar saat sumber panas aktif.
