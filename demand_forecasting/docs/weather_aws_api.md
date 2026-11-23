# Automatic Weather System (AWS) — API Documentation

> **⚠️ AWS ≠ Amazon Web Services**  
> Dalam konteks ECO-AIMS, **AWS** adalah singkatan dari **Automatic Weather System**, yaitu sistem stasiun cuaca otomatis lapangan yang mengirimkan data observasi meteorologi secara real-time.

---

## 1. Ringkasan Fungsi Endpoint

| Endpoint | Method | Fungsi |
|---|---|---|
| `/api/v1/weather/aws/ingest` | `POST` | Menerima satu observasi cuaca dari stasiun AWS, menjalankan normalisasi dan quality control, lalu menyimpannya ke database. |
| `/api/v1/weather/aws/latest` | `GET` | Mengembalikan *n* observasi terbaru untuk suatu stasiun, diurutkan dari yang terbaru. |
| `/api/v1/weather/aws/range` | `GET` | Mengembalikan observasi untuk suatu stasiun dalam rentang waktu tertentu, diurutkan ascending. |
| `/api/v1/weather/aws/daily` | `GET` | Menghasilkan agregasi harian (statistik + GHI kumulatif) untuk suatu stasiun pada tanggal tertentu. |

Keempat endpoint terdaftar di router `APIRouter(prefix="/api/v1/weather/aws", tags=["weather-aws"])`.

---

## 2. POST /api/v1/weather/aws/ingest

### Deskripsi
Menerima payload AWS, melakukan normalisasi (*solar_radiation* → *ghi*), menjalankan quality control, dan menyimpan hasilnya. Duplikat berdasarkan `(station_id, timestamp)` akan di-*update* di tempat (idempoten).

### Request Body (JSON)

| Field | Tipe | Wajib | Deskripsi |
|---|---|---|---|
| `station_id` | `string` | Ya | Identitas stasiun (min 1 karakter, tidak boleh spasi saja) |
| `timestamp` | `string` (ISO-8601) | Ya | Waktu observasi (sebaiknya *timezone-aware*) |
| `temperature` | `float` | Tidak | Suhu udara (°C) |
| `humidity` | `float` | Tidak | Kelembaban relatif (%) |
| `pressure` | `float` | Tidak | Tekanan atmosfer (hPa) |
| `solar_radiation` | `float` | Tidak | Radiasi matahari / GHI (W/m²) |
| `wind_speed` | `float` | Tidak | Kecepatan angin (m/s) |
| `wind_direction` | `float` | Tidak | Arah angin (derajat dari utara, 0–360) |
| `rainfall` | `float` | Tidak | Curah hujan (mm) |
| `battery_voltage` | `float` | Tidak | Tegangan baterai stasiun (V) |

### Contoh Payload Valid

```json
{
  "station_id": "AWS001",
  "timestamp": "2026-05-13T08:00:00+07:00",
  "temperature": 28.5,
  "humidity": 78.0,
  "pressure": 1009.3,
  "solar_radiation": 650.0,
  "wind_speed": 3.2,
  "wind_direction": 180.0,
  "rainfall": 0.0,
  "battery_voltage": 12.5
}
```

### Contoh Response Sukses (HTTP 200)

```json
{
  "ok": true,
  "id": 1,
  "station_id": "AWS001",
  "timestamp": "2026-05-13T08:00:00+07:00",
  "quality_flag": "good",
  "quality_messages": []
}
```

### Contoh Response dengan quality_flag="bad" (HTTP 200)

Payload dengan humidity di luar rentang 0–100% tetap diterima (HTTP 200), tetapi diberi tanda `quality_flag="bad"`:

```json
{
  "ok": true,
  "id": 2,
  "station_id": "AWS001",
  "timestamp": "2026-05-13T08:00:00+07:00",
  "quality_flag": "bad",
  "quality_messages": [
    "humidity out of range 0-100% (150.00%) — bad"
  ]
}
```

### Contoh cURL

```bash
curl -X POST http://localhost:8000/api/v1/weather/aws/ingest \
  -H "Content-Type: application/json" \
  -d '{
    "station_id": "AWS001",
    "timestamp": "2026-05-13T08:00:00+07:00",
    "temperature": 28.5,
    "humidity": 78.0,
    "pressure": 1009.3,
    "solar_radiation": 650.0,
    "wind_speed": 3.2,
    "wind_direction": 180.0,
    "rainfall": 0.0,
    "battery_voltage": 12.5
  }'
```

---

## 3. GET /api/v1/weather/aws/latest

### Deskripsi
Mengembalikan sejumlah observasi terbaru untuk suatu stasiun, diurutkan dari timestamp terbaru ke terlama.

### Query Parameters

| Parameter | Tipe | Wajib | Default | Deskripsi |
|---|---|---|---|---|
| `station_id` | `string` | Ya | — | Identitas stasiun (min 1 karakter) |
| `limit` | `integer` | Tidak | `1` | Jumlah maksimal record (1–500) |

### Contoh Response (HTTP 200)

```json
{
  "ok": true,
  "station_id": "AWS001",
  "count": 2,
  "data": [
    {
      "id": 3,
      "station_id": "AWS001",
      "timestamp": "2026-05-13T14:00:00+07:00",
      "source": "automatic_weather_system",
      "temperature": 28.0,
      "humidity": 78.0,
      "pressure": 1009.3,
      "ghi": 650.0,
      "wind_speed": 3.2,
      "wind_direction": 180.0,
      "rainfall": 0.0,
      "battery_voltage": 12.5,
      "quality_flag": "good",
      "quality_messages": [],
      "created_at": "2026-05-13T14:00:00+07:00"
    },
    {
      "id": 2,
      "station_id": "AWS001",
      "timestamp": "2026-05-13T13:00:00+07:00",
      "source": "automatic_weather_system",
      "temperature": 27.0,
      "humidity": 78.0,
      "pressure": 1009.3,
      "ghi": 650.0,
      "wind_speed": 3.2,
      "wind_direction": 180.0,
      "rainfall": 0.0,
      "battery_voltage": 12.5,
      "quality_flag": "good",
      "quality_messages": [],
      "created_at": "2026-05-13T14:00:00+07:00"
    }
  ]
}
```

### Contoh cURL

```bash
curl "http://localhost:8000/api/v1/weather/aws/latest?station_id=AWS001&limit=1"
```

---

## 4. GET /api/v1/weather/aws/range

### Deskripsi
Mengembalikan semua observasi untuk suatu stasiun dalam rentang waktu tertentu, diurutkan ascending (terlama ke terbaru).

### Query Parameters

| Parameter | Tipe | Wajib | Deskripsi |
|---|---|---|---|
| `station_id` | `string` | Ya | Identitas stasiun (min 1 karakter) |
| `start` | `string` (ISO-8601) | Ya | Awal rentang waktu (inklusif) |
| `end` | `string` (ISO-8601) | Ya | Akhir rentang waktu (inklusif) |

### Contoh Response (HTTP 200)

```json
{
  "ok": true,
  "station_id": "AWS001",
  "start": "2026-05-13T12:30:00+07:00",
  "end": "2026-05-13T14:30:00+07:00",
  "count": 2,
  "data": [
    {
      "id": 2,
      "station_id": "AWS001",
      "timestamp": "2026-05-13T13:00:00+07:00",
      "source": "automatic_weather_system",
      "temperature": 26.0,
      "humidity": 78.0,
      "pressure": 1009.3,
      "ghi": 650.0,
      "wind_speed": 3.2,
      "wind_direction": 180.0,
      "rainfall": 0.0,
      "battery_voltage": 12.5,
      "quality_flag": "good",
      "quality_messages": [],
      "created_at": "2026-05-13T14:00:00+07:00"
    },
    {
      "id": 3,
      "station_id": "AWS001",
      "timestamp": "2026-05-13T14:00:00+07:00",
      "source": "automatic_weather_system",
      "temperature": 27.0,
      "humidity": 78.0,
      "pressure": 1009.3,
      "ghi": 650.0,
      "wind_speed": 3.2,
      "wind_direction": 180.0,
      "rainfall": 0.0,
      "battery_voltage": 12.5,
      "quality_flag": "good",
      "quality_messages": [],
      "created_at": "2026-05-13T14:00:00+07:00"
    }
  ]
}
```

### Contoh cURL

```bash
curl "http://localhost:8000/api/v1/weather/aws/range?station_id=AWS001&start=2026-05-13T12:30:00%2B07:00&end=2026-05-13T14:30:00%2B07:00"
```

---

## 5. Aturan Deduplikasi

Deduplikasi dilakukan berdasarkan pasangan `(station_id, timestamp)`:

1. Saat menerima payload baru, store layer melakukan pencarian data existing dengan `station_id` dan `timestamp` yang sama.
2. Jika ditemukan data existing:
   - Semua kolom observasi (temperature, humidity, dll.) di-*overwrite* dengan nilai baru.
   - Kolom `created_at` tetap (tidak diubah).
3. Jika tidak ditemukan data existing:
   - Data baru di-insert sebagai row baru.
4. Hasil akhir: **tidak pernah ada duplikat row** untuk pasangan `(station_id, timestamp)` yang sama.

Strategi ini disebut **upsert‑by‑return**: idempoten, aman untuk pengiriman ulang data.

---

## 6. Aturan Quality Control (QC) Awal

Quality control diterapkan pada setiap observasi setelah normalisasi:

1. **Structural checks** (selalu dijalankan):
   - `station_id` tidak boleh kosong.
   - `timestamp` tidak boleh `None`.

2. **Field-level range checks** (hanya jika nilai tidak `None`):
   - `ghi` < 0 → bad
   - `humidity` < 0 atau > 100 → bad
   - `wind_speed` < 0 → bad
   - `wind_direction` < 0 atau > 360 → bad
   - `pressure` < 500 atau > 1200 → bad; antara 800–1100 di luar rentang → suspect
   - `temperature` < -70 atau > 80 → bad; antara -50..60 di luar rentang → suspect
   - `rainfall` < 0 → bad

3. **Penentuan flag akhir**:
   - Jika tidak ada masalah → `quality_flag = "good"`
   - Jika hanya masalah *suspect* → `quality_flag = "suspect"`
   - Jika ada satu atau lebih masalah *bad* → `quality_flag = "bad"`

4. **Data bad tetap disimpan**: Observasi dengan `quality_flag="bad"` tidak ditolak. Data tetap masuk ke database dengan flag dan messages yang menjelaskan penyebabnya. Hal ini memungkinkan audit dan re-evaluasi di kemudian hari.

---

## 7. Catatan Penting

### 7.1 Integrasi Forecasting

Endpoint AWS ini **belum langsung menjalankan forecasting supply**. Fungsinya saat ini terbatas pada:
- Menerima data observasi AWS
- Menormalisasi dan melakukan quality control
- Menyimpan ke database
- Menyediakan query latest dan range

Integrasi forecasting supply energi PV/WT akan dilakukan pada **fase berikutnya** (Phase 1E dan seterusnya) melalui mekanisme:
- **Daily aggregation**: data AWS harian diagregasi menjadi input features harian.
- **Inference terjadwal**: model forecasting dijalankan secara periodik (misalnya setiap jam atau setiap hari) berdasarkan data agregat.

### 7.2 Idempotensi

Endpoint POST bersifat **idempoten** untuk pasangan `(station_id, timestamp)` yang sama. Mengirim ulang payload yang sama tidak akan membuat duplikat.

### 7.3 Timezone

Payload dapat menggunakan timezone *aware* atau *naive*. Sebaiknya gunakan timezone-aware (misal `+07:00` untuk WIB). Naive datetime diperlakukan sebagai UTC.

### 7.4 Partial Payload

Semua field meteorologi bersifat opsional (`null` = tidak ada data). Nilai `None` tidak dianggap error dan tidak masuk ke quality control.

---

## 8. GET /api/v1/weather/aws/daily — Daily Aggregation

### 8.1 Deskripsi

Mengagregasi observasi AWS harian untuk suatu stasiun pada tanggal tertentu. Endpoint ini menghitung statistik harian (mean, max, min) dan GHI harian (kWh/m²/hari) dari data observasi yang tersedia.

### 8.2 Query Parameters

| Parameter | Tipe | Wajib | Default | Deskripsi |
|---|---|---|---|---|
| `station_id` | `string` | Ya | — | Identitas stasiun |
| `date` | `string` (YYYY-MM-DD) | Ya | — | Tanggal agregasi (timezone WIB) |
| `include_bad` | `string` ("true"/"false") | Tidak | `"false"` | Jika `"true"`, observasi dengan `quality_flag="bad"` ikut dalam perhitungan statistik dan GHI |
| `expected_interval_minutes` | `integer` | Tidak | `60` | Interval sampling yang diharapkan (menit) untuk menghitung `coverage_ratio` |

### 8.3 Response Body

```json
{
  "status": "success",
  "date": "2026-05-13",
  "station_id": "AWS001",
  "records_total": 24,
  "records_good": 24,
  "records_bad": 0,
  "records_valid_used": 24,
  "sampling_density_ratio": 1.0,
  "day_coverage_ratio": 1.0,
  "day_status": "complete_day",
  "coverage_ratio": 1.0,
  "aggregation_status": "complete_day",
  "first_timestamp": "2026-05-13T00:00:00+07:00",
  "last_timestamp": "2026-05-13T23:00:00+07:00",
  "daily": {
    "temperature_mean": 28.5,
    "temperature_max": 32.0,
    "temperature_min": 25.0,
    "humidity_mean": 75.0,
    "pressure_mean": 1009.3,
    "wind_speed_mean": 3.2,
    "wind_direction_mean": 180.0,
    "rainfall_total": 0.0,
    "ghi_mean": 350.0,
    "ghi_daily": 4.2
  }
}
```

### 8.4 GHI Daily — Metode Integrasi

GHI harian dihitung menggunakan **left-hand Riemann sum** (aturan Riemann kiri):

Rumus untuk setiap interval antar-observasi berurutan:

```
ghi_interval_kWh = ghi_Wm2 × delta_hours / 1000
```

di mana:

- `ghi_Wm2`: nilai GHI dari observasi **pertama** dalam interval (left-hand rule)
- `delta_hours`: selisih waktu ke observasi berikutnya dalam jam

**Alur perhitungan:**

1. Data diurutkan berdasarkan `timestamp` ascending.
2. Untuk setiap pasangan observasi berurutan `(obs_i, obs_{i+1})`:
   - Hitung `delta_hours = (timestamp_{i+1} - timestamp_i) / timedelta(hours=1)`
   - Jika `delta_hours <= 0`, lewati (data tidak valid).
   - Jika `delta_hours > max_delta_hours`, gunakan `max_delta_hours` (clamping).
   - Kontribusi interval: `ghi_i × delta_hours_clamped / 1000`.
3. Observasi terakhir dalam hari **tidak** memiliki kontribusi (*no tail contribution*).
4. `ghi_daily` adalah jumlah seluruh kontribusi interval.
5. Jika hanya ada 0 atau 1 observasi, `ghi_daily = None`.

**Contoh:**

| Waktu | GHI (W/m²) | delta (jam) | delta_clamped | Kontribusi (kWh) |
|---|---|---|---|---|
| 08:00 | 600 | 1.0 (→09:00) | 1.0 | 600 × 1.0 / 1000 = 0.6 |
| 09:00 | 800 | 2.0 (→11:00) | 1.0 (clamped) | 800 × 1.0 / 1000 = 0.8 |
| 11:00 | 200 | — (terakhir) | — | 0 (no tail) |

**Total GHI harian = 0.6 + 0.8 = 1.4 kWh/m²**

### 8.5 Parameter `max_delta_hours`

Nilai `max_delta_hours` dikonfigurasi di `aws_aggregator.py` dengan default **1.0 jam**. Clamping ini mencegah interval data yang terlalu panjang (misalnya karena data hilang) memberikan kontribusi GHI yang tidak realistis.

### 8.6 Coverage Ratio — Dua Dimensi Kelengkapan Data

Mulai versi hardened, sistem membedakan **dua dimensi** kelengkapan data:

#### 8.6.1 `sampling_density_ratio` — Kerapatan Sampling dalam Rentang Observasi

Mengukur seberapa **rapat** observasi dalam rentang waktu antara first_timestamp dan last_timestamp.

```
time_span_minutes = (last_timestamp - first_timestamp).total_seconds() / 60
expected_in_span = time_span_minutes / expected_interval_minutes

if expected_in_span <= 0 atau records_valid_used < 2:
    sampling_density_ratio = 0.0
else:
    sampling_density_ratio = min(records_valid_used / expected_in_span, 1.0)
```

- `time_span_minutes`: selisih menit antara observasi pertama dan terakhir.
- `expected_interval_minutes`: parameter query (default `60` menit).
- `records_valid_used`: jumlah observasi valid yang digunakan.
- Hasil di-clamp ke maksimum 1.0.
- Jika hanya ada 0 atau 1 observasi valid, rasio = 0.0 (tidak cukup data untuk mengukur kerapatan).

**Contoh:** 12 observasi hourly dalam rentang 11 jam (660 menit) dengan `expected_interval_minutes=60`:
- `expected_in_span = 660 / 60 = 11`
- `density = 12 / 11 ≈ 1.09 → clamped to 1.0` (sangat rapat)

**Contoh:** 3 observasi dalam rentang 23 jam (1380 menit) dengan `expected_interval_minutes=60`:
- `expected_in_span = 1380 / 60 = 23`
- `density = 3 / 23 ≈ 0.13` (sangat jarang)

#### 8.6.2 `day_coverage_ratio` — Cakupan terhadap Satu Hari Penuh

Mengukur seberapa besar **cakupan** data terhadap satu hari penuh 24 jam (bukan hanya terhadap observed time span).

```
expected_daily = 1440 / expected_interval_minutes  # 1440 menit = 24 jam
day_coverage_ratio = min(records_valid_used / expected_daily, 1.0)
```

- `expected_daily`: jumlah observasi yang diharapkan dalam 24 jam penuh.
- `expected_interval_minutes`: parameter query (default `60` menit).
- `records_valid_used`: jumlah observasi valid yang digunakan.
- Hasil di-clamp ke maksimum 1.0.

**Contoh:** 12 observasi hourly (00:00–11:00) dengan `expected_interval_minutes=60`:
- `expected_daily = 1440 / 60 = 24`
- `day_coverage = 12 / 24 = 0.5` (hanya setengah hari)

**Contoh:** 24 observasi hourly (00:00–23:00) dengan `expected_interval_minutes=60`:
- `expected_daily = 24`
- `day_coverage = 24 / 24 = 1.0` (hari penuh)

#### 8.6.3 Perbedaan Utama

| Aspek | `sampling_density_ratio` | `day_coverage_ratio` |
|---|---|---|
| **Apa yang diukur?** | Kerapatan observasi dalam rentang yang tersedia | Cakupan terhadap 24 jam penuh |
| **Denominator** | `time_span_minutes / expected_interval_minutes` | `1440 / expected_interval_minutes` |
| **Fungsi** | Mendeteksi data yang jarang dalam rentang sempit | Mendeteksi data yang hanya mencakup sebagai hari |
| **Contoh rapat tapi setengah hari** | 1.0 (rapat dalam 11 jam) | 0.5 (hanya setengah hari) |
| **Contoh jarang tapi 24 jam** | 0.13 (jarang) | 0.125 (sedikit) |

### 8.7 `day_status` — Aturan Final `complete_day` / `partial_day`

Sistem menggunakan **tiga kondisi** secara bersamaan untuk menentukan apakah suatu hari *complete*:

| Kondisi | Threshold | Keterangan |
|---|---|---|
| `day_coverage_ratio >= complete_day_threshold` | ≥ 0.8 | Cakupan terhadap 24 jam memadai |
| `sampling_density_ratio >= sampling_density_threshold` | ≥ 0.8 | Sampling dalam rentang rapat |
| `records_valid_used >= min_obs_threshold` | ≥ 2 | Minimal 2 observasi untuk integrasi GHI |

Jika **semua** kondisi terpenuhi → `day_status = "complete_day"`.

Jika **satu atau lebih** kondisi tidak terpenuhi → `day_status = "partial_day"`.

Jika `records_total == 0` → `day_status = "no_data"`.

**Contoh skenario:**

| Skenario | day_coverage | sampling_density | valid_obs | `day_status` |
|---|---|---|---|---|
| 24 obs hourly (00–23) | 1.0 | 1.0 | 24 | `complete_day` |
| 12 obs hourly (00–11) | 0.5 | 1.0 | 12 | `partial_day` |
| 12 obs hourly (00–23) + jarak 2 jam | 0.5 | 0.5 | 12 | `partial_day` |
| 3 obs (00, 12, 23) | 0.125 | 0.13 | 3 | `partial_day` |
| 1 obs | 0.042 | 0.0 | 1 | `partial_day` |
| 0 obs | 0.0 | 0.0 | 0 | `no_data` |

### 8.8 GHI Daily pada `partial_day`

Jika `day_status = "partial_day"`, nilai `ghi_daily` tetap dihitung dan dikembalikan. Namun, nilai tersebut adalah **nilai sementara/parsial** yang hanya mencakup rentang waktu data yang tersedia. Nilai ini dapat digunakan untuk estimasi sementara, tetapi **tidak boleh** digunakan sebagai input final untuk model forecasting supply tanpa verifikasi lebih lanjut.

Keputusan untuk menggunakan atau mengabaikan `ghi_daily` pada `partial_day` sepenuhnya ada di pihak pengguna (*caller*). Aggregator hanya melaporkan status — tidak memfilter atau membatalkan data.

### 8.9 Quality Flag Handling

Parameter `include_bad` mengontrol apakah observasi dengan `quality_flag="bad"` disertakan:

| include_bad | records_total | records_good | records_bad | Statistik & GHI |
|---|---|---|---|---|
| `false` (default) | Semua data | Hanya `good` + `suspect` | `bad` count | Hitung dari `good` + `suspect` |
| `true` | Semua data | Hanya `good` + `suspect` | `bad` count | Hitung dari semua data |

Counter `records_total`, `records_good`, dan `records_bad` selalu mencerminkan seluruh data di database tanpa filter.
