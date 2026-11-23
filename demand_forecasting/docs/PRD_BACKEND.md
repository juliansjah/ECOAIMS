# PROJECT REQUIREMENT DOCUMENT (PRD) — Backend

## ECOAIMS: Emission & Consumption Optimization using AI-based Monitoring System

**Versi:** 2.1 (Comprehensive Research & Audit Grade)
**Backend API Version:** `4.0.0`
**Last Updated:** 2026-04-24
**Repository:** `ECOAIMS_Adv_BE v-4`

---

## 1. Executive Summary

ECOAIMS is an AI-driven energy management platform that synchronizes **supply** (renewable generation, grid, battery) and **demand** (HVAC, lighting, pump loads) data for building-scale energy optimization. The system implements:

- **End-to-End Pipeline** — Ingestion → Validation → Feature Engineering → Forecasting → Optimization → Dashboard → Calibration/Certification
- **Precooling Strategy** — AI-based HVAC precooling for peak shaving and energy efficiency
- **Battery Management** — Strict 20-80 SoC protocol for battery health preservation
- **Multi-Scenario Simulation** — Normal, peak load, extreme weather, sensor failure scenarios
- **Indoor Climate Monitoring** — Real-time zone-level temperature, humidity, CO₂ tracking
- **CSV Upload & Validation** — Historical data ingestion with preview/commit workflow
- **Cache Layer** — Dual-write (DB + Redis/filesystem) with SHA256 integrity verification
- **Audit-Grade Reporting** — QA scorecards, calibration artifacts, Greenship/NZE certification exports

---

## 2. Target Audience & Stakeholders

| Stakeholder | Role | Backend Relevance |
|-------------|------|-------------------|
| **Energy Auditor (Internal/External)** | Primary user for data validation & certification | QA scorecard endpoints, calibration exports, audit trails |
| **Building Manager & Utility Operator** | Physical asset & electrical system manager | Real-time monitoring APIs, precooling status, BMS data |
| **Sustainability Officer** | ESG & carbon emission reporting | KPI payloads, emission metrics, certification artifacts |
| **Research & Development** | Algorithm validation & model tuning | E2E pipeline, scenario simulation, forecasting metrics |
| **System Administrator** | Backend configuration & maintenance | Health checks, circuit breaker status, cache reconciliation |

---

## 3. Standard Kepatuhan & Regulasi

| Standard | Scope | Backend Implementation |
|----------|-------|----------------------|
| **ISO 50001** | Energy Management (Baseline & EnPI) | QA scorecard, KPI tracking, energy baseline comparison |
| **ISO 14064** | Greenhouse Gas Reporting | CO₂ emission calculations per energy source, certification exports |
| **Greenship (GBCI)** | Energy Efficiency & Conservation (EEC) | Calibration certification artifacts (`artifact_type="greenship"`) |
| **NZE (Net Zero Energy)** | Building certification | Calibration certification artifacts (`artifact_type="nze"`) |
| **ASHRAE 55** | Thermal Comfort (Indoor Climate) | Indoor temperature/RH validation, comfort compliance KPI |

---

## 4. System Architecture

### 4.1 Technology Stack

| Component | Technology | Version |
|-----------|-----------|---------|
| **API Framework** | FastAPI | ≥0.104.0 |
| **ASGI Server** | Uvicorn | ≥0.24.0 |
| **Database** | SQLite (WAL mode) | — |
| **ORM** | SQLAlchemy | ≥2.0.0 |
| **Validation** | Pydantic v2 | ≥2.0.0 |
| **Data Processing** | Pandas, NumPy | 2.2.x |
| **Rate Limiting** | SlowAPI | ≥0.1.9 |
| **Cache** | Redis + Filesystem | ≥5.0.0 |
| **HTTP Client** | HTTPX | ≥0.25.0 |
| **Plotting** | Matplotlib | 3.8.x |
| **Python** | — | ≥3.10 |

### 4.2 Database Schema

**File:** [`api/database.py`](api/database.py:1)

- **Engine:** SQLite with WAL journal mode, synchronous=NORMAL, 64MB journal size limit
- **Connection:** `sqlite:///.run/ecoaims.db` (isolated in `.run/` directory)
- **Retry Logic:** Exponential backoff with jitter for `database is locked` errors (max 8 attempts)

**Tables** (defined in [`api/models.py`](api/models.py:1)):

| Table | Purpose | Key Columns |
|-------|---------|-------------|
| `app_configs` | Key-value configuration store | `key` (PK), `value` (JSON), `updated_at` |
| `simulation_data` | Simulation result persistence | `id` (PK), `data` (JSON), `created_at` |
| `daily_metrics` | Aggregated daily KPIs | `date` (PK), `metrics` (JSON), `updated_at` |
| `indoor_readings` | Zone-level sensor data | `zone_id`, `timestamp_utc`, `zone_temp_c`, `zone_rh_pct`, `co2_ppm`, `source`, `ingest_key` |
| `indoor_readings_rejected` | Rejected sensor records | `zone_id`, `raw_payload` (JSON), `reason`, `source` |
| `indoor_ingest_idempotency` | Idempotency tracking | `ingest_key` (PK), `request_sha256`, `status`, `response_json` |

### 4.3 API Layer Architecture

**File:** [`api/app_factory.py`](api/app_factory.py:246)

The `create_app()` factory function assembles the FastAPI application with:

1. **Middleware Stack:**
   - CORS middleware (configurable via `ECOAIMS_ALLOWED_ORIGINS` or `["*"]` in dev)
   - SlowAPI rate limiter middleware
   - Request logging middleware (JSON-structured logs with request ID, FE session tracking)
   - Sensitive header masking via `security.redaction`

2. **Route Registration** (in order):
   - Precooling router (`/api/precooling`)
   - Reports precooling impact router (`/api/reports/precooling-impact`)
   - Cache API router (`/api/v3/cache`)
   - CSV Upload router (`/api/v4/csv`)
   - Precooling Read-only router (`/api/v5/precooling`)
   - Auth routes (`/api/auth/captcha`, `/api/auth/login`)
   - Reports files routes (`/api/reports/list`, `/api/reports/download/{filename}`)
   - System routes, Indoor routes, Indoor v1 data routes
   - Contract registry routes (`/api/contracts/index`, `/api/contracts/{manifest_id}`)
   - Monitoring dashboard routes (energy data, live energy)
   - Diagnostic routes, Ops watch routes
   - Startup info route
   - Scorecard routes
   - Optimizer dispatch routes
   - Forecasting routes (`/ai/forecast/multi-end-use`)
   - Dashboard reporting routes (`/dashboard/dispatch`, `/dashboard/kpi`, etc.)
   - E2E pipeline routes
   - Calibration routes (`/calibration/export`, `/calibration/health`)

3. **Global Endpoints:**
   - `GET /health` — Basic health check
   - `GET /health/deep` — Deep health check (DB WAL journal mode verification)
   - `GET /metrics` — Prometheus-format cache metrics

---

## 5. Complete API Endpoint Reference

### 5.1 Authentication

**File:** [`api/routes/auth.py`](api/routes/auth.py:217)

| Method | Endpoint | Description | Rate Limit |
|--------|----------|-------------|------------|
| `GET` | `/api/auth/captcha` | Generate CAPTCHA + CSRF tokens | — |
| `GET` | `/api/v1/auth/captcha` | Alias for CAPTCHA generation | — |
| `POST` | `/api/auth/login` | Authenticate with username + password + CAPTCHA | 5/15min |

**Auth Flow:**
1. Client requests `GET /api/auth/captcha` → receives SVG CAPTCHA image + CSRF token + signed cookies
2. Client submits `POST /api/auth/login` with `username`, `password`, `captcha_input`, `csrf_token`
3. Server validates: CSRF token (HMAC comparison) → CAPTCHA text → Username → Password (PBKDF2 SHA-256)
4. On success: returns signed session token (default TTL: 86400s / 24h)

**Default Credentials:**
- Username: `AdminECOAIMS`
- Password: `Admin3C041M5` (plaintext) or PBKDF2 hash via `ECOAIMS_ADMIN_PASSWORD_HASH`

### 5.2 Indoor Climate — Phase 1 (Legacy)

**File:** [`api/routes/indoor.py`](api/routes/indoor.py:70)

| Method | Endpoint | Description | Rate Limit |
|--------|----------|-------------|------------|
| `POST` | `/api/sensors/indoor-live` | Ingest live sensor readings (JSON) | 30/min |
| `POST` | `/api/indoor/csv/upload` | Upload CSV with sensor readings | 10/min |
| `GET` | `/api/indoor/latest` | Get latest reading per zone | 60/min |

**Pydantic Schema — `IndoorSensorRecord`** (line 51):
```python
class IndoorSensorRecord(BaseModel):
    timestamp_utc: datetime       # Alias: "timestamp_utc", "timestamp", "ts"
    zone_id: str
    zone_temp_c: float            # Alias: "zone_temp_c", "temp_c", "temp", "temperature"
    zone_rh_pct: float            # Alias: "zone_rh_pct", "rh_pct", "rh", "humidity"
    co2_ppm: float | None = None  # Alias: "co2_ppm", "co2"
```

**CSV Upload Columns** (case-insensitive):
- Required: `timestamp_utc` (or `timestamp`, `ts`), `zone_temp_c` (or `temp_c`, `temp`, `temperature`), `zone_rh_pct` (or `rh_pct`, `rh`, `humidity`)
- Optional: `zone_id` (or `zone`), `co2_ppm` (or `co2`)

### 5.3 Indoor Climate — Phase 1 v1 (Enhanced)

**File:** [`api/routes/indoor_v1_data.py`](api/routes/indoor_v1_data.py:147)

| Method | Endpoint | Description | Rate Limit |
|--------|----------|-------------|------------|
| `POST` | `/api/v1/data/indoor/raw` | Ingest raw indoor records (batch) | 30/min |
| `GET` | `/api/v1/data/indoor/latest` | Get latest readings per zone | — |
| `GET` | `/api/v1/data/indoor/timeseries` | Query historical time-series data | — |

**Pydantic Schema — `IndoorRawRecord`** (line 132):
```python
class IndoorRawRecord(BaseModel):
    zone_id: str
    timestamp_utc: datetime | None = None         # Alias: "timestamp_utc", "timestamp"
    timestamp_local: datetime | None = None
    utc_offset_minutes: int | None = None
    zone_temp_c: float                             # Alias: "zone_temp_c", "temp_c", "temp", "temperature"
    zone_rh_pct: float                             # Alias: "zone_rh_pct", "rh_pct", "rh", "humidity"
    co2_ppm: float | None = None                   # Alias: "co2_ppm", "co2"
```

**Validation Rules:**
- `zone_temp_c`: -50.0 to 80.0 °C
- `zone_rh_pct`: 0.0 to 100.0 %
- `co2_ppm`: 200.0 to 20000.0 ppm (if provided)
- Timestamp drift: max ±15 minutes (configurable via `INDOOR_V1_DRIFT_MINUTES`)
- Max batch size: 200 records (configurable via `INDOOR_V1_MAX_BATCH`)
- Idempotency via `X-Request-ID` header (24h window)
- Per-zone rate limiting
- Circuit breaker for DB failures

### 5.4 Cache Service — Phase 3

**File:** [`api/routes/cache_api.py`](api/routes/cache_api.py:22)

**Router prefix:** `/api/v3/cache`

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/v3/cache/ingest` | Dual-write ingestion (DB + Redis/filesystem) |
| `GET` | `/api/v3/cache/snapshot/{zone_id}` | Get zone snapshot from cache |
| `POST` | `/api/v3/cache/reconcile` | Trigger cache-DB reconciliation |
| `GET` | `/api/v3/cache/metrics` | Get cache metrics (Prometheus format) |
| `GET` | `/api/v3/cache/health` | Cache service health check |

**Cache Architecture** ([`api/cache_service.py`](api/cache_service.py:1)):
- **Dual-write pattern:** Every write goes to both SQLite DB and Redis/filesystem cache
- **Zone snapshots:** Per-zone data with versioning, SHA256 integrity hashes, gzip compression
- **Atomic writes:** Uses temp file + rename pattern for filesystem snapshots
- **TTL:** Default 1 hour per snapshot
- **Metrics:** `cache_hit`, `cache_mismatch_count` exposed via `/metrics` endpoint

### 5.5 CSV Upload — Phase 4

**File:** [`api/routes/csv_upload_api.py`](api/routes/csv_upload_api.py:23)

**Router prefix:** `/api/v4/csv`

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/v4/csv/upload` | Upload CSV file for processing |
| `POST` | `/api/v4/csv/preview/{job_id}` | Preview parsed CSV data before commit |
| `POST` | `/api/v4/csv/commit/{job_id}` | Commit previewed data to database |
| `GET` | `/api/v4/csv/status/{job_id}` | Get upload job status |
| `POST` | `/api/v4/csv/cancel/{job_id}` | Cancel an upload job |
| `GET` | `/api/v4/csv/rejected/{job_id}` | Download rejected rows as CSV |
| `GET` | `/api/v4/csv/jobs` | List all upload jobs |
| `POST` | `/api/v4/csv/cleanup` | Clean up old upload jobs |
| `GET` | `/api/v4/csv/stats` | Get CSV upload statistics |
| `GET` | `/api/v4/csv/health` | CSV upload service health check |

**CSVUploadConfig** ([`api/csv_upload_service.py`](api/csv_upload_service.py:54)):
```python
@dataclass
class CSVUploadConfig:
    max_file_size_mb: int = 20
    max_rows: int = 50000
    timeout_seconds: int = 60
    chunk_size: int = 1000
    skip_bad_lines: bool = True
    required_columns: List[str] = None  # Default: ["zone_id", "timestamp_utc", "zone_temp_c", "zone_rh_pct"]
```

### 5.6 Precooling — Core Engine

**File:** [`precooling/api.py`](precooling/api.py:18)

**Router prefix:** `/api/precooling`

| Method | Endpoint | Description | Rate Limit |
|--------|----------|-------------|------------|
| `GET` | `/api/precooling/status` | Get precooling status for a zone | — |
| `GET` | `/api/precooling/status_v2` | Get precooling status v2 | — |
| `GET` | `/api/precooling/zones` | List all managed zones | — |
| `GET` | `/api/precooling/schedule` | Get precooling schedule for a zone | — |
| `POST` | `/api/precooling/simulate` | Run precooling simulation | 20/min |
| `POST` | `/api/precooling/selector/preview` | Preview precooling selector candidates | 30/min |
| `GET` | `/api/precooling/scenarios` | List available scenarios | — |
| `GET` | `/api/precooling/kpi` | Get precooling KPI for a zone | — |
| `GET` | `/api/precooling/alerts` | Get precooling alerts for a zone | — |
| `GET` | `/api/precooling/audit` | Get precooling audit trail | — |
| `POST` | `/api/precooling/apply` | Apply precooling schedule | 30/min |
| `POST` | `/api/precooling/force_fallback` | Force fallback mode | 30/min |

**Zone ID Format:** `floor{1|2|3}_{a|b|c}` (e.g., `floor1_a`, `floor2_b`, `floor3_c`)

**Simulation Input** (`PrecoolingEngineInput`):
- `weather`: Array of `{timestamp, outdoor_temp_c, outdoor_rh_pct, ghi_w_m2, wind_speed_m_s}`
- `indoor`: Array of `{timestamp, zone_temp_c, zone_rh_pct, co2_ppm}`
- `energy`: Array of `{timestamp, pv_forecast_kw, wt_forecast_kw, battery_soc, battery_power_limit_kw, grid_tariff_rp_per_kwh, grid_emission_factor_kg_per_kwh}`
- `scenario`: `"optimized"`, `"conservative"`, `"aggressive"`, etc.
- `objective_weights`: Cost, emission, peak, self-consumption, comfort weights

**Simulation Output KPIs:**
- `energy_saving_kwh`, `peak_reduction_kw`, `cost_saving_rp`, `co2_reduction_kg`
- `comfort_compliance_pct`, `latent_load_kwh`, `shr_avg`, `exergy_efficiency`, `ipei`

### 5.7 Precooling Read-only — Phase 5

**File:** [`api/routes/precooling_readonly_api.py`](api/routes/precooling_readonly_api.py:26)

**Router prefix:** `/api/v5/precooling`

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/v5/precooling/zone/{zone_id}` | Get precooling data for a zone |
| `GET` | `/api/v5/precooling/zones` | Get precooling data for multiple zones |
| `GET` | `/api/v5/precooling/circuit-breaker` | Get circuit breaker status |
| `POST` | `/api/v5/precooling/circuit-breaker/reset` | Reset circuit breaker |
| `GET` | `/api/v5/precooling/fallback` | Get fallback strategy status |
| `POST` | `/api/v5/precooling/fallback` | Update fallback strategy |
| `GET` | `/api/v5/precooling/metrics` | Get service metrics |
| `GET` | `/api/v5/precooling/health` | Service health check |

**Error Handling:**
- `503 Service Unavailable` — Circuit breaker open
- `404 Not Found` — Insufficient history for zone
- `206 Partial Content` — Stale data returned with warning

### 5.8 Forecasting — AI Module

**File:** [`api/routes/ai/forecasting.py`](api/routes/ai/forecasting.py:36)

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/ai/forecast/multi-end-use` | Multi-end-use forecasting (streaming) |
| `POST` | `/ai/forecast/multi-step` | Multi-step forecasting |
| `POST` | `/ai/forecast/reset` | Reset forecast stream state |

**Model Types:** `"auto"`, `"lstm"`, `"linear"`
**Scaler Types:** `"standard"`, `"minmax"`
**End Uses:** `["HVAC", "Lighting", "Pump"]`

#### 5.8.1 UI Functional Requirements — Forecasting Tab

The following requirements govern the frontend Forecasting Tab behaviour and are verified against the backend API.

| ID | Requirement | Acceptance |
|----|-------------|------------|
| **UI-04** | Dashboard Tab Forecasting menyediakan dropdown pemilihan model: Linear, LSTM, Auto. Default = Auto. | Dropdown `id='model-selector'` with options `linear`, `lstm`, `auto`; default value `auto`. |
| **UI-05** | Sistem menampilkan indikator model aktif di UI setelah training: hijau untuk LSTM, oranye untuk fallback linear, merah untuk error. | `forecast-result` shows green `✅ LSTM Active` for `backend='lstm'`, orange `⚠️ Linear Active (fallback)` for `backend='linear_sequence'`, red `❌ Error` for failures. |
| **UI-06** | User dapat mengupload file CSV (format: timestamp, HVAC, Lighting, Pump, temperature, humidity) sebagai data historis untuk training LSTM. Jika tidak upload, sistem menggunakan data sintetis fallback. | `dcc.Upload(id='upload-csv')` accepts `.csv`; parsed into `csv-data-store`; `_run_ai_forecast` prioritises CSV data over `_SAMPLE_BOOTSTRAP`. |

**UI Implementation Files:**
- Layout: [`forecasting_layout.py`](../ECOAIMS_Adv_FE v-4/ecoaims_frontend/layouts/forecasting_layout.py:99) — `create_forecasting_layout()`
- Callbacks: [`forecasting_callbacks.py`](../ECOAIMS_Adv_FE v-4/ecoaims_frontend/callbacks/forecasting_callbacks.py:83) — `register_forecasting_callbacks()`
- Sample Data: [`sample_forecast_data.csv`](../ECOAIMS_Adv_FE v-4/ecoaims_frontend/data/sample_forecast_data.csv) — 48 rows of synthetic hourly data

### 5.9 Optimizer — Dispatch

**File:** [`api/routes/ai/optimizer_dispatch.py`](api/routes/ai/optimizer_dispatch.py:1)

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/optimize` | Simple energy distribution optimization | 120/min |
| `POST` | `/api/optimizer/dispatch` | Advanced dispatch optimization |
| `GET` | `/api/optimizer/dispatch/{job_id}` | Get dispatch job result |
| `POST` | `/api/optimizer/dispatch/config` | Update optimizer configuration |

**Optimizer Backends:** `"hybrid"`, `"milp"`, `"rl"`, `"grid"`, `"random"`, `"mpc"`, `"cem"`, `"ga"`

**OptimizerConfig** ([`optimizer/adaptive_control.py`](optimizer/adaptive_control.py:14)):
- Battery: 80 kWh capacity, 20-80% SoC range, 30 kW charge/discharge, 95% efficiency
- Grid: 80 kW import/export limit
- Biofuel: 25 kW capacity
- Costs: Grid $0.16/kWh, Biofuel $0.18/kWh, Battery cycle $0.03/kWh
- Emissions: Grid 0.82 kgCO₂/kWh, Biofuel 0.36 kgCO₂/kWh
- RL: Q-learning with 9 SoC bins × 11 net demand bins, 5 action levels

### 5.10 Monitoring Dashboard

**File:** [`api/routes/dashboard/monitoring_dashboard.py`](api/routes/dashboard/monitoring_dashboard.py:21)

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/energy-data` | Get energy data (supply + demand + dispatch) |
| `POST` | `/api/energy-data` | Post live energy data |
| `GET` | `/api/energy-data/live` | Get latest live energy point |
| `POST` | `/api/energy-data/live` | Update live energy point |
| `POST` | `/api/energy-data/stream` | Stream energy data ingestion |
| `GET` | `/api/energy-data/stream` | Get stream energy data |
| `POST` | `/api/alert/check` | Check alert conditions |

**File:** [`api/routes/dashboard/dashboard_reporting.py`](api/routes/dashboard/dashboard_reporting.py:64)

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/dashboard/dispatch` | Get dispatch history |
| `GET` | `/dashboard/kpi` | Get KPI payload (with period, timezone, building area) |
| `GET` | `/dashboard/forecast` | Get forecast history |
| `GET` | `/dashboard/health` | Get dashboard health status |
| `POST` | `/dashboard/export` | Export certification artifacts |
| `POST` | `/dashboard/reset` | Reset dashboard stream |
| `POST` | `/dashboard/trim` | Trim dashboard history |

### 5.11 Calibration & Certification

**File:** [`api/routes/calibration.py`](api/routes/calibration.py:20)

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/calibration/export` | Export certification artifacts (Greenship/NZE) |
| `GET` | `/calibration/health` | Calibration service health check (rate-limited) |

### 5.12 End-to-End Pipeline

**File:** [`api/routes/qa.py`](api/routes/qa.py:1)

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/pipeline/e2e/run` | Run full E2E pipeline |
| `GET` | `/api/pipeline/e2e/jobs` | List E2E pipeline jobs |
| `GET` | `/api/pipeline/e2e/jobs/{job_id}` | Get E2E job status |
| `POST` | `/api/pipeline/e2e/cancel/{job_id}` | Cancel E2E job |
| `GET` | `/api/scorecard` | Get QA scorecard data |
| `GET` | `/api/scorecard/summary` | Get QA scorecard summary |

**E2E Pipeline Steps** ([`pipelines/end_to_end.py`](pipelines/end_to_end.py:36)):
1. **Ingestion** — Load supply (`S_2006_2024.csv`) and demand (`D_2006_2024.csv`) CSV data
2. **Validation & QA** — Schema validation, physical constraints, outlier detection, quality flags, scorecard
3. **Feature Engineering** — Temporal features, PV/WT potential, demand features, z-score normalization
4. **Forecasting Training** — Multi-end-use forecaster (linear/LSTM), 24-sequence, 1-horizon
5. **Streaming Forecast + Optimizer + Dashboard** — Per-scenario simulation with rolling updates
6. **Calibration & Certification** — Sensor calibration, stress tests, Greenship/NZE artifact export

**Scenarios:** `"normal_load"`, `"peak_load"`, `"cuaca_ekstrem"`, `"sensor_missing_error"`

### 5.13 Reports & Files

**File:** [`api/routes/reports_files.py`](api/routes/reports_files.py:20)

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/reports/list` | List available report files |
| `GET` | `/api/reports/download/{filename}` | Download a report file |

**File:** [`api/routes/reports_precooling_impact.py`](api/routes/reports_precooling_impact.py:11)

**Router prefix:** `/api/reports/precooling-impact`

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/reports/precooling-impact` | Get precooling impact summary |
| `GET` | `/api/reports/precooling-impact/history` | Get precooling impact history |
| `GET` | `/api/reports/precooling-impact/filter-options` | Get filter options |
| `GET` | `/api/reports/precooling-impact/session-detail` | Get session detail |
| `GET` | `/api/reports/precooling-impact/session-timeseries` | Get session time-series |

### 5.14 Contract Registry

**File:** [`api/routes/contracts_registry.py`](api/routes/contracts_registry.py:9)

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/contracts/index` | List all registered contracts |
| `GET` | `/api/contracts/{manifest_id}` | Get contract by manifest ID |

### 5.15 System & Diagnostics

| Method | Endpoint | Description | File |
|--------|----------|-------------|------|
| `GET` | `/health` | Basic health check | [`api/app_factory.py`](api/app_factory.py:437) |
| `GET` | `/health/deep` | Deep health (DB WAL check) | [`api/app_factory.py`](api/app_factory.py:441) |
| `GET` | `/metrics` | Prometheus cache metrics | [`api/app_factory.py`](api/app_factory.py:457) |
| `GET` | `/api/system/info` | System startup info | [`api/routes/diag.py`](api/routes/diag.py:1) |
| `GET` | `/api/system/contracts` | System contract info | [`api/routes/diag.py`](api/routes/diag.py:1) |
| `GET` | `/ops/watch` | Operations watch endpoint | [`api/routes/ops_watch.py`](api/routes/ops_watch.py:1) |

### 5.16 UI Acceptance Criteria — Forecasting Tab (Gherkin)

The following Gherkin scenarios define the acceptance criteria for the Forecasting Tab UI features (requirements UI-04, UI-05, UI-06).

```gherkin
Feature: Forecasting Tab — Model Selection & CSV Upload

  Scenario: Energy Manager mengupload CSV dan melatih LSTM
    Given user berada di tab Forecasting
    When user mengupload file CSV dengan 48 baris data valid
    Then UI menampilkan "📁 Using uploaded data (48 rows from file.csv)"
    And user memilih "LSTM" dari dropdown
    And user menekan "Run Forecast"
    Then sistem menampilkan indikator hijau "✅ LSTM Active"
    Dan training menggunakan data dari CSV yang diupload

  Scenario: CSV memiliki kolom tidak lengkap
    Given user mengupload file CSV tanpa kolom "temperature"
    Then UI menampilkan pesan error "Missing required columns: temperature"
    Dan data tidak disimpan ke store

  Scenario: Tidak ada CSV — fallback ke data sintetis
    Given user berada di tab Forecasting
    And user belum mengupload file CSV apapun
    Then UI menampilkan "Belum ada file CSV. Data sintetis akan digunakan."
    When user memilih "Auto" dari dropdown
    And user menekan "Run Forecast"
    Then sistem menampilkan indikator "🔧 Using synthetic data"
    Dan training menggunakan data sintetis bawaan

  Scenario: Model selector default value
    Given user berada di tab Forecasting
    Then dropdown model selector memiliki nilai default "Auto"
    And opsi yang tersedia adalah "Linear Regression (Cepat)", "LSTM (Akurat, lebih lambat)", dan "Auto (Coba LSTM, fallback linear)"

  Scenario: Indikator backend setelah training
    Given user menekan "Run Forecast"
    When backend merespon dengan "backend": "lstm"
    Then UI menampilkan teks hijau "✅ LSTM Active"
    When backend merespon dengan "backend": "linear_sequence"
    Then UI menampilkan teks oranye "⚠️ Linear Active (fallback)"
    When backend mengembalikan error (timeout / connection error)
    Then UI menampilkan teks merah "❌ Error"
```

---

## 6. Information Architecture & Interface Mapping

| Tab Menu | Function | Backend Endpoints |
|----------|----------|-------------------|
| **Home** | Executive Dashboard & Alert Status | `GET /api/energy-data`, `GET /dashboard/kpi`, `POST /api/alert/check` |
| **Monitoring** | Real-time Weather & Energy Visualization | `GET /api/energy-data/live`, `GET /api/energy-data/stream` |
| **Forecasting** | Energy Production Prediction (Next 24h) | `POST /ai/forecast/multi-end-use`, `POST /ai/forecast/multi-step` |
| **Optimization** | Energy Mix Decision Algorithm | `POST /optimize`, `POST /api/optimizer/dispatch` |
| **Precooling** | AI-based HVAC Efficiency Strategy | `GET /api/precooling/status`, `POST /api/precooling/simulate`, `GET /api/precooling/kpi` |
| **BMS** | Battery Monitoring System (SoC & DoD) | `GET /api/energy-data` (battery fields), `POST /api/alert/check` |
| **Utility** | Infrastructure Asset Monitoring | `GET /api/precooling/zones`, `GET /api/indoor/latest` |
| **Indoor Climate** | Comfort & Air Quality Data | `POST /api/v1/data/indoor/raw`, `GET /api/v1/data/indoor/latest`, `GET /api/v1/data/indoor/timeseries` |
| **Report** | Automated Audit Report Generator | `GET /api/reports/list`, `GET /api/reports/download/{filename}`, `POST /calibration/export` |
| **Setting** | Configuration, Thresholds & CSV Upload | `POST /api/v4/csv/upload`, `GET /api/v4/csv/jobs`, `GET /api/system/info` |

---

## 7. Data Flow & Visualization Specifications

### 7.1 Supply Data (Weather & Renewable Generation)

**Source Files:** `S_2006_2024.csv` (20 years historical)

| Parameter | Column | Unit | Source |
|-----------|--------|------|--------|
| Solar Irradiance | `ALLSKY_SFC_SW_DWN` / `ghi` | W/m² | NASA POWER |
| Temperature | `T2M` / `temperature` | °C | NASA POWER |
| Humidity | `RH2M` / `humidity` | % | NASA POWER |
| Wind Speed | `WS10M` / `wind_speed` | m/s | NASA POWER |

### 7.2 Demand Data (Energy Consumption)

**Source Files:** `D_2006_2024.csv` (19 years historical)

| Parameter | Column | Unit |
|-----------|--------|------|
| Total Energy | `kWh_per_jam` / `total_energy_kWh` | kWh |
| HVAC Load | `HVAC` | kWh (derived: ~44% + temp adjustment) |
| Lighting Load | `Lighting` | kWh (derived: ~24% + diurnal adjustment) |
| Pump Load | `Pump` | kWh (derived: residual, clamped 12-45%) |

### 7.3 Indoor Climate Data

| Parameter | Field | Unit | Valid Range |
|-----------|-------|------|-------------|
| Zone Temperature | `zone_temp_c` | °C | -50.0 to 80.0 |
| Relative Humidity | `zone_rh_pct` | % | 0.0 to 100.0 |
| CO₂ Concentration | `co2_ppm` | ppm | 200.0 to 20000.0 |

### 7.4 Energy Dispatch Data

| Parameter | Description | Unit |
|-----------|-------------|------|
| `pv_used_kwh` | Solar PV energy utilized | kWh |
| `wt_used_kwh` | Wind turbine energy utilized | kWh |
| `battery_charge_kwh` | Battery charging energy | kWh |
| `battery_discharge_kwh` | Battery discharging energy | kWh |
| `grid_import_kwh` | Grid energy imported | kWh |
| `grid_export_kwh` | Grid energy exported | kWh |
| `biofuel_kwh` | Biofuel generator energy | kWh |
| `unmet_load_kwh` | Unmet load (deficit) | kWh |
| `soc` | Battery State of Charge | ratio (0.0-1.0) |
| `total_cost` | Total operational cost | USD |
| `total_emission` | Total CO₂ emission | kg |

---

## 8. Battery Management Protocol (BMS)

ECOAIMS implements the **"Strict 20-80"** cycle for battery health index preservation, enforced in [`optimizer/adaptive_control.py`](optimizer/adaptive_control.py:14):

| Parameter | Value | Description |
|-----------|-------|-------------|
| `battery_capacity_kwh` | 80.0 | Total battery capacity |
| `battery_soc_min` | 0.2 (20%) | Minimum SoC — charging trigger |
| `battery_soc_max` | 0.8 (80%) | Maximum SoC — charging stop |
| `battery_max_charge_kw` | 30.0 | Maximum charge rate |
| `battery_max_discharge_kw` | 30.0 | Maximum discharge rate |
| `battery_charge_efficiency` | 0.95 | Charging efficiency |
| `battery_discharge_efficiency` | 0.95 | Discharging efficiency |

**Protocol Rules:**
1. **Charging Trigger:** Charging starts ONLY when renewable surplus exists AND SoC ≤ 20%
2. **Charging Stop:** Automatic stop when SoC reaches 80%
3. **Discharge Limit:** Discharge stops when DoD reaches 80% (SoC = 20%)
4. **Grid Export:** Battery charges before grid export (`charge_before_export = True`)

---

## 9. Alert System

**File:** [`dashboard/monitoring.py`](dashboard/monitoring.py:28) — `DashboardThresholdConfig`

| Level | Color | Trigger | Action |
|-------|-------|---------|--------|
| **Warning** | Yellow | DoD ≥ 70% (SoC ≤ 30%) | Log event, notify operator |
| **Critical** | Orange | DoD ≥ 80% (SoC ≤ 20%) | Strict protocol active, load shifts to Grid/Biofuel |
| **Emergency** | Red | Battery temp > 45°C or sensor anomaly | Emergency shutdown protocol |

**Additional Alert Thresholds:**
- `unmet_load_high_kwh`: > 5.0 kWh
- `total_cost_high`: > $200.00
- `total_emission_high`: > 250.0 kg CO₂
- `renewable_fraction_low`: < 30%

---

## 10. Security & Authentication

### 10.1 Authentication Flow
- **CAPTCHA:** 6-character alphanumeric (excluding ambiguous chars: 0, O, I, 1)
- **CSRF:** Double-submit cookie pattern with HMAC-signed tokens
- **Session:** HMAC-signed JWT-like tokens with configurable TTL (default 24h)
- **Password:** PBKDF2 SHA-256 with 310,000 iterations

### 10.2 Environment Variables

| Variable | Purpose | Default |
|----------|---------|---------|
| `ECOAIMS_AUTH_SECRET` | HMAC signing key | (required in prod) |
| `ECOAIMS_ADMIN_USERNAME` | Admin username | `AdminECOAIMS` |
| `ECOAIMS_ADMIN_PASSWORD_HASH` | PBKDF2 password hash | (required in prod) |
| `ECOAIMS_ADMIN_PASSWORD_PLAINTEXT` | Fallback plaintext password | `Admin3C041M5` |
| `ECOAIMS_SESSION_TTL_S` | Session token lifetime | `86400` |
| `ECOAIMS_ENV` | Environment mode | `dev` |
| `ECOAIMS_ALLOWED_ORIGINS` | CORS allowed origins (comma-separated) | `["*"]` (dev) |
| `ECOAIMS_CORS_MODE` | CORS mode: `"explicit"` or `"wildcard"` | `"wildcard"` |
| `ECOAIMS_REQUIRE_SECURE_AUTH` | Require secure auth in all modes | `false` |
| `ECOAIMS_ENFORCE_HTTPS` | Enforce HTTPS redirect | `false` |
| `SERVER_PORT` | Backend server port | `8008` |
| `SERVER_HOST` | Backend server host | `0.0.0.0` |
| `SQLITE_PATH` | SQLite database path | `.run/ecoaims.db` |
| `INDOOR_SENSOR_ENABLED` | Enable indoor live sensor endpoint | `true` |
| `INDOOR_CSV_ENABLED` | Enable indoor CSV upload endpoint | `true` |
| `INDOOR_V1_DRIFT_MINUTES` | Max timestamp drift for v1 indoor | `15` |
| `INDOOR_V1_MAX_BATCH` | Max batch size for v1 indoor | `200` |
| `ECOAIMS_E2E_SUPPLY_PATH` | Supply data CSV path | `S_2006_2024.csv` |
| `ECOAIMS_E2E_DEMAND_PATH` | Demand data CSV path | `D_2006_2024.csv` |
| `ECOAIMS_OPTIMIZER_BACKEND` | Default optimizer backend | `hybrid` |
| `ECOAIMS_REPORTS_DIR` | Reports output directory | `output/reports` |
| `PRECOOLING_ENABLED` | Enable precooling engine | `true` |
| `ECOAIMS_BACKEND_LOG_PATH` | Backend log file path | `.run/backend.log` |
| `ECOAIMS_REDIS_URL` | Redis connection URL | (optional, uses filesystem fallback) |
| `ECOAIMS_RATE_LIMIT_ENABLED` | Enable rate limiting | `true` |
| `ECOAIMS_RATE_LIMIT_DEFAULT` | Default rate limit | `60/minute` |

---

## 11. Technical Requirements & KPI Success Metrics

### 11.1 Environment Requirements

| Requirement | Specification |
|-------------|---------------|
| **Python** | ≥ 3.10 |
| **RAM** | ≥ 4 GB (8 GB recommended for E2E pipeline) |
| **Disk** | ≥ 1 GB for database + cache + reports |
| **OS** | Linux (production), macOS/Windows (development) |
| **Redis** | Optional (filesystem fallback available) |

### 11.2 Data Processing Pipeline

| Stage | Technology | Max Latency | Error Handling |
|-------|-----------|-------------|----------------|
| Ingestion | Pandas CSV/Excel/JSON | 5s per 10K rows | Schema validation, outlier detection |
| Validation | Pydantic v2 | 1s per 1K records | Rejected records stored in `indoor_readings_rejected` |
| Feature Engineering | Pandas + NumPy | 3s per 10K rows | Missing value imputation, z-score normalization |
| Forecasting | Linear/LSTM (via scikit-learn) | 10s per forecast | Fallback to naive forecast on failure |
| Optimization | Hybrid/MILP/RL/MPC | 30s per dispatch | Fallback schedule on optimizer failure |
| Dashboard | In-memory DataFrame | 500ms per query | Circuit breaker for DB failures |
| Calibration | JSON/CSV/PNG export | 5s per artifact | Retry with exponential backoff |

### 11.3 KPI Success Metrics

| KPI | Target | Measurement Method | Endpoint |
|-----|--------|-------------------|----------|
| **Energy Cost Savings** | ≥ 15% vs baseline | `total_cost` comparison | `GET /dashboard/kpi` |
| **Peak Load Reduction** | ≥ 20% peak shaving | `peak_reduction_kw` | `GET /api/precooling/kpi` |
| **Renewable Fraction** | ≥ 40% of total supply | `renewable_fraction` | `GET /dashboard/kpi` |
| **Battery Cycle Efficiency** | ≥ 90% round-trip | `battery_discharge_kwh / battery_charge_kwh` | `GET /api/energy-data` |
| **CO₂ Reduction** | ≥ 25% vs baseline | `total_emission` comparison | `GET /dashboard/kpi` |
| **Comfort Compliance** | ≥ 95% within ASHRAE 55 | `comfort_compliance_pct` | `GET /api/precooling/kpi` |
| **Forecast Accuracy (MAPE)** | ≤ 15% | Mean Absolute Percentage Error | `GET /dashboard/forecast` |
| **System Uptime** | ≥ 99.5% | Health check polling | `GET /health` |
| **Data Quality Score** | ≥ 90% | QA scorecard | `GET /api/scorecard` |

### 11.4 Audit Trail Requirements

| Requirement | Implementation |
|-------------|----------------|
| **Request Logging** | JSON-structured logs with `request_id`, `fe_session`, `ts`, `method`, `path`, `status_code`, `duration_ms` |
| **Idempotency** | SHA256 of request body stored in `indoor_ingest_idempotency` table (24h window) |
| **Rejected Records** | All validation failures stored in `indoor_readings_rejected` with `reason` field |
| **CSV Upload Audit (SEC-02 / AUTH-02)** | Every CSV upload from the frontend is logged to `audit_log` table via `POST /api/v1/ingest/csv/upload`. Records: `user_id`, `action="CSV_UPLOAD"`, `details` (JSON with filename, row_count, columns). Non-blocking — returns 200 even on DB error. |
| **Certification Artifacts** | JSON + CSV + PNG exports with manifest hash for Greenship/NZE audit |
| **Contract Registry** | Immutable endpoint manifest with version, hash, and route listing |

**Audit Log Schema** ([`api/models.py`](api/models.py:75)):

| Column | Type | Description |
|--------|------|-------------|
| `id` | Integer (PK, autoincrement) | Unique audit entry ID |
| `timestamp` | DateTime (UTC) | When the action occurred |
| `user_id` | String | Who performed the action (from JWT or "unknown") |
| `action` | String (indexed) | Action type, e.g. `"CSV_UPLOAD"` |
| `details` | JSON | Action-specific payload (filename, row_count, columns) |

**Endpoint:** [`POST /api/v1/ingest/csv/upload`](api/routes/ingest.py:59)

```json
// Request
{ "filename": "data.csv", "row_count": 1500, "columns": ["timestamp", "HVAC", "Lighting"], "user_id": "juliansyah" }

// Response (200 OK)
{ "status": "logged", "audit_id": 1 }
```

The endpoint is intentionally **non-blocking**: if the database write fails, the error is logged server-side and a synthetic `audit_id: -1` is returned so the frontend is never blocked by audit logging.

---

## 12. Error Handling & Resilience Patterns

### 12.1 Error Envelope Format

**File:** [`api/error_envelope.py`](api/error_envelope.py:8)

All API errors follow a standardized envelope:

```python
class ErrorEnvelope(BaseModel):
    ok: bool = False
    error: ErrorDetail
    request_id: str | None = None

class ErrorDetail(BaseModel):
    code: str          # Machine-readable error code (e.g., "VALIDATION_ERROR", "RATE_LIMITED")
    message: str       # Human-readable description
    details: Any = None  # Optional structured details
```

### 12.2 HTTP Status Code Mapping

| Status Code | Usage | Example Scenario |
|-------------|-------|------------------|
| `200 OK` | Successful request | Data retrieved, operation completed |
| `202 Accepted` | Async job accepted | Optimizer dispatch, E2E pipeline run |
| `206 Partial Content` | Stale data returned | Precooling read-only with expired cache |
| `400 Bad Request` | Validation failure | Missing required field, invalid value range |
| `401 Unauthorized` | Authentication failure | Invalid CAPTCHA, expired session |
| `403 Forbidden` | Authorization failure | CSRF token mismatch |
| `404 Not Found` | Resource not found | Unknown zone_id, missing job_id |
| `422 Unprocessable Entity` | Schema validation error | Pydantic validation failure |
| `429 Too Many Requests` | Rate limit exceeded | SlowAPI rate limiter triggered |
| `500 Internal Server Error` | Unexpected error | DB connection failure, unhandled exception |
| `503 Service Unavailable` | Circuit breaker open | DB circuit breaker, E2E pipeline overload |

### 12.3 Circuit Breaker Pattern

Applied in two critical paths:

| Circuit Breaker | Location | Threshold | Open Duration |
|----------------|----------|-----------|---------------|
| **DB Circuit Breaker** | [`api/app_factory.py`](api/app_factory.py:106) | 5 failures | 30 seconds |
| **E2E Pipeline Circuit Breaker** | [`api/app_factory.py`](api/app_factory.py:408) | 3 failures | 60 seconds |

### 12.4 Rate Limiting

**File:** [`api/rate_limit.py`](api/rate_limit.py:1)

- **Library:** SlowAPI with `get_remote_address` key function
- **Disabled during pytest** (detected via `PYTEST_CURRENT_TEST` env var)
- **Per-endpoint limits** defined in route registration (see Section 5)

### 12.5 Retry & Backoff

| Component | Strategy | Max Attempts |
|-----------|----------|-------------|
| **SQLite `database is locked`** | Exponential backoff with jitter | 8 |
| **Cache dual-write** | Immediate retry on Redis failure | 3 |
| **E2E Pipeline** | ThreadPoolExecutor with timeout | 1 (circuit breaker) |

---

## 13. Development & Deployment

### 13.1 Quick Start

```bash
# 1. Clone repository
git clone <repo-url> ECOAIMS_Adv_BE_v4
cd ECOAIMS_Adv_BE_v4

# 2. Create virtual environment
python3 -m venv venv
source venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment
cp .env.example .env
# Edit .env as needed (see Section 10.2)

# 5. Initialize database
python -c "from api.database import Base, engine; Base.metadata.create_all(bind=engine)"

# 6. Start backend server
uvicorn api.app_factory:create_app --host 0.0.0.0 --port 8008 --reload
```

### 13.2 Testing

| Test Type | Command | Location |
|-----------|---------|----------|
| Unit Tests | `pytest tests/ -v` | `tests/` |
| Cache Service | `python scripts/test_phase3.py` | `scripts/test_phase3.py` |
| CSV Upload | `python scripts/test_phase4.py` | `scripts/test_phase4.py` |
| Precooling Read-only | `python scripts/test_phase5.py` | `scripts/test_phase5.py` |
| E2E Pipeline Demo | `python -c "from pipelines.end_to_end import run_e2e_pipeline_demo; run_e2e_pipeline_demo()"` | `pipelines/end_to_end.py` |
| Browser Smoke Test | `python scripts/browser_smoke.py` | `scripts/browser_smoke.py` |
| Pre-commit Hook | `./scripts/precommit_pytest.sh` | `scripts/precommit_pytest.sh` |

### 13.3 Key Scripts

| Script | Purpose |
|--------|---------|
| [`scripts/run_backend_server.sh`](scripts/run_backend_server.sh) | Start production backend server |
| [`scripts/stack_control.py`](scripts/stack_control.py) | Start/stop/restart full stack (BE + FE + cache worker) |
| [`scripts/stack_reset_canonical.py`](scripts/stack_reset_canonical.py) | Reset stack to canonical state |
| [`scripts/backup_ecoaims_db.sh`](scripts/backup_ecoaims_db.sh) | Backup SQLite database |
| [`scripts/sqlite_vacuum_backup.py`](scripts/sqlite_vacuum_backup.py) | Vacuum and backup SQLite |
| [`scripts/clean_output.py`](scripts/clean_output.py) | Clean output/reports directories |
| [`scripts/contract_doctor.py`](scripts/contract_doctor.py) | Diagnose contract registry issues |
| [`scripts/health_contract_dashboard.py`](scripts/health_contract_dashboard.py) | Health check for contracts + dashboard |
| [`scripts/generate_reports_bundle.py`](scripts/generate_reports_bundle.py) | Generate bundled audit reports |
| [`scripts/dev_seed_energy.py`](scripts/dev_seed_energy.py) | Seed development energy data |
| [`scripts/dev_seed_history.py`](scripts/dev_seed_history.py) | Seed historical data for development |
| [`scripts/sensor_bridge.py`](scripts/sensor_bridge.py) | Bridge between sensor hardware and API |
| [`scripts/launchd_services.py`](scripts/launchd_services.py) | macOS launchd service management |
| [`scripts/launchd_frontend_wrapper.py`](scripts/launchd_frontend_wrapper.py) | macOS launchd wrapper for frontend |

### 13.4 Deployment Architecture

```
┌─────────────────────────────────────────────────────┐
│                    Load Balancer                      │
├─────────────────────────────────────────────────────┤
│                   FastAPI (Uvicorn)                   │
│              Port 8008 / 0.0.0.0                      │
├─────────────────────────────────────────────────────┤
│  ┌──────────┐  ┌──────────┐  ┌───────────────────┐  │
│  │  SQLite   │  │  Redis   │  │  Filesystem Cache  │  │
│  │  WAL mode │  │ (optional)│  │  .run/ cache/     │  │
│  └──────────┘  └──────────┘  └───────────────────┘  │
├─────────────────────────────────────────────────────┤
│  ┌──────────────────────────────────────────────┐   │
│  │         Cache Worker (optional)               │   │
│  │         scripts/start_cache_worker.sh         │   │
│  └──────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────┘
```

---

## 14. Phase Roadmap

| Phase | Focus | Key Deliverables | Status |
|-------|-------|------------------|--------|
| **Phase 1** | Indoor Climate Monitoring | Live sensor ingestion, CSV upload, time-series query | ✅ Complete |
| **Phase 1 v1** | Enhanced Indoor API | Batch ingestion, idempotency, circuit breaker, per-zone rate limiting | ✅ Complete |
| **Phase 2** | Advanced Indoor | (Planned) MQTT/BACnet integration, real-time streaming | 📋 Planned |
| **Phase 3** | Cache Layer | Dual-write (DB + Redis/filesystem), SHA256 integrity, zone snapshots | ✅ Complete |
| **Phase 4** | CSV Upload | Preview/commit workflow, validation, rejected rows, job management | ✅ Complete |
| **Phase 5** | Precooling Read-only | Circuit breaker, fallback strategies, actuation zones, metrics | ✅ Complete |
| **Phase 6** | Authentication & Security | CAPTCHA, CSRF, PBKDF2 login, session management | ✅ Complete |
| **Phase 7** | Forecasting Engine | Multi-end-use forecasting, LSTM/linear models, multi-step prediction | ✅ Complete |
| **Phase 8** | Optimizer Dispatch | Hybrid/MILP/RL/MPC backends, battery 20-80 protocol, tuner/policy | ✅ Complete |
| **Phase 9** | Monitoring Dashboard | Energy data, live streaming, alert system, KPI tracking | ✅ Complete |
| **Phase 10** | E2E Pipeline | 7-step orchestration, multi-scenario simulation, certification | ✅ Complete |
| **Phase 11** | Reports & Certification | Precooling impact reports, Greenship/NZE artifacts, contract registry | ✅ Complete |
| **Phase 12** | Operations & Diagnostics | Ops watch, system info, health checks, metrics | ✅ Complete |

---

## Appendix A: File Reference Index

| File | Purpose | Key Lines |
|------|---------|-----------|
| [`api/app_factory.py`](api/app_factory.py:246) | FastAPI application factory, middleware, route registration | `create_app()` at line 246 |
| [`api/database.py`](api/database.py:1) | SQLite engine, session, WAL pragmas, retry logic | `get_db()` at line 67 |
| [`api/models.py`](api/models.py:1) | SQLAlchemy ORM models (6 tables) | All models |
| [`api/error_envelope.py`](api/error_envelope.py:8) | Standardized error response format | `ErrorEnvelope` at line 14 |
| [`api/rate_limit.py`](api/rate_limit.py:1) | SlowAPI rate limiter configuration | `limiter` at line 10 |
| [`api/json_logger.py`](api/json_logger.py:1) | JSON-structured request logging | `setup_json_logging()` |
| [`api/routes/auth.py`](api/routes/auth.py:217) | CAPTCHA, CSRF, login authentication | `register_auth_routes()` at line 217 |
| [`api/routes/indoor.py`](api/routes/indoor.py:70) | Phase 1 indoor climate routes | `register_indoor_routes()` at line 70 |
| [`api/routes/indoor_v1_data.py`](api/routes/indoor_v1_data.py:147) | Phase 1 v1 enhanced indoor routes | `register_indoor_v1_data_routes()` at line 147 |
| [`api/routes/cache_api.py`](api/routes/cache_api.py:22) | Phase 3 cache API routes | Router at `/api/v3/cache` |
| [`api/routes/csv_upload_api.py`](api/routes/csv_upload_api.py:23) | Phase 4 CSV upload routes | Router at `/api/v4/csv` |
| [`api/routes/precooling_readonly_api.py`](api/routes/precooling_readonly_api.py:26) | Phase 5 precooling read-only routes | Router at `/api/v5/precooling` |
| [`api/routes/ai/forecasting.py`](api/routes/ai/forecasting.py:36) | AI forecasting endpoints | `register_forecasting_routes()` at line 36 |
| [`api/routes/ai/optimizer_dispatch.py`](api/routes/ai/optimizer_dispatch.py:182) | Optimizer dispatch endpoints | `register_optimizer_dispatch_routes()` at line 182 |
| [`api/routes/ai/optimizer_simple.py`](api/routes/ai/optimizer_simple.py:35) | Simple optimizer endpoint | `register_optimize_simple_route()` at line 35 |
| [`api/routes/dashboard/monitoring_dashboard.py`](api/routes/dashboard/monitoring_dashboard.py:21) | Monitoring dashboard routes | `register_monitoring_dashboard_routes()` at line 21 |
| [`api/routes/dashboard/dashboard_reporting.py`](api/routes/dashboard/dashboard_reporting.py:64) | Dashboard reporting routes | `register_dashboard_reporting_routes()` at line 64 |
| [`api/routes/calibration.py`](api/routes/calibration.py:20) | Calibration & certification endpoints | `register_calibration_routes()` at line 20 |
| [`api/routes/reports_files.py`](api/routes/reports_files.py:20) | Report file listing & download | `register_reports_files_routes()` at line 20 |
| [`api/routes/reports_precooling_impact.py`](api/routes/reports_precooling_impact.py:11) | Precooling impact reports | Router at `/api/reports/precooling-impact` |
| [`api/routes/contracts_registry.py`](api/routes/contracts_registry.py:9) | Contract registry endpoints | `register_contract_routes()` at line 9 |
| [`api/routes/ops_watch.py`](api/routes/ops_watch.py:89) | Operations watch endpoint | `register_ops_watch_routes()` at line 89 |
| [`api/cache_service.py`](api/cache_service.py:67) | Dual-write cache service | `CacheService` class at line 67 |
| [`api/csv_upload_service.py`](api/csv_upload_service.py:145) | CSV upload service | `CSVUploadService` class at line 145 |
| [`api/precooling_readonly_service.py`](api/precooling_readonly_service.py:1) | Precooling read-only service | Service class |
| [`precooling/api.py`](precooling/api.py:18) | Precooling core engine API | Router at `/api/precooling` |
| [`pipelines/end_to_end.py`](pipelines/end_to_end.py:36) | E2E pipeline orchestrator | `EcoAIMSEndToEndPipeline` class at line 36 |
| [`optimizer/adaptive_control.py`](optimizer/adaptive_control.py:14) | Adaptive dispatch optimizer | `OptimizerConfig` at line 14, `AdaptiveDispatchOptimizer` at line 561 |
| [`dashboard/monitoring.py`](dashboard/monitoring.py:27) | Dashboard monitoring service | `DashboardMonitoringService` class at line 38 |
| [`ingestion/loader.py`](ingestion/loader.py:12) | Data ingestion (CSV/Excel/sensor) | `DataIngestor` class at line 12 |

---

## Appendix B: Data Dictionary

### B.1 Supply Data Columns (`S_2006_2024.csv`)

| Column | Type | Description | Unit |
|--------|------|-------------|------|
| `YEAR` | int | Year | — |
| `MO` | int | Month | — |
| `DY` | int | Day | — |
| `HR` | int | Hour (0-23) | — |
| `ALLSKY_SFC_SW_DWN` | float | Solar irradiance | W/m² |
| `T2M` | float | Temperature at 2m | °C |
| `RH2M` | float | Relative humidity at 2m | % |
| `WS10M` | float | Wind speed at 10m | m/s |
| `ghi` | float | Global horizontal irradiance | W/m² |
| `temperature` | float | Temperature | °C |
| `humidity` | float | Relative humidity | % |
| `wind_speed` | float | Wind speed | m/s |

### B.2 Demand Data Columns (`D_2006_2024.csv`)

| Column | Type | Description | Unit |
|--------|------|-------------|------|
| `YEAR` | int | Year | — |
| `MO` | int | Month | — |
| `DY` | int | Day | — |
| `HR` | int | Hour (0-23) | — |
| `kWh_per_jam` | float | Total energy consumption | kWh |
| `total_energy_kWh` | float | Total energy consumption (alias) | kWh |
| `HVAC` | float | HVAC load (derived) | kWh |
| `Lighting` | float | Lighting load (derived) | kWh |
| `Pump` | float | Pump load (derived) | kWh |

### B.3 Indoor Reading Columns (`indoor_readings` table)

| Column | Type | Description | Unit | Valid Range |
|--------|------|-------------|------|-------------|
| `id` | int (PK) | Auto-increment ID | — | — |
| `zone_id` | str | Zone identifier | — | — |
| `timestamp_utc` | datetime | UTC timestamp | — | — |
| `zone_temp_c` | float | Zone temperature | °C | -50.0 to 80.0 |
| `zone_rh_pct` | float | Zone relative humidity | % | 0.0 to 100.0 |
| `co2_ppm` | float (nullable) | CO₂ concentration | ppm | 200.0 to 20000.0 |
| `source` | str | Data source | — | — |
| `ingest_key` | str | Idempotency key | — | — |

---

## Appendix C: Error Codes Reference

| Error Code | HTTP Status | Description | Resolution |
|------------|-------------|-------------|------------|
| `VALIDATION_ERROR` | 422 | Pydantic schema validation failed | Check request body against schema |
| `MISSING_FIELD` | 400 | Required field not provided | Include all required fields |
| `INVALID_VALUE` | 400 | Value outside valid range | Check value constraints |
| `RATE_LIMITED` | 429 | Too many requests | Wait and retry with backoff |
| `AUTH_FAILED` | 401 | Authentication failed | Check credentials |
| `CSRF_MISMATCH` | 403 | CSRF token validation failed | Refresh CAPTCHA and retry |
| `CAPTCHA_EXPIRED` | 401 | CAPTCHA token expired | Request new CAPTCHA |
| `SESSION_EXPIRED` | 401 | Session token expired | Re-authenticate |
| `NOT_FOUND` | 404 | Resource not found | Check resource identifier |
| `CIRCUIT_OPEN` | 503 | Circuit breaker is open | Wait for circuit to close |
| `DB_LOCKED` | 500 | Database is locked | Automatic retry with backoff |
| `INTERNAL_ERROR` | 500 | Unexpected server error | Check server logs |
| `INDOOR_DISABLED` | 400 | Indoor feature is disabled | Enable via environment variable |
| `ZONE_RATE_LIMITED` | 429 | Per-zone rate limit exceeded | Reduce request frequency per zone |
| `IDEMPOTENCY_REPLAY` | 409 | Duplicate request detected | Use new X-Request-ID |
| `TIMESTAMP_DRIFT` | 400 | Timestamp drift exceeds limit | Check clock synchronization |
| `FILE_TOO_LARGE` | 413 | Uploaded file exceeds size limit | Reduce file size |
| `INVALID_CSV` | 400 | CSV format or column mismatch | Check CSV structure |
| `JOB_NOT_FOUND` | 404 | Upload job not found | Check job ID |
| `JOB_EXPIRED` | 410 | Upload job has expired | Create new upload job |

---

*Document version 2.0 — Generated from codebase audit on 2026-04-24*