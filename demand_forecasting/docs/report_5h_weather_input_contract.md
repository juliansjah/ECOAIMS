# Report Tahap 5H — Weather Input Channel Contract

## 1. Tujuan

Tahap ini mendefinisikan kontrak awal untuk dua saluran input data cuaca pada modul Supply Forecasting:

1. Manual upload file data cuaca aktual.
2. Future channel dari Automatic Weather Station (AWS).

Dokumen ini belum mengimplementasikan endpoint upload. Tujuannya adalah menetapkan kontrak data, staging, validasi, dan batasan agar implementasi berikutnya aman.

## 2. Latar Belakang

Pipeline Supply Forecasting saat ini menggunakan data cuaca historis dari `S_2006_2024.csv`. Loader existing menormalisasi CSV sumber ke canonical hourly weather, kemudian mengagregasi data menjadi daily weather.

Target model saat ini masih `physical_estimate`, bukan actual production. Dengan demikian data cuaca digunakan untuk membentuk physical supply target dan fitur model forecasting.

## 3. Format Input Manual Upload

Format manual upload tahap awal mengikuti format NASA POWER yang sudah kompatibel dengan loader existing.

Kolom wajib minimal:

- `YEAR`
- `MO`
- `DY`
- `HR`
- `ALLSKY_SFC_SW_DWN`
- `T2M`
- `RH2M`
- `WS10M`

Kolom optional yang boleh ikut:

- `PRECTOTCORR`
- `PS`
- `WS50M`
- `WD10M`
- `WD50M`
- `CLRSKY_SFC_SW_DWN`
- `ALLSKY_SFC_SW_DNI`
- `ALLSKY_SFC_SW_DIFF`

## 4. Mapping ke Canonical Hourly

Mapping input ke canonical hourly:

| Input | Canonical |
|---|---|
| `YEAR`, `MO`, `DY`, `HR` | `timestamp` |
| `ALLSKY_SFC_SW_DWN` | `ghi` |
| `T2M` | `temperature` |
| `RH2M` | `humidity` |
| `WS10M` | `wind_speed` |

Canonical hourly output:

- `timestamp`
- `source`
- `station_id`
- `ghi`
- `temperature`
- `humidity`
- `wind_speed`

Untuk manual upload, `source` diset sebagai `MANUAL_UPLOAD`. Untuk AWS channel, `source` diset sebagai `AWS`.

## 5. Daily Weather Output

Canonical hourly diagregasi menjadi daily weather dengan kolom:

- `date`
- `ghi_daily`
- `ghi_mean`
- `ghi_max`
- `temperature_mean`
- `temperature_max`
- `temperature_min`
- `humidity_mean`
- `wind_speed_mean`
- `wind_speed_max`
- `wind_speed_min`
- `ghi_daily_Wh_m2`
- `ghi_daily_kWh_m2`

Catatan satuan:

- `ghi_daily` = Wh/m²/hari
- `ghi_daily_Wh_m2` = alias eksplisit untuk `ghi_daily`
- `ghi_daily_kWh_m2` = `ghi_daily / 1000`

PV physical estimate wajib memakai `ghi_daily_kWh_m2`, bukan `ghi_daily` mentah.

## 6. Kebutuhan Rolling Window

Model supply forecasting menggunakan fitur rolling 3, 7, dan 30 hari. Oleh karena itu upload manual untuk inference yang lengkap harus menyediakan konteks historis minimal 30 hari sebelum tanggal prediksi.

Jika data kurang dari 30 hari, sistem boleh memvalidasi file tetapi tidak boleh langsung menganggap data siap untuk inference production.

## 7. Validasi Wajib

Validasi minimal:

- File dapat dibaca sebagai CSV.
- Kolom wajib tersedia.
- Timestamp valid.
- Tidak ada duplicate timestamp.
- Daily output tidak memiliki duplicate date.
- Missing values dilaporkan.
- Rentang tanggal dilaporkan.
- Jumlah baris hourly dan daily dilaporkan.
- Nilai GHI, temperatur, kelembapan, dan wind speed dapat dikonversi menjadi numerik.

## 8. Staging Policy

Upload manual tidak boleh langsung overwrite production artifacts.

File upload disimpan ke staging, misalnya:

- `supply_forecasting/staging/weather_uploads/raw/`
- `supply_forecasting/staging/weather_uploads/canonical_hourly/`
- `supply_forecasting/staging/weather_uploads/daily/`

Production artifacts hanya boleh diperbarui melalui tahap eksplisit dan tervalidasi.

## 9. AWS Channel

AWS channel belum diimplementasikan sebagai koneksi real-time. Untuk tahap awal, AWS dibuat sebagai adapter/stub yang menghasilkan format canonical hourly yang sama dengan manual upload.

Kontrak AWS canonical:

- `timestamp`
- `source = AWS`
- `station_id`
- `ghi`
- `temperature`
- `humidity`
- `wind_speed`

Dengan demikian, AWS dan upload manual dapat memakai pipeline validasi dan agregasi yang sama.

## 10. Timezone Caveat

Data NASA POWER saat ini diperlakukan sebagai UTC dan timestamp masih naive. Untuk integrasi AWS lokal, perlu keputusan eksplisit apakah timestamp AWS memakai UTC atau WIB/UTC+7.

Sebelum production final, timezone harus distandarkan agar agregasi harian tidak bergeser tanggal.

## 11. Leakage Guard

Target saat ini masih physical estimate. Kolom target fisik seperti `pv_physical_kWh_day`, `wt_physical_kWh_day`, `total_physical_supply_kWh_day`, dan rolling turunannya tidak boleh dipakai sebagai fitur model karena merupakan source data target dan berisiko leakage.

## 12. Rekomendasi Implementasi

Urutan implementasi yang direkomendasikan:

1. Endpoint backend untuk validasi upload manual CSV.
2. Penyimpanan file upload ke staging.
3. Normalisasi ke canonical hourly.
4. Agregasi ke daily weather.
5. Report validasi.
6. UI upload manual di Frontend.
7. AWS adapter/stub.
8. Baru kemudian inference/retraining workflow.

## 13. Verdict

PASS — Kontrak awal Weather Input Channel ditetapkan. Tahap berikutnya dapat mengimplementasikan endpoint backend untuk manual upload CSV ke staging tanpa mengubah production artifacts.
