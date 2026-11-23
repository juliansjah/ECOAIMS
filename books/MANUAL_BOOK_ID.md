# MANUAL BOOK (ID) — Operasional & Stabilitas ECO-AIMS (BE+FE)

Dokumen ini adalah panduan operasional untuk memastikan sistem ECO-AIMS stabil saat demo/rilis maupun saat berjalan dengan data realtime dari sensor.

## 1. Tujuan & Prinsip

### 1.1 Tujuan
- Menjaga demo/rilis selalu predictable (stabil, tidak bergantung sensor).
- Mencegah mismatch kontrak FE↔BE (drift endpoint, schema, hash).
- Memudahkan tracing saat ada mismatch (apakah BE berubah atau FE belum refresh).
- Menjaga lane realtime stabil tanpa mengganggu demo lane.

### 1.2 Prinsip utama stabilitas
- Pisahkan lane: demo/kanonik vs realtime/dev.
- Jalankan demo lane sebagai always-on (BE 8008) + watcher kontrak.
- Jalankan sensor-bridge terisolasi di lane realtime (tidak mengubah demo output).
- Jadikan `make release-check` sebagai checklist wajib sebelum demo/uji.

## 2. Konsep Lane (Wajib Dipahami)

### 2.1 Lane Demo/Kanonik (stabil)
- Backend: `http://127.0.0.1:8008`
- Tujuan: demo/rilis predictable.
- Mode demo: pembacaan file live dimatikan agar data demo tidak “ketabrak” sensor:
  - `ECOAIMS_DISABLE_LIVE_ENERGY_FILE=1`

### 2.2 Lane Realtime/Dev (sensor & eksperimen)
- Backend: `http://127.0.0.1:8009` (atau port lain sesuai kebutuhan)
- Tujuan: integrasi sensor, eksperimen, dan debugging tanpa mengganggu demo lane.

## 3. Perintah Operasional (Ringkas)

### 3.0 Menjalankan Sistem (tanpa `launchd`)
Pilih salah satu mode berikut (jangan dicampur dalam 1 sesi).

Install dependency (sekali saja):

```bash
make install
```

Opsional (1 command, bisa dijalankan dari direktori mana saja):

```bash
make -C "/Users/juliansyah/Documents/UNDIP/Disertasi/4. Apps/pythonProject/ECO_AIMS/ECOAIMS_Adv_BE v-4" stack-up API_PORT=8008 FE_REPO="/Users/juliansyah/Documents/UNDIP/Disertasi/4. Apps/pythonProject/ECO_AIMS/ECOAIMS_Adv_FE v-2"
```

Opsional (menjalankan FE dari direktori mana saja, repo FE terpisah):

```bash
make -C "/Users/juliansyah/Documents/UNDIP/Disertasi/4. Apps/pythonProject/ECO_AIMS/ECOAIMS_Adv_FE v-4" doctor-stack BACKEND="http://127.0.0.1:8008" && \
make -C "/Users/juliansyah/Documents/UNDIP/Disertasi/4. Apps/pythonProject/ECO_AIMS/ECOAIMS_Adv_FE v-4" run-frontend-canonical ECOAIMS_API_BASE_URL_CANONICAL="http://127.0.0.1:8008"
```

#### 3.0.A Foreground (manual, 2 terminal)
Mode ini cocok untuk development harian atau uji cepat.

Terminal 1 — jalankan backend kanonik (demo lane, port 8008):

```bash
make run-api API_PORT=8008
```

Terminal 2 — jalankan frontend kanonik (Dash) yang mengarah ke backend di atas (pastikan path FE di-quote bila mengandung spasi):

```bash
make fe-run-canonical API_PORT=8008
```

Jika repo FE bukan di path default, override `FE_REPO`:

```bash
make fe-run-canonical API_PORT=8008 FE_REPO="/path/ke/ECOAIMS_Adv_FE v-4"
```

Verifikasi cepat:

```bash
curl -s http://127.0.0.1:8008/health
curl -s http://127.0.0.1:8050/__runtime
```

#### 3.0.B Background (one-command, pidfile di `.run/`)
Mode ini menyalakan BE + FE sekaligus sebagai proses background dan menyimpan pidfile/log ke `.run/`.

```bash
make stack-up API_PORT=8008
make stack-status API_PORT=8008
make stack-logs
```

Verifikasi cepat:

```bash
curl -s http://127.0.0.1:8008/health
curl -s http://127.0.0.1:8050/__runtime
```

Stop (mode background):

```bash
make stack-down API_PORT=8008
```

Persist env auth backend (disarankan untuk demo lane agar restart tidak mengubah kredensial/token signing):

```bash
bash scripts/run_backend_server.sh bootstrap-env
bash scripts/run_backend_server.sh restart
```

Catatan:
- File env tersimpan di `.run/backend.env` (permission ketat). Jangan commit file ini.
- Jika `GET /api/auth/captcha` kadang 200 kadang 404, biasanya ada lebih dari 1 proses yang listen di port yang sama. Cek: `lsof -iTCP:8008 -sTCP:LISTEN -n -P`.

Doctor stack (refresh registry/cache kontrak FE) saat ada perubahan endpoint/manifest:
- Perintah ini akan menghentikan FE pada port 8050 lalu menyalakan ulang FE setelah verifikasi.

```bash
make fe-doctor API_PORT=8008
```

### 3.0.2 Pemisahan Training & Testing (Dataset 2006–2024)
Dataset default di root repo:
- `D_2006_2024.csv` (demand) dan `S_2006_2024.csv` (supply), format time-series per jam (`YEAR, MO, DY, HR`).

Kebijakan split yang digunakan untuk time-series adalah chronological split (baris awal → training, baris akhir → testing) melalui:
- Skrip/fungsi: `ai_models/modeling.py` → `split_train_test(df, target_col, train_ratio=0.8)`
- Contoh pemakaian di pipeline AI: `pipelines/optimization.py` (argumen `--split-ratio`, default 0.8)

Komposisi split untuk dataset 2006–2024 dengan `train_ratio=0.8`:
- Training (80%): `2006-01-01 00:00` s/d `2021-03-14 23:00`
- Testing (20%): `2021-03-15 00:00` s/d `2024-12-31 23:00`

Catatan anti-leakage:
- Pastikan preprocessing yang melakukan fit statistik (mis. scaling/imputasi) hanya di training, lalu diterapkan ke testing.

Catatan multi-lantai (Precooling/Settings):
- `zone_id` yang digunakan untuk gedung 4 lantai: `floor{1..4}_{a|b|c}`.
- Definisi “Zone all” pada UI scope berarti memilih `A+B+C` pada lantai yang dipilih (bukan `floorX_all`).

### 3.0.1 Reports Bundle (Backend) — file siap unduh untuk analisis
Generate bundle CSV (output `output/reports/*.csv`):

```bash
make reports-bundle
```

List & download dari backend:

```bash
curl -s http://127.0.0.1:8008/api/reports/list
curl -L -o scenario_summary.csv http://127.0.0.1:8008/api/reports/download/scenario_summary.csv
```

### 3.1 Demo lane (8008) — Bekukan backend + watcher

Install & start (always-on backend + contract watcher):

```bash
make demo-install
```

Cek status:

```bash
make demo-status
```

Uninstall:

```bash
make demo-uninstall
```

Menjalankan FE demo (manual, saat diperlukan):

```bash
make -C "/Users/juliansyah/Documents/UNDIP/Disertasi/4. Apps/pythonProject/ECO_AIMS/ECOAIMS_Adv_FE v-4" doctor-stack BACKEND="http://127.0.0.1:8008"
```

Jika Anda benar-benar ingin FE demo juga always-on:

```bash
make demo-full-install FE_REPO="/Users/juliansyah/Documents/UNDIP/Disertasi/4. Apps/pythonProject/ECO_AIMS/ECOAIMS_Adv_FE v-4"
make demo-full-status
```

### 3.2 Checklist BE sebelum demo/uji (wajib)

```bash
make demo-preflight
```

Checklist ini menjalankan verifikasi BE (lint+test+smoke) dan membuat snapshot kontrak untuk traceability.

### 3.4 Realtime lane (8009) — Always-on BE + Sensor Bridge (terisolasi dari demo)
Untuk menjalankan lane realtime sebagai service terpisah (macOS launchd):
```bash
make realtime-backend-install
make realtime-sensor-install
make realtime-status
```

### 3.5 Realtime lane (8009) — Jalankan cepat BE+FE (pidfile, 1 perintah)
Jika Anda ingin realtime lane berjalan cepat dalam satu sesi kerja (tanpa launchd), jalankan:
```bash
ECOAIMS_DISABLE_LIVE_ENERGY_FILE=0 make stack-up API_PORT=8009
make stack-status API_PORT=8009
```

### 3.3 Cek endpoint wajib (kanonik)

Minimal yang harus tersedia dan konsisten di demo lane:
- `GET /health`
- `GET /api/startup-info`
- `GET /api/contracts/index`
- `GET /api/system/status`
- `GET /diag/monitoring`

Cek cepat:

```bash
make diag-monitoring API_BASE_URL="http://127.0.0.1:8008"
make diag-doctor API_BASE_URL="http://127.0.0.1:8008"
```

### 3.6 Eksperimen DRL (Safe): Tuner & Policy Proposer
Tujuan bagian ini adalah memberi jalur uji yang aman (additive) untuk adaptasi, tanpa mengganti MILP/hybrid.

Tuner (meta-controller) mengusulkan bobot objective + shield:
```bash
curl -s -X POST "http://127.0.0.1:8008/api/optimizer/tuner/suggest" \
  -H "Content-Type: application/json" \
  -d '{"stream_id":"default","optimizer_backend":"hybrid","end_use_cols":["HVAC","Lighting","Pump"],"soc":0.55,"demand_total_kwh":80.0,"renewable_potential_kwh":20.0,"timestamp":"2026-04-07T06:45:00+00:00"}'
```

Policy proposer mengusulkan aksi baterai, lalu safety projection memperbaiki jika perlu:
```bash
curl -s -X POST "http://127.0.0.1:8008/api/optimizer/policy/propose" \
  -H "Content-Type: application/json" \
  -d '{"stream_id":"default","optimizer_backend":"hybrid","end_use_cols":["HVAC","Lighting","Pump"],"soc":0.55,"demand_total_kwh":80.0,"renewable_potential_kwh":20.0,"timestamp":"2026-04-07T06:45:00+00:00"}'
```

Integrasi ke dispatch:
- Aktifkan tuner lewat `optimizer_config.tuner_enabled=true` pada request `POST /ai/optimizer/dispatch`.
- Aktifkan policy proposer lewat `optimizer_config.policy_enabled=true` pada request `POST /ai/optimizer/dispatch`.
- Snapshot audit tersedia di status job: `GET /ai/optimizer/jobs/{job_id}` pada field `tuner_snapshot` dan `policy_snapshot`.

## 4. Traceability FE↔BE (Build-ID + Logging)

### 4.1 Header yang dikirim FE (opsional tapi sangat dianjurkan)
- `X-ECOAIMS-FE-BUILD` (mis. `demo-20260326-1`)
- `X-ECOAIMS-FE-SESSION` (ID unik per proses FE)
- `X-ECOAIMS-FE-VERSION` (opsional)

### 4.2 Apa yang dicatat di log BE
Log request BE (`http_request`) akan memuat:
- `fe_build=...`
- `fe_session=...`
- `fe_version=...`

Manfaat:
- Jika terjadi mismatch, Anda bisa memastikan FE mana yang mengirim request.

## 5. Watcher Kontrak (Health Contract Dashboard)

### 5.1 Apa yang direkam
Watcher mencatat periodik:
- Status `/health`
- `contract_version` + `contract_manifest_hash` dari `/api/startup-info`
- Registry version + endpoint map digest dari `/api/contracts/index`
- Flag `startup_vs_registry_hash_match`

### 5.2 Lokasi log
- Demo lane watcher:
  - `.run/health_contract.demo8008.jsonl`

Rotasi berbasis ukuran:
- Env: `ECOAIMS_HEALTH_CONTRACT_MAX_BYTES` (default 10_000_000)

## 6. Sensor-Bridge (Realtime Lane)

### 6.1 Lokasi file data sensor (input)
Sensor ingestion (mis. adaptor MQTT) menulis ke:
- `output/live_supply.csv`
- `output/live_demand.csv`

### 6.2 Lokasi file live yang dibaca API (output)
Sensor-bridge menghasilkan:
- `output/energy_live.json`

Endpoint `GET /api/energy-data` akan membaca file live ini bila tersedia.

### 6.3 Menjalankan sensor-bridge
Sekali:

```bash
make sensor-bridge-once
```

Loop periodik:

```bash
make sensor-bridge-watch
```

Menjadi service terpisah (terisolasi):

```bash
make realtime-sensor-install
make realtime-status
```

### 6.4 Alternatif: Sensor Push HTTP (tanpa file CSV)
Jika Anda ingin sensor (atau gateway/bridge eksternal) mengirim data langsung ke backend via HTTP, gunakan endpoint berikut:
- `POST /api/sensors/energy-live`
- `GET /api/sensors/energy-live`
- `POST /api/sensors/energy-live/{floor}/{zone}` (contoh: `/api/sensors/energy-live/2/b`)

Catatan:
- Dashboard/FE tetap membaca data via `GET /api/energy-data`.
- Untuk realtime lane, jalankan backend di port `8009` dengan `ECOAIMS_DISABLE_LIVE_ENERGY_FILE=0`.
- Jika live enabled, payload sensor juga dipakai oleh `GET /dashboard/kpi` untuk menghitung `actual_kwh` dari `meter_kwh`/`consumption_kwh`, dan `window.end_ts` mengikuti timestamp record sensor terbaru.
- Untuk persist setelah restart, gunakan `write_file=true` agar `output/energy_live.json` tersimpan.

Contoh kirim data (tanpa menulis file, cocok untuk uji cepat):

```bash
curl -X POST "http://127.0.0.1:8009/api/sensors/energy-live/2/b?write_file=false" \
  -H "Content-Type: application/json" \
  -d '{"source":"sensor_push","records":[{"timestamp":"2026-03-15T05:00:00+00:00","solar":10,"wind":2,"grid":3,"biofuel":1,"battery":-4,"soc_pct":55}]}'
```

Verifikasi:

```bash
curl -s "http://127.0.0.1:8009/api/energy-data?stream_id=floor2_b&limit=2"
```

Verifikasi KPI (opsional, untuk memastikan `actual_kwh` ter-update dari sensor):

```bash
curl -s "http://127.0.0.1:8009/dashboard/kpi?stream_id=floor2_b&tz=UTC" | python -m json.tool
```

## 7. Riwayat Diskusi & Forensik (Operator)
- Catatan diskusi/keputusan operasional: `docs/CATATAN_DISKUSI_CLI_BE_2026-03-26.md`
- Log backend (ops-watch): `.run/backend.log`
- Snapshot kontrak/health demo lane: `.run/health_contract.demo8008.jsonl`
- Ringkasan cepat dari BE:
  - `GET /ops/watch?tail=...&minutes=...`
  - `make ops-watch API_PORT=8008 TAIL=200 MINUTES=60`

## 7. Praktik “Bump Kontrak” (Anti Mismatch)

Jika ada perubahan di BE yang menyentuh kontrak FE (endpoint baru/diubah, schema response berubah, metadata manifest berubah):
- Update sumber kebenaran kontrak di:
  - `utils/contract_meta.py` (`CONTRACT_VERSION`, `CONTRACT_HASH`)
- Jalankan checklist demo lane:
  - `make demo-preflight`
- Jalankan verifikasi integrasi FE↔BE (jika memakai FE canonical):
  - `make release-check-stack API_PORT=8008`

## 8. Troubleshooting (Cepat & Observability)

### 8.1 Observability Operator (ops-snapshot)
Untuk triage cepat (melihat status API, info startup, index kontrak, status sensor bridge, dan tail log terakhir), gunakan:
```bash
make ops-snapshot
```

### 8.1.1 Monitoring Backend dari Log (ops-watch)
Untuk ringkasan otomatis dari `.run/backend.log` (429/500 per menit, endpoint yang paling error, dan snapshot kontrak/base_url), gunakan:
```bash
make ops-watch API_PORT=8008 TAIL=200 MINUTES=60
```

Catatan: Panel “Backend Monitoring & Diagnostics (Live)” di tab “Reports” (dashboard) menampilkan output yang sama (sumber: `GET /ops/watch`) dan bisa di-refresh lewat tombol “Refresh Monitoring”.

### 8.2 Banner “Waiting for backend / connection refused”
- Artinya BE tidak listen di base_url yang dituju FE atau sedang direstart.
- Cek:
  - `make demo-status`
  - `curl http://127.0.0.1:8008/health`

### 8.3 Banner mismatch kontrak
- `startup_contract_invalid`: `contract_version` dari `/api/startup-info` tidak sesuai ekspektasi FE.
- `runtime_endpoint_contract_mismatch` / `endpoint_not_in_manifest`: cache registry FE belum refresh atau endpoint belum masuk manifest.
- Solusi:
  - Jalankan `doctor-stack` di FE terhadap backend yang aktif.
  - Pastikan `make manifest-coverage API_PORT=8008` lulus.

### 8.4 Monitoring: “Comparison degraded” (insufficient history)
- Gejala: tab Monitoring menampilkan `Comparison degraded` dengan alasan `insufficient_history_for_comparison` (minimal 12 record).
- Penyebab: `GET /api/energy-data?stream_id=...&limit=12` mengembalikan record < 12.
- Solusi cepat (tanpa sensor-bridge):
  - Push data energi via `POST /api/sensors/energy-live?stream_id=...` dengan minimal 12 record timestamp berurutan.
  - Alternatif: jalankan script seeding di `scripts/` pada backend untuk mengisi database/file demo.
- Catatan: beberapa UI mencoba memanggil “seed history endpoint via HTTP”, tetapi backend kanonik tidak menyediakan endpoint seed-history tersebut (HTTP 404).

### 8.5 Dispatch “Terlihat Diam” (202 Accepted tapi hasil tidak muncul)
Pada mode async, `POST /ai/optimizer/dispatch` mengembalikan `202 Accepted` dengan `job_id`, lalu optimasi berjalan sebagai background task. Jika operator melihat tidak ada update pada `GET /dashboard/dispatch`, triage paling cepat adalah cek status job:

```bash
curl -s "http://127.0.0.1:8008/ai/optimizer/jobs/<job_id>"
```

Interpretasi field penting:
- `status`: `queued|running|success|error`
- `reason_code`: `JOB_QUEUED|JOB_RUNNING|JOB_SUCCESS|JOB_FAILED`
- `error`: pesan ringkas jika gagal (tanpa perlu membaca log)
- `last_dashboard_timestamp`: timestamp dispatch terakhir bila tersedia pada schedule, fallback ke waktu server bila tidak ada.

Pengaturan memori job (opsional):
- `ECOAIMS_OPTIMIZER_JOB_TTL_S` (default 1800)
- `ECOAIMS_OPTIMIZER_JOB_MAX_ITEMS` (default 1000)

### 8.6 Sensor Bridge Stale (Data Realtime Usang)
- Jika output di dashboard tidak berubah, cek status bridge melalui `/diag/monitoring` atau via `make ops-snapshot`.
- Status `stale_sensor_data` berarti file `live_supply.csv` atau `live_demand.csv` tidak diperbarui lebih dari 5 menit (threshold default).
- Pastikan pipeline ingestion (mis. adaptor MQTT) berjalan dan menulis ke file CSV dengan benar.

## 9. Fondasi Data, Performa, & Keamanan (Backend)

### 9.1 Sentralisasi JSON Logging
Semua log backend sekarang diformat sebagai JSON dan dapat ditelusuri per-sesi klik dari antarmuka FE melalui field `fe_session`. Fitur ini memudahkan integrasi dengan tool pemantauan (ELK, Datadog) dan pelacakan error internal (HTTP 500) ke asal pengguna spesifik.

### 9.2 Persistent Database (SQLite)
Alih-alih menyimpan metrik *dashboard monitoring* (forecast, dispatch, alerts, KPI) dan konfigurasi di dalam memori (*cache* sementara), semua state tersebut kini direkam di database persisten SQLite (`.run/ecoaims.db`). Dengan ini, data simulasi dan pengaturan *precooling* tidak akan hilang (*reset* ke kosong) ketika backend di-*restart*.

### 9.3 Asynchronous / Background Tasks
Endpoint simulasi beban berat (seperti `/ai/optimizer/dispatch` dan `/simulate`) telah di-*refactor* agar berjalan di latar belakang (Background Tasks). Saat *request* diajukan dari UI, backend akan merespon secara instan (`202 Accepted`) tanpa menyebabkan *timeout* (*connection hanging* > 30 detik).

### 9.4 Rate Limiting
Sistem dilindungi oleh *SlowAPI Rate Limiter* (secara global dibatasi hingga 100 *request* per menit dari IP yang sama) untuk mencegah server *crash* akibat *spam klik* dari *user* atau skrip otomatis eksternal. Endpoint *health-check* (`/health`) dikecualikan agar polling FE tidak memicu HTTP 429 yang bisa memunculkan banner “Waiting for backend”.

### 9.5 Troubleshooting: FE menunjuk backend yang salah (base_url 8009 vs 8008)
Jika antarmuka menampilkan “Waiting for backend” dan detail menunjukkan `base_url=http://127.0.0.1:8009` padahal Anda sedang menjalankan demo lane di `8008`, maka penyebabnya biasanya LaunchAgent lama masih aktif dan menjalankan FE/BE di port lain.

Langkah aman:
- Periksa runtime FE: `curl -s http://127.0.0.1:8050/__runtime`
- Hentikan service always-on yang lama: `make services-uninstall`
- Jalankan ulang demo lane: `make stack-restart API_PORT=8008`

## 10. Catatan Diskusi (2026-04-08)
- DRL ditambahkan sebagai eksperimen “safe additive”:
  - Tuner (meta-controller) mengusulkan bobot objective + shield: `POST /api/optimizer/tuner/suggest`
  - Policy proposer mengusulkan aksi baterai + safety projection + fallback MILP: `POST /api/optimizer/policy/propose`
- Integrasi observability: `tuner_snapshot` dan `policy_snapshot` dipropagasi ke status job (`GET /ai/optimizer/jobs/{job_id}`) dan effective optimizer config.
- Monitoring: `Comparison degraded` muncul jika `GET /api/energy-data` belum memiliki minimal 12 record; solusi adalah push data via `POST /api/sensors/energy-live` (atau seed via `scripts/`) sampai history mencukupi.
