# Catatan Diskusi CLI Backend (BE) — 2026-03-26

Dokumen ini merangkum seluruh rangkaian diskusi dan aktivitas troubleshooting/pengembangan yang terjadi pada sisi Backend (BE) ECO-AIMS sepanjang hari, dengan fokus pada stabilitas integrasi BE↔FE dan observability (“Waiting for backend”, 429/500, mismatch kontrak).

Catatan ini disusun untuk:
- Referensi historis Anda (operator/peneliti).
- Bahan pembelajaran agar langkah diagnosis dan keputusan teknis dapat diulang dengan aman.

## 1) Konteks Masalah Awal (Gejala di UI)

Gejala yang muncul di Frontend (Dash):
- Banyak tab/visualisasi kosong atau tidak muncul: Home/Monitoring/Forecasting/Optimization/Precooling.
- Produksi energi (PV/Wind/Grid/Biofuel/Battery) tampil 0 kWh.
- Muncul pesan ketidakcocokan/penurunan kualitas: `Comparison degraded` dan `runtime_endpoint_contract_mismatch`.
- Sering muncul overlay: “Waiting for backend…”, sehingga FE terlihat “putus” dari BE.

Tujuan operasional:
- Menstabilkan BE dulu (availability + kontrak), baru memastikan FE membaca data yang benar.
- Perbaikan harus aman (tidak merusak struktur/pipeline/skrip yang sudah rapi).

## 2) Akar Masalah Kunci yang Ditemukan

### 2.1 Port conflict & proses “nyangkut”
Saat mencoba menjalankan stack demo/dev, proses lama masih listening di port yang sama (contoh 8008), menyebabkan:
- Backend gagal start / FE gagal handshake.

Pola solusi:
- Identifikasi proses yang menahan port (mis. `lsof -nP -iTCP:<port> -sTCP:LISTEN`).
- Hentikan proses tersebut (kill PID) lalu ulangi start stack.

### 2.2 Makefile error (missing separator)
Terjadi error Make klasik:
- `Makefile:...: *** missing separator. Stop.`

Penyebab umum:
- Make mensyaratkan TAB (bukan spasi) untuk indent perintah.

Solusi:
- Rapikan target Makefile yang terkait sehingga menggunakan TAB.

### 2.3 “Waiting for backend” yang intermittent (429 pada /health)
Ditemukan bahwa overlay “Waiting for backend” bukan selalu karena backend mati, tetapi karena:
- FE melakukan polling agresif ke endpoint `/health`.
- BE menerapkan rate limiting (SlowAPI).
- `/health` ikut ter-rate-limit → menghasilkan HTTP 429, sehingga FE menganggap backend “down”.

Keputusan solusi permanen yang diambil:
- Opsi yang paling aman/robust: mengecualikan `/health` dari kebijakan rate limiting / atau minimal menjamin `/health` tidak 429 walau dibombardir.

Verifikasi yang dilakukan (konsep):
- Bombard `/health` berkali-kali → harus tetap 200 (tidak 429).
- Bombard endpoint “berat” → boleh 429 sebagai proteksi.

## 3) Rencana Kerja Bertahap (Prioritas Stabilitas)

Karena isu tersebar di banyak tab, pendekatan dibuat berurutan:
- P0: stabilitas lane/port & startup handshake (BE online, `/health` stabil, `/api/startup-info` valid).
- P1: stabilitas kontrak dan endpoint registry (`/api/contracts/index`, `/api/contracts/{manifest_id}`).
- P2: endpoint domain (Monitoring/Precooling/Forecasting/Optimizer) sesuai kontrak, data tidak “0 karena kosong”.
- P3: UX & observability (reporting, watchdog, triage cepat).

## 4) Implementasi Observability: Monitoring Otomatis dari `.run/backend.log`

Tujuan fitur:
- BE dapat “memonitor dirinya sendiri” menggunakan log `.run/backend.log`.
- Menghasilkan ringkasan yang bisa dilihat operator untuk mendeteksi:
  - lonjakan 429, 500 (per menit),
  - endpoint mana yang paling error,
  - snapshot diag (base_url runtime, versi/hash kontrak, jumlah endpoint registry, dsb).

### 4.1 Endpoint Monitoring: `/ops/watch`
Implementasi telah tersedia dan digunakan sebagai sumber report:
- File: `api/routes/ops_watch.py`
- Endpoint: `GET /ops/watch?tail=<N>&minutes=<M>&stream_id=<id>`
- Output: Plain text report.

Isi report (format ringkas):
- Metadata: `generated_at`, `base_url`, `contract_version`, `contract_hash`, `endpoint_registry_count`
- DIAG SNAPSHOT: status health dan ringkasan data monitoring
- LOG SUMMARY (per-minute): `total,2xx,4xx,5xx,429,500`
- TOP ERROR ENDPOINTS: urutan endpoint paling sering error dalam window
- RECENT ERRORS: tail event error terakhir

Catatan teknis parsing log:
- Parser mengharapkan log JSON per baris (json logger).
- Mengekstrak status/method/path dari message (regex untuk format `http_request ...` dan akses log uvicorn).
- Bucket per menit menggunakan timestamp ISO-8601.

### 4.2 Shortcut Operasional via Makefile
Ada target untuk memanggil report ini:
- Target: `make ops-watch API_PORT=8008 TAIL=200 MINUTES=60`
- File: `Makefile`

## 5) Integrasi ke UI: Tab “Reports” Menampilkan Monitoring Backend

Permintaan:
- Menampilkan report khusus monitoring backend pada tab “Reports”.
- Report harus mengambil data langsung dari `.run/backend.log` (via endpoint BE) dan menampilkan ringkasannya.

Implementasi:
- File: `dashboard/integrated_dashboard.py`
- Perubahan: menambahkan panel “Backend Monitoring & Diagnostics (Live)” pada tab “Reports”.
- Mekanisme data:
  - Saat tab “Reports” aktif, FE melakukan `GET {API_BASE}/ops/watch?tail=20&minutes=60`.
  - Isi response ditampilkan sebagai `html.Pre(...)`.
  - Terdapat tombol “Refresh Monitoring” untuk manual refresh tanpa reload halaman.

Catatan kompatibilitas Dash:
- `app.config.suppress_callback_exceptions = True` diaktifkan agar callback yang merujuk komponen dinamis pada tab tetap aman.

## 6) Contoh Output Verifikasi yang Pernah Didapat

Contoh (ringkas) saat memanggil `make ops-watch`:
- `events` besar dalam window, namun `errors` kecil.
- `health_non_200_in_window=0` menandakan `/health` stabil.
- Ada 422 pada `/ops/watch` (historis) yang membantu mengindikasikan query param yang pernah tidak valid (contoh: tail/minutes tidak memenuhi constraints).

## 7) File/Komponen yang Relevan (Untuk Belajar & Audit)

Backend (FastAPI / wiring):
- `api/app_factory.py` — wiring app FastAPI, registrasi routes, `/health`, registry kontrak, diag.
- `api/routes/ops_watch.py` — report log `.run/backend.log` dan ringkasan per menit.
- `Makefile` — target triage (`ops-snapshot`, `ops-watch`, `stack-*`, `health-contract-*`).

Frontend (Dash UI “integrated_dashboard”):
- `dashboard/integrated_dashboard.py` — tab “Reports” menampilkan report monitoring live.

## 8) Prosedur Operasional (Checklist Saat “Waiting for backend” Muncul)

1) Pastikan BE benar-benar online:
- `curl -s http://127.0.0.1:8008/health`

2) Cek handshake kontrak:
- `curl -s http://127.0.0.1:8008/api/startup-info`
- `curl -s http://127.0.0.1:8008/api/contracts/index`

3) Ambil ringkasan monitoring dari log:
- `curl -s "http://127.0.0.1:8008/ops/watch?minutes=60&tail=200"`
- atau `make ops-watch API_PORT=8008`

4) Jika masalah “kadang muncul kadang hilang”:
- fokus pada 2 hal: base_url FE→BE dan rate limiting `/health`.

## 9) Keterbatasan Catatan

Catatan ini adalah ringkasan proses dan keputusan teknis berdasarkan percakapan dan artefak repository saat ini.
Jika Anda ingin “transkrip 100% raw” (semua command + output terminal), kita perlu menggabungkan:
- isi `.run/backend.log` dan `.run/frontend.log`,
- output terminal historis yang tersimpan (jika ada),
- dan/atau catatan manual dari sesi terminal.

## 10) Catatan Diskusi (2026-04-10 s/d 2026-04-11) — Auth, CSRF/Captcha, dan Persist Env

### 10.1 Latar masalah
- Endpoint download report mengembalikan `{"detail":"report_file_not_found"}` di server karena path report berbasis working directory proses.
- Login FE gagal walau username/password benar karena request login tidak membawa cookie dan/atau CSRF token.
- Endpoint auth sempat terlihat “kadang ada kadang tidak” (intermittent 404) karena ada lebih dari 1 proses uvicorn yang listen pada port yang sama.

### 10.2 Keputusan teknis yang diambil (ringkas)
- Reports:
  - Path report distandarkan ke absolut dan dapat dioverride via `ECOAIMS_REPORTS_DIR`.
- Auth:
  - Menambahkan endpoint:
    - `GET /api/auth/captcha` (menghasilkan captcha + CSRF session)
    - `POST /api/auth/login` (validasi username/password + captcha + CSRF, rate limit 5/15 menit/IP, audit log)
  - Captcha response ditambah `captcha_svg` agar FE bisa render tanpa decoding.
  - Ditambahkan fallback token-based (`csrf_session` + `captcha_token`) agar login tetap bisa dilakukan meski cookie tidak terkirim (menghindari masalah credentials/cross-origin/host mismatch).
- Operasional:
  - Menambah `scripts/run_backend_server.sh` untuk start/stop/restart BE via pidfile/log.
  - Menambahkan persist env auth via `.run/backend.env` dan command `bootstrap-env` agar restart tidak mengubah token signing dan hash password.
  - Ditekankan aturan: satu port hanya boleh ada satu listener (hindari 200/404 bergantian).

### 10.3 Pola diagnosis yang terbukti efektif
- Validasi endpoint ada:
  - `curl -i http://127.0.0.1:8008/api/auth/captcha`
  - `curl -s http://127.0.0.1:8008/openapi.json | grep -n '\"/api/auth/captcha\"'`
- Cek port conflict:
  - `lsof -iTCP:8008 -sTCP:LISTEN -n -P`
  - `ps -ww -p <PID> -o pid=,command=`
- Jika login gagal:
  - lihat audit log `audit.auth` untuk `reason=csrf_missing|csrf_mismatch|captcha_missing|invalid_credentials`.

### 10.4 SOP “safe restart” (demo lane)
1) Pastikan tidak ada proses lain yang menahan port:
   - `lsof -iTCP:8008 -sTCP:LISTEN -n -P`
2) Restart backend lewat script:
   - `bash scripts/run_backend_server.sh restart`
3) Pastikan env auth tidak berubah saat restart:
   - `bash scripts/run_backend_server.sh bootstrap-env` (sekali, akan membuat `.run/backend.env`)
4) Verifikasi:
   - `curl -s http://127.0.0.1:8008/health`
   - `curl -s http://127.0.0.1:8008/api/auth/captcha | python -m json.tool`
