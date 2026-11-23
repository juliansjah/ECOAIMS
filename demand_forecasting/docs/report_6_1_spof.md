# SINGLE POINT OF FAILURE (SPOF) — ECOAIMS Backend v4

**Peran:** Security & Risk Engineer  
**Tanggal:** 23 Mei 2026  
**Tujuan:** Identifikasi komponen yang jika gagal akan melumpuhkan sistem, lengkap dengan tingkat keparahan, alasan, dan rekomendasi mitigasi.

---

## Daftar SPOF Teridentifikasi

### 🔴 SPOF-1: SQLite Database Tunggal (`ecoaims.db`)
- **Komponen:** SQLite WAL — file tunggal di `.run/ecoaims.db`
- **Keparahan:** **HIGH**
- **Alasan:**
  - Semua data bisnis (indoor readings, weather observations, auth users, benchmark snapshots) tersimpan dalam satu file SQLite.
  - SQLite adalah single-writer: hanya satu koneksi bisa menulis pada satu waktu.
  - Jika file korup (disk full, write error saat crash), **seluruh data hilang** — tidak ada failover.
  - Tidak ada replikasi bawaan (berbeda dengan PostgreSQL/MySQL yang memiliki streaming replication).
  - File dapat terkunci selamanya jika proses crash saat transaksi aktif (meski WAL + busy_retry mengurangi risiko).
  - Benchmarking v2 menggunakan database SQLite terpisah (`benchmarking_v2.db`), tetapi data inti tetap di satu file.
- **Mitigasi:**
  - **Segera:** Backup SQLite periodik (cron job `cp ecoaims.db ecoaims.db.$(date +%Y%m%d_%H%M%S)` setiap 1 jam).
  - **Segera:** Integrasikan `initialize_db.py` atau script terpisah untuk auto-backup sebelum write besar.
  - **Jangka menengah:** Migrasi ke PostgreSQL untuk replication + point-in-time recovery.
  - **Jangka pendek:** Aktifkan `PRAGMA integrity_check` setiap restart untuk deteksi dini korupsi.

### 🔴 SPOF-2: App Factory Monolitik (`api/app_factory.py`)
- **Komponen:** Fungsi `create_app()` — 704 baris, 7+ tanggung jawab
- **Keparahan:** **HIGH**
- **Alasan:**
  - Semua inisialisasi (DB, middleware, 18+ router, CORS, rate limiting, auth, circuit breaker, job registry) terjadi dalam satu fungsi.
  - Jika satu komponen gagal saat startup (misal Redis tidak reachable, secret missing), **seluruh backend gagal start** — zero partial availability.
  - Tidak ada mekanisme graceful degradation: `create_app()` memanggil `_assert_secure_auth_config()` yang raise RuntimeError jika konfigurasi tidak lengkap.
  - Tidak bisa melakukan rolling update tanpa downtime total.
- **Mitigasi:**
  - **Segera:** Pisahkan komponen opsional (cache, benchmark, weather) ke dalam `lifespan` handler agar failure tidak memblokir startup core.
  - **Jangka menengah:** Implementasi pola **Lazy Initialization** untuk Redis, cache service, dan registry agar bisa start tanpa Redis.
  - **Jangka menengah:** Pisahkan `create_app()` menjadi beberapa factory function atau gunakan dependency injection container.

### 🔴 SPOF-3: Redis Single Instance (Tanpa Failover)
- **Komponen:** `redis.from_url("redis://localhost:6379")` — instance Redis tunggal
- **Keparahan:** **HIGH**
- **Alasan:**
  - Cache service (`api/cache_service.py`) mengasumsikan Redis selalu tersedia.
  - Tidak ada Redis dalam `docker-compose.yml` — artinya di deployment saat ini Redis mungkin tidak berjalan sama sekali, atau dijalankan manual.
  - Jika Redis crash: snapshots gagal dibuat, dual-write gagal, cache miss untuk semua request → **semua request fallback ke filesystem, meningkatkan latency drastis**.
  - Tidak ada cluster Redis / sentinel / replication dalam konfigurasi.
  - Cache service tidak memiliki retry logic untuk koneksi Redis (hanya try/except dengan log error).
- **Mitigasi:**
  - **Segera:** Tambahkan Redis ke `docker-compose.yml` dengan healthcheck dan restart policy.
  - **Segera:** Implementasikan **Redis connection retry** di `CacheService.__init__()` agar tidak langsung crash.
  - **Jangka menengah:** Gunakan Redis Sentinel atau Redis Cluster untuk high availability.
  - **Jangka menengah:** Buat **cache fallback ke filesystem-only** jika Redis unreachable (graceful degradation).

### 🟡 SPOF-4: Registry Builder Hardcoded (`api/registry_builder.py`)
- **Komponen:** `build_contracts_and_endpoint_map()` — 753 baris, semua endpoint didefinisikan manual
- **Keparahan:** **MEDIUM**
- **Alasan:**
  - Setiap endpoint dan kontrak didefinisikan secara eksplisit dalam dict literal raksasa.
  - Jika ada perubahan routing (rename path, tambah/hapus endpoint), harus diingat untuk update registry_builder — jika lupa, contract registry dan endpoint map menjadi **tidak sinkron** dengan realitas.
  - Tidak ada auto-discovery endpoint — semua mapping adalah hardcoded string.
  - Satu kesalahan sintaks atau referensi yang salah bisa membuat seluruh endpoint registry tidak valid.
- **Mitigasi:**
  - **Segera:** Tambahkan smoke test yang membandingkan registry dengan actual app routes (cek `app.routes` vs `endpoint_map`).
  - **Jangka menengah:** Implementasikan auto-discovery menggunakan decorator atau import hook untuk generate contract registry secara otomatis.
  - **Jangka menengah:** Refactor `registry_builder.py` menjadi modul modular per domain (auth, forecasting, weather, dll).

### 🟡 SPOF-5: Auth Middleware In-Process (Tunggal)
- **Komponen:** Middleware auth di `api/app_factory.py` baris 314-335 + `api/routes/auth.py`
- **Keparahan:** **MEDIUM**
- **Alasan:**
  - Auth berjalan sebagai middleware di dalam proses FastAPI yang sama — tidak ada auth gateway terpisah.
  - Jika backend crash karena alasan lain (misal OOM, deadlock), **auth ikut mati** — tidak ada permintaan yang bisa dilayani.
  - Token JWT diverifikasi dengan secret lokal yang disimpan di environment variable — tidak ada mekanisme token revocation (tidak ada blacklist Redis).
  - Semua route dilindungi oleh middleware yang sama — jika bug di middleware auth, **seluruh API tidak bisa diakses**.
- **Mitigasi:**
  - **Segera:** Implementasikan token blacklist di Redis (untuk logout paksa).
  - **Segera:** Tambahkan circuit breaker di auth middleware agar jika eksternal auth provider gagal, fallback ke cache.
  - **Jangka menengah:** Pisahkan auth ke service terpisah (API Gateway / Reverse Proxy seperti NGINX + auth_request).

### 🟡 SPOF-6: Single Supply Artifact Directory
- **Komponen:** `supply_forecasting/artifacts/` — direktori tunggal untuk semua model artifacts
- **Keparahan:** **MEDIUM**
- **Alasan:**
  - Semua file production-critical (ensemble predictions, config, metadata, leaderboard, manifest) berada dalam satu direktori.
  - Jika direktori ini terhapus tidak sengaja (`rm -rf`), corrupt, atau permissions bermasalah: **semua endpoint forecasting supply mengembalikan error**.
  - Tidak ada redundancy — tidak ada backup otomatis untuk artifacts ini (hanya backup manual DLinear promotion di `output/backups/`).
  - Loading artifacts dilakukan setiap request (tidak di-cache) — kegagalan baca file = kegagalan endpoint.
- **Mitigasi:**
  - **Segera:** Backup otomatis artifacts ke `output/backups/artifacts/` setiap kali ada training baru.
  - **Segera:** Implementasikan caching in-memory dengan TTL untuk artifact yang sering diakses (ensemble predictions).
  - **Jangka menengah:** Gunakan object storage (MinIO / S3) untuk artifact storage dengan versioning.

### 🟡 SPOF-7: Dual Benchmarking Implementation (v1 + v2)
- **Komponen:** `api/reports/benchmarking/` (v1) + `api/reports/benchmarking_v2/` (v2)
- **Keparahan:** **MEDIUM**
- **Alasan:**
  - Dua implementasi terpisah untuk fungsi yang sama — meningkatkan permukaan kegagalan dan biaya pemeliharaan.
  - Benchmarking v1 tidak dihapus setelah v2 dibuat — kode usang (dead code) tetap dipelihara.
  - Benchmarking v2 menggunakan database SQLite terpisah (`benchmarking_v2.db`) — satu lagi single point of failure tambahan.
  - Jika ada bug di salah satu, debugging menjadi ambigu (apakah bug di v1 atau v2?).
- **Mitigasi:**
  - **Segera:** Hapus benchmarking v1 setelah memastikan v2 berfungsi penuh.
  - **Segera:** Tambahkan integrasi test yang mencakup kedua implementasi untuk memastikan konsistensi.

### 🟢 SPOF-8: Environment Configuration (.env Tunggal)
- **Komponen:** `.env` + `.env.example` — satu sumber konfigurasi
- **Keparahan:** **LOW**
- **Alasan:**
  - Semua konfigurasi (DB path, CORS, auth secret, API keys) dari satu file `.env`.
  - `.env.example` sangat minimal (hanya 11 baris untuk indoor sensor) — tidak mendokumentasikan 30+ environment variable yang digunakan di seluruh kode.
  - Konfigurasi didefault di banyak tempat berbeda (`api/database.py`, `api/cache_service.py`, `api/app_factory.py`, `start-be.sh`, `docker-compose.yml`) — tidak ada konsistensi.
  - Jika `.env` hilang atau corrupt saat deploy, aplikasi menggunakan default yang mungkin tidak sesuai environment.
- **Mitigasi:**
  - **Segera:** Buat `.env.example` lengkap yang mendokumentasikan semua environment variable.
  - **Segera:** Validasi environment variable di startup dengan error message yang jelas.
  - **Jangka menengah:** Gunakan tool seperti `pydantic-settings` untuk validasi dan type coercion konfigurasi.

### 🟢 SPOF-9: Manual Service Management (Tanpa Orchestrator)
- **Komponen:** `start-be.sh` — script bash manual + tidak ada systemd/kubernetes
- **Keparahan:** **LOW**
- **Alasan:**
  - Service management dilakukan manual via `start-be.sh` (318 baris) — tidak ada systemd unit, supervisor, atau container orchestrator.
  - Jika proses crash, **tidak ada auto-restart** (kecuali docker-compose dengan `restart: unless-stopped`).
  - Monitoring hanya via `eco-monitor.sh` (747 baris) — script bash yang harus dijalankan manual, bukan daemon.
  - Tidak ada health check integration dengan orchestration platform.
- **Mitigasi:**
  - **Segera:** Buat systemd service file untuk production deployment.
  - **Segera:** Integrasikan `eco-monitor.sh` sebagai cron job untuk alerting otomatis.
  - **Jangka menengah:** Migrasi ke container orchestration (Kubernetes / Docker Swarm).

### 🟢 SPOF-10: External Integration — AWS Weather API
- **Komponen:** `weather/aws_store.py` — integrasi dengan AWS Weather Service
- **Keparahan:** **LOW**
- **Alasan:**
  - Ketergantungan pada API eksternal (AWS) yang bisa timeout, rate-limited, atau service disruption.
  - Tidak ada mekanisme fallback weather (misal menggunakan cached data atau NASA POWER).
  - Tidak ada retry dengan exponential backoff — hanya try/exception di store layer.
  - Jika AWS Weather tidak tersedia, endpoint `supply_physical` mungkin mengembalikan error atau menggunakan data basi.
- **Mitigasi:**
  - **Segera:** Implementasikan retry dengan exponential backoff dan jitter di `aws_store.py`.
  - **Segera:** Simpan weather cache lokal (SQLite atau filesystem) untuk serving data historis jika API down.
  - **Jangka menengah:** Gunakan multi-source weather provider dengan failover otomatis (AWS → NASA POWER → cached).

---

## Ringkasan Keparahan

| Level   | Jumlah | Daftar SPOF                          |
|---------|--------|--------------------------------------|
| 🔴 HIGH | 3      | SPOF-1 (SQLite), SPOF-2 (App Factory), SPOF-3 (Redis) |
| 🟡 MEDIUM | 4   | SPOF-4 (Registry Builder), SPOF-5 (Auth In-Process), SPOF-6 (Artifacts), SPOF-7 (Dual Benchmarking) |
| 🟢 LOW  | 3      | SPOF-8 (.env), SPOF-9 (Manual Management), SPOF-10 (AWS Weather) |

**Total: 10 Single Points of Failure teridentifikasi**

---

## Rekomendasi Prioritas

### Minggu 1-2 (Critical)
1. **SPOF-1:** Backup SQLite otomatis + cron job integrity check
2. **SPOF-3:** Redis docker-compose + retry logic + graceful degradation
3. **SPOF-2:** Pisahkan komponen opsional di `create_app()` agar startup tidak gagal total

### Minggu 3-4 (High)
4. **SPOF-5:** Token blacklist + circuit breaker auth
5. **SPOF-6:** Backup artifacts otomatis + in-memory caching
6. **SPOF-4:** Auto-verify registry vs actual routes

### Bulan 2 (Medium)
7. **SPOF-7:** Hapus benchmarking v1
8. **SPOF-8:** Pydantic settings untuk konfigurasi
9. **SPOF-9:** Systemd service / orchestration
10. **SPOF-10:** Multi-source weather dengan failover
