# REKOMENDASI INSTRUMENTASI TAMBAHAN — ECOAIMS Backend v4

**Peran:** Observability Engineer  
**Tanggal:** 23 Mei 2026  
**Tujuan:** Berdasarkan bottleneck dan SPOF yang sudah diidentifikasi, berikan rekomendasi custom metrics, distributed tracing, dan alerting rules.

---

## 1. Custom Metrics Tambahan

Saat ini, satu-satunya metrics endpoint adalah `/metrics` yang mengekspos **cache metrics** dari `CacheService.get_prometheus_metrics()` (cache hits, misses, mismatches, snapshots, dual-writes). Berikut 15 metrik tambahan yang perlu dimonitor:

### 🔴 HIGH Priority — Database & Persistence

| # | Metric | Nama Prometheus | Tipe | Sumber | Threshold Waspada |
|---|--------|-----------------|------|--------|-------------------|
| **M1** | SQLite lock retry count | `ecoaims_sqlite_busy_retry_total` | Counter | `database.py` — `sqlite_busy_retry()` | >5/min |
| **M2** | SQLite lock retry duration | `ecoaims_sqlite_busy_retry_duration_ms` | Histogram | Ukur waktu antara attempt pertama dan terakhir | p50 >500ms |
| **M3** | SQLite WAL file size | `ecoaims_sqlite_wal_size_bytes` | Gauge | `os.path.getsize(".run/ecoaims.db-wal")` setiap 60 detik | >50 MB |
| **M4** | DB connection pool usage | `ecoaims_db_connection_in_use` | Gauge | `engine.pool.checkedin()` / `engine.pool.checkedout()` | >80% pool |

### 🔴 HIGH Priority — Cache & Redis

| # | Metric | Nama Prometheus | Tipe | Sumber | Threshold Waspada |
|---|--------|-----------------|------|--------|-------------------|
| **M5** | Cache hit ratio per layer | `ecoaims_cache_layer_hit_ratio` | Gauge | Hitung rasio hit/(hit+miss) per layer | <0.8 |
| **M6** | File-based snapshot latency | `ecoaims_cache_filesystem_read_ms` | Histogram | Ukur waktu baca file JSON dari disk | p95 >200ms |
| **M7** | Snapshot creation rate | `ecoaims_snapshot_created_total` | Counter | Di `/metrics` sudah ada, perlu label per zona | >10/min |
| **M8** | Redis connection status | `ecoaims_redis_connected` | Gauge (0/1) | `redis_client.ping()` setiap 30 detik | 0 (disconnected) |

### 🟡 MEDIUM Priority — Async Jobs & Circuit Breaker

| # | Metric | Nama Prometheus | Tipe | Sumber | Threshold Waspada |
|---|--------|-----------------|------|--------|-------------------|
| **M9** | E2E pipeline queue depth | `ecoaims_e2e_queue_depth` | Gauge | Hitung antrian di `e2e_jobs` dict | >1 |
| **M10** | E2E pipeline duration | `ecoaims_e2e_pipeline_duration_seconds` | Histogram | Ukur waktu di `run_e2e_pipeline_guarded()` | p95 >60s |
| **M11** | Circuit breaker state | `ecoaims_circuit_breaker_open` | Gauge (0/1) | `e2e_breaker.allow()` — 1 jika open | 1 (open) |
| **M12** | Circuit breaker failure count | `ecoaims_circuit_breaker_failures_total` | Counter | `_CircuitBreaker._failure_count` increment | >3 |
| **M13** | Optimizer job queue depth | `ecoaims_optimizer_queue_depth` | Gauge | Hitung antrian di `optimizer_jobs` dict | >2 |

### 🟢 LOW Priority — Application

| # | Metric | Nama Prometheus | Tipe | Sumber | Threshold Waspada |
|---|--------|-----------------|------|--------|-------------------|
| **M14** | Auth login attempt rate | `ecoaims_auth_login_attempts_total` | Counter (label: ok/fail) | `auth_login()` — count success vs failure | fail rate >10% |
| **M15** | Forecast fallback count | `ecoaims_forecast_fallback_total` | Counter (label: model) | Hitung setiap kali fallback chain digunakan | >5% of predictions |

---

## 2. Distributed Tracing

### Status Saat Ini
- ✅ **Correlation ID**: `X-Request-ID` header sudah ada — di-generate di `app_factory.py` baris 437 (`uuid4().hex`), diteruskan ke response header baris 450, dan di-log di JSON logger.
- ✅ **JSON structured logging**: Sudah ada di `api/json_logger.py` dengan field `request_id`, `fe_session`.
- ❌ **Tidak ada span/trace context**: Tidak ada OpenTelemetry, Jaeger, atau Zipkin integration.
- ❌ **Tidak ada propagation**: `X-Request-ID` tidak otomatis diteruskan ke layanan downstream (Redis, database queries, async tasks).

### Rekomendasi Implementasi Sederhana

#### Tahap 1: End-to-End Trace ID Propagation (Minggu 1)
Tambahkan **Trace ID** yang di-propagate ke semua komponen dengan `contextvars`:

```python
trace_id_var = contextvars.ContextVar("trace_id", default="")

@app.middleware("http")
async def tracing_middleware(request: Request, call_next):
    trace_id = request.headers.get("X-Trace-ID") or request.headers.get("X-Request-ID") or uuid4().hex
    span_id = uuid4().hex[:8]
    token = trace_id_var.set(trace_id)
    request.state.trace_id = trace_id
    request.state.span_id = span_id
    response = await call_next(request)
    response.headers["X-Trace-ID"] = trace_id
    trace_id_var.reset(token)
    return response
```

Kemudian di JSON logger, tambahkan field `trace_id` dan `span_id` ke setiap log record.

#### Tahap 2: Span untuk Database Queries (Minggu 2)
Bungkus eksekusi SQLAlchemy dengan span sederhana:

```python
def traced_query(label: str, fn, *args, **kwargs):
    trace_id = trace_id_var.get() or "unknown"
    span_id = uuid4().hex[:8]
    start = time.perf_counter()
    try:
        result = fn(*args, **kwargs)
        duration_ms = (time.perf_counter() - start) * 1000
        logger.info("db_span trace_id=%s span_id=%s label=%s duration_ms=%.2f ok=true",
                    trace_id, span_id, label, duration_ms)
        return result
    except Exception as e:
        duration_ms = (time.perf_counter() - start) * 1000
        logger.warning("db_span trace_id=%s span_id=%s label=%s duration_ms=%.2f ok=false error=%s",
                       trace_id, span_id, label, duration_ms, str(e))
        raise
```

#### Tahap 3: OpenTelemetry Integration (Jangka Menengah)
- Gunakan `opentelemetry-api` + `opentelemetry-sdk` + `opentelemetry-instrumentation-fastapi`.
- Export traces ke Jaeger / OTLP endpoint jika tersedia.
- Instrumentasi otomatis untuk FastAPI, SQLAlchemy, Redis, dan HTTP clients.

```python
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
trace.set_tracer_provider(TracerProvider())
tracer = trace.get_tracer(__name__)

if os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
    from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.trace.export import BatchSpanProcessor
    span_processor = BatchSpanProcessor(OTLPSpanExporter())
    trace.get_tracer_provider().add_span_processor(span_processor)
```

---

## 3. Alerting Rules

Format **Prometheus Alerting Rules** — dapat diadaptasi ke Grafana, PagerDuty, atau tool monitoring lain.

### 🔴 P1 — Critical (Respons dalam 15 menit)

| # | Rule | Expression | Durasi | Dampak |
|---|------|-----------|--------|--------|
| **A1** | SQLite Write Failures | `rate(ecoaims_sqlite_busy_retry_total[5m]) > 10` | 2m | Write timeout, data loss |
| **A2** | Circuit Breaker Open | `ecoaims_circuit_breaker_open == 1` | 1m | Semua E2E pipeline ditolak |
| **A3** | Redis Unreachable | `ecoaims_redis_connected == 0` | 30s | Cache miss storm besar |
| **A4** | High Cache Miss Rate | `rate(ecoaims_cache_miss_total[5m]) / (rate(ecoaims_cache_hit_total[5m]) + rate(ecoaims_cache_miss_total[5m])) > 0.8` | 5m | Cache tidak efektif |
| **A5** | Backend Not Ready | `probe_success{job="ecoaims-backend"} == 0` | 1m | Backend down total |

### 🟡 P2 — High (Respons dalam 1 jam)

| # | Rule | Expression | Durasi | Dampak |
|---|------|-----------|--------|--------|
| **A6** | SQLite Lock Contention | `rate(ecoaims_sqlite_busy_retry_total[5m]) > 5` | 5m | Write latency meningkat |
| **A7** | WAL File Too Large | `ecoaims_sqlite_wal_size_bytes > 50e6` | 10m | WAL checkpoint diperlukan |
| **A8** | E2E Pipeline Timeout | `rate(ecoaims_e2e_pipeline_duration_seconds_bucket{le="120"}[5m]) == 0` | 10m | Pipeline selalu timeout |
| **A9** | High Auth Fail Rate | `rate(ecoaims_auth_login_attempts_total{status="fail"}[5m]) / rate(ecoaims_auth_login_attempts_total[5m]) > 0.2` | 5m | Brute force attack |
| **A10** | Artifact File Missing | `absent(ecoaims_artifact_present{artifact="ensemble_test_predictions.csv"})` | 1m | Predictions endpoint error |

### 🟢 P3 — Warning (Respons dalam 24 jam)

| # | Rule | Expression | Durasi | Dampak |
|---|------|-----------|--------|--------|
| **A11** | Snapshot Dir Too Large | `ecoaims_cache_snapshots_dir_size_bytes > 500e6` | 30m | Disk usage tinggi |
| **A12** | Optimizer Queue Buildup | `ecoaims_optimizer_queue_depth > 5` | 10m | Optimizer jobs menumpuk |
| **A13** | Fallback Model Active | `rate(ecoaims_forecast_fallback_total[1h]) > 10` | 1h | Model utama bermasalah |
| **A14** | High HTTP 5xx Rate | `rate(http_requests_total{status=~"5.."}[5m]) > 0.05` | 5m | Internal server errors |
| **A15** | Low Cache Hit Rate | `rate(ecoaims_cache_hit_total[30m]) / (rate(ecoaims_cache_hit_total[30m]) + rate(ecoaims_cache_miss_total[30m])) < 0.6` | 15m | Cache degradation |

---

## 4. Instrumentasi yang Sudah Ada vs. Rekomendasi

| Komponen | Status Saat Ini | Rekomendasi |
|----------|----------------|-------------|
| **JSON structured logging** | ✅ Ada — `request_id`, `fe_session` | Tambahkan `trace_id`, `span_id` |
| **HTTP request logging** | ✅ Ada — middleware | Tambahkan body size, route params |
| **Cache metrics (Prometheus)** | ✅ Ada — `/metrics` endpoint | Tambahkan per-layer hit ratio |
| **Correlation ID** | ✅ Ada — `X-Request-ID` | Propagate ke async tasks & Redis |
| **Database query tracing** | ❌ Tidak ada | Wrapper `traced_query()` |
| **Span/trace context** | ❌ Tidak ada | OpenTelemetry atau span logger |
| **Custom business metrics** | ❌ Tidak ada | M1-M15 di atas |
| **Health check** | ✅ Ada — `/health`, `/health/deep` | Tambahkan dependency health |
| **Alerting** | ❌ Tidak ada | 15 aturan alerting P1-P3 |
| **Dashboard** | ❌ Tidak ada | Grafana dashboard |

---

## 5. Implementasi Prioritas

### Minggu 1 — Foundation
1. **Tambahkan `trace_id` ke JSON logger** — propagasi end-to-end.
2. **Implementasikan M1-M4 (SQLite metrics)** — monitoring database health.
3. **Implementasikan M5-M8 (Cache metrics per layer)** — monitoring cache effectiveness.
4. **Buat alert A1-A5 (Critical)** — SQLite, circuit breaker, Redis.

### Minggu 2 — Deepening
5. **Implementasikan M9-M13 (Async job metrics)** — E2E pipeline, optimizer, circuit breaker.
6. **Tracing wrapper untuk database queries** — span logging.
7. **Buat alert A6-A10 (High)** — lock contention, auth brute force, artifacts.
8. **Integrasikan metrics endpoint dengan Grafana** — visual dashboard.

### Minggu 3-4 — Advanced
9. **OpenTelemetry setup** — automated instrumentation.
10. **Buat alert A11-A15 (Warning)** — capacity planning.
11. **Custom Grafana dashboard** — real-time system overview.
12. **Integrasikan dengan PagerDuty / Slack** — notifikasi otomatis.
