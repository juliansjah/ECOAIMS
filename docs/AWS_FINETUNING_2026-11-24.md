# Data AWS BRIN Puspiptek dan fine-tuning (24 Nov 2026)

## Data
AWS BTN-2 BRIN Puspiptek, per jam, 19 Nov 2024 - 8 Nov 2026 (17.272 jam). -9999 = hilang, 4,4 %, sebagian besar
Nov 2024 - Feb 2025 (celah terpanjang 358 jam, Jan 2025). Sejak Mar 2025 kelengkapan >= 99 %.
Periode logger (12 Okt - 8 Nov 2026) lengkap 96,8 %. Cap waktu = akhir jam, digeser -1 jam.

## Perbandingan dengan NASA POWER
NASA rata-rata 2,5 °C LEBIH DINGIN dari AWS (MAE 2,65 °C, r 0,85), konsisten tiap triwulan (2,0-3,5 °C),
paling besar siang-sore (-3,6 °C) dan hampir nol pukul 07-08. Radiasi AWS rata-rata 90 W/m2 vs NASA 189 W/m2
(r 0,77): perlu dicek apakah sensor radiasi AWS terhalang/kotor. Tekanan NASA 3,3 kPa lebih rendah (elevasi sel).
Artinya: angka MAE model suhu pada uji NASA (0,45 °C) tidak berlaku langsung untuk cuaca lokal.

## Fine-tuning (arahan pembimbing: AWS 2025 fine-tuning, AWS 2026 uji)
python -m weather.aws_hourly_export --xlsx <AWS.xlsx> --out aws_serpong_hourly.csv
python -m ai_forecast.finetune.aws_finetune --aws aws_serpong_hourly.csv --nasa S_2025_2026_ekstensi.csv
Metode utama: model sisa (LightGBM) per horizon di atas model dasar NASA. Pembanding: MOS linear.
Uji coba LightGBM (sandbox), MAE AWS 2026:
| | tanpa | MOS | residual | baseline jam-sama-kemarin |
|---|---|---|---|---|
| nowcast | 1,288 | 1,179 | 1,016 | 1,128 |
| dayahead | 1,302 | 1,202 | 1,146 | 1,128 |
Model latih dari nol hanya dengan AWS 2025: 1,47 / 1,41 (lebih buruk). Cuaca lokal jauh lebih berisik dari NASA,
jadi baseline jam-sama-kemarin di AWS jauh lebih sulit dikalahkan pada horizon panjang.

## Model termal ruang dengan AWS
Dua simpul dikalibrasi ulang dengan AWS: uji 0,64 K (NASA 0,71 K). Parameter `--params krke_aws`.
