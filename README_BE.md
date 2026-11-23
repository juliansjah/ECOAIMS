# ECOAIMS — Backend (BE v-4)

Dokumen ini khusus untuk **backend** (FastAPI) pada repo `ECOAIMS_Adv_BE v-4`. Panduan frontend (Dash) berada di repo `ECOAIMS_Adv_FE v-4`.

## Ringkasan fitur backend
- FastAPI API kanonik untuk FE: kontrak runtime, monitoring dashboard, precooling/LAEOPF, forecasting, dan optimizer dispatch.
- Optimizer dispatch async (`202 Accepted`) dengan **job status endpoint**:
  - `GET /ai/optimizer/jobs/{job_id}`
- Transparansi konfigurasi dispatch:
  - ACK dispatch mengembalikan `effective_optimizer_config` + `warnings` (audit trail clamp/normalisasi).
- Eksperimen DRL (safe, additive):
  - DRL tuner (meta-controller) untuk mengusulkan bobot objektif + shield: `POST /api/optimizer/tuner/suggest`
  - DRL policy proposer untuk mengusulkan aksi baterai + safety projection + fallback MILP: `POST /api/optimizer/policy/propose`
  - Snapshot audit tersimpan di job (`tuner_snapshot`, `policy_snapshot`) dan `effective_optimizer_config`.
- Guardrail baterai:
  - SoC dipaksa berada pada 20%–80% (clamp) melalui konfigurasi optimizer.
- Normalisasi casing payload dispatch (best-effort):
  - Backend dapat melakukan auto-fix casing key (mis. `hvac` → `HVAC`) dan menambahkan warning `PAYLOAD_CASE_NORMALIZED`.

## Dependencies

### Python packages
Instalasi dependensi Python:

```bash
make install
```

> **Catatan:** TensorFlow tidak wajib diinstal. Backend tetap dapat berjalan dengan conditional import. Fitur yang membutuhkan TensorFlow (misal model forecasting LSTM) akan menggunakan fallback secara otomatis. Jika ingin mengaktifkan model berbasis TensorFlow:
>
> ```bash
> # Pastikan NumPy versi 1.x (TensorFlow tidak kompatibel dengan NumPy 2.x)
> pip install "numpy<2"
> pip install tensorflow tf-keras
> ```
>
> Verifikasi instalasi:
> ```bash
> python -c "import tensorflow as tf; print('TF:', tf.__version__)"
> ```
>
> Lihat status ketersediaan model via endpoint: `GET /api/models/status`
## Endpoint penting
- Health: `GET /health`
- Auth (captcha + login):
  - `GET /api/auth/captcha`
  - `POST /api/auth/login`
- Startup info + kontrak:
  - `GET /api/startup-info`
  - `GET /api/contracts/index`
  - `GET /api/contracts/{manifest_id}`
- Dashboard (state/forecast/dispatch/kpi/health): `GET /dashboard/*`
- Optimizer dispatch:
  - `POST /ai/optimizer/dispatch`
  - `POST /ai/optimizer/dispatch/batch`
  - `POST /ai/optimizer/dispatch/reset`
  - `GET /ai/optimizer/jobs/{job_id}`
- Optimizer DRL (safe, additive):
  - `POST /api/optimizer/tuner/suggest`
  - `POST /api/optimizer/policy/propose`

## Forecasting

### Model yang tersedia

Backend mendukung beberapa model forecasting yang dipilih via parameter `model_type`:

| `model_type`  | Backend Aktual           | Ketersediaan LSTM | Keterangan |
|---------------|--------------------------|-------------------|------------|
| `"linear"`    | Linear Regression        | —                 | Cepat, tanpa dependensi tambahan |
| `"lstm"`      | LSTM (jika TF tersedia)  | ✅ (dengan TF)    | Akurat, memerlukan TensorFlow |
| `"auto"`      | LSTM → fallback Linear   | ✅ (dengan TF)    | Mencoba LSTM dulu, fallback jika gagal |
| `"ensemble"`  | DLinear + LightGBM       | —                 | Pre-trained, tanpa TensorFlow |

### Cek status LSTM

Gunakan endpoint berikut untuk mengecek apakah LSTM tersedia:

```bash
curl -s http://127.0.0.1:8008/api/models/status
```

Contoh respons jika LSTM tersedia:
```json
{
  "lstm_available": true,
  "tensorflow_version": "2.16.2",
  "keras_backend": "tf_keras",
  "fallback_reason": null,
  "recommended_model": "lstm"
}
```

Contoh respons jika LSTM tidak tersedia:
```json
{
  "lstm_available": false,
  "tensorflow_version": null,
  "keras_backend": null,
  "fallback_reason": "TensorFlow tidak terinstall...",
  "recommended_model": "linear"
}
```

### Fallback warning

Saat `model_type='lstm'` atau `'auto'` tetapi LSTM gagal dimuat, endpoint forecasting akan mengembalikan field `warning` tambahan:

```json
{
  "backend": "linear_sequence",
  "warning": "LSTM gagal dimuat, fallback ke Linear Regression...",
  ...
}
```

Frontend dapat menampilkan peringatan ini ke pengguna.

## Menjalankan backend (kanonik)
Install dependency (sekali saja):

```bash
make install
```

Jalankan backend kanonik (demo lane) pada port 8008:

```bash
make run-api API_PORT=8008
```

Verifikasi cepat:

```bash
curl -s http://127.0.0.1:8008/health
curl -s http://127.0.0.1:8008/api/startup-info
curl -s http://127.0.0.1:8008/api/contracts/index
```

### Menjalankan backend lokal (tanpa SSH tunnel)
Untuk menjalankan backend langsung tanpa SSH tunnel (cocok untuk development lokal):

```bash
python -m uvicorn api.qa_scorecard_fastapi:app --host 127.0.0.1 --port 8008 --reload
```

## Menjalankan backend (background + env persisten)
Mode ini menyimpan pidfile/log di `.run/` dan dapat menyimpan environment auth agar tidak hilang saat restart.

1) Install (sekali saja):

```bash
bash scripts/run_backend_server.sh install
```

2) Generate & simpan env auth (sekali, akan membuat `.run/backend.env` dengan permission ketat):

```bash
bash scripts/run_backend_server.sh bootstrap-env
```

3) Start/restart backend (script otomatis akan load `.run/backend.env` bila ada):

```bash
bash scripts/run_backend_server.sh start
bash scripts/run_backend_server.sh status
bash scripts/run_backend_server.sh logs
```

Verifikasi cepat:

```bash
curl -s http://127.0.0.1:8008/health
curl -s http://127.0.0.1:8008/api/auth/captcha | python -m json.tool
```

Catatan stabilitas:
- Hindari menjalankan lebih dari 1 proses uvicorn pada port yang sama (gejala: request kadang 200 kadang 404). Cek: `lsof -iTCP:8008 -sTCP:LISTEN -n -P`.

## Dispatch: pola pemakaian async + job observability
1) Submit dispatch:

```bash
curl -s -X POST "http://127.0.0.1:8008/ai/optimizer/dispatch" \
  -H "Content-Type: application/json" \
  -d '{
    "stream_id": "default",
    "optimizer_backend": "hybrid",
    "end_use_cols": ["HVAC", "Lighting", "Pump"],
    "demand_row": {"timestamp":"2026-04-02T03:00:00+00:00","HVAC":10,"Lighting":5,"Pump":2},
    "supply_row": {"timestamp":"2026-04-02T03:00:00+00:00","PV_potential_kWh":0,"WT_potential_kWh":0},
    "optimizer_config": {"grid_import_limit_kw": 80.0}
  }'
```

Response akan berisi `job_id`, `effective_optimizer_config`, dan `warnings` bila ada clamp/normalisasi.

2) Cek status job:

```bash
curl -s "http://127.0.0.1:8008/ai/optimizer/jobs/<job_id>"
```

3) Ambil hasil dispatch dari dashboard:

```bash
curl -s "http://127.0.0.1:8008/dashboard/dispatch?stream_id=default"
```

Pengaturan memori job (opsional):
- `ECOAIMS_OPTIMIZER_JOB_TTL_S` (default 1800)
- `ECOAIMS_OPTIMIZER_JOB_MAX_ITEMS` (default 1000)

## DRL (safe): tuner & policy proposer
Preview rekomendasi bobot objective (tuner) tanpa menjalankan dispatch:

```bash
curl -s -X POST "http://127.0.0.1:8008/api/optimizer/tuner/suggest" \
  -H "Content-Type: application/json" \
  -d '{
    "stream_id":"default",
    "optimizer_backend":"hybrid",
    "end_use_cols":["HVAC","Lighting","Pump"],
    "soc":0.55,
    "demand_total_kwh":80.0,
    "renewable_potential_kwh":20.0,
    "timestamp":"2026-04-07T06:45:00+00:00"
  }'
```

Preview aksi policy proposer (usulan vs hasil safety projection):

```bash
curl -s -X POST "http://127.0.0.1:8008/api/optimizer/policy/propose" \
  -H "Content-Type: application/json" \
  -d '{
    "stream_id":"default",
    "optimizer_backend":"hybrid",
    "end_use_cols":["HVAC","Lighting","Pump"],
    "soc":0.55,
    "demand_total_kwh":80.0,
    "renewable_potential_kwh":20.0,
    "timestamp":"2026-04-07T06:45:00+00:00"
  }'
```

## Testing & lint

```bash
make lint
make test
```

## Sensor Live (Energy) → Dashboard KPI
Backend menerima data energi realtime via endpoint sensor-push:
- `POST /api/sensors/energy-live` (atau scoped `/api/sensors/energy-live/{floor}/{zone}`)

Jika `ECOAIMS_DISABLE_LIVE_ENERGY_FILE=0` (live enabled), data ingest akan:
- Tersedia di `GET /api/energy-data` (untuk tab monitoring FE).
- Dipakai oleh `GET /dashboard/kpi` untuk menghitung `actual_kwh` (menjumlahkan `meter_kwh`/`consumption_kwh` dalam window), dan `window.end_ts` mengikuti timestamp record sensor terbaru.

Contoh uji cepat (jalankan BE dengan live enabled):

```bash
ECOAIMS_DISABLE_LIVE_ENERGY_FILE=0 make run-api API_PORT=8008
```

Kirim data (opsional simpan ke file agar persist setelah restart):

```bash
curl -s -X POST "http://127.0.0.1:8008/api/sensors/energy-live?stream_id=default&write_file=true" \
  -H "Content-Type: application/json" \
  -d '{
    "source":"manual_test",
    "records":[
      {"timestamp":"2026-04-07T06:45:00+00:00","meter_kwh":2.5},
      {"timestamp":"2026-04-07T06:50:00+00:00","meter_kwh":3.0}
    ]
  }'
```

Verifikasi KPI (pakai `tz=UTC` supaya window mudah dibaca):

```bash
curl -s "http://127.0.0.1:8008/dashboard/kpi?stream_id=default&tz=UTC" | python -m json.tool
```

Catatan untuk tab Monitoring (comparison):
- Jika muncul `Comparison degraded` dengan alasan `insufficient_history_for_comparison`, artinya `GET /api/energy-data` belum punya cukup record (minimal 12).
- Solusi: push minimal 12 record via `POST /api/sensors/energy-live?stream_id=...` (lihat contoh di atas) atau jalankan seeding script di `scripts/` pada lane dev/realtime.

## Troubleshooting

### LSTM selalu fallback ke Linear Regression

**Gejala:** Semua panggilan forecasting dengan `model_type='lstm'` atau `'auto'` mengembalikan `backend: "linear_sequence"` dan log menunjukkan `LSTM gagal dibangun`.

**Penyebab umum:**
1. **TensorFlow tidak terinstall** — Cek dengan `python -c "import tensorflow"`
2. **NumPy 2.x tidak kompatibel** — TensorFlow membutuhkan NumPy < 2.0
3. **Konflik protobuf** — Versi protobuf yang terlalu baru dapat menyebabkan crash

**Solusi:**
```bash
# 1. Uninstall versi lama
pip uninstall tensorflow tf-keras -y

# 2. Install NumPy 1.x
pip install "numpy<2"

# 3. Install TensorFlow kompatibel
pip install tensorflow tf-keras
```

**Verifikasi:**
```bash
python -c "import tensorflow as tf; print('OK:', tf.__version__)"
curl -s http://127.0.0.1:8008/api/models/status | python -m json.tool
```

### Fallback diam-diam (silent fallback)

Sebelum perbaikan, LSTM yang gagal akan fallback ke Linear Regression tanpa pemberitahuan eksplisit ke pengguna. Setelah perbaikan:

1. **Log backend** — Akan mencatat `LSTM gagal dibangun: ... Fallback ke Linear Regression` dengan level WARNING
2. **Response API** — Menyertakan field `warning` jika fallback terjadi
3. **Endpoint status** — `GET /api/models/status` menunjukkan ketersediaan LSTM secara real-time

## Riwayat Diskusi & Forensik
- Catatan diskusi/keputusan teknis: `docs/CATATAN_DISKUSI_CLI_BE_2026-03-26.md`
- Catatan ringkas diskusi 2026-04-08: integrasi DRL safe (tuner + policy proposer), observability snapshot, dan troubleshooting `Comparison degraded` (lihat bagian DRL dan Sensor Live di dokumen ini).
- Log health/kontrak demo lane (snapshot periodik): `.run/health_contract.demo8008.jsonl`
- Log backend terkini (untuk ops-watch): `.run/backend.log`
- Ringkasan operasional cepat:
  - `GET /ops/watch?tail=...&minutes=...`
  - `make ops-watch API_PORT=8008 TAIL=200 MINUTES=60`

## Log Maintenance

File log di direktori `.run/` (seperti `backend.log`, `frontend.log`, dll.) dapat membesar seiring waktu. Mekanisme rotasi otomatis telah disediakan untuk mencegah penggunaan disk berlebih.

### Cara kerja rotasi

- **Script rotasi:** [`scripts/rotate_logs.sh`](scripts/rotate_logs.sh)
- Setiap file `*.log` di dalam `.run/` (dan subdirektori) diperiksa ukurannya.
- Jika ukuran melebihi **100 MB**, file tersebut dipindahkan ke `logs/archive/` dengan nama `{filename}_YYYYMMDD_HHMMSS.log` dan file asli dikosongkan (truncate) — aman untuk file yang sedang ditulis oleh proses berjalan.
- File archive yang berusia lebih dari **90 hari** akan dihapus secara otomatis.

### Menjalankan rotasi secara manual

```bash
# Rotasi semua file log yang melebihi 100 MB
bash scripts/rotate_logs.sh

# Dry-run (lihat file yang akan dirotasi tanpa memindahkan)
bash scripts/rotate_logs.sh --dry-run

# Via run_backend_server.sh
bash scripts/run_backend_server.sh rotate-logs
```

### Rotasi terjadwal (cron)

Agar rotasi berjalan otomatis setiap hari pukul 02:00, tambahkan crontab berikut:

```bash
# Buka crontab editor
crontab -e

# Tambahkan baris berikut (sesuaikan path jika perlu):
0 2 * * * cd /path/to/ECOAIMS_Adv_BE_v-4 && bash scripts/rotate_logs.sh >> logs/rotate_logs.cron.log 2>&1
```

Atau jika menggunakan systemd timer, sesuaikan dengan environment masing-masing.
