# ARSITEKTUR & STRUKTUR SISTEM

> **Sistem:** ECO-AIMS (Energy Cost Optimization with AI-based Management System)
> **Versi:** BE v-4
> **Tanggal:** 23 Mei 2026

---

## 1. Komponen Backend

### 1.1 Ringkasan Stack
| Lapisan | Teknologi | Peran |
|---------|-----------|-------|
| Framework API | **FastAPI** + Uvicorn | REST API server, async request handling, CORS, rate limiting (SlowAPI) |
| ORM | **SQLAlchemy 2.0** | Object-relational mapping, session management, query building |
| Validasi | **Pydantic v2** | Request/response schema validation, data contracts |
| Auth | **JWT (HS256)** + PBKDF2-SHA256 | Stateless authentication, role-based access (RBAC), captcha |
| Logging | **Python logging** + JSON structured logs | Structured JSON logging with request ID, FE session tracking |
| Caching | **Redis** + Filesystem snapshots | Dual-write cache, per-zone snapshot, SHA256 integrity |
| Task Queue | In-process (ThreadPoolExecutor) | Async job execution for pipeline & optimizer dispatch |
| Database | **SQLite (WAL mode)** | Primary relational store |

### 1.2 Komponen Inti Backend

| Komponen | Nama/Path | Peran | Teknologi | Pola Komunikasi |
|----------|-----------|-------|-----------|-----------------|
| **API Gateway** | `api/app_factory.py:create_app()` | FastAPI app factory, middleware stack, route registration, CORS, auth middleware, rate limiter | FastAPI + CORSMiddleware + SlowAPIMiddleware | HTTP synchronous + middleware chain |
| **Auth Service** | `api/routes/auth.py` | Captcha generation, JWT creation/validation, PBKDF2 password hashing, RBAC enforcement | JWT (HS256), PBKDF2-SHA256, HMAC | HTTP request/response, dependency injection |
| **Forecasting Engine** | `ai_models/forecasting.py` | Multi-end-use demand forecasting (Linear, LSTM, Ensemble) | scikit-learn, TensorFlow (optional), NumPy | In-process method calls via `StreamForecastRegistry` |
| **Optimizer Dispatch** | `optimizer/adaptive_control.py` | Adaptive dispatch optimization (hybrid, MILP, RL, grid, MPC, CEM, GA) with battery guardrails | Custom MILP + RL heuristics | Async job submission (`202 Accepted`) with `OptimizerDispatchRegistry` |
| **Precooling Service** | `precooling/api.py` + `precooling/service.py` | Precooling/LAEOPF settings management, zone status, scenarios simulation, KPI, alerts | Custom Python logic | HTTP REST with state machine |
| **Dashboard Service** | `dashboard/monitoring.py` | Real-time energy monitoring, KPI calculation, state aggregation | Python in-memory (`DashboardMonitoringService`) | In-process shared state |
| **Alert Manager** | `dashboard/alerts.py` | Threshold-based alerting, alert history management | Python | Synchronous method calls |
| **Calibration Service** | `calibration/certification.py` | Model calibration, testing, certification pipeline | Custom Python | Method calls + dashboard integration |
| **End-to-End Pipeline** | `pipelines/end_to_end.py` | Full pipeline orchestration (supply → demand → forecast → optimize → dispatch) | Python + Circuit Breaker pattern | Async job submission with timeout/circuit breaker |
| **Ingestion Layer** | `ingestion/` | Data ingestion from CSV, MQTT, Modbus, BACnet, Excel | pandas, paho-mqtt, pymodbus, BAC0 | Adapter pattern per source |
| **Validation Layer** | `validation/` | Data cleaning, schema validation, quality checks, outlier detection, drift detection | pandas, numpy | Pipeline processing (validator chain) |
| **Feature Engineering** | `feature_engineering/` | Temporal features, lag/rolling transforms, PV/WT features, normalization | pandas, numpy | Pipeline processing via `FeatureEngineer` class |
| **Supply Forecasting** | `supply_forecasting/` | PV/WT energy production forecasting (Ridge, RF, XGBoost, DLinear, Ensemble) | scikit-learn, LightGBM, PyTorch | Batch training + artifact-based prediction |
| **Weather AWS Service** | `weather/` | AWS (Automatic Weather System) ingestion, normalization, quality control, aggregation | Python + SQLAlchemy | REST ingest → store → aggregate |
| **Supply Estimator** | `supply_estimator/` | Physical PV/WT estimation from weather data | Physics-based models | Method calls |
| **Benchmarking** | `api/reports/benchmarking/` + `benchmarking_v2/` | Model comparison, snapshot management, performance metrics | SQLAlchemy + pandas | REST API + SQLite persistence |
| **Cache Service** | `api/cache_service.py` | Dual-write (DB + Redis), filesystem snapshots with atomic rename, SHA256 integrity, reconciliation | Redis + Filesystem + gzip | Async dual-write + periodic reconciliation |
| **Job Registry** | `api/app_factory.py:StreamForecastRegistry/OptimizerDispatchRegistry` | Stream-scoped model/optimizer singleton management with re-creation on config change | Python dicts + Lock | Synchronous singleton registry |
| **Contract Registry** | `api/registry_builder.py` | Endpoint manifest, contract index, versioned contract validation | Python dataclasses | Static registry built at app startup |

### 1.3 Pola Komunikasi

```
Browser/FE → HTTP → FastAPI Gateway
                         ├── Auth Middleware (JWT + RBAC)
                         ├── Rate Limiter (SlowAPI)
                         ├── Request Logging Middleware
                         ├── CORS Middleware
                         └── Route Handlers
                              ├── Synchronous: Health, Dashboard, Contracts, Cache
                              ├── Async (202): Optimizer Dispatch, E2E Pipeline
                              └── Streaming: Sensor Energy Live
```

- **Synchronous request-response**: Mayoritas endpoint (health, dashboard, contracts, settings)
- **Async job pattern**: Optimizer dispatch dan E2E pipeline menggunakan `202 Accepted` + `GET /jobs/{job_id}` untuk polling status
- **Circuit Breaker**: E2E pipeline dilindungi `_CircuitBreaker` dengan failure threshold + open timeout
- **Registry pattern**: `StreamForecastRegistry` dan `OptimizerDispatchRegistry` untuk singleton management per stream_id
- **Middleware chain**: auth → rate limit → request logging → CORS

---

## 2. Komponen Frontend

### 2.1 Ringkasan Stack
| Lapisan | Teknologi | Peran |
|---------|-----------|-------|
| Framework | **Dash** (Plotly) + **Flask** | Multi-page reactive SPA dengan Flask auth gateway |
| Styling | **Bootstrap** (Dash Bootstrap Components) | Responsive layouts |
| State / Session | **Flask session** + `itsdangerous` URLSafeTimedSerializer | Signed session cookies, login state, CSRF tokens |
| HTTP Client | **requests** library | Backend API calls |
| Auth Gateway | **Flask middleware** + proxy pattern | Captcha forwarding, login proxy, cookie management |
| Contract Validation | `contract_registry.py` + `contract_negotiation.py` | Runtime response validation against registered contracts |
| Charts | **Plotly** (via Dash `dcc.Graph`) | Real-time KPI gauges, forecasting charts, dispatch visualization |

### 2.2 Komponen Frontend

| Komponen | Path | Peran | Teknologi |
|----------|------|-------|-----------|
| **App Factory** | `app.py` | Flask-Dash app creation, auth middleware, route setup, server startup | Flask + Dash |
| **Login Layout** | `layouts/login_layout.py` | Captcha + login form UI | Dash Bootstrap |
| **Main Layout** | `layouts/main_layout.py` | Dashboard tabs (Home, Monitoring, Forecast, Optimization, Settings, Reports, BMS, Precooling) | Dash Bootstrap + dcc.Tabs |
| **Forecasting Layout** | `layouts/forecasting_layout.py` | Supply baseline forecasting UI with model selection | Dash + Plotly |
| **Reports Layout** | `layouts/reports_layout.py` | Precooling impact reports, history, filtering | Dash + DataTable |
| **Data Service** | `services/data_service.py` | Central backend API client, contract validation, monitoring data processing | requests + contract validation |
| **Reports API** | `services/reports_api.py` | Reports-specific backend calls with contract validation | requests |
| **Monitoring Service** | `services/data_service.py` (integrated) | Energy monitoring data aggregation, KPI formatting | Python dict processing |
| **Callbacks** | `callbacks/*.py` | Dash reactive callbacks per feature (forecasting, optimization, auth, precooling, indoor, BMS, settings, reports) | Dash callback decorators |
| **Auth Gateway** | `app.py` (Flask routes) | Captcha proxy, login proxy, session management, CSRF protection | Flask session + requests |
| **Config** | `config.py` | Environment variables, API base URL, feature flags | Python env vars |

### 2.3 State Management
- **Auth State**: Flask session cookies (`ecoaims_session`, `ecoaims_csrf`, `ecoaims_captcha`) — signed by `itsdangerous`
- **Application State**: Dash reactive callbacks with `dcc.Store` for cross-tab data sharing
- **API Response Cache**: In-memory dicts with cooldown timers (`_BACKEND_DOWN_UNTIL_TS`, `_REPORTS_DOWN_UNTIL_TS`)
- **Contract Validation State**: `_LAST_ENDPOINT_CONTRACT` dicts tracking last validation status per service

### 2.4 Routing (Flask)
| Route | Metode | Fungsi |
|-------|--------|--------|
| `/` | GET | Landing page (redirects to `/login` if not authenticated) |
| `/login` | GET/POST | Login page with captcha |
| `/logout` | POST | Session destruction |
| `/api/auth/*` | GET/POST | Auth proxy to backend (captcha, login) |
| `/api/proxy/*` | GET/POST | Generic API proxy to backend |

### 2.5 Integrasi FE ↔ BE
```
Browser → Dash (Flask:8050) → Auth Gateway Proxy → Backend FastAPI (8008)
                                              ↓
                                        JWT Protection
                                              ↓
                                        Route Handlers
```

- **Auth Mode**: Proxy — FE meneruskan auth request ke BE, cookies di-forward ke browser
- **Contract Validation**: Setiap response API divalidasi terhadap registered contracts
- **Fallback**: Simulasi lokal jika backend down (diatur `ALLOW_LOCAL_SIMULATION_FALLBACK`)
- **CORS**: Backend mengizinkan origins dari FE (`ECOAIMS_ALLOWED_ORIGINS`)

---

## 3. Basis Data & Penyimpanan

### 3.1 Database (SQLite — WAL mode)

**Lokasi**: `.run/ecoaims.db`

**SQLite Pragmas yang diaktifkan:**
| Pragma | Nilai | Tujuan |
|--------|-------|--------|
| `journal_mode` | WAL | Concurrent read/write, write performance |
| `synchronous` | NORMAL | Balance durability/speed |
| `journal_size_limit` | 67,108,864 (64MB) | Prevent WAL file bloat |
| `cache_size` | -20000 (20MB) | In-memory cache |
| `mmap_size` | 134,217,728 (128MB) | Memory-mapped I/O |
| `temp_store` | MEMORY | Temp tables in RAM |
| `busy_timeout` | 5000ms | Busy wait timeout |

### 3.2 Skema Tabel

| Tabel | Deskripsi | Indeks Kunci | Unik Constraint |
|-------|-----------|-------------|-----------------|
| `users` | User accounts with RBAC roles | `idx_username` | `username` (unique) |
| `app_configs` | Key-value JSON config storage | `pk_key` | — |
| `simulation_data` | Persisted simulation results | `idx_id` | — |
| `daily_metrics` | Aggregated daily KPIs | `idx_date` | — |
| `indoor_readings` | Indoor sensor data (temp, RH, CO2) | `ix_indoor_readings_timestamp_utc`, `ix_indoor_readings_zone_id_timestamp_utc` | — |
| `indoor_readings_rejected` | Rejected indoor readings (validation failures) | `ix_indoor_readings_rejected_timestamp_utc`, `ix_indoor_readings_rejected_zone_id_timestamp_utc` | — |
| `indoor_ingest_idempotency` | Idempotency keys for indoor ingest | `pk_ingest_key` | — |
| `audit_log` | Immutable audit trail (SEC-02 / AUTH-02) | `idx_action` | — |
| `weather_observations` | AWS weather observations | `ix_weather_obs_station_id`, `ix_weather_obs_station_id_timestamp` | `uq_weather_obs_station_ts` (station_id + timestamp) |
| `benchmarking_snapshots` | Benchmarking v2 snapshots | `idx_snapshot_id`, `idx_created_at` | — |

### 3.3 Caching Architecture

| Lapisan | Teknologi | Mekanisme | TTL | Integritas |
|---------|-----------|-----------|-----|------------|
| **In-memory** | Python dicts | `StreamForecastRegistry`, `OptimizerDispatchRegistry`, `DashboardMonitoringService` | Seumur hidup app / sampai config berubah | Thread-safe via `Lock` |
| **Redis** | Redis >=5.0 | Key-value with prefix `ecoaims:indoor` | 1–24 jam (per data type) | SHA256 hash verification |
| **Filesystem** | JSON snapshots | Atomic rename pattern (`tempfile` → rename) | 24 jam (archive after) | SHA256 checksum per snapshot |
| **Archive** | Gzipped JSON | Retention-based cleanup (default 7 hari) | 7 hari | — |

**Cache Pattern**: Dual-write (DB + Redis simultaneously) dengan auto-snapshot setelah setiap insert.
**Reconciliation**: Periodik membandingkan Redis ↔ database, fix mismatch (cache-only or db-only entries).
**Prometheus Metrics**: `/metrics` endpoint exposes `cache_hit`, `cache_mismatch_count`, `cache_miss`.

### 3.4 Penyimpanan File

| Direktori | Tujuan | Jenis File |
|-----------|--------|------------|
| `output/csv/` | Pipeline output CSV exports | CSV |
| `output/reports/` | Generated reports | JSON, CSV, PDF |
| `output/uploads/` | CSV upload files | CSV |
| `output/tmp/` | Temporary artifacts (model training) | JSON, CSV, NPZ |
| `cache_snapshots/` | Zone snapshots + archive | JSON, JSON.gz, SHA256 |
| `supply_forecasting/artifacts/` | Trained model artifacts | CSV (predictions), model binaries |
| `output/backups/` | Pre-promotion backups | CSV |
| `.run/` | Runtime files (DB, logs, PID) | DB, log, env |

### 3.5 Pola Sinkronisasi

- **DB ↔ Cache (Redis)**: Dual-write pada setiap insert `indoor_readings`, reconciler periodik
- **DB ↔ Filesystem Snapshots**: Snapshot dibuat setelah insert, diverifikasi via SHA256
- **Artifact ↔ API**: Supply predictions dimuat dari file CSV (`supply_forecasting/artifacts/`) saat startup, dimuat ulang per request
- **Leaderboard ↔ Manifest**: `supply_model_leaderboard.csv` disinkronkan dengan model manifest endpoint

---

## 4. Integrasi Eksternal

### 4.1 Weather Data (AWS - Automatic Weather System)

| Aspek | Detail |
|-------|--------|
| **Source** | AWS stations (Automatic Weather System) |
| **Protocol** | HTTP REST (JSON) `POST /api/weather/aws/ingest` |
| **Schema** | `AwsWeatherPayload` — station_id, timestamp, temperature, humidity, pressure, GHI, wind_speed, wind_direction, rainfall, battery_voltage |
| **Processing** | normalize → quality_control → store (DB) → aggregate (daily) |
| **Storage** | `weather_observations` table (unique by station_id + timestamp) |
| **Quality** | Field-level quality flags (`good`, `suspect`, `bad`, `missing`) via `aws_quality_control.py` |
| **Aggregation** | Hourly → daily via `aws_aggregator.py` |
| **Endpoint** | `GET /api/weather/aws/observations` — query by station, time range, quality |

### 4.2 Sensor Data — Indoor Environment

| Aspek | Detail |
|-------|--------|
| **Source** | Indoor sensors (temperature, humidity, CO2) |
| **Protocol** | HTTP REST `POST /api/sensors/energy-live` + Indoor ingest endpoints |
| **Processing** | Validation → Dual-write (DB + Redis) → Auto-snapshot |
| **Idempotency** | `ingest_key` based deduplication via `indoor_ingest_idempotency` table |
| **Rejection** | Invalid readings stored in `indoor_readings_rejected` with reason |

### 4.3 SCADA / Building Automation — Protocol Adapters

| Adapter | Protokol | Fungsi | Implementasi |
|---------|----------|--------|-------------|
| **Modbus Adapter** | Modbus TCP | Read PLC/RTU registers (energy meters, power quality) | `ingestion/modbus_adapter.py` |
| **BACnet Adapter** | BACnet/IP | Read BMS points (HVAC, lighting, pump status) | `ingestion/bacnet_adapter.py` |
| **MQTT Adapter** | MQTT v3.1.1 | Subscribe sensor topics (weather station, smart meters) | `ingestion/mqtt_adapter.py` with `paho-mqtt` |

### 4.4 Authentication & Security

| Provider | Fungsi | Mekanisme |
|----------|--------|-----------|
| **Captcha** (built-in) | Human verification before login | Simple math/SVG captcha, one-time use, cookie-based |
| **JWT Auth** (built-in) | Stateless session management | HS256 HMAC-signed JWT, configurable TTL, refresh support |
| **RBAC** (built-in) | Role-based access control | Roles: `energy_manager`, `facility_operator`, `researcher`, `auditor`, `viewer` |
| **Rate Limiter** | DDoS & brute-force protection | SlowAPI (Redis-backed in production, in-memory in dev) |
| **Audit Trail** | Immutable action logging | `audit_log` table (SEC-02 / AUTH-02 compliant) |

### 4.5 File Upload / CSV

| Aspek | Detail |
|-------|--------|
| **Endpoint** | `POST /api/upload-csv` (multipart form-data) |
| **Storage** | `output/uploads/` — UUID-prefixed filenames |
| **Use Cases** | Manual weather data upload, forecasting data ingestion |
| **Validation** | File type check, size check (via FastAPI UploadFile) |

### 4.6 Docker Containerization

| Service | Image | Port | Dependencies |
|---------|-------|------|-------------|
| **backend** | FastAPI (build from Dockerfile) | 8008 | SQLite, Redis (optional) |
| **frontend** | Dash/Flask (commented in compose) | 8050 | backend |
| **redis** (optional) | redis:alpine (not in compose, configured via env) | 6379 | — |

### 4.7 Message / Event Flow

Tidak ada message broker eksternal (RabbitMQ, Kafka) — semua komunikasi internal in-process:
- Pipeline orchestration via method calls
- Async job tracking via in-memory dicts (`e2e_jobs`, `optimizer_jobs`)
- Alert propagation via in-process `AlertManager`
- Cache reconciliation berjalan inline (bukan background worker)

---

## 5. Diagram Alir Data (End-to-End)

```
[External Sources]
    ├── CSV Files ──────────→ ingestion/loader.py ──→ validation/ ──→ feature_engineering/
    ├── MQTT Sensors ───────→ ingestion/mqtt_adapter.py                                               
    ├── Modbus PLC ─────────→ ingestion/modbus_adapter.py            AI Pipeline
    ├── BACnet BMS ─────────→ ingestion/bacnet_adapter.py          ┌──────────────────┐
    ├── AWS Weather ────────→ weather/aws_* ──────────────────────→│ supply_forecasting│─→ Predictions
    └── Indoor Sensors ─────→ POST /api/sensors/energy-live        │ (Ridge, RF, XGB,  │   (CSV + API)
                                                                    │  DLinear, Ensemble)│
                                                                    └──────────────────┘
                                                                             ↓
              ┌──────────────────────────────────────────────────────────────┘
              ↓
   [FastAPI Backend]
    ├── Demand Forecasting (ai_models/) ──→ Multi-end-use forecast
    ├── Optimizer Dispatch (optimizer/) ──→ Dispatch plan (hybrid/MILP/RL)
    ├── Dashboard Service (dashboard/) ───→ KPI, State, Energy Data
    ├── Precooling (precooling/) ─────────→ HVAC precooling strategy
    └── Reports (api/reports/) ───────────→ Benchmarking results
              ↓
   [Database + Cache]
    ├── SQLite (WAL) ───────→ Schema: users, metrics, weather, indoor, audit
    ├── Redis ──────────────→ Indoor zone snapshots, reading cache
    └── Filesystem ─────────→ Cache snapshots, model artifacts, reports
              ↓
   [Dash Frontend :8050]
    ├── Auth Gateway (proxy)
    ├── Dashboard (energy monitoring, KPI)
    ├── Forecasting (supply prediction viewer)
    ├── Optimization (dispatch control)
    ├── Precooling (settings & simulation)
    ├── Reports (benchmarking, precooling impact)
    └── Settings (user preferences, app config)
```

---

## 6. Security Architecture

| Layer | Mekanisme | Detail |
|-------|-----------|--------|
| **Transport** | HTTPS enforcement (production) | `ECOAIMS_ENFORCE_HTTPS`, `ECOAIMS_FORCE_HTTPS` |
| **Authentication** | JWT (HS256) + PBKDF2-SHA256 | Stateless tokens, configurable TTL, refresh |
| **Authorization** | RBAC (5 roles) | Middleware-level `require_role()` decorator |
| **Rate Limiting** | SlowAPI (per-IP, per-endpoint) | Redis-backed in production, memory in dev |
| **CORS** | Origin whitelist | `ECOAIMS_ALLOWED_ORIGINS` — strict in production |
| **Input Validation** | Pydantic schemas | Type coercion, field constraints, custom validators |
| **Idempotency** | `ingest_key` + SHA256 | Deduplication at database level |
| **Audit Trail** | Immutable `audit_log` table | User action recording (SEC-02 / AUTH-02) |
| **Session Security** | Signed cookies (itsdangerous) | HttpOnly, Secure, SameSite=Lax |

---

## 7. Pipeline & Deployment Flow

### 7.1 Ringkasan Stack CI/CD

| Lapisan | Teknologi | Fungsi |
|---------|-----------|--------|
| **Version Control** | GitHub (monorepo) | Source of truth, branch management, PR workflow |
| **CI Server** | GitHub Actions | Automated lint, test, security scan on push/PR |
| **Static Analysis** | Ruff + SonarQube | Code quality, coverage, maintainability |
| **Security** | Bandit + pip-audit + semgrep | SAST, dependency vuln scan |
| **Artifact Registry** | GitHub (source-based) | No binary registry — deploy from git |
| **Container Registry** | Docker (optional) | Docker Hub / local registry for containerized deployment |
| **Deployment Target** | macOS host (bare metal) | Local dev, demo lane (launchd), realtime lane |
| **Orchestration** | launchd (macOS) + Makefile | Background services, restart policy |
| **Config Management** | `.env` files + environment variables | Per-lane configuration, secrets via file |

### 7.2 Tahapan CI/CD

```
[Push / PR] → GitHub Actions (ci.yml)
                  │
                  ├── 1. Checkout + Setup Python 3.11
                  ├── 2. Install Deps (pip)
                  ├── 3. Lint (ruff check)
                  ├── 4. Test (pytest tests/ -v)
                  │
                  └── [Manual] Local Gate (make check)
                           ├── lint
                           ├── test
                           ├── audit-callbacks
                           └── smoke
```

#### Trigger
| Event | Action | Branch |
|-------|--------|--------|
| `push` | CI pipeline (lint + test) | All branches |
| `pull_request` | CI pipeline (lint + test) | PR to any branch |
| Manual (`git push`) | Developer push triggers CI | Feature branches |

#### CI Pipeline Detail (`ci.yml`)
```yaml
name: ci
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
          cache: "pip"
      - name: Install
        run: |
          python -m pip install -U pip
          python -m pip install -r requirements-dev.txt
          python -m pip install -e .
      - name: Lint
        run: python -m ruff check .
      - name: Tests
        run: python -m pytest tests/ -v
```

#### Quality Gates (Local — `make check`)
Sebelum push ke remote, developer menjalankan:
```bash
make check    # lint + test + audit-callbacks + smoke
make sec-bandit      # SAST scan
make sec-pip-audit   # Dependency vulnerability scan
make sec-semgrep     # Semgrep SAST
make precommit-run   # Pre-commit hooks
```

#### Pre-commit Hooks (`.pre-commit-config.yaml`)
```yaml
repos:
  - repo: local
    hooks:
      - id: ruff
        name: ruff
        entry: bash -c './.venv/bin/python -m ruff check .'
        language: system
        pass_filenames: false
        always_run: true
```

### 7.3 Lingkungan & Strategi Promosi

#### Lingkungan

| Lingkungan | Host | Port BE | Port FE | Manajemen | Database |
|------------|------|---------|---------|-----------|----------|
| **Local Dev** | `127.0.0.1` (macOS) | 8008 | 8050 | `start-be.sh` / `start-fe.sh` manual | `.run/ecoaims.db` (SQLite) |
| **Demo Lane** | `127.0.0.1` (macOS launchd) | 8008 | 8050 | launchd always-on (`demo-full-install`) | `.run/ecoaims.db` (SQLite) |
| **Realtime Lane** | `127.0.0.1` (macOS launchd) | 8009 | — | launchd BE-only (`realtime-backend-install`) | `.run/ecoaims.db` (SQLite) |
| **Container** | Docker host | 8008 | 8050 | `docker-compose up` | SQLite (volume-mounted) |

#### Strategi Promosi

Tidak ada strategi **blue-green** atau **canary** formal. Promosi dilakukan secara **manual**:

```
Feature Branch → Merge ke main → Pull ke host → Restart service
```

| Tahap | Tindakan | Validasi |
|-------|----------|----------|
| **1. Development** | `git checkout -b feat/nama` | `make check` (lint + test + smoke) |
| **2. PR Review** | PR ke `main` | GitHub Actions (lint + test) + review manual |
| **3. Merge** | Merge ke `main` | CI passes |
| **4. Pull ke Production** | `git pull origin main` di host | — |
| **5. Restart Service** | `make dev-reset` atau `demo-backend-install` | `eco-monitor.sh` full health check |
| **6. Rollback (jika gagal)** | `git revert` + restart | — |

#### Rollback Strategy

Karena deployment bersifat **source-based** (bukan container image versioning):

| Skenario | Mekanisme Rollback | Perintah |
|----------|--------------------|----------|
| **Code regression** | `git revert HEAD` → restart | `git revert HEAD && make dev-reset` |
| **Database corruption** | Restore from backup | `cp .run/ecoaims.db.bak .run/ecoaims.db && ./start-be.sh` |
| **Model artifact failure** | Restore from `output/backups/` | `cp output/backups/*.csv supply_forecasting/artifacts/` |
| **Full stack failure** | Git checkout tag + restart | `git checkout tags/v1.0.0 && make dev-reset` |

### 7.4 Manajemen Konfigurasi & Secrets

#### Environment Variables

| Kategori | Variabel | Sumber | Contoh Nilai |
|----------|----------|--------|-------------|
| **Backend Runtime** | `ECOAIMS_ENV` | `.env` + env var | `dev` / `prod` |
| **Auth** | `ECOAIMS_AUTH_SECRET` | `.env` (file) | Random 256-bit hex |
| **Auth** | `ECOAIMS_ADMIN_PASSWORD_HASH` | `.env` (file) | PBKDF2-SHA256 hash |
| **Auth** | `ECOAIMS_AUTH_ENABLED` | `.env` | `true` / `false` |
| **Auth** | `ECOAIMS_REQUIRE_SECURE_AUTH` | `.env` | `true` (prod) |
| **CORS** | `ECOAIMS_ALLOWED_ORIGINS` | `.env` | `http://localhost:8050,http://frontend:8050` |
| **Database** | `SQLITE_PATH` | `.env` + Docker env | `/app/.run/ecoaims.db` |
| **HTTPS** | `ECOAIMS_ENFORCE_HTTPS` | `.env` | `true` (prod) |
| **Rate Limiting** | `ECOAIMS_REDIS_URL` | `.env` | `redis://localhost:6379` |
| **Cache** | `CACHE_SNAPSHOTS_DIR` | `.env` | `cache_snapshots` |
| **Monitoring** | `ECOAIMS_REPORTS_DIR` | `.env` | `output/reports` |

#### Secret Storage

| Metode | Keamanan | Digunakan Untuk |
|--------|----------|-----------------|
| `.env` file (gitignored) | File permission 600 | Dev environment secrets |
| `.run/backend.env` (auto-generated) | File permission 600 | Auth keys persisted by `start-be.sh bootstrap-env` |
| macOS Keychain | Encrypted | Production credentials (planned) |
| Environment variables in Docker | Container-scoped | Container deployment |
| **No vault** (HashiCorp Vault belum diimplementasi) | — | — |

#### Secret Rotation

| Secret | Frekuensi Rotasi | Mekanisme |
|--------|-------------------|-----------|
| `ECOAIMS_AUTH_SECRET` | Manual (per rilis) | Generate baru → update `.env` → restart |
| `ECOAIMS_ADMIN_PASSWORD_HASH` | Manual (perubahan user) | `scripts/seed_auth_users.py` |
| JWT Signing Key | Per session | Auto-generated di memory by `api/routes/auth.py` |
| API Keys (indoor) | Manual | Update di `.env` |

#### Bootstrap Auth Environment
```bash
# Generate env auth file (sekali, permission ketat)
bash scripts/run_backend_server.sh bootstrap-env
# Output: .run/backend.env dengan ECOAIMS_AUTH_SECRET random
```

### 7.5 Automasi & Gates

#### Pre-Deployment Gates

| Gate | Lokasi | Command / Trigger | Gagal? |
|------|--------|-------------------|--------|
| **Lint** | Local + CI | `make lint` (ruff) | Block commit via pre-commit, block CI |
| **Unit Test** | Local + CI | `make test` (pytest) | Block merge |
| **Security Scan** | Local (optional) | `make sec-bandit && make sec-pip-audit` | Warning (tidak blocking) |
| **Smoke Test** | Local | `make smoke` | Block deployment |
| **FE Integration** | Local | `make verify-fe-integration` | Block deployment |
| **Manifest Coverage** | Local | `make manifest-coverage` | Block deployment |
| **Contract Doctor** | Local | `make contract-doctor` | Warning |
| **Pre-commit** | Local (git hook) | `make precommit-run` | Block commit |

#### Pre-Release Gates (`make release-check`)

```bash
make release-check     # check + verify-fe + manifest-coverage
make release-check-stack  # stack-up + verify + fe-doctor + stack-down
make demo-preflight    # release-check + health-contract-snapshot
```

#### Monitoring Gates (Runtime)

| Gate | Tool | Frekuensi | Action |
|------|------|-----------|--------|
| **Health Check** | `/health` + `/health/deep` | Every request | Alert if 503 |
| **Contract Watch** | `scripts/health_contract_dashboard.py` | Every 30s (launchd) | Log mismatch to `health_contract.jsonl` |
| **System Monitor** | `eco-monitor.sh` | On-demand (full / quick / contract) | Manual investigation |
| **DB Integrity** | `GET /health/deep` (PRAGMA journal_mode) | Every deep health check | 503 if not WAL mode |
| **Circuit Breaker** | `_CircuitBreaker` (E2E pipeline) | Per pipeline run | 503 if open |
| **Rate Limiter** | SlowAPI | Per request | 429 if exceeded |

#### Deployment Automation

| Automasi | Tool | Fungsi |
|----------|------|--------|
| **Background Service** | macOS launchd | Auto-start on boot, restart on crash |
| **Stack Control** | `scripts/stack_control.py` | `up`/`down`/`restart`/`status` untuk BE+FE |
| **Log Rotation** | `scripts/rotate_logs.sh` | Auto-rotate logs >100MB, archive 90 hari |
| **Sensor Bridge** | `scripts/sensor_bridge.py` | Periodik generate energy data from CSV |
| **Health Snapshot** | `scripts/health_contract_dashboard.py` | Periodik catat health + contract ke jsonl |
| **Docker Compose** | `docker-compose.yml` | Containerized BE + FE + Redis |

#### Approval Workflow

Saat ini **tidak ada** approval gate formal di CI (GitHub Actions tidak memiliki environment approval). Proses approval manual:

```
Developer → PR → Review (manual) → Merge → Pull di host → Restart
```

Untuk production, disarankan menambahkan:
1. **Environment protection rules** di GitHub (required reviewers untuk `main`)
2. **Deployment tags** (`v*`) untuk rilis resmi
3. **GitHub Actions environments** dengan approval gate untuk `prod`

### 7.6 Container Deployment

#### Docker Build
```dockerfile
FROM python:3.12-slim
RUN apt-get update && apt-get install -y libopenblas-dev liblapack-dev
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
EXPOSE 8008
CMD ["uvicorn", "api.app_factory:app", "--host", "0.0.0.0", "--port", "8008"]
```

#### Docker Compose Stack
```yaml
services:
  backend:
    build: .
    ports: ["8008:8008"]
    volumes: ["./backend_data:/app/.run"]
    env_file: [".env"]
    environment:
      - SQLITE_PATH=/app/.run/ecoaims.db
      - ECOAIMS_ALLOWED_ORIGINS=http://localhost:8050,http://frontend:8050
  # frontend: (commented — deployed separately)
```

#### Build & Deploy Steps
```bash
# Build image
docker build -t ecoaims-backend:latest .

# Run with compose
docker-compose up -d

# Check health
curl http://localhost:8008/health
```

### 7.7 Ringkasan Makefile Targets untuk Pipeline

| Target | Kegunaan | Stage |
|--------|----------|-------|
| `install` | Install dependencies | Build |
| `lint` | Ruff code linting | Quality Gate |
| `test` | Pytest unit/integration tests | Quality Gate |
| `smoke` | Smoke test dashboard + API | Quality Gate |
| `check` | lint + test + audit-callbacks + smoke (gate) | Pre-commit |
| `release-check` | check + verify-fe-integration + manifest-coverage | Pre-deployment |
| `release-check-stack` | End-to-end release validation | Pre-deployment |
| `demo-preflight` | release-check + health-contract-snapshot | Pre-deployment |
| `sec-bandit` | SAST scan (bandit) | Security |
| `sec-pip-audit` | Dependency vuln scan | Security |
| `sec-semgrep` | Semgrep SAST | Security |
| `sonar-baseline` | SonarQube scan | Quality |
| `run-api` | Start backend dev server | Deployment |
| `dev` | Start BE + FE simultaneously | Deployment |
| `dev-reset` | Kill + restart BE + FE | Deployment |
| `stack-up` | Background BE + FE (pidfile) | Deployment |
| `stack-down` | Stop background BE + FE | Deployment |
| `stack-restart` | Restart background BE + FE | Deployment |
| `demo-full-install` | Install launchd (BE+FE+contract watch) | Production |
| `demo-full-uninstall` | Uninstall launchd services | Production |
| `services-install` | Install always-on macOS services | Production |
| `contract-doctor` | Validate endpoint contracts | Monitoring |
| `verify-fe-integration` | Check FE↔BE integration | Monitoring |
| `manifest-coverage` | Check endpoint manifest coverage | Monitoring |
| `health-contract-snapshot` | Snapshot health + contract status | Monitoring |
| `ops-watch` | Monitoring report (TAIL/MINUTES) | Monitoring |
| `clean` | Clean build artifacts | Maintenance |

---

## 8. Flowchart & Alur Data/Kontrol

### 8.1 Alur Request-Response (Synchronous)

#### Flow Diagram: FE → Gateway → BE → DB → Response

```
┌──────────┐     ┌──────────────┐     ┌──────────────────┐     ┌──────────────┐
│  Browser  │ ──→ │  Flask Auth  │ ──→ │  FastAPI Gateway │ ──→ │  SQLAlchemy  │
│ (Dash FE) │ ←── │  Gateway     │ ←── │  (app_factory)   │ ←── │  + SQLite    │
└──────────┘     └──────────────┘     └──────────────────┘     └──────────────┘
      │                  │                      │
      │ 1. GET /login    │                      │
      ├─────────────────→│                      │
      │                  │ 2. GET /api/auth/    │
      │                  │    captcha (proxy)    │
      │                  ├─────────────────────→│
      │                  │                      │ 3. Generate captcha
      │                  │                      │    (in-memory + cookie)
      │                  │                      │ 4. Set-Cookie:
      │                  │                      │    ecoaims_captcha
      │                  │                      │
      │                  │ 5. Response ←────────│
      │                  │    (captcha image)   │
      │ 6. Set-Cookie ←──│                     │
      │    (forwarded)   │                      │
      │                  │                      │
      │ 7. POST /login   │                      │
      │    (captcha +    │                      │
      │     credentials) │                      │
      ├─────────────────→│                      │
      │                  │ 8. POST /api/auth/  │
      │                  │    login (proxy)     │
      │                  ├─────────────────────→│
      │                  │                      │ 9. Validate captcha
      │                  │                      │10. Verify password
      │                  │                      │    (PBKDF2-SHA256)
      │                  │                      │11. Query `users` table
      │                  │                      ├──→ SQLite
      │                  │                      │12. Generate JWT
      │                  │                      │    (HS256, include role)
      │                  │ 13. Response ←───────│
      │                  │     (JWT token +     │
      │                  │      Set-Cookie:     │
      │                  │      ecoaims_session)│
      │ 14. Set-Cookie   │                     │
      │     ←────────────│                     │
      │    (session JWT) │                      │
```

#### Request-Response Detail per Endpoint Type

| Tipe Endpoint | Flow Lengkap | Contoh |
|--------------|--------------|--------|
| **Health/Public** | Browser → FastAPI → Response (tanpa auth) | `GET /health`, `GET /docs` |
| **Dashboard KPI** | Browser → Flask Gateway → FastAPI → Auth Middleware (JWT decode) → Route Handler → DashboardMonitoringService (in-memory) → Response | `GET /dashboard/kpi` |
| **Dashboard Energy Data** | Browser → Flask Gateway → FastAPI → Auth Middleware → Route → DB Query (SQLAlchemy) → Response | `GET /api/energy-data` |
| **Precooling Settings** | Browser → FastAPI → Precooling Service (state machine) → JSON Response | `GET/POST /api/precooling/settings` |
| **Weather Ingest** | AWS Station → FastAPI → Weather Normalizer → Quality Control → DB Store → Response | `POST /api/weather/aws/ingest` |
| **Indoor Sensor Push** | Sensor → FastAPI → Validation → Dual-write (DB + Redis) → Auto-snapshot → Response | `POST /api/sensors/energy-live` |
| **Upload CSV** | Browser → FastAPI → File save to `output/uploads/` → Response | `POST /api/upload-csv` |

#### Middleware Chain (FastAPI)

Setiap request melewati middleware dalam urutan berikut:

```
1. CORSMiddleware          — Handle CORS preflight + headers
2. SlowAPIMiddleware       — Rate limiting (per-IP, per-endpoint)
3. Auth Middleware         — JWT decode + RBAC (jika ECOAIMS_AUTH_ENABLED=true)
4. Request Logging         — JSON structured logging (method, path, status, duration, FE session)
5. Route Handler           — Business logic
6. Exception Handler       — Global catch for HTTPException, validation errors
```

#### Contract Validation (FE-side)

Setiap response dari BE ke FE melewati contract validation:

```
BE Response → contract_registry.validate_endpoint(endpoint_key, payload)
                  │
                  ├── ✓ Match → Data diteruskan ke Dash callback
                  │
                  └── ✗ Mismatch → Log error, tampilkan warning di UI
                        (field missing, type mismatch, version mismatch)
```

### 8.2 Alur Asinkron

#### Pola Async Job (Optimizer Dispatch & E2E Pipeline)

```
Client                     FastAPI                     Background Thread
  │                          │                              │
  │ POST /ai/optimizer/dispatch                             │
  ├─────────────────────────→│                              │
  │                          │ Validasi payload             │
  │                          │ Buat job_id (uuid)           │
  │                          │ Submit ke ThreadPoolExecutor  │
  │                          ├─────────────────────────────→│
  │ 202 Accepted             │                              │
  │ ←────────────────────────│                              │
  │ {job_id, status:         │                              │
  │  "processing"}           │                              │
  │                          │                              │
  │                          │                              ├─→ Optimizer Dispatch
  │                          │                              │   (hybrid/MILP/RL)
  │                          │                              │
  │ GET /ai/optimizer/       │                              │
  │ jobs/{job_id} (polling)  │                              │
  ├─────────────────────────→│                              │
  │                          │ Cari job_id di dict          │
  │ ←────────────────────────│                              │
  │ {status: "completed"     │                              │
  │  atau "processing"}      │                              │
  │                          │                              │
```

#### Optimizer Dispatch Detail

```
POST /ai/optimizer/dispatch
  │
  ├── 1. Normalize payload case (auto-fix casing key)
  ├── 2. Create OptimizerConfig with clamp/normalisasi
  ├── 3. Get or create AdaptiveDispatchOptimizer (registry pattern)
  ├── 4. Submit to background thread
  │       ├── Config validation & warnings
  │       ├── Dispatch run (hybrid/MILP/RL/MPC/CEM/GA)
  │       ├── Battery guardrail (SoC 20%-80%)
  │       └── Result stored in optimizer_jobs dict
  └── 5. Return 202 + job_id
```

#### E2E Pipeline Detail

```
POST /api/e2e/pipeline/run
  │
  ├── 1. Circuit Breaker check
  │       └── Open (503) → Reject request
  ├── 2. Submit to ThreadPoolExecutor (with timeout)
  │       ├── Load supply CSV + demand CSV
  │       ├── Feature engineering + validation
  │       ├── Forecast (multi-end-use)
  │       ├── Optimize dispatch
  │       └── Store results
  ├── 3. Timeout → Record failure → Circuit Breaker increment
  └── 4. Success → Record success → Circuit Breaker reset
```

#### Event-Driven Flows (In-process, Tanpa Message Broker)

| Flow | Trigger | Action | Sinkron/Async |
|------|---------|--------|---------------|
| **Sensor Ingest → Cache Update** | `POST /api/sensors/energy-live` | Dual-write ke DB + Redis, auto-snapshot | Async (fire-and-forget `asyncio.ensure_future`) |
| **Dispatch Complete → Dashboard Update** | Selesai background job | Dashboard state diperbarui via in-process `DashboardMonitoringService` | Sync (in-memory) |
| **E2E Pipeline Complete** | Selesai background job | Hasil tersimpan di `e2e_jobs` dict | Sync (in-memory) |
| **Health Degraded → Alert** | Health check gagal | `AlertManager` mencatat alert, dashboard menampilkan | Sync (in-process) |
| **Contract Mismatch Detected** | Response API divalidasi | `_LAST_ENDPOINT_CONTRACT` dict diperbarui, warning di UI | Sync (per request) |

#### Retry & Dead Letter

Sistem **tidak memiliki** mekanisme retry formal atau dead letter queue. Pola retry yang ada:

| Komponen | Mekanisme Retry | Batas | Dead Letter |
|----------|-----------------|-------|-------------|
| **SQLite Database** | `sqlite_busy_retry()` — exponential backoff (2^n * base_delay) | 8 attempts, max 1s delay | Tidak ada — exception naik ke handler |
| **E2E Pipeline** | Circuit breaker — setelah 3 failure, open selama 20s | 3 consecutive failures | Tidak ada — request ditolak 503 |
| **Health Check** | Periodic polling (30s via launchd) | Unlimited | Log ke `.run/health_contract.jsonl` |
| **Cache Reconciliation** | Inline scan + fix mismatches | Per-zone, per panggilan | Log mismatch ke report |

#### Future Queue Architecture (Rekomendasi)

Untuk production, disarankan menambahkan:
1. **Redis Queue** atau **Celery** untuk background job yang可靠
2. **Dead Letter Queue** untuk job yang gagal setelah retry habis
3. **Retry with exponential backoff** untuk external API calls
4. **Webhook notification** untuk notifikasi job completion ke FE

### 8.3 State & Session Management

#### Authentication State

| Lapisan | Mekanisme | Storage | TTL | Invalidasi |
|---------|-----------|---------|-----|------------|
| **Captcha** | SHA256 token in cookie | Cookie `ecoaims_captcha` (signed) | Single use | Consumed after login attempt |
| **JWT Session** | HS256 HMAC-signed token | Cookie `ecoaims_session` (HttpOnly, Secure) | Configurable (default: 1 jam) | Expired token → redirect ke login |
| **CSRF** | Random token in cookie | Cookie `ecoaims_csrf` (signed) | Per session | Match with request header |
| **FE Session** | `itsdangerous` URLSafeTimedSerializer | Flask session cookie | Per browser session | Clear on logout |
| **RBAC** | `role` claim in JWT payload | In-memory (decoded from JWT) | Per request | Re-decode setiap request |

#### Token Lifecycle

```
Login
  │
  ├── POST /api/auth/login
  │       ├── Validate captcha (one-time use)
  │       ├── Verify password (PBKDF2-SHA256)
  │       ├── Query `users` table for role
  │       └── Generate JWT payload:
  │             { sub: user_id,
  │               username, role,
  │               iat, exp (now + TTL) }
  │
  ├── Response:
  │       Set-Cookie: ecoaims_session=<JWT>;
  │         HttpOnly; Secure; SameSite=Lax; Path=/
  │
  ├── Every Request:
  │       Auth Middleware:
  │         1. Extract token from:
  │              - Authorization: Bearer <token> (priority)
  │              - Cookie: ecoaims_session (fallback)
  │         2. Decode + verify HMAC signature
  │         3. Check expiration (exp claim)
  │         4. Inject user info ke request.state
  │
  └── Logout:
        Clear cookie → session destroyed
        (JWT tetap valid hingga exp — no blacklist)
```

#### Cookie Inventory

| Cookie Name | Source | HttpOnly | Secure | SameSite | Fungsi |
|-------------|--------|----------|--------|----------|--------|
| `ecoaims_captcha` | BE auth | Yes | Yes | Lax | Captcha challenge token |
| `ecoaims_session` | BE auth | Yes | Yes | Lax | JWT bearer token |
| `ecoaims_csrf` | BE auth | No | Yes | Lax | CSRF protection token |
| `session` | Flask FE | Yes | Configurable | Lax | Flask signed session |

#### Cache Invalidation Strategy

| Cache | Invalidasi Trigger | Mekanisme | Latency |
|-------|--------------------|-----------|---------|
| **In-memory Model Registry** | Config change (different params) | `StreamForecastRegistry` — detect signature change → recreate model | Immediate |
| **Optimizer Registry** | Config change | `OptimizerDispatchRegistry` — detect signature change → recreate optimizer | Immediate |
| **Dashboard State** | New sensor data | `DashboardMonitoringService` — in-place update | Immediate |
| **Redis Cache** | TTL expiry | `redis.setex()` — TTL 1-24 jam | TTL-based |
| **Filesystem Snapshots** | New snapshot written | Atomic rename — `latest.json` pointing to newest version | Immediate |
| **Benchmarking Cache** | Rebuild trigger | `POST /api/reports/benchmarking/rebuild` → regenerate from artifacts | Manual |
| **Contract Registry** | App restart | Static dict re-built at startup | Restart |

#### FE State Cooldown Pattern

Frontend menggunakan cooldown untuk mencegah hammering ke backend yang down:

```python
_BACKEND_DOWN_UNTIL_TS: float = 0.0
_BACKEND_COOLDOWN_S: float = 5.0   # dari env MONITORING_BACKEND_COOLDOWN_S

def _should_skip_request():
    if time.time() < _BACKEND_DOWN_UNTIL_TS:
        return True  # Skip — backend dalam cooldown
    return False

def _record_backend_down():
    _BACKEND_DOWN_UNTIL_TS = time.time() + _BACKEND_COOLDOWN_S
```

### 8.4 Edge Cases & Fallback

#### Timeout Handling

| Komponen | Timeout | Behavior |
|----------|---------|----------|
| **E2E Pipeline** | `ECOAIMS_E2E_RUN_TIMEOUT_S` (default: 0 = no timeout) | `TimeoutError` → circuit breaker increment → 504 Gateway Timeout |
| **SQLite Busy** | `sqlite_busy_retry` max 8 attempts × exponential backoff | Max ~2.5 detik → `OperationalError` jika masih locked |
| **HTTP Client (FE → BE)** | Requests library default (~30s) | `requests.exceptions.Timeout` → fallback ke simulasi lokal |
| **Redis Connection** | Default Redis client timeout | `redis.exceptions.ConnectionError` → fallback ke filesystem |
| **Launchd Health Check** | 2.5s × 12 retries = 30s max | Backend dianggap gagal start |

#### Circuit Breaker (E2E Pipeline)

```python
class _CircuitBreaker:
    def __init__(self, *, failure_threshold: int, open_seconds: float):
        self._failure_threshold = failure_threshold  # default: 3
        self._open_seconds = open_seconds            # default: 20
    
    def allow(self) -> bool:     # Cek apakah request diizinkan
    def record_success(self):    # Reset failure count
    def record_failure(self):    # Increment; jika >= threshold → open
```

| State | Behavior |
|-------|----------|
| **Closed** | Semua request diproses normal |
| **Open** | Semua request langsung 503 (selama `open_seconds`) |
| **Half-Open** | (Tidak diimplementasi — setelah `open_seconds` langsung closed kembali) |

⚠️ **Catatan**: Circuit breaker tidak memiliki half-open state — setelah `open_seconds` berlalu, langsung closed kembali. Ini bisa menyebabkan thundering herd jika failure bersifat persisten.

#### Graceful Degradation

| Skenario | Degraded Behavior | User Experience |
|----------|-------------------|-----------------|
| **Backend Down** | FE menggunakan `ALLOW_LOCAL_SIMULATION_FALLBACK` → simulasi data lokal | Dashboard menampilkan data simulasi, banner "Offline Mode" |
| **Database Locked** | `sqlite_busy_retry` exponential backoff, lalu 500 | Request gagal, retry otomatis dari FE |
| **Model Artifact Missing** | Endpoint supply predictions return error, FE hide forecasting tab | Forecasting tab tidak tersedia |
| **Redis Down** | Fallback ke filesystem snapshots (get_zone_snapshot) | Cache mungkin stale, data tetap tersedia |
| **TensorFlow Unavailable** | Forecasting fallback dari LSTM → Linear Regression (dengan `warning` field) | Response `backend: "linear_sequence"` + `warning` |
| **Rate Limit Exceeded** | SlowAPI return 429 | FE menampilkan "Too Many Requests" |
| **Contract Mismatch** | Contract validation gagal → warning di log, data tetap dikirim dengan flag | UI mungkin menampilkan data tidak lengkap |
| **E2E Pipeline Circuit Open** | Request langsung 503 | FE menampilkan "Pipeline temporarily unavailable" |
| **Optimizer Job TTL Expired** | Job dihapus dari dict, GET job return 404 | FE menampilkan "Job expired" |

#### Fallback Chain (Forecasting)

Sistem forecasting memiliki fallback chain untuk memastikan ketersediaan:

```
Request: model_type="lstm" atau "auto"
  │
  ├── 1. Coba LSTM (TensorFlow)
  │       ├── ✓ Berhasil → Return LSTM forecast
  │       └── ✗ Gagal (TF tidak terinstal / model error)
  │             └── Log warning → Lanjut ke fallback
  │
  ├── 2. Fallback: Linear Regression
  │       ├── ✓ Berhasil → Return linear forecast + warning
  │       └── ✗ Gagal → 500 error
  │
  └── Response menyertakan field `warning` jika fallback terjadi
```

#### Error Envelope Pattern

Backend menggunakan error envelope untuk respons error yang konsisten:

| Status Code | Arti | Response Body |
|-------------|------|---------------|
| `200` | Success | Data sesuai kontrak |
| `202` | Accepted (async) | `{job_id, status: "processing", effective_optimizer_config, warnings}` |
| `400` | Bad Request | `{detail: "deskripsi error"}` |
| `401` | Unauthorized | `{detail: "authentication_required"}` |
| `403` | Forbidden | `{detail: "insufficient_permissions"}` |
| `404` | Not Found | `{detail: "resource_not_found"}` |
| `422` | Validation Error | `{detail: [...Pydantic validation errors...]}` |
| `429` | Rate Limited | `{detail: "rate_limit_exceeded"}` + Retry-After header |
| `500` | Internal Error | `{detail: "internal_server_error"}` (detail disembunyikan di prod) |
| `503` | Service Unavailable | `{detail: "e2e_pipeline_circuit_open"}` |
| `504` | Gateway Timeout | `{detail: "e2e_pipeline_timeout"}` |

#### Data Integrity & Edge Case Handling

| Edge Case | Detection | Handling |
|-----------|-----------|----------|
| **Negative predictions** | Supply forecasting validation | Clamp ke 0, log warning |
| **Missing timestamps** | Weather aggregation | Forward-fill + interpolation |
| **Duplicate sensor readings** | Idempotency key (`ingest_key`) | Skip if key exists (HTTP 200 with "duplicate" flag) |
| **Out-of-order data** | Timestamp comparison | Sort ascending, warn if drift > threshold |
| **NaN/Inf values** | Quality control (`aws_quality_control`) | Flag as `bad`, exclude from aggregation |
| **Battery SoC out of range** | Optimizer guardrail | Clamp 20%-80%, add warning `BATTERY_SOC_CLAMPED` |
| **Casing mismatch** | Payload normalization | Auto-fix casing, add warning `PAYLOAD_CASE_NORMALIZED` |
| **Stale snapshots** | TTL-based cleanup | Archive old snapshots, delete expired |
| **SQLite WAL file bloat** | `journal_size_limit=64MB` | Auto-truncate at checkpoint |

---

## 9. Struktur & Analisis Log Files

### 9.1 Ringkasan Stack Observability

| Lapisan | Teknologi | Fungsi |
|---------|-----------|--------|
| **Log Format** | JSON structured (via `JSONFormatter`) | Semua log backend dalam format JSON |
| **Log Transport** | stdout + file sink | Stream ke stdout, disimpan ke file di `.run/` |
| **Request Tracing** | UUID-based `request_id` per request | Correlation ID via `X-Request-ID` header + contextvars |
| **FE Session Tracking** | `fe_session` context var + `X-ECOAIMS-FE-SESSION` header | Menghubungkan log BE dengan sesi FE |
| **Audit Trail** | DB table `audit_log` (immutable) | Semua user actions terekam |
| **Health Monitoring** | `eco-monitor.sh` + `/health` + `/health/deep` | Runtime health checks |
| **Contract Watch** | `health_contract_dashboard.py` | Periodik snapshot health + contract |
| **System Monitor** | `eco-monitor.sh` (3 mode) | Port check, endpoint check, contract check |
| **Log Rotation** | `scripts/rotate_logs.sh` | Auto-rotate > 100 MB, archive 90 hari |
| **Metrics** | Prometheus format via `/metrics` | Cache hit/miss, snapshots, dual-write |

> ⚠️ **Catatan**: ECO-AIMS saat ini **tidak** menggunakan ELK Stack, Grafana, Loki, atau Datadog. Observability berbasis file log + script monitoring + database audit trail.

### 9.2 Sumber Log

#### A. Backend Application Log (`backend.log`)

| Aspek | Detail |
|-------|--------|
| **File** | `.run/backend.log` |
| **Source** | stdout/stderr dari proses uvicorn |
| **Format** | JSON per baris (JSON Lines) |
| **Logger Names** | `api.qa_scorecard_fastapi`, `api.auth`, `api.cache_service`, `uvicorn`, `uvicorn.error`, `uvicorn.access`, `fastapi` |
| **Level** | INFO, WARNING, ERROR, DEBUG (dev) |
| **Content** | HTTP request log, business logic events, model loading, DB operations, errors |

#### B. Frontend Log (`frontend.log`)

| Aspek | Detail |
|-------|--------|
| **File** | `.run/frontend.log` (dari monitoring BE) |
| **Source** | Dash/Flask application stdout |
| **Format** | Plain text (standard logging) |
| **Content** | Callback errors, API response validation, auth events |

#### C. Contract Watch Log (`health_contract.jsonl`)

| Aspek | Detail |
|-------|--------|
| **File** | `.run/health_contract.jsonl` |
| **Source** | `scripts/health_contract_dashboard.py` via launchd (interval 30s) |
| **Format** | JSON Lines (`.jsonl`) — satu snapshot per baris |
| **Content** | Timestamp, health status, startup-info summary, contracts/index summary, endpoint map count |

#### D. Audit Trail (Database)

| Aspek | Detail |
|-------|--------|
| **Table** | `audit_log` |
| **Source** | `api/routes/ingest.py` + middleware logging |
| **Format** | SQL row dengan JSON field |
| **Schema** | `id`, `timestamp`, `user_id`, `action` (indexed), `details` (JSON) |
| **Immutability** | Insert-only, no update/delete |
| **Compliance** | SEC-02 / AUTH-02 |

#### E. Launchd Service Logs

| File | Source | Konten |
|------|--------|--------|
| `.run/launchd/backend.err.log` | launchd stderr | BE startup errors, crashes |
| `.run/launchd/backend.out.log` | launchd stdout | BE startup info, health |
| `.run/launchd/contractwatch.demo8008.err.log` | launchd stderr | Contract watcher errors |
| `.run/launchd/contractwatch.demo8008.out.log` | launchd stdout | Contract watcher health snaps |
| `.run/launchd/frontend.err.log` | launchd stderr | FE startup errors |
| `.run/launchd/frontend.out.log` | launchd stdout | FE startup info |
| `.run/launchd/sensorbridge.rt8009.err.log` | launchd stderr | Sensor bridge errors |
| `.run/launchd/sensorbridge.rt8009.out.log` | launchd stdout | Sensor bridge data flow |

#### F. Operational Snapshots

| File | Format | Frekuensi | Konten |
|------|--------|-----------|--------|
| `.run/ops_watch_latest.txt` | Plain text | Per panggilan `ops/watch` | Ringkasan monitoring |
| `.run/static_analysis_report.json` | JSON | Per `make static-report` | Ruff + pytest results |
| `.run/fpa_det_snapshot.json` | JSON | Periodik | FPA detection snapshot |

### 9.3 Format & Level

#### Log Format (JSON)

Setiap baris log backend berbentuk JSON object:

```json
{
  "timestamp": "2026-05-23T12:34:56.789+00:00",
  "level": "INFO",
  "logger": "api.qa_scorecard_fastapi",
  "message": "http_request method=POST path=/api/auth/login status=200 duration_ms=45 request_id=a1b2c3d4... fe_session=fe_abc123",
  "fe_session": "fe_abc123",
  "request_id": "a1b2c3d4e5f6..."
}
```

#### Field Descriptions

| Field | Tipe | Contoh | Sumber |
|-------|------|--------|--------|
| `timestamp` | ISO 8601 | `2026-05-23T12:34:56.789+00:00` | `datetime.utcnow()` |
| `level` | string | `INFO`, `WARNING`, `ERROR` | Logging level |
| `logger` | string | `api.auth` | Logger name |
| `message` | string | `http_request method=POST path=/api/auth/login...` | Log message with key=value pairs |
| `fe_session` | string | `fe_abc123` | `X-ECOAIMS-FE-SESSION` header |
| `request_id` | string | `a1b2c3d4...` | `X-Request-ID` header atau UUID |
| `exception` | string | `Traceback (most recent call last):...` | Hanya ada jika exception |

#### HTTP Request Log Format

Backend mencatat setiap request HTTP dalam format key=value:

```
http_request method=GET path=/dashboard/kpi status=200 duration_ms=12 request_id=xxx fe_build=demo-20260523 fe_session=yyy fe_version=1.0 headers={...}
```

Fields:
- `method` — HTTP method (GET, POST, PUT, DELETE)
- `path` — Request path (normalized)
- `status` — HTTP status code
- `duration_ms` — Response time in milliseconds
- `request_id` — UUID or X-Request-ID from client
- `fe_build` — Frontend build ID (`X-ECOAIMS-FE-BUILD`)
- `fe_session` — Frontend session ID (`X-ECOAIMS-FE-SESSION`)
- `fe_version` — Frontend version (`X-ECOAIMS-FE-VERSION`)
- `headers` — Masked request headers (sensitive headers redacted via `mask_sensitive_headers`)

#### Log Levels

| Level | Penggunaan | Contoh |
|-------|-----------|--------|
| `DEBUG` | Development only — detailed flow | Model loading steps, cache operations |
| `INFO` | Normal operations — request log, startup | `http_request`, `Backend berjalan`, `Database tables created` |
| `WARNING` | Kondisi abnormal tapi tidak fatal | `LSTM gagal dibangun — Fallback ke Linear Regression`, `Auto-snapshot after insert failed` |
| `ERROR` | Error yang memerlukan investigasi | `Error creating snapshot`, `Dual-write error`, `HTTPException` |
| `CRITICAL` | System-level failure | Startup failure, circuit breaker open (503) |

#### Correlation ID Flow

```
Browser/FE                     FastAPI                        File Log
  │                              │                              │
  │ Request (X-Request-ID:       │                              │
  │   uuid/acak atau header)     │                              │
  ├─────────────────────────────→│                              │
  │                              │ request.state.request_id = x │
  │                              │ request_id_var.set(x)       │
  │                              │                              │
  │                              │ Process request              │
  │                              │   ├── Auth middleware        │
  │                              │   ├── Route handler          │
  │                              │   └── DB queries             │
  │                              │                              │
  │                              │ logger.info("http_request    │
  │                              │   request_id=%s ...", x)    │
  │                              ├─────────────────────────────→│ JSON line {"request_id": "x",...}
  │                              │                              │
  │ ←────────────────────────────│                              │
  │ Response (X-Request-ID: x)   │                              │
```

#### Error Envelope Format

Backend menggunakan Pydantic model untuk error response:

```python
class ErrorDetail(BaseModel):
    code: str        # e.g. "VALIDATION_ERROR", "AUTH_FAILED"
    message: str     # Human-readable description
    details: dict | None  # Optional additional context

class ErrorEnvelope(BaseModel):
    ok: bool = False
    error: ErrorDetail
    request_id: str | None
```

#### Audit Log Schema

```python
class AuditLog(Base):
    __tablename__ = "audit_log"
    id = Column(Integer, primary_key=True)
    timestamp = Column(DateTime, nullable=False, default=utcnow)
    user_id = Column(String, nullable=False, default="unknown")
    action = Column(String, nullable=False, index=True)
    details = Column(JSON, nullable=False, default=dict)
```

| Action | Detail Example |
|--------|---------------|
| `CSV_UPLOAD` | `{"filename": "data.csv", "size": 1024, "uploaded_by": "admin"}` |
| `LOGIN_SUCCESS` | `{"username": "admin", "ip": "192.168.1.1"}` |
| `LOGIN_FAILED` | `{"username": "admin", "ip": "192.168.1.1", "reason": "invalid_password"}` |
| `SETTINGS_CHANGE` | `{"key": "precooling_mode", "old": "auto", "new": "manual"}` |

### 9.4 Pola Error & Anomali

#### Error Classification

| Kategori | Kode HTTP | Contoh | Dampak |
|----------|-----------|--------|--------|
| **Validation** | 400, 422 | Missing field, wrong type | Request ditolak, user diminta koreksi |
| **Authentication** | 401 | JWT expired, invalid token | Redirect ke login |
| **Authorization** | 403 | Insufficient role | Fitur tidak dapat diakses |
| **Resource** | 404 | Job not found, artifact missing | Polling gagal, FE fallback |
| **Rate Limit** | 429 | Too many requests | Cooldown, retry later |
| **Internal** | 500 | DB error, model crash | Log error, FE tampilkan pesan |
| **Circuit Open** | 503 | Pipeline circuit breaker | FE tampilkan "Temporarily unavailable" |
| **Timeout** | 504 | E2E pipeline timeout | FE retry |

#### Common Error Patterns (Production)

| Pattern | Log Snippet | Frekuensi | Root Cause | Mitigasi |
|---------|-------------|-----------|------------|----------|
| **Database Locked** | `OperationalError: database is locked` | Low | SQLite concurrent writes | `sqlite_busy_retry`, WAL mode, retry logic |
| **LSTM Fallback** | `WARNING — LSTM gagal dibangun... Fallback ke Linear Regression` | Medium | TensorFlow tidak terinstal atau NumPy 2.x | Conditional import, auto-fallback dengan warning |
| **Contract Mismatch** | `Contract mismatch detected for endpoint X` | Medium | BE/FE version mismatch | `health_contract.jsonl` monitoring |
| **Circuit Breaker Open** | `e2e_pipeline_circuit_open` → 503 | Low | Pipeline timeout atau error beruntun | Auto-recover setelah `open_seconds` |
| **Cache SHA256 Mismatch** | `SHA256 mismatch for zone X` | Low | Filesystem corruption | Reconciliation, fallback to DB |
| **Idempotency Duplicate** | Tidak ada log error — silent 200 with "duplicate" flag | High (normal) | Sensor data dikirim ulang | Intentional — idempotency by design |
| **Backend Cooldown** | FE skip request — `_BACKEND_DOWN_UNTIL_TS` | Medium | Backend tidak merespon | Cooldown + local simulation fallback |

#### Log Analysis Commands

```bash
# Cari error dalam 50 baris terakhir
tail -50 .run/backend.log | grep -E '"level":"(ERROR|CRITICAL|WARNING)"'

# Cari HTTP 500 errors
grep -E '"status":5[0-9][0-9]' .run/backend.log

# Cari slow requests (> 1000ms)
grep -E '"duration_ms":[1-9][0-9]{3,}' .run/backend.log

# Cari fallback events
grep -i "fallback" .run/backend.log

# Cari contract mismatches
grep -i "mismatch" .run/backend.log

# Hitung frekuensi error per jam
grep -c "ERROR" .run/backend.log

# Cari traceback (exception stack)
grep -E '"exception"' .run/backend.log | python3 -c "
import sys, json
for line in sys.stdin:
    try:
        data = json.loads(line)
        print(f\"=== {data.get('timestamp')} [{data.get('level')}] {data.get('logger')} ===\")
        print(data.get('exception', '')[:500])
    except: pass
"

# Monitor real-time
tail -f .run/backend.log | while read line; do
    echo "$line" | python3 -m json.tool 2>/dev/null || echo "$line"
done

# Cek audit trail langsung
sqlite3 .run/ecoaims.db "SELECT timestamp, user_id, action, json_extract(details, '$.filename') as file FROM audit_log ORDER BY id DESC LIMIT 20;"

# System health quick check
./eco-monitor.sh quick
```

### 9.5 Retensi & Rotasi

#### Log Rotation Policy

| Parameter | Nilai | Sumber |
|-----------|-------|--------|
| **Max file size** | 100 MB | `MAX_SIZE_MB=100` di `scripts/rotate_logs.sh` |
| **Archive age** | 90 hari | `MAX_AGE_DAYS=90` di `scripts/rotate_logs.sh` |
| **Archive location** | `logs/archive/` | `ARCHIVE_DIR` |
| **Archive naming** | `{filename}_{YYYYMMDD_HHMMSS}.log` | `date +%Y%m%d_%H%M%S` |
| **Rotation trigger** | Manual via cron (jadwal 02:00) | Crontab entry |

#### Rotation Mechanism

```bash
# Manual rotation
bash scripts/rotate_logs.sh

# Dry-run
bash scripts/rotate_logs.sh --dry-run

# Via run_backend_server.sh
bash scripts/run_backend_server.sh rotate-logs

# Cron (setiap hari 02:00)
# 0 2 * * * cd /path/ke/project && bash scripts/rotate_logs.sh >> logs/rotate_logs.cron.log 2>&1
```

Algoritma rotasi:
1. Scan semua `*.log` di `.run/` (recursive)
2. Jika ukuran > 100 MB → `mv` ke `logs/archive/{name}_{timestamp}.log`
3. `touch` file baru di lokasi asli (safe untuk proses yang sedang berjalan — old inode tetap dipegang proses)
4. Archive > 90 hari dihapus

⚠️ **Catatan**: File yang sedang ditulis proses tetap merujuk ke inode lama (yang sudah dipindah ke archive) hingga proses di-restart. Rotasi di `start-be.sh` stop/start akan mengarahkan ke file baru.

#### Data Retention by Category

| Data | Lokasi | Retention | Kebijakan | Compliant |
|------|--------|-----------|-----------|-----------|
| **Backend logs** | `.run/backend.log` | 90 days (archive) | Auto-rotate + archive | ✅ |
| **Frontend logs** | `.run/frontend.log` | 90 days (archive) | Auto-rotate + archive | ✅ |
| **Health contract snapshots** | `.run/health_contract.jsonl` | 90 days (archive) | Included in rotation | ✅ |
| **Launchd logs** | `.run/launchd/` | 90 days (archive) | Included in rotation | ✅ |
| **Audit trail** | `audit_log` table in SQLite | Indefinite (immutable) | Insert-only, no deletion | ✅ (SEC-02 / AUTH-02) |
| **Database** | `.run/ecoaims.db` | Indefinite | Manual backup via `output/backups/` | ✅ |
| **Model artifacts** | `supply_forecasting/artifacts/` | Indefinite | Pre-promotion backup di `output/backups/` | ✅ |
| **Cache snapshots** | `cache_snapshots/` | 24 hours (archive), 7 days (archive retention) | Auto-archive + cleanup via `cleanup_old_snapshots()` | ✅ |
| **Static analysis report** | `.run/static_analysis_report.json` | Per run | Overwritten | ⚠️ |
| **Ops watch** | `.run/ops_watch_latest.txt` | Per panggilan | Overwritten | ⚠️ |

#### Compliance & Audit

| Requirement | Implementasi | Bukti |
|-------------|--------------|-------|
| **Immutable audit trail** | `audit_log` table — insert-only | Schema constraint + application logic |
| **User action tracking** | Setiap action tercatat dengan `user_id`, `action`, `details` | `api/routes/ingest.py` |
| **Timeline reconstruction** | `timestamp` + `action` + `details` JSON | Query SQL |
| **Log protection** | File permission 600 untuk `.run/backend.env` | `.env` file handling |
| **Rotation compliance** | Archive 90 hari, hapus otomatis setelahnya | `scripts/rotate_logs.sh` |
| **No PII in logs** | `mask_sensitive_headers()` untuk headers | Security redaction module |

#### Recommended Improvements

1. **Centralized Logging**: Integrasi dengan ELK Stack / Grafana Loki untuk log aggregation dan search
2. **Alerting**: Integrasi dengan Slack/PagerDuty untuk ERROR rate > threshold
3. **Log Retention Policy Formal**: Dokumentasi kebijakan retensi sesuai regulasi
4. **Structured Error Codes**: Kode error terstandarisasi (ERR-xxx) untuk memudahkan kategorisasi
5. **Synthetic Monitoring**: Periodic smoke test dari external monitoring service
6. **Structured Metrics Dashboard**: Grafana dashboard untuk `cache_hit_ratio`, `error_rate`, `p95_latency`


