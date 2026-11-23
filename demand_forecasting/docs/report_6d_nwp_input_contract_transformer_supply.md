# Report Tahap 6D-B — NWP Input Contract for Transformer Supply Forecasting

## 1. Tujuan

Tahap ini menetapkan kontrak input NWP untuk rencana pengembangan Transformer + NWP pada PV-WT Supply Forecasting.

Tahap ini belum melakukan training Transformer, belum membuat prediction artifact, belum membuat metrics, dan belum mengubah endpoint, leaderboard, manifest, atau Frontend.

## 2. Latar Belakang

Transformer + NWP membutuhkan definisi input cuaca masa depan yang eksplisit.

Tanpa kontrak NWP, model berisiko memakai weather actual dari periode test sebagai input future weather. Hal tersebut dapat menyebabkan data leakage dan membuat hasil evaluasi tidak valid secara metodologis.

## 3. Status Saat Ini

Hasil Tahap 6D-A menunjukkan:

- dependency dasar tersedia: `torch`, `numpy`, `pandas`, `sklearn`
- belum ada artifact NWP forecast resmi
- yang tersedia baru weather upload staging dan manifest
- Transformer belum boleh dilatih sebelum kontrak NWP ditetapkan

## 4. Definisi NWP

Dalam konteks ini, NWP berarti Numerical Weather Prediction atau forecast cuaca masa depan yang tersedia sebelum waktu prediksi dilakukan.

NWP berbeda dari weather actual historical.

NWP boleh berasal dari:

- provider forecast cuaca resmi
- file forecast eksternal
- scenario forecast yang diberi label eksplisit
- synthetic forecast untuk eksperimen, dengan catatan metodologis

## 5. Prinsip Anti-Leakage

Kontrak ini menetapkan prinsip berikut:

1. Transformer tidak boleh menggunakan weather actual masa depan sebagai input forecast.
2. Weather actual dari periode test hanya boleh dipakai sebagai target/evaluasi atau historical lag yang sudah tersedia sebelum prediksi.
3. Jika future weather digunakan sebagai input, sumbernya harus NWP forecast, bukan actual observation.
4. Semua file synthetic/scenario forecast harus diberi label eksplisit agar tidak disalahartikan sebagai actual NWP production.
5. Evaluation report harus mencatat apakah input NWP adalah real forecast, scenario forecast, atau synthetic forecast.

## 6. Horizon Forecast

Kontrak awal menetapkan horizon NWP sebagai:

- horizon minimal: 1 hari ke depan
- horizon eksperimen awal: 1-step daily forecast
- horizon lanjutan: dapat diperluas ke 7 hari atau 30 hari setelah pipeline dasar valid

Tahap awal Transformer direkomendasikan melakukan one-step daily prediction terlebih dahulu agar sebanding dengan pipeline supply forecasting existing.

## 7. Temporal Resolution

Resolusi minimum NWP untuk supply forecasting:

- daily aggregated forecast

Resolusi yang boleh diterima:

- hourly forecast yang kemudian diagregasi menjadi daily
- daily forecast langsung

Jika input hourly digunakan, agregasi harus menghasilkan daily features yang konsisten dengan canonical supply/weather pipeline.

## 8. Kolom Wajib NWP Daily

NWP daily contract minimal:

- `date`
- `ghi_daily_forecast`
- `ghi_mean_forecast`
- `ghi_max_forecast`
- `temperature_mean_forecast`
- `temperature_max_forecast`
- `temperature_min_forecast`
- `humidity_mean_forecast`
- `wind_speed_mean_forecast`
- `wind_speed_max_forecast`
- `wind_speed_min_forecast`

## 9. Kolom Metadata

Kolom metadata yang direkomendasikan:

- `forecast_issue_time`
- `forecast_horizon_days`
- `source`
- `station_id`
- `provider`
- `scenario_id`
- `is_synthetic`

Kolom ini penting untuk membedakan real NWP, scenario forecast, dan synthetic forecast.

## 10. Satuan

Satuan yang digunakan:

- GHI daily: Wh/m² per hari
- GHI mean/max: W/m²
- temperature: °C
- humidity: %
- wind speed: m/s

Satuan harus konsisten dengan canonical supply/weather pipeline.

## 11. Validasi Data

File NWP daily harus lolos validasi berikut:

- kolom wajib lengkap
- `date` dapat di-parse sebagai tanggal
- tidak ada duplicate date
- tidak ada missing value pada kolom wajib
- semua numeric feature finite
- horizon tidak negatif
- `forecast_issue_time` lebih kecil atau sama dengan tanggal forecast sesuai horizon
- tidak ada indikasi penggunaan actual future weather sebagai forecast

## 12. Format File

Format file awal:

CSV.

Lokasi staging yang direkomendasikan:

`output/tmp/nwp_contract/`

Artifact production belum dibuat pada tahap ini.

## 13. Mapping ke Transformer Input

Transformer input awal dapat terdiri dari:

1. Historical lookback features dari supply forecasting existing.
2. Optional NWP daily forecast untuk target date.
3. Calendar features yang tidak menyebabkan leakage.

Input awal yang direkomendasikan:

- lookback window: 30 hari
- historical feature size: 35
- NWP feature vector: sesuai kontrak NWP daily
- target: PV dan WT terpisah

## 14. Output Transformer

Output yang direkomendasikan untuk tahap awal:

- `pv_transformer_pred`
- `wt_transformer_pred`
- `total_transformer_pred`

Total dihitung dari:

`pv_transformer_pred + wt_transformer_pred`

## 15. Batasan Tahap Ini

Tahap ini tidak melakukan:

- training Transformer
- pembuatan artifact prediction
- pembuatan metrics
- perubahan production model
- perubahan endpoint
- perubahan leaderboard
- perubahan manifest
- perubahan Frontend

## 16. Rekomendasi Tahap Berikutnya

Tahap berikutnya adalah:

`6D-C — NWP Contract Validator Dry-run`

Tahap 6D-C perlu membuat validator untuk file NWP daily contract dan menjalankan dry-run pada sample/synthetic NWP file.

## 17. Verdict

PASS — kontrak input NWP untuk Transformer Supply Forecasting ditetapkan.

Transformer training tetap ditahan sampai validator NWP dry-run selesai dan risiko leakage dapat dikendalikan.
