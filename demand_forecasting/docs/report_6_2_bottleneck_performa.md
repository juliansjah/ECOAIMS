# BOTTLENECK PERFORMA — ECOAIMS Backend v4

**Peran:** Performance Engineer  
**Tanggal:** 23 Mei 2026  
**Tujuan:** Identifikasi 3 bottleneck performa utama beserta indikator yang bisa di-monitor.

---

## 🔴 Bottleneck 1: SQLite Lock Contention (Single-Writer Bottleneck)

- **Deskripsi:**  
  SQLite adalah single-writer. Meskipun WAL mode memungkinkan concurrent read saat write, semua operasi write dikunci oleh satu writer lock. Dengan arsitektur saat ini:
  - `api/database.py` → semua route menggunakan session yang sama dari `SessionLocal()`.
  - `sqlite_busy_retry()` → exponential backoff dengan max 8 attempts (total ~2 detik wait sebelum timeout).
  - Setiap permintaan POST indoor sensor memicu **dual-write** (DB + Redis) + **auto-snapshot** (async fire-and-forget).
  - Benchmarking v2 menggunakan database SQLite terpisah (`benchmarking_v2.db`), mengurangi tekanan di DB utama, tetapi data inti tetap di satu file.
  - Jika ada 5+ request write simultan (misal sensor batch upload + weather ingestion + auth login), SQLite akan mengantri dan beberapa akan timeout.

- **Dampak:**  
  - `sqlite_busy_retry` menghabiskan waktu CPU untuk polling + sleep.
  - Request write bisa gagal dengan `database_is_locked` setelah 8 retry (~2 detik).
  - Karena `timeout=30` di `create_engine`, session bisa hold connection pool lebih lama dari yang dibutuhkan.
  - **Contoh skenario terburuk:** Jika ada batch upload CSV (1000 baris) + indoor sensor streaming bersamaan, lock contention meningkat drastis.

- **Indikator Monitoring:**
  | Indikator | Sumber | Threshold Waspada | Threshold Kritis |
  |-----------|--------|-------------------|------------------|
  | `sqlite_busy_retry_count` | Log pattern "database is locked" di `database.py` baris 50-51 | >5 retries/min | >20 retries/min |
  | `sqlite_busy_retry_duration_ms` | Durasi antara attempt pertama dan sukses | >500 ms/request | >1500 ms/request |
  | `sqlite_wal_checkpoint_count` | `PRAGMA wal_checkpoint` atau file size `.run/ecoaims.db-wal` | >10 checkpoints/min | >30 checkpoints/min |
  | `sqlite_write_queue_depth` | Jumlah thread menunggu write lock (estimasi dari concurrent requests) | >3 concurrent | >10 concurrent |
  | `http_5xx_rate` | Rate 503/500 pada endpoint write-POST | >1% dari total | >5% dari total |
  | `avg_write_latency_ms` | Latency rata-rata untuk POST /api/indoor/* | >200 ms | >1000 ms |

- **Mitigasi Rekomendasi:**
  - **Segera:** Kurangi `sqlite_busy_retry.max_attempts` dari 8 ke 5 agar feedback lebih cepat (fail fast).
  - **Segera:** Batch indoor sensor writes dengan buffer 100ms (kumpulkan, lalu flush batch).
  - **Jangka menengah:** Pisahkan write-heavy dan read-heavy ke SQLite terpisah (indoor readings → `indoor.db`, auth → `auth.db`).
  - **Jangka panjang:** Migrasi ke PostgreSQL untuk concurrent write scaling.

---

## 🔴 Bottleneck 2: Cache Miss Storm & Redis Single Point Dependency

- **Deskripsi:**  
  Cache service (`api/cache_service.py` — 1013 baris) mengimplementasikan 4 lapis caching:
  1. **In-memory** — via `CacheMetrics` dan registry objects.
  2. **Redis** — untuk fast access, TTL-based.
  3. **Filesystem** — snapshot JSON + SHA256 di `cache_snapshots/`.
  4. **Archive** — snapshot gzip di `cache_snapshots/archive/`.

  Masalah utama:
  - **Redis tidak ada di docker-compose** → di lingkungan container, Redis mungkin tidak berjalan sama sekali. Semua request langsung ke filesystem (lambat).
  - `CacheService.__init__()` melakukan `redis.from_url()` tanpa retry → jika Redis tidak reachable, **exception langsung muncul saat startup**.
  - Jika Redis crash setelah startup: semua operasi Redis gagal dengan `ConnectionError` → setiap request membuat log error + fallback ke filesystem.
  - Fallback ke filesystem masih **membaca file JSON dari disk** untuk setiap request → I/O blocking pada disk single-point.
  - Auto-snapshot setiap insert (fire-and-forget async) → jika banyak insert simultan, ada **snapshot storm** yang memenuhi disk.

- **Dampak:**
  - Cache miss = filesystem read = **10-50x lebih lambat** dari Redis (1-5ms vs 50-200ms per request).
  - Snapshot storm: jika 100 sensor readings per detik, setiap reading memicu `create_zone_snapshot()` → 100 file JSON + 100 file SHA256 per detik → disk I/O saturation.
  - Tanpa Redis: endpoint `/metrics` gagal generate Prometheus metrics, `dual_write_reading` selalu return `cache_success=False`.

- **Indikator Monitoring:**
  | Indikator | Sumber | Threshold Waspada | Threshold Kritis |
  |-----------|--------|-------------------|------------------|
  | `ecoaims_cache_hit_total` | `/metrics` endpoint (cache_service.py baris 881) | <80% hit rate | <50% hit rate |
  | `ecoaims_cache_miss_total` | `/metrics` endpoint | >20% miss rate | >50% miss rate |
  | `ecoaims_cache_mismatch_count` | `/metrics` endpoint baris 890 | >0 (SHA256 mismatch = data korupsi) | >5 dalam 1 jam |
  | `redis_ping_latency_ms` | `redis_client.ping()` setiap 10 detik | >10 ms | >100 ms (Redis overload) |
  | `snapshot_files_per_second` | Jumlah file di `cache_snapshots/*/snapshot_v*.json` yang berubah per detik | >5 files/sec | >20 files/sec |
  | `cache_snapshots_dir_size_mb` | Total size direktori cache_snapshots | >100 MB | >500 MB |
  | `cache_service_errors_total` | `/metrics` endpoint | >1% dari total ops | >5% dari total ops |

- **Mitigasi Rekomendasi:**
  - **Segera:** Buat Redis connection retry + graceful degradation (filesystem-only mode jika Redis unreachable).
  - **Segera:** Batasi auto-snapshot dengan **throttling** (maks 1 snapshot per zona per 5 menit), bukan setiap insert.
  - **Segera:** Tambahkan Redis ke docker-compose.yml dengan healthcheck.
  - **Jangka menengah:** Implementasikan **cache-aside pattern** (Redis L1 + filesystem L2).
  - **Jangka menengah:** Gunakan in-memory cache (contoh: `cachetools.TTLCache`) sebagai L0 sebelum Redis untuk data yang sangat sering diakses.

---

## 🟡 Bottleneck 3: Serial Async Job Processing & Thread Contention

- **Deskripsi:**  
  Beberapa pola async/job di aplikasi memiliki bottleneck serialisasi:

  1. **ThreadPoolExecutor single-thread untuk E2E pipeline** — `app_factory.py` baris 499:
     - `max_workers=1` → hanya 1 pipeline bisa jalan dalam satu waktu.
     - Pipeline E2E bisa memakan waktu 30-120 detik → semua request E2E lain antri atau timeout.
     - Circuit breaker (`_CircuitBreaker`) akan membuka setelah 3 failure dalam periode tertentu → semua request E2E langsung 503.

  2. **LSTM fallback chain** — Jika model utama gagal, ada fallback ke model lain. Setiap fallback butuh load ulang model dari disk → I/O blocking + CPU recompute. Fallback chain bersifat serial → total latency terakumulasi.

  3. **Optimizer dispatch job lock** — `optimizer_job_lock = Lock()` → semua permintaan optimizer dispatch diserialisasi. Jika optimizer runtime heavy (MILP solver), request lain harus menunggu.

  4. **E2E pipeline lock** — `e2e_pipeline_lock = Lock()` → pipeline lain tidak bisa jalan saat satu pipeline sedang berjalan.

  5. **Circuit breaker state lock** — `_CircuitBreaker._lock = Lock()` → thread-safe tapi menambah contention saat banyak request concurrent.

- **Dampak:**
  - **Sequential bottleneck:** Satu request lambat bisa memblokir request lain yang seharusnya cepat.
  - **Cascading failure:** Pipeline timeout → circuit breaker open → semua E2E request 503 → user retry → breaker tetap closed → **bad request storm**.
  - **Resource underutilization:** CPU idle saat satu thread menunggu I/O disk, sementara request lain mengantri.

- **Indikator Monitoring:**
  | Indikator | Sumber | Threshold Waspada | Threshold Kritis |
  |-----------|--------|-------------------|------------------|
  | `e2e_pipeline_queue_length` | Jumlah request E2E dalam antrian | >1 request | >5 requests |
  | `e2e_pipeline_avg_duration_s` | Rata-rata durasi pipeline | >30 detik | >120 detik |
  | `e2e_circuit_breaker_state` | `e2e_breaker.allow()` return | False (open) sesekali | False terus-menerus |
  | `e2e_circuit_breaker_failures` | Counter di `_CircuitBreaker._failure_count` | >2 failures/jam | >5 failures/jam |
  | `optimizer_job_avg_duration_s` | Rata-rata durasi optimizer solve | >5 detik | >30 detik |
  | `optimizer_job_queue_length` | Jumlah antrian job optimizer | >2 requests | >10 requests |
  | `lstm_fallback_count` | Counter fallback dari model utama ke fallback | >5% dari prediksi | >20% dari prediksi |
  | `lstm_fallback_avg_latency_ms` | Latensi tambahan dari fallback chain | >500 ms | >2000 ms |
  | `thread_pool_active_count` | ThreadPoolExecutor active threads | >1 (selalu) | >5 (jenuh) |
  | `lock_contention_rate` | Rate thread menunggu lock (`optimizer_job_lock`, `e2e_pipeline_lock`) | >1 contention/sec | >5 contentions/sec |

- **Mitigasi Rekomendasi:**
  - **Segera:** Naikkan `max_workers` dari 1 ke 3-5 untuk E2E pipeline, dengan **semaphore** untuk membatasi total concurrent pipeline.
  - **Segera:** Atur `optimizer_job_lock` menjadi **per-stream_id** (bukan global) agar optimizer untuk stream berbeda bisa berjalan paralel.
  - **Segera:** Implementasikan **request timeout** yang lebih ketat di circuit breaker (buka breaker dalam 5 detik, bukan 20 detik).
  - **Jangka menengah:** Pindahkan pipeline E2E dan optimizer ke **background task queue** (Celery / Redis Queue / ARQ) agar tidak memblokir HTTP thread pool FastAPI.
  - **Jangka menengah:** Implementasikan **fallback cache** untuk LSTM — simpan output prediksi terakhir di Redis dengan TTL 1 jam, agar fallback tidak perlu reload model dari disk.
  - **Jangka panjang:** Gunakan distributed task queue (Celery + Redis) untuk semua job berat, dengan worker auto-scaling.

---

## Ringkasan

| Bottleneck | Level | Dampak Utama | Indikator Kunci | Mitigasi Segera |
|------------|-------|--------------|-----------------|-----------------|
| **B1: SQLite Lock Contention** | 🔴 HIGH | Write timeout, request gagal di concurrent load | `sqlite_busy_retry_count` >5/min | Fail fast (kurangi max_retries), batch writes |
| **B2: Cache Miss Storm** | 🔴 HIGH | Semua request fallback ke filesystem (10-50x lebih lambat) | `cache_hit_rate` <80% | Redis retry + graceful degradation, throttle snapshots |
| **B3: Serial Async Jobs** | 🟡 MEDIUM | Request queue, cascading failure, CPU idle | `e2e_queue_length` >1 | Naikkan max_workers, per-stream lock, background queue |

---

## Rekomendasi Prioritas Berdasarkan Dampak

### Immediate (Next 24-48 jam)
1. **Redis graceful degradation** — CacheService harus bisa start tanpa Redis dan fallback ke filesystem-only.
2. **Throttle auto-snapshot** — Maks 1 snapshot per zona per 5 menit, bukan setiap insert.
3. **Naikkan E2E max_workers** ke 3-5 dengan semaphore.

### Short-term (Minggu 1-2)
4. **Optimizer lock per-stream** — Buka bottleneck serial optimizer dispatch.
5. **Fail fast SQLite** — Kurangi `max_attempts` dari 8 ke 5 agar feedback lebih cepat.
6. **Circuit breaker tuning** — Sesuaikan failure threshold dan open duration berdasarkan real traffic.

### Medium-term (Minggu 3-4)
7. **Background task queue** — Pindahkan pipeline E2E + optimizer ke Celery/ARQ.
8. **LSTM fallback cache** — Simpan prediksi terakhir di Redis agar fallback instan.
9. **Pisahkan database** — Indoor readings ke SQLite terpisah untuk mengurangi lock contention.
