# MANUAL BOOK (RESEARCH ID) — Desain Stabilitas, Lane, dan Traceability ECO-AIMS

Dokumen ini merangkum pendekatan penelitian/rekayasa untuk membuat sistem ECO-AIMS “mendekati sangat stabil” dalam konteks demonstrasi dan operasi data realtime. Fokusnya adalah mencegah mismatch kontrak FE↔BE, memisahkan risiko operasional, dan menyediakan bukti forensik ketika mismatch/insiden terjadi.

## 1. Pernyataan Masalah

### 1.1 Gejala yang sering muncul
- FE menampilkan banner:
  - “Waiting for backend / connection refused”
  - “startup_contract_invalid”
  - “runtime_endpoint_contract_mismatch / endpoint_not_in_manifest”
- Root cause tidak selalu jelas (BE berubah, FE cache belum refresh, port salah, atau backend tidak running).

### 1.2 Sasaran penelitian operasional
- Demo/rilis selalu predictable (bisa diputar kapan pun tanpa bergantung sensor).
- Realtime lane tetap berjalan stabil walau ingestion sensor mengalami gangguan.
- Setiap mismatch dapat ditrace: “siapa berubah dulu (BE atau FE)”.

## 2. Strategi: Two-Lane Architecture

### 2.1 Lane Demo/Kanonik (stabil)
- Port: BE 8008, FE 8050 (opsional)
- Karakteristik:
  - Always-on backend + contract watcher
  - Output monitoring tidak terpengaruh sensor (mode demo)
- Prinsip:
  - Perubahan kontrak bersifat terkontrol dan dibuktikan lewat gate.

### 2.2 Lane Realtime/Dev (eksperimen & sensor)
- Port: BE 8009 (atau port lain)
- Karakteristik:
  - Sensor-bridge terisolasi
  - Boleh menerima data live, error ingestion tidak boleh menjatuhkan demo lane

### 2.3 Justifikasi pemisahan lane
- Menghilangkan “single point of chaos”: sensor/realtime tidak boleh merusak demo.
- Mempermudah debugging: perubahan bisa diuji di lane realtime sebelum masuk demo lane.
- Menurunkan peluang mismatch: demo lane jarang berubah, FE demo jarang perlu refresh.

## 3. Anti-Drift Contract Engineering

### 3.1 Sumber kebenaran kontrak
- BE menyimpan versi/hash kontrak di `utils/contract_meta.py`:
  - `CONTRACT_VERSION`
  - `CONTRACT_HASH`

### 3.2 Gate untuk mencegah drift
1) `make release-check`:
- lint + test + smoke

2) `make manifest-coverage`:
- memastikan endpoint FE core ada di registry `endpoint_map`
- memastikan metadata `contract_manifest_*` konsisten

3) `make release-check-stack` (opsional untuk end-to-end):
- menyalakan stack, verifikasi integrasi FE↔BE, refresh doctor FE, lalu stop

### 3.3 Kebijakan bump kontrak
Jika ada perubahan yang berdampak ke FE (endpoint baru/diubah, schema response berubah, metadata manifest berubah):
- bump `CONTRACT_HASH` secara konsisten
- jalankan gate pada lane demo (API_PORT=8008)

## 4. Observability & Traceability

### 4.1 Triage Cepat (ops-snapshot)
Untuk melihat sekilas status sistem, kontrak, diag monitoring, dan log terakhir:
```bash
make ops-snapshot
```

### 4.1.1 Monitoring Backend dari Log (ops-watch)
Untuk meringkas insiden operasional dari `.run/backend.log` (agregasi 429/500 per menit, endpoint yang paling error, dan snapshot kontrak/base_url runtime), gunakan:
```bash
make ops-watch API_PORT=8008 TAIL=200 MINUTES=60
```

### 4.2 Traceability FE↔BE lewat header
FE mengirim header identitas:
- `X-ECOAIMS-FE-BUILD`
- `X-ECOAIMS-FE-SESSION`
- `X-ECOAIMS-FE-VERSION` (opsional)

BE menulis field ke log request:
- `fe_build`
- `fe_session`
- `fe_version`

Interpretasi forensik:
- Jika mismatch terjadi, cek log BE dan identifikasi build FE yang mengirim request.
- Jika BE hash berubah tapi FE build masih sama, kemungkinan FE belum refresh registry/doctor.

### 4.2 Health Contract Dashboard (watcher)
Watcher mencatat periodik snapshot:
- `/health`
- `/api/startup-info` (contract version/hash)
- `/api/contracts/index` (registry + endpoint_map digest)

Output:
- JSONL `.run/health_contract.demo8008.jsonl` (demo lane)

Rotasi:
- berbasis ukuran, diatur via `ECOAIMS_HEALTH_CONTRACT_MAX_BYTES`

### 4.3 Riwayat Diskusi & Forensik
- Catatan diskusi dan keputusan teknis: `docs/CATATAN_DISKUSI_CLI_BE_2026-03-26.md`
- Log backend terkini (sumber ops-watch): `.run/backend.log`
- Snapshot kontrak/health (watcher): `.run/health_contract.demo8008.jsonl`
- Akses cepat ringkasan operasional:
  - `GET /ops/watch?tail=...&minutes=...`
  - `make ops-watch API_PORT=8008 TAIL=200 MINUTES=60`

## 5. Realtime Data Path (Sensor → API → FE)

### 5.1 Model minimal yang deterministik
Sensor ingestion menulis data ke file (input):
- `output/live_supply.csv`
- `output/live_demand.csv`

Sensor-bridge menghasilkan file live untuk API (output):
- `output/energy_live.json`

API endpoint:
- `GET /api/energy-data` membaca `output/energy_live.json` jika ada, fallback ke simulasi jika tidak ada.

### 5.1.1 Alternatif: Sensor Push HTTP (tanpa file CSV)
Untuk integrasi sensor yang lebih langsung (gateway → backend), backend menyediakan endpoint ingest:
- `POST /api/sensors/energy-live` (menerima JSON berisi `records` dan menyiapkan data live untuk `GET /api/energy-data`)
- `POST /api/sensors/energy-live/{floor}/{zone}` (jalur eksplisit per lantai/zone)
- `GET /api/sensors/energy-live` (cek payload terakhir yang diterima)

Implikasi desain:
- FE/Dashboard tidak berubah; FE tetap polling `GET /api/energy-data`.
- Endpoint ingest dapat dipakai pada realtime lane (umum: port `8009`) agar demo lane (8008) tetap stabil.
- Jika live enabled (`ECOAIMS_DISABLE_LIVE_ENERGY_FILE=0`), payload sensor juga dapat dipakai untuk menghitung KPI di `GET /dashboard/kpi`:
  - `actual_kwh` dihitung dari penjumlahan `meter_kwh`/`consumption_kwh` dalam window.
  - `window.end_ts` mengikuti timestamp record sensor terbaru.
  - Untuk persist setelah restart, gunakan `write_file=true` agar `output/energy_live.json` tersimpan.

Konvensi scope untuk gedung 4 lantai:
- `stream_id`: `floor{1..4}_{a|b|c}`
- Definisi “Zone all” pada UI scope berarti memilih `A+B+C` pada lantai yang dipilih (bukan `floorX_all`).

### 5.2 Isolasi demo vs realtime
Demo lane mematikan pembacaan file live:
- `ECOAIMS_DISABLE_LIVE_ENERGY_FILE=1`

Dengan ini:
- sensor-bridge boleh berjalan terus, tetapi tidak mempengaruhi demo lane.

## 6. Protokol Operasional (SOP Praktis)

### 6.0 Cara Menjalankan Sistem (runbook minimal)
Tujuan bagian ini adalah menyediakan langkah yang deterministik untuk menyalakan sistem dan memverifikasi bahwa FE benar-benar menunjuk ke BE yang benar (base_url).

Install dependency (sekali saja) dari repo BE:

```bash
make install
```

Opsional (1 command, bisa dijalankan dari direktori mana saja):

```bash
make -C "/Users/juliansyah/Documents/UNDIP/Disertasi/4. Apps/pythonProject/ECO_AIMS/ECOAIMS_Adv_BE v-4" stack-up API_PORT=8008 FE_REPO="/Users/juliansyah/Documents/UNDIP/Disertasi/4. Apps/pythonProject/ECO_AIMS/ECOAIMS_Adv_FE v-4"
```

Opsional (menjalankan FE dari direktori mana saja, repo FE terpisah):

```bash
make -C "/Users/juliansyah/Documents/UNDIP/Disertasi/4. Apps/pythonProject/ECO_AIMS/ECOAIMS_Adv_FE v-4" doctor-stack BACKEND="http://127.0.0.1:8008" && \
make -C "/Users/juliansyah/Documents/UNDIP/Disertasi/4. Apps/pythonProject/ECO_AIMS/ECOAIMS_Adv_FE v-4" run-frontend-canonical ECOAIMS_API_BASE_URL_CANONICAL="http://127.0.0.1:8008"
```

Pilih salah satu mode berikut (jangan dicampur dalam 1 sesi):

**A. Foreground (manual, 2 terminal)**

```bash
make run-api API_PORT=8008
make fe-run-canonical API_PORT=8008
```

**B. Background (one-command, pidfile di `.run/`)**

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

Tambahan verifikasi auth (untuk memastikan FE dapat login deterministik):

```bash
curl -s http://127.0.0.1:8008/api/auth/captcha | python -m json.tool
```

Persist env auth backend (agar restart tidak mengubah token signing dan hash password):

```bash
bash scripts/run_backend_server.sh bootstrap-env
bash scripts/run_backend_server.sh restart
```

Catatan stabilitas (penyebab “intermittent 404”):
- Jika endpoint auth kadang ada kadang hilang, biasanya terdapat 2 proses berbeda yang sama-sama listen di port yang sama. Deteksi: `lsof -iTCP:8008 -sTCP:LISTEN -n -P`.

### 6.0.1 Pemisahan Training & Testing (Dataset 2006–2024)
Tujuan pemisahan ini adalah memastikan evaluasi model tidak “mengintip masa depan” (future leakage) pada data time-series.

Dataset default di root repo:
- `D_2006_2024.csv` (demand) dan `S_2006_2024.csv` (supply), format time-series per jam (`YEAR, MO, DY, HR`).

Implementasi split yang tersedia:
- `ai_models/modeling.py` → `split_train_test` (chronological split berbasis urutan baris, default `train_ratio=0.8`)
- Contoh pemakaian pada pipeline AI: `pipelines/optimization.py` (argumen CLI `--split-ratio`)

Komposisi split untuk dataset 2006–2024 dengan `train_ratio=0.8`:
- Training (80%): `2006-01-01 00:00` s/d `2021-03-14 23:00`
- Testing (20%): `2021-03-15 00:00` s/d `2024-12-31 23:00`

Kriteria “tidak dapat melihat/membaca bagian lainnya”:
- Secara data: tidak ada overlap timestamp (training berakhir tepat sebelum testing dimulai).
- Secara pemodelan: semua transformasi yang melakukan fit statistik (scaler/imputer/encoder) harus fit di training saja, lalu diaplikasikan ke testing.

Generate “Reports Bundle (Backend)” (CSV siap unduh di tab “Reports”):

```bash
make reports-bundle
curl -s http://127.0.0.1:8008/api/reports/list
```

Jika ingin menjalankan realtime/dev lane (umum: 8009) tanpa mengganggu demo lane:

```bash
ECOAIMS_DISABLE_LIVE_ENERGY_FILE=0 make stack-up API_PORT=8009
make stack-status API_PORT=8009
```

### 6.1 SOP Demo (8008)
1) Pastikan BE demo always-on + watcher:
- `make demo-install`
- `make demo-status`

2) Jalankan checklist:
- `make demo-preflight`

3) Jalankan FE demo (manual) bila diperlukan:
- `doctor-stack BACKEND=http://127.0.0.1:8008`

### 6.2 SOP Realtime/Dev (8009)
1) Jalankan BE 8009 (manual atau service):
- `make realtime-backend-install` (opsional)

2) Jalankan sensor-bridge sebagai service terpisah:
- `make realtime-sensor-install`

3) Monitor:
- `make realtime-status`

Jika Anda memilih mode cepat (tanpa launchd) untuk eksperimen, jalankan BE+FE via pidfile dan pastikan live file tidak dimatikan:
```bash
ECOAIMS_DISABLE_LIVE_ENERGY_FILE=0 make stack-up API_PORT=8009
make stack-status API_PORT=8009
```

## 7. Metode Evaluasi Stabilitas (Suggested Metrics)

### 7.1 Stabilitas kontrak
- Persentase run demo yang lulus:
  - `release-check` + `manifest-coverage`
- Frekuensi mismatch FE banner per sesi demo (target mendekati 0)

### 7.2 Availability operasional
- Uptime BE demo (launchd runs/restarts)
- Waktu pemulihan saat crash (launchd auto-restart)

### 7.3 Traceability
- Semua request FE demo menghasilkan log `fe_build`/`fe_session` di BE.
- Mismatch dapat dipetakan:
  - (BE berubah) vs (FE belum refresh) vs (port salah/down)

## 8. Stabilitas Data dan Skalabilitas API (Backend)

### 8.1 Persistensi Data (State Management)
Untuk mencegah hilangnya metrik agregasi historis dan konfigurasi simulasi (LAEOPF) saat *backend* *restart*, penyimpanan sementara di memori diganti menggunakan *Persistent Database* berbasis SQLite dan SQLAlchemy (`.run/ecoaims.db`). Ini membuat riwayat prediksi dan *dispatch* selalu *resilient*.

### 8.2 Eksekusi Asinkron untuk Algoritma Kompleks
Optimasi AI dan *Machine Learning* untuk pengalihan beban sering membutuhkan waktu proses lebih dari 30 detik (menimbulkan *Connection Timeout* di Frontend). Solusinya diatasi dengan `BackgroundTasks` dari FastAPI, di mana HTTP *Request* langsung mendapat balasan `202 Accepted` bersama `job_id`, dan perhitungan berjalan aman di belakang layar.

#### 8.2.1 Job Observability untuk Dispatch Asinkron
Masalah umum pada arsitektur async adalah *silent failure*: UI menerima `202`, tetapi background task gagal sebelum sempat menulis hasil ke dashboard. Untuk menutup blind spot ini, backend menyediakan observability yang *additive* dan terisolasi:
- Endpoint status job: `GET /ai/optimizer/jobs/{job_id}`
- Snapshot job memuat:
  - `status`: `queued|running|success|error`
  - `reason_code`: `JOB_QUEUED|JOB_RUNNING|JOB_SUCCESS|JOB_FAILED`
  - `error`: pesan ringkas saat gagal (tanpa membuka log)
  - `last_dashboard_timestamp`: timestamp dispatch terakhir bila tersedia pada schedule (fallback ke waktu server bila tidak ada)
- Bounded memory: TTL + max items
  - `ECOAIMS_OPTIMIZER_JOB_TTL_S` (default 1800)
  - `ECOAIMS_OPTIMIZER_JOB_MAX_ITEMS` (default 1000)

#### 8.2.2 Eksperimen DRL “Safe Additive” (tanpa mengganti MILP/hybrid)
Untuk kebutuhan riset adaptasi (tanpa mengorbankan stabilitas demo), pendekatan DRL diposisikan sebagai komponen tambahan dan selalu dijaga oleh guardrail:
- DRL tuner (meta-controller): mengusulkan bobot objective dan/atau flag policy, lalu optimizer deterministik tetap menghitung dispatch.
  - Endpoint: `POST /api/optimizer/tuner/suggest`
  - Shield: bobot dipaksa finite, non-negative, dan di-clip; jika invalid → fallback ke bobot default.
- DRL policy proposer: mengusulkan aksi baterai langsung, lalu safety projection memperbaiki aksi agar feasible; jika tidak dapat diperbaiki → fallback MILP.
  - Endpoint: `POST /api/optimizer/policy/propose`
  - Audit: snapshot `proposed_action`, `projected_action`, `projection_meta`, dan status fallback tersedia untuk forensik.

Prinsip penelitian yang dipenuhi:
- Reproducibility: deterministic jika `*_random_seed` diset.
- Safety: constraint fisik/operasional ditegakkan oleh projection/shield.
- Explainability: setiap perubahan rekomendasi tercatat sebagai snapshot (job + effective config).

### 8.3 Rate Limiting & Pengendalian Traffic
Menerapkan perlindungan menggunakan *SlowAPI* pada *middleware router* FastAPI. Mekanisme ini dirancang untuk membatasi frekuensi *request* yang masuk dari klien yang sama (dibatasi 100 *request* per menit) untuk menghindari kelebihan beban (*Overload*), *memory leaks*, dan interupsi layanan saat skenario pengujian agresif dilakukan. Endpoint *health-check* (`/health`) dikecualikan agar polling FE tidak memicu HTTP 429 yang dapat terlihat sebagai “Waiting for backend”.

### 8.4 Sentralisasi Logging (JSON Traceability)
Log internal FastAPI dan server Uvicorn telah diubah menjadi format JSON terpadu yang memuat field kunci `fe_session` (diperoleh melalui propagasi `contextvars` dari *middleware*). Desain ini memudahkan tim riset melacak *stack trace errors* secara langsung ke interaksi klik pengguna tertentu dari frontend.

## 9. Risiko Residual & Mitigasi

### 9.1 Residual: Ketidaksesuaian base_url FE→BE pada mode multi-lane
Pada mode multi-lane (demo `8008` vs realtime `8009`), FE dapat terlihat “menunggu backend” apabila runtime `base_url` menunjuk ke port yang salah (umumnya karena LaunchAgent lama masih aktif).

Mitigasi:
- Gunakan endpoint runtime FE: `GET /__runtime` untuk mengecek `ecoaims_api_base_url`.
- Uninstall service always-on yang lama sebelum berpindah lane: `make services-uninstall`.
- FE always-on di 8050 dapat restart berulang jika environment FE berubah; mitigasi: jalankan FE demo manual, atau gunakan `demo-full-install` hanya bila FE environment stabil.
- Sensor CSV format berubah; mitigasi: kunci schema atau buat adaptor transform sebelum sensor-bridge.
- Port conflict; mitigasi: gunakan lane yang jelas (8008 vs 8009) dan service suffix yang berbeda.

### 9.2 Residual: Monitoring diblok oleh policy backend (provenance=backend_policy)
Pada FE, banner “Monitoring blocked” dengan detail `provenance=backend_policy` berarti UI mengikuti policy yang dikirim dari `GET /api/system/status`.

Risiko:
- Backend lama/berbeda versi dapat mengirim `recommended_mode` yang tidak kompatibel dengan FE (contoh `demo`) sehingga FE menganggapnya tidak valid dan memblok fitur.

Mitigasi:
- Pastikan FE menunjuk ke backend yang benar via `GET /__runtime`.
- Pastikan endpoint `GET /api/system/status` mengembalikan `recommended_mode` yang kompatibel (mis. `normal`) dan lane dipisahkan lewat flag runtime live file, bukan dengan memblok fitur.

### 9.3 Residual: Fallback “Misterius” akibat Mismatch Casing Payload Dispatch
Pada dispatch optimizer, beberapa klien dapat mengirim key demand/supply dengan casing berbeda (contoh `hvac` vs `HVAC`, `pv_potential_kwh` vs `PV_potential_kWh`). Jika backend memproses secara case-sensitive, ini bisa memicu jalur fallback walau data sebenarnya tersedia.

Mitigasi yang diterapkan:
- Normalisasi payload dispatch secara *best-effort* (case-insensitive) pada layer API untuk key demand (`end_use_cols`) dan supply (`PV_potential_kWh`, `WT_potential_kWh`).
- Jika terjadi normalisasi, ACK dispatch menambahkan warning `PAYLOAD_CASE_NORMALIZED` agar operator tahu ada “auto-fix”.

## 10. Catatan Diskusi (2026-04-08)
- DRL yang ada pada sistem adalah tabular RL sederhana + komponen “safe additive”; belum ada Deep RL (policy network).
- Keputusan desain: DRL digunakan sebagai eksperimen tambahan (tuner/policy proposer) dengan guardrail dan fallback, bukan mengganti MILP/hybrid.
- Endpoint baru untuk eksperimen DRL:
  - `POST /api/optimizer/tuner/suggest` (tuner + shield)
  - `POST /api/optimizer/policy/propose` (propose + projection + fallback)
- Observability: snapshot `tuner_snapshot` dan `policy_snapshot` dipropagasi ke job status (`GET /ai/optimizer/jobs/{job_id}`) dan effective optimizer config.
- Insiden Monitoring: pesan `Comparison degraded` terjadi karena data energi historis tidak cukup (minimal 12 record pada `GET /api/energy-data`).
  - Mitigasi praktis: push data via `POST /api/sensors/energy-live` hingga jumlah record memenuhi minimum, atau gunakan seeding script di `scripts/`.
  - Catatan: beberapa UI mencoba “seed endpoint via HTTP”, tetapi backend kanonik tidak menyediakan endpoint seed-history tersebut (HTTP 404).
