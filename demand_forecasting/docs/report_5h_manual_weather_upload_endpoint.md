# Report Tahap 5H-C — Manual Weather Upload Validation Endpoint

## 1. Tujuan

Tahap ini menambahkan endpoint Backend untuk validasi upload manual CSV cuaca aktual pada modul Supply Forecasting.

Endpoint ini hanya melakukan validasi dan staging. Endpoint tidak mengubah production artifacts.

## 2. Endpoint Baru

Endpoint:

`POST /api/v1/forecast/supply/weather/upload/validate`

Endpoint menerima file CSV manual upload dan parameter `station_id`.

## 3. Format CSV yang Didukung

Format tahap awal mengikuti NASA POWER-compatible CSV.

Kolom wajib minimal:

- `YEAR`
- `MO`
- `DY`
- `HR`
- `ALLSKY_SFC_SW_DWN`
- `T2M`
- `RH2M`
- `WS10M`

Kolom ini dipetakan ke canonical weather:

- `timestamp`
- `source`
- `station_id`
- `ghi`
- `temperature`
- `humidity`
- `wind_speed`

## 4. Staging Output

Upload disimpan ke staging:

- `supply_forecasting/staging/weather_uploads/raw/`
- `supply_forecasting/staging/weather_uploads/canonical_hourly/`
- `supply_forecasting/staging/weather_uploads/daily/`

Production artifacts tidak disentuh.

## 5. Validasi

Endpoint melakukan:

- validasi ekstensi `.csv`
- validasi file tidak kosong
- validasi ukuran maksimum 20 MB
- normalisasi memakai loader supply existing
- agregasi ke daily weather
- report daily weather
- flag `ready_for_rolling_30d`

## 6. Runtime Test

Runtime test dilakukan menggunakan sample 40 hari dari `S_2006_2024.csv`.

Hasil validasi:

- canonical hourly: 960 baris × 7 kolom
- daily weather: 40 baris × 13 kolom
- source: `MANUAL_UPLOAD`
- station_id: `MANUAL_TEST`
- duplicate daily dates: 0
- nulls: 0
- ready_for_rolling_30d: true
- production artifacts tidak disentuh

## 7. Catatan

Endpoint ini belum menjalankan inference atau retraining. Endpoint hanya menyiapkan jalur upload manual yang aman untuk tahap berikutnya.

AWS channel tetap memakai route existing `/api/v1/weather/aws/...` dan akan disambungkan ke canonical supply weather pada tahap lanjutan.

## 8. Verdict

PASS — Manual weather upload validation endpoint tersedia dan aman untuk staging data cuaca aktual tanpa mengubah production artifacts.
