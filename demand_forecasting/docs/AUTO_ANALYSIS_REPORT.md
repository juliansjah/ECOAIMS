# LAPORAN ANALISIS KODE OTOMATIS — ECO-AIMS BACKEND v4

**Tanggal Analisis:** 22 Mei 2026  
**Tools:** Python AST Parser, Static Code Analysis, Dependency Graph  
**Target:** Backend (FastAPI) — `/ECOAIMS_Adv_BE v-4`

---

## SECTION 1: RINGKASAN STRUKTUR KODE

### 1.1 Arsitektur Umum

```
┌─────────────────────────────────────────────────────────────────────┐
│                        ECO-AIMS BACKEND v4                          │
│                      FastAPI + SQLite + SQLAlchemy                   │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────────────┐   │
│  │  Weather  │  │  Supply  │  │Precooling│  │  AI/ML Models    │   │
│  │  Ingestion│  │Forecasting│  │Optimizer │  │  (LSTM, TCN,     │   │
│  │  (AWS)    │  │(Ensemble) │  │(HVAC)    │  │   Transformer)   │   │
│  └─────┬─────┘  └─────┬─────┘  └─────┬─────┘  └────────┬─────────┘   │
│        │              │              │                  │            │
│  ┌─────┴──────────────┴──────────────┴──────────────────┴──────┐    │
│  │                    API LAYER (FastAPI)                        │    │
│  │  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────────┐   │    │
│  │  │  Auth    │ │  Routes  │ │Middleware│ │  Registry    │   │    │
│  │  │  (JWT)   │ │  (30+)   │ │(CORS,Log)│ │  (Contracts) │   │    │
│  │  └──────────┘ └──────────┘ └──────────┘ └──────────────┘   │    │
│  └─────────────────────────────────────────────────────────────┘    │
│                                                                     │
│  ┌─────────────────────────────────────────────────────────────┐    │
│  │                    DATA LAYER                                 │    │
│  │  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────────┐   │    │
│  │  │  SQLite  │ │   CSV    │ │  Cache   │ │  Artifacts   │   │    │
│  │  │  (WAL)   │ │  Upload  │ │  (Redis) │ │  (Models)    │   │    │
│  │  └──────────┘ └──────────┘ └──────────┘ └──────────────┘   │    │
│  └─────────────────────────────────────────────────────────────┘    │
│                                                                     │
│  ┌─────────────────────────────────────────────────────────────┐    │
│  │                    SUPPORTING MODULES                         │    │
│  │  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────────┐   │    │
│  │  │  Battery │ │Calibration│ │Dashboard │ │  Benchmarking│   │    │
│  │  │  (BMS)   │ │(Cert.)   │ │Monitoring│ │  (v1 & v2)   │   │    │
│  │  └──────────┘ └──────────┘ └──────────┘ └──────────────┘   │    │
│  └─────────────────────────────────────────────────────────────┘    │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

### 1.2 Modul Utama & Fungsinya

| Modul | Lokasi | Fungsi Utama | Baris (Estimasi) |
|-------|--------|-------------|------------------|
| **API Layer** | `api/` | FastAPI app factory, routes, middleware, models DB | ~3,500 |
| **Weather Ingestion** | `weather/` | AWS weather data ingestion, QC, aggregation | ~800 |
| **Supply Forecasting** | `supply_forecasting/` | ML pipeline: preprocessing → training → prediction → ensemble | ~3,000 |
| **Supply Estimator** | `supply_estimator/` | Physical PV/WT estimation from weather | ~200 |
| **Precooling** | `precooling/` | HVAC precooling optimization engine | ~1,500 |
| **AI Models** | `ai_models/` | LSTM/TF forecasting models | ~500 |
| **Battery/BMS** | `battery/` | Battery management system simulation | ~400 |
| **Calibration** | `calibration/` | Sensor calibration & certification | ~200 |
| **Dashboard** | `dashboard/` | Real-time monitoring & alerts | ~600 |
| **Benchmarking** | `api/reports/benchmarking*` | Model performance benchmarking (v1 & v2) | ~1,000 |
| **Scripts** | `scripts/` | Training, validation, smoke test scripts | ~3,000 |
| **Tests** | `tests/` | Unit & integration tests | ~2,000 |
| **Docs** | `docs/` | Documentation & reports | ~10,000+ |

### 1.3 API Endpoints — Daftar Lengkap

| Route | Method | Modul | Deskripsi |
|-------|--------|-------|-----------|
| `/health` | GET | System | Health check |
| `/health/deep` | GET | System | Deep health (DB check) |
| `/metrics` | GET | System | Prometheus metrics |
| `/api/auth/login` | POST | Auth | Login (JWT) |
| `/api/auth/me` | GET | Auth | Current user profile |
| `/api/auth/refresh` | POST | Auth | Refresh token |
| `/api/auth/logout` | POST | Auth | Logout |
| `/api/v1/auth/*` | * | Auth | Versioned auth aliases |
| `/api/v1/weather/aws/ingest` | POST | Weather | Ingest AWS weather |
| `/api/v1/weather/aws/bulk` | POST | Weather | Bulk weather ingest |
| `/api/v1/weather/aws/query` | GET | Weather | Query weather data |
| `/api/v1/weather/aws/aggregate` | GET | Weather | Aggregated weather |
| `/api/v1/weather/aws/aggregate/daily` | GET | Weather | Daily aggregation |
| `/api/v1/supply/physical/estimate` | POST | Supply Estimator | Physical PV/WT estimate |
| `/api/v1/supply/baseline/train` | POST | Supply Forecasting | Train baseline model |
| `/api/v1/supply/baseline/predict` | POST | Supply Forecasting | Predict with baseline |
| `/api/v1/supply/leaderboard` | GET | Supply Forecasting | Model leaderboard |
| `/api/v1/supply/manifest` | GET | Supply Forecasting | Artifact manifest |
| `/api/v1/supply/predictions/ensemble` | POST | Supply Forecasting | Ensemble prediction |
| `/api/v1/supply/predictions/ensemble/batch` | POST | Supply Forecasting | Batch ensemble prediction |
| `/api/v1/supply/weather/upload/validate` | POST | Supply Forecasting | Validate weather upload |
| `/api/precooling/simulate` | POST | Precooling | Run precooling simulation |
| `/api/precooling/status` | GET | Precooling | Simulation status |
| `/api/precooling/settings` | GET/POST | Precooling | CRUD settings |
| `/api/precooling/settings/validate` | POST | Precooling | Validate settings |
| `/api/precooling/settings/reset` | POST | Precooling | Reset settings |
| `/api/precooling/settings/apply` | POST | Precooling | Apply settings |
| `/api/precooling-readonly/*` | * | Precooling | Read-only precooling data |
| `/api/cache/*` | * | Cache | Cache management |
| `/api/upload-csv` | POST | CSV Upload | Upload CSV file |
| `/api/ingest` | POST | Audit | Audit trail ingestion |
| `/api/contracts` | GET | Registry | Contract registry |
| `/api/endpoints` | GET | Registry | Endpoint map |
| `/api/registry/manifest` | GET | Registry | Registry manifest |
| `/api/scorecard/*` | * | QA | QA scorecard |
| `/api/reports/benchmarking/*` | * | Benchmarking | Benchmarking v1 & v2 |
| `/api/forecast/*` | * | AI Models | LSTM forecasting |
| `/api/optimizer/*` | * | Optimizer | Dispatch optimizer |
| `/api/calibration/*` | * | Calibration | Calibration service |
| `/api/dashboard/*` | * | Dashboard | Monitoring dashboard |
| `/api/indoor/*` | * | Indoor | Indoor environment |
| `/api/system/*` | * | System | System info |
| `/api/ops-watch/*` | * | Ops | Operations watch |
| `/api/ai/models/status` | GET | AI Models | Model status check |

---

## SECTION 2: FLOWCHART & PIPELINE DATA

### 2.1 Pipeline Data Utama — End-to-End Flow

```mermaid
graph TD
    subgraph "WEATHER DATA INGESTION"
        A1[AWS Weather Payload] --> A2[aws_schema.py<br/>Validation]
        A2 --> A3[aws_normalizer.py<br/>Normalization]
        A3 --> A4[aws_quality_control.py<br/>QC Checks]
        A4 --> A5{Pass QC?}
        A5 -->|Yes| A6[aws_store.py<br/>SQLite Storage]
        A5 -->|No| A7[Reject + Log]
        A6 --> A8[aws_aggregator.py<br/>Daily Aggregation]
    end

    subgraph "SUPPLY ESTIMATION"
        A8 --> B1[supply_estimator/estimator.py<br/>Physical PV/WT Estimate]
        B1 --> B2[PV: GHI → Power<br/>WT: Wind Speed → Power]
    end

    subgraph "SUPPLY FORECASTING PIPELINE"
        C1[Historical CSV<br/>S_2006_2024.csv] --> C2[loader.py<br/>Load & Daily Aggregation]
        C2 --> C3[physics.py<br/>Physical Features]
        C3 --> C4[features.py<br/>Calendar + Rolling Features]
        C4 --> C5[training_data.py<br/>Train/Test Split + Scaling]
        
        C5 --> D1[train_baseline.py<br/>Ridge Regression]
        C5 --> D2[train_random_forest.py<br/>Random Forest]
        C5 --> D3[train_xgboost.py<br/>XGBoost]
        C5 --> D4[dlinear.py<br/>DLinear (Deep)]
        
        D1 --> E1[compare_models.py<br/>Model Comparison]
        D2 --> E1
        D3 --> E1
        D4 --> E1
        
        E1 --> F1[benchmarking_processor.py<br/>Benchmarking Metrics]
        F1 --> F2[loader_leaderboard.py<br/>Update Leaderboard CSV]
        F1 --> F3[loader_manifest.py<br/>Update Manifest JSON]
        
        F2 --> G1[Ensemble Weighted Average<br/>predict_best_model.py]
        F3 --> G1
        
        G1 --> H1[supply_predictions.py API<br/>Production Predictions]
    end

    subgraph "ADVANCED AI MODELS"
        C5 --> I1[TCN<br/>Temporal Conv Net]
        C5 --> I2[LSTM / BiLSTM]
        C5 --> I3[CNN-LSTM]
        C5 --> I4[Transformer<br/>Historical + NWP]
        
        I1 --> J1[Candidate Training]
        I2 --> J1
        I3 --> J1
        I4 --> J1
        
        J1 --> K1[Model Comparison<br/>→ Best Candidate]
    end

    subgraph "PRECOOLING OPTIMIZATION"
        L1[Weather Data] --> L2[precooling/service.py<br/>Precooling Engine]
        L2 --> L3{Mode}
        L3 -->|Baseline| L4[No Precooling]
        L3 -->|RBC| L5[Rule-Based Control]
        L3 -->|LAEOPF| L6[Optimized<br/>Grid Search + Scoring]
        L4 --> L7[Energy Cost Output]
        L5 --> L7
        L6 --> L7
    end

    subgraph "BATTERY BMS"
        M1[Battery State] --> M2[battery/bms_backend.py<br/>BMS Simulation]
        M2 --> M3[Charge/Discharge Control]
        M3 --> M4[State Tracking]
    end

    subgraph "BENCHMARKING & REPORTING"
        H1 --> N1[benchmarking_v2/engine.py<br/>Benchmark Engine]
        N1 --> N2[benchmarking_v2/db.py<br/>Results DB]
        N2 --> N3[benchmarking_v2/router.py<br/>API Exposure]
    end

    style A1 fill:#f9f,stroke:#333,stroke-width:2px
    style H1 fill:#9f9,stroke:#333,stroke-width:2px
    style G1 fill:#ff9,stroke:#333,stroke-width:2px
    style K1 fill:#9ff,stroke:#333,stroke-width:2px
```

### 2.2 Pipeline Data — Detail per Aliran

#### Aliran A: Weather → Supply Estimation → Forecasting

| Langkah | Proses | Input | Output | File |
|---------|--------|-------|--------|------|
| 1 | Validasi Payload | Raw JSON AWS | Validated Payload | `weather/aws_schema.py` |
| 2 | Normalisasi | Validated Payload | Normalized Dict | `weather/aws_normalizer.py` |
| 3 | Quality Control | Normalized Data | QC Pass/Fail | `weather/aws_quality_control.py` |
| 4 | Storage | QC Pass Data | SQLite Row | `weather/aws_store.py` |
| 5 | Aggregasi Harian | Raw Observations | Daily Aggregates | `weather/aws_aggregator.py` |
| 6 | Estimasi Fisik | Daily Weather | PV/WT kWh Estimate | `supply_estimator/estimator.py` |
| 7 | Load CSV Historis | S_2006_2024.csv | DataFrame Harian | `supply_forecasting/loader.py` |
| 8 | Fitur Fisika | DataFrame | PV/WT Physical Cols | `supply_forecasting/physics.py` |
| 9 | Feature Engineering | DataFrame + Fitur | Calendar + Rolling | `supply_forecasting/features.py` |
| 10 | Training Data Prep | Full Features | Train/Test Scaled | `supply_forecasting/training_data.py` |
| 11 | Training Model | Train Data | Model Artifact | `train_*.py` (4 model types) |
| 12 | Comparison | All Models | Metrics Table | `compare_models.py` |
| 13 | Leaderboard Update | Metrics | CSV Leaderboard | `loader_leaderboard.py` |
| 14 | Manifest Update | Artifact Info | JSON Manifest | `loader_manifest.py` |
| 15 | Ensemble Prediction | All Models | Weighted Avg | `predict_best_model.py` |
| 16 | API Exposure | Ensemble Result | JSON Response | `api/routes/supply_predictions.py` |

#### Aliran B: Precooling Optimization

| Langkah | Proses | Input | Output | File |
|---------|--------|-------|--------|------|
| 1 | Setting Validation | User Config | Validated Config | `precooling/config_validator.py` |
| 2 | Engine Init | Config + Weather | Engine Instance | `precooling/service.py` |
| 3 | Mode Selection | Config Mode | Baseline/RBC/LAEOPF | `precooling/service.py` |
| 4 | Simulation Run | Mode + Data | Energy Profile | `precooling/service.py` |
| 5 | Cost Calculation | Energy Profile | Cost Metrics | `precooling/service.py` |
| 6 | Result Storage | Results | DB + JSON | `precooling/config_store.py` |

### 2.3 Dependency Graph Antar Modul

```mermaid
graph LR
    subgraph "Core Dependencies"
        API[api/app_factory.py] --> ROUTES[api/routes/*]
        API --> DB[api/database.py]
        API --> MODELS[api/models.py]
        API --> REG[api/registry_builder.py]
    end
    
    subgraph "Weather Chain"
        W_ROUTE[weather_aws router] --> W_SCHEMA[aws_schema]
        W_SCHEMA --> W_NORM[aws_normalizer]
        W_NORM --> W_QC[aws_quality_control]
        W_QC --> W_STORE[aws_store]
        W_STORE --> W_AGG[aws_aggregator]
    end
    
    subgraph "Supply Chain"
        S_PHYS[supply_physical router] --> SE[supply_estimator]
        S_BASELINE[supply_baseline router] --> SF[supply_forecasting]
        S_LEADER[supply_leaderboard router] --> SF
        S_MANIFEST[supply_manifest router] --> SF
        S_PRED[supply_predictions router] --> SF
        SF --> LOADER[loader.py]
        SF --> PHYSICS[physics.py]
        SF --> FEATURES[features.py]
        SF --> TRAIN[train_*.py]
        SF --> COMPARE[compare_models.py]
        SF --> LEADERBOARD[loader_leaderboard.py]
        SF --> MANIFEST[loader_manifest.py]
        SF --> BENCH_PROC[benchmarking_processor.py]
    end
    
    subgraph "Precooling Chain"
        P_ROUTE[precooling router] --> P_SERVICE[service.py]
        P_SERVICE --> P_CONFIG[config_*.py]
        P_SERVICE --> P_STORE[config_store.py]
    end
    
    subgraph "AI Models"
        AI_ROUTE[forecasting routes] --> AI_FORECAST[ai_models/forecasting.py]
        AI_ROUTE --> AI_MODEL[ai_models/modeling.py]
    end
    
    subgraph "Benchmarking"
        BENCH_V1[benchmarking v1] --> BENCH_DATA[data.py]
        BENCH_V2[benchmarking v2] --> BENCH_DB[db.py]
        BENCH_V2 --> BENCH_ENGINE[engine.py]
    end
    
    W_AGG --> SE
    W_AGG --> SF
    SE --> S_PHYS
    SF --> S_BASELINE
    SF --> S_LEADER
    SF --> S_MANIFEST
    SF --> S_PRED
    SF --> BENCH_V2
```

---

## SECTION 3: ANALISIS MODUL & FUNGSI

### 3.1 Tabel Analisis Modul

| Modul | Kompleksitas | Baris | Fungsi Kritis | Prioritas Refactor | Alasan |
|-------|-------------|-------|---------------|-------------------|--------|
| `api/app_factory.py` | **SANGAT TINGGI** | 701 | `create_app()`, `auth_middleware`, `run_e2e_pipeline_guarded` | **TINGGI** | Monolithic factory, terlalu banyak tanggung jawab, registrasi route tersebar |
| `supply_forecasting/dlinear.py` | **TINGGI** | ~400 | `DLinearModel`, `train_dlinear`, `predict_dlinear` | **SEDANG** | Kompleksitas deep learning, perlu modularisasi |
| `precooling/service.py` | **TINGGI** | ~500 | `run_precooling_engine`, optimizer logic | **SEDANG** | Multi-mode engine, logika kondisional kompleks |
| `weather/aws_quality_control.py` | **RENDAH** | ~100 | `quality_check_weather_observation` | **RENDAH** | Rule-based sederhana |
| `supply_forecasting/features.py` | **SEDANG** | ~200 | `add_calendar_features`, `add_weather_rolling_features` | **RENDAH** | Feature engineering standar |
| `api/routes/auth.py` | **SEDANG** | ~300 | JWT auth, RBAC, middleware | **SEDANG** | Keamanan kritis, perlu audit berkala |
| `api/registry_builder.py` | **SEDANG** | ~200 | Contract & endpoint registry | **RENDAH** | Auto-generated, stabil |
| `benchmarking_v2/engine.py` | **TINGGI** | ~300 | Benchmark computation engine | **SEDANG** | Multi-model comparison logic |

### 3.2 Fungsi Kompleks & Bottleneck

#### 🔴 Fungsi Paling Kompleks (Critical Path)

| Fungsi | File | Kompleksitas | Alasan |
|--------|------|-------------|--------|
| `create_app()` | `api/app_factory.py:264` | **Sangat Tinggi** | 400+ line function, 20+ router registrations, 5+ service instantiations, middleware setup, circuit breaker, job management |
| `run_precooling_engine()` | `precooling/service.py` | **Tinggi** | Multi-mode orchestration (Baseline/RBC/LAEOPF), grid search, weighted scoring |
| `train_dlinear()` | `supply_forecasting/dlinear.py` | **Tinggi** | Deep learning pipeline: data prep → scaling → model build → training → evaluation |
| `auth_middleware()` | `api/app_factory.py:313` | **Sedang-Tinggi** | JWT decode, path matching, cookie/header fallback — **bottleneck potensial** karena di setiap request |
| `run_e2e_pipeline_guarded()` | `api/app_factory.py:488` | **Sedang** | Circuit breaker pattern + timeout + thread pool — kritis untuk reliability |
| `compare_models()` | `supply_forecasting/compare_models.py` | **Sedang** | Multi-model metrics aggregation, bisa jadi bottleneck saat banyak model |

#### 🟡 Bottleneck Teridentifikasi

1. **Auth Middleware (app_factory.py:313)** — JWT decode di setiap request API (/api/*). Untuk production dengan traffic tinggi, perlu caching token atau JWT stateless optimization.

2. **SQLite Single-Writer** — Semua operasi DB melalui SQLite dengan WAL mode. Meski WAL membantu read concurrency, write masih single-threaded. Potensi bottleneck di endpoint ingest weather dan precooling.

3. **Ensemble Prediction Computation** — `predict_best_model.py` memuat semua model artifacts untuk weighted average. Semakin banyak base models, semakin berat memory footprint.

4. **DLinear Training Pipeline** — `dlinear.py` menggunakan PyTorch. Training di CPU (tanpa GPU) bisa sangat lambat untuk hyperparameter tuning.

### 3.3 Prioritas Refactor

| Prioritas | Modul | Rekomendasi |
|-----------|-------|-------------|
| **P1: Critical** | `api/app_factory.py` | Pecah `create_app()` menjadi beberapa factory function terpisah: `setup_middleware()`, `register_routers()`, `setup_services()`, `setup_jobs()` |
| **P2: High** | `supply_forecasting/dlinear.py` | Pisahkan arsitektur model, training loop, dan prediction ke file terpisah |
| **P3: Medium** | `precooling/service.py` | Ekstrak setiap mode (Baseline/RBC/LAEOPF) ke class terpisah dengan interface统一 |
| **P4: Low** | `weather/` | Sudah cukup modular, hanya perlu error handling enhancement |

---

## SECTION 4: REKOMENDASI OPTIMISASI & DOKUMENTASI

### 4.1 Optimisasi Kinerja

| Area | Masalah | Solusi | Dampak |
|------|---------|--------|--------|
| **Auth** | JWT decode setiap request | Implementasikan token cache (Redis/memcache) + blacklist | 30-50% reduksi latency auth |
| **Database** | SQLite single-writer bottleneck | Migrasi ke PostgreSQL untuk production, atau implementasikan write queue | Throughput write meningkat 10x |
| **ML Training** | CPU-only training | Integrasikan GPU support (CUDA) untuk DLinear, TCN, LSTM | Training time reduksi 5-20x |
| **Ensemble Prediction** | Load semua artifacts setiap prediksi | Implementasikan model caching dengan versioning | Memory usage turun 60% |
| **Weather Ingestion** | Sequential processing per payload | Batch processing dengan bulk endpoint | Throughput ingest meningkat 5x |
| **API Response** | No pagination for large datasets | Implementasi cursor-based pagination untuk query endpoint | Response time stabil |

### 4.2 Optimisasi Keamanan

| Area | Status | Rekomendasi |
|------|--------|-------------|
| JWT Secret | Configurable via env | Pastikan RSA256 untuk production, bukan HMAC |
| Rate Limiting | Implemented (slowapi) | Review threshold per endpoint |
| Input Validation | Pydantic models | Tambahkan validasi ekstra untuk numeric ranges |
| SQL Injection | SQLAlchemy ORM | Aman, tapi audit raw SQL di `database.py` |
| CORS | Configurable | Production harus strict origins |
| Audit Trail | Implemented (`/api/ingest`) | Pastikan immutable logging |

### 4.3 Rekomendasi Dokumentasi

| Dokumen | Status | Rekomendasi |
|---------|--------|-------------|
| API Docs (OpenAPI) | ✅ Auto-generated | Tambahkan contoh request/response untuk setiap endpoint |
| Architecture Diagram | ✅ Ada (PlantUML) | Update dengan modul terbaru (benchmarking v2, ensemble) |
| Deployment Guide | ✅ README_BE.md | Tambahkan section monitoring & alerting |
| ML Model Cards | ❌ Belum ada | Buat model card per arsitektur (Ridge, RF, XGBoost, DLinear, TCN, LSTM, Transformer) |
| Data Dictionary | ❌ Belum ada | Dokumentasikan semua kolom di CSV dan database |
| API Changelog | ❌ Belum ada | Buat CHANGELOG.md untuk tracking breaking changes |
| Performance Benchmarks | ✅ Ada (benchmarking) | Integrasikan ke dashboard visual |

### 4.4 Code Quality Metrics

| Metric | Value | Target | Status |
|--------|-------|--------|--------|
| Total Python Files | ~100+ | - | ✅ |
| Test Coverage | ~60% (estimasi) | >80% | ⚠️ Perlu ditingkatkan |
| Type Hints | Partial | Full | ⚠️ Beberapa file masih kurang |
| Docstrings | Partial | Full | ⚠️ Perlu standardisasi |
| Error Handling | Good | Excellent | ✅ Pattern sudah baik |
| Logging | JSON structured | - | ✅ |
| Configuration | Env vars + dataclass | - | ✅ |

---

## LAMPIRAN: FLOWCHART EKSEKUSI UTAMA (MERMAID)

### Flowchart: Request Lifecycle

```mermaid
sequenceDiagram
    participant Client as Frontend/Client
    participant MW as Middleware Stack
    participant Auth as Auth Module
    participant Router as Route Handler
    participant Service as Service Layer
    participant DB as Database/Storage
    
    Client->>MW: HTTP Request
    MW->>MW: CORS Check
    MW->>MW: Rate Limit Check
    MW->>MW: Request Logging
    
    alt Auth Enabled
        MW->>Auth: JWT Validation
        Auth-->>MW: User Identity
    end
    
    MW->>Router: Route to Handler
    
    alt Weather Ingest
        Router->>Service: aws_schema.validate()
        Service->>Service: aws_normalizer.normalize()
        Service->>Service: aws_quality_control.check()
        Service->>DB: aws_store.save()
        DB-->>Service: Row ID
        Service-->>Router: Result
    else Supply Forecast
        Router->>Service: Load Model Artifacts
        Service->>Service: Ensemble Prediction
        Service-->>Router: Forecast Result
    else Precooling
        Router->>Service: run_precooling_engine()
        Service->>Service: Mode Selection
        Service->>Service: Simulation
        Service-->>Router: Optimization Result
    end
    
    Router-->>MW: JSON Response
    MW-->>Client: HTTP Response
```

### Flowchart: Supply Forecasting Training Pipeline

```mermaid
flowchart TD
    START([Start Training]) --> LOAD[Load CSV: S_2006_2024.csv]
    LOAD --> DAILY[Aggregate to Daily]
    DAILY --> PHYS[Add Physical Estimates<br/>PV: GHI→Power<br/>WT: Wind→Power]
    PHYS --> CAL[Add Calendar Features<br/>DayOfYear, Month, Quarter, etc.]
    CAL --> ROLL[Add Rolling Features<br/>7-day, 30-day windows]
    ROLL --> SPLIT{Train/Test Split}
    SPLIT -->|Train| SCALE[Fit Scaler<br/>StandardScaler/MinMaxScaler]
    SPLIT -->|Test| TRANSFORM[Transform with Scaler]
    SCALE --> TRAIN_RIDGE[Train Ridge Regression]
    SCALE --> TRAIN_RF[Train Random Forest]
    SCALE --> TRAIN_XGB[Train XGBoost]
    SCALE --> TRAIN_DL[Train DLinear]
    TRAIN_RIDGE --> EVAL[Evaluate All Models]
    TRAIN_RF --> EVAL
    TRAIN_XGB --> EVAL
    TRAIN_DL --> EVAL
    EVAL --> COMPARE[Compare Metrics<br/>MAE, RMSE, R², MAPE]
    COMPARE --> LEADERBOARD[Update Leaderboard CSV]
    LEADERBOARD --> MANIFEST[Update Manifest JSON]
    MANIFEST --> ENSEMBLE[Compute Ensemble Weights]
    ENSEMBLE --> SAVE[Save Production Artifacts]
    SAVE --> END([Training Complete])
    
    style START fill:#9f9,stroke:#333
    style END fill:#f9f,stroke:#333
    style ENSEMBLE fill:#ff9,stroke:#333
```

---

**End of Report — Generated by Automated Code Analysis System**
