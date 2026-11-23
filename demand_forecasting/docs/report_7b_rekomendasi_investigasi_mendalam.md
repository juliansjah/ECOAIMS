# REKOMENDASI LANGKAH INVESTIGASI MENDALAM (Bagian 7)

> **Peran:** Root Cause Analyst  
> **Tanggal:** 23 Mei 2026  
> **Referensi:** Temuan dari Bagian 6 (Audit Pipeline, Model Ranking, Promotion Readiness) + Laporan Analisis Komprehensif

---

## A. RINGKASAN TEMUAN AWAL (Dari Bagian 6)

### A.1 Performance & Scalability Bottlenecks
| # | Temuan | Severity | Area |
|---|--------|----------|------|
| P1 | Tidak ada caching layer → repeated forecast latency tinggi | **CRITICAL** | API Layer |
| P2 | SQLite single-writer → throughput bottleneck pada write-heavy ops | **CRITICAL** | Database |
| P3 | Auth middleware JWT decode di setiap request (tanpa cache) | **HIGH** | Middleware |
| P4 | Ensemble prediction load semua artifacts setiap prediksi | **HIGH** | Supply Forecasting |
| P5 | DLinear/TCN/LSTM training CPU-only (tanpa GPU) | **MEDIUM** | AI Models |
| P6 | Pipeline sequential tanpa parallelization | **MEDIUM** | Orchestration |
| P7 | Validasi 3-pass redundan (schema → quality → constraints) | **LOW-MEDIUM** | Validation |

### A.2 Data & Model Integrity
| # | Temuan | Severity | Area |
|---|--------|----------|------|
| D1 | Demand forecasting tidak bisa training — tidak ada canonical dataset (hanya 24 rows) | **CRITICAL** | Demand |
| D2 | GRU model artifacts unavailable — training gagal | **HIGH** | AI Models |
| D3 | Row count mismatch antara Ensemble (1096) vs candidate models (1066) | **HIGH** | Ensemble |
| D4 | Bias temporal: supply data 2006-2024, candidate diuji 2022-2024 | **MEDIUM** | Forecasting |
| D5 | Feature leakage risk: rolling features bisa bocorkan future info | **MEDIUM** | Feature Engineering |
| D6 | DLinear Archived masih di leaderboard—perlu cleanup | **LOW** | Artifacts |

### A.3 Infrastructure & DevOps
| # | Temuan | Severity | Area |
|---|--------|----------|------|
| I1 | Tidak ada CI/CD pipeline — semua deployment manual | **HIGH** | DevOps |
| I2 | Tidak ada monitoring metrics (Prometheus/Grafana) | **HIGH** | Observability |
| I3 | Tidak ada load testing suite | **MEDIUM** | QA |
| I4 | Tidak ada distributed tracing (Jaeger) | **MEDIUM** | Observability |
| I5 | Backup hanya manual via git | **MEDIUM** | Disaster Recovery |
| I6 | Tidak ada secrets manager — JWT secret di .env plaintext | **HIGH** | Security |

### A.4 Code Quality & Documentation
| # | Temuan | Severity | Area |
|---|--------|----------|------|
| C1 | Monolithic `create_app()` — 400+ line dengan banyak tanggung jawab | **HIGH** | Architecture |
| C2 | Dokumentasi internal hanya ~50% | **MEDIUM** | Documentation |
| C3 | Tidak ada model cards per arsitektur | **MEDIUM** | ML Documentation |
| C4 | Tidak ada data dictionary | **MEDIUM** | Documentation |
| C5 | Tidak ada CHANGELOG / API changelog | **MEDIUM** | Documentation |
| C6 | MultiEndUseForecaster terlalu kompleks (~800 LOC) | **MEDIUM** | Code Quality |

---

## B. ARTEfAK YANG DIPERLUKAN

### B.1 Log & Trace Samples
```
# == Backend API Access Logs (JSON structured) ==
docker logs ecoaims-backend --tail 10000 > logs/backend_access_$(date +%Y%m%d).log

# == Slow Query Log (>500ms) ==
docker logs ecoaims-backend 2>&1 | grep -i "slow\|warning\|>500ms" > logs/slow_queries.log

# == Error & Exception Log ==
docker logs ecoaims-backend 2>&1 | grep -i "error\|exception\|traceback\|fail" > logs/error_trace.log

# == Auth Failure Log ==
docker logs ecoaims-backend 2>&1 | grep -i "auth\|jwt\|401\|unauthorized" > logs/auth_failures.log

# == LSTM/ML Training Log ==
docker logs ecoaims-backend 2>&1 | grep -i "lstm\|training\|epoch\|model\|forecast" > logs/ml_training.log

# == Circuit Breaker Events ==
docker logs ecoaims-backend 2>&1 | grep -i "circuit\|breaker\|open\|closed\|half" > logs/circuit_breaker.log

# == Cache Hit/Miss Stats ==
docker logs ecoaims-backend 2>&1 | grep -i "cache\|hit\|miss\|ttl" > logs/cache_stats.log
```

### B.2 Profiling & Diagnostic Dumps
```
# == Python Profiler Output (cProfile) ==
python -m cProfile -o output/profiles/api_profile.prof api/app_factory.py
python -m cProfile -o output/profiles/forecast_profile.prof -c 'import supply_forecasting.predict_best_model; ...'

# == Memory Profiler (for ensemble prediction) ==
python -m memory_profiler supply_forecasting/predict_best_model.py --output output/profiles/memory_ensemble.txt

# == SQLite Query Plan Analysis ==
sqlite3 data/ecoaims.db "EXPLAIN QUERY PLAN SELECT * FROM weather_observations WHERE timestamp > '2026-01-01';"

# == Database Size & Growth ==
ls -lh data/ecoaims.db
sqlite3 data/ecoaims.db "SELECT count(*) FROM sqlite_master WHERE type='table';"
sqlite3 data/ecoaims.db "SELECT name, rows FROM sqlite_stat1 ORDER BY rows DESC;" 2>/dev/null || echo "ANALYZE dulu: sqlite3 data/ecoaims.db 'ANALYZE;'"

# == Thread/Async Dump (for deadlock investigation) ==
kill -3 <PID>  # JVM thread dump equivalent for Python — prints stack traces to stderr

# == Network Trace (API latency breakdown) ==
tcpdump -i lo0 -w output/traces/api_traffic.pcap port 8008 -c 10000
```

### B.3 Configuration Diffs
```
# == Runtime Config Snapshot ==
curl -s http://localhost:8008/api/system/runtime-config > output/config_snapshots/runtime_config_$(date +%Y%m%d).json

# == Environment Diff (dev vs staging vs prod) ==
diff .env.example .env > output/config_diffs/env_diff_$(date +%Y%m%d).txt

# == Docker Compose Diff ==
git diff docker-compose.yml > output/config_diffs/docker_compose_diff_$(date +%Y%m%d).txt

# == Requirements Diff ==
git diff requirements.txt > output/config_diffs/requirements_diff_$(date +%Y%m%d).txt

# == Model Artifact Version Check ==
cat supply_forecasting/artifacts/supply_model_manifest.json | jq '.models | keys'
python -c "
import json
with open('supply_forecasting/artifacts/supply_model_manifest.json') as f:
    m = json.load(f)
for k,v in m.get('models',{}).items():
    print(f'{k}: version={v.get(\"version\",\"?\")}, updated={v.get(\"updated_at\",\"?\")}')
"
```

### B.4 Model Artifact Snapshots
```
# == Leaderboard CSV Full Snapshot ==
cp supply_forecasting/artifacts/supply_model_leaderboard.csv \
   output/backups/leaderboard_$(date +%Y%m%d_%H%M%S).csv

# == Ensemble Config Snapshot ==
cp supply_forecasting/artifacts/ensemble_config_pv.json \
   output/backups/ensemble_config_pv_$(date +%Y%m%d).json
cp supply_forecasting/artifacts/ensemble_config_wt.json \
   output/backups/ensemble_config_wt_$(date +%Y%m%d).json

# == Metrics JSON Comparison (semua candidate) ==
python scripts/compare_models.py --full-output > output/comparisons/full_comparison_$(date +%Y%m%d).json

# == Prediction Output Sample (100 rows) ==
python -c "
import pandas as pd
df = pd.read_csv('supply_forecasting/artifacts/predictions/ensemble_predictions_pv.csv')
df.head(100).to_csv('output/samples/ensemble_pv_sample_100rows.csv', index=False)
print(f'Shape: {df.shape}')
print(f'Date range: {df.iloc[0][0]} to {df.iloc[-1][0]}')
print(f'Nulls: {df.isnull().sum().sum()}')
"

# == Check for prediction drift ==
python scripts/check_prediction_drift.py \
  --baseline output/backups/predictions_1month_ago.csv \
  --current supply_forecasting/artifacts/predictions/ensemble_predictions_total.csv \
  --output output/reports/drift_report_$(date +%Y%m%d).json
```

---

## C. PERINTAH / DIAGNOSTIK

### C.1 API Endpoint Health & Performance
```bash
# == Quick Health ===
curl -s http://localhost:8008/health | jq .
curl -s http://localhost:8008/health/deep | jq .

# == Endpoint Latency Test (5x consecutive) ==
for i in 1 2 3 4 5; do
  curl -o /dev/null -s -w "Attempt $i: %{time_total}s\n" http://localhost:8008/health
done

# == Endpoint Stress (10 concurrent requests) ==
seq 1 10 | xargs -P10 -I{} curl -o /dev/null -s -w "Request {}: %{time_total}s\n" \
  http://localhost:8008/api/v1/supply/predictions/ensemble

# == Auth Middleware Overhead Test ==
# With auth enabled:
time curl -s -H "Authorization: Bearer $(TOKEN)" http://localhost:8008/api/v1/supply/leaderboard | jq .
# vs without auth:
time curl -s http://localhost:8008/api/v1/supply/leaderboard | jq .

# == Cache Performance Comparison ==
# Before cache:
time curl -s http://localhost:8008/api/v1/supply/physical/estimate -X POST ... | jq .
# After cache (repeat same request):
time curl -s http://localhost:8008/api/v1/supply/physical/estimate -X POST ... | jq .
```

### C.2 Database Diagnostics
```bash
# == SQLite Performance Check ==
sqlite3 data/ecoaims.db "
  PRAGMA page_size;
  PRAGMA page_count;
  PRAGMA freelist_count;
  PRAGMA journal_mode;
  PRAGMA synchronous;
  PRAGMA cache_size;
"

# == Table Row Counts ==
sqlite3 data/ecoaims.db "
  SELECT name AS table_name, 
         (SELECT COUNT(*) FROM pragma_table_info(name)) AS column_count
  FROM sqlite_master 
  WHERE type='table' AND name NOT LIKE 'sqlite_%'
  ORDER BY name;
"

# == Slow Query Candidates ==
sqlite3 data/ecoaims.db "
  -- Dashboard query typical pattern
  EXPLAIN QUERY PLAN
  SELECT date(timestamp) as day, AVG(temperature), AVG(humidity)
  FROM weather_observations
  WHERE timestamp >= '2026-01-01'
  GROUP BY day;
"

# == Index Coverage Analysis ==
sqlite3 data/ecoaims.db "
  SELECT name, sql FROM sqlite_master 
  WHERE type='index' AND name NOT LIKE 'sqlite_%';
"
```

### C.3 ML Model Diagnostics
```bash
# == Feature Importance Comparison ==
python -c "
import pandas as pd
import json

# Load leaderboard
lb = pd.read_csv('supply_forecasting/artifacts/supply_model_leaderboard.csv')
print('=== LEADERBOARD ===')
print(lb.to_string())

# Load manifest
with open('supply_forecasting/artifacts/supply_model_manifest.json') as f:
    manifest = json.load(f)
print('\n=== MANIFEST MODELS ===')
for m, info in manifest.get('models', {}).items():
    print(f'{m}: path={info.get(\"path\",\"?\")}, updated={info.get(\"updated_at\",\"?\")}')
"

# == Prediction Distribution Check ==
python scripts/check_prediction_distribution.py \
  --predictions supply_forecasting/artifacts/predictions \
  --output output/reports/distribution_report.json

# == Residual Analysis (actual vs predicted) ==
python scripts/analyze_residuals.py \
  --actual data/actual_supply_2024.csv \
  --predicted supply_forecasting/artifacts/predictions/ensemble_predictions_total.csv \
  --output output/reports/residual_analysis.json

# == Feature Drift Detection ==
python scripts/detect_feature_drift.py \
  --training supply_forecasting/artifacts/training_data.csv \
  --inference output/samples/recent_inference.csv \
  --output output/reports/feature_drift.json

# == Cross-Validation Stability Test ==
python scripts/crossval_stability.py \
  --model ensemble \
  --folds 5 \
  --output output/reports/crossval_stability.json
```

### C.4 Profiling Tools
```bash
# == Py-Spy Sampling Profiler (production-safe) ==
pip install py-spy

# CPU profiling (10 seconds):
sudo py-spy record -o output/profiles/cpu_profile.svg --pid $(pgrep -f uvicorn) --duration 10

# == Memory Usage Timeline ==
python scripts/memory_timeline.py \
  --module supply_forecasting.predict_best_model \
  --interval 0.1 \
  --output output/profiles/memory_timeline.json

# == SQLite Query Profiling ==
python -c "
import sqlite3, time
conn = sqlite3.connect('data/ecoaims.db')
start = time.time()
# Typical dashboard query
cur = conn.execute('''
  SELECT date(timestamp) as day, COUNT(*) as obs,
         AVG(temperature) as avg_temp, AVG(humidity) as avg_hum,
         AVC(wind_speed) as avg_wind
  FROM weather_observations
  WHERE timestamp BETWEEN '2026-01-01' AND '2026-06-01'
  GROUP BY day
  ORDER BY day
''')
rows = cur.fetchall()
elapsed = time.time() - start
print(f'Query returned {len(rows)} rows in {elapsed:.3f}s')
"

# == Uvicorn Worker CPU Profile ==
# Enable profiling via SIGUSR2 (if configured) or attach py-spy:
py-spy record -o output/profiles/api_workers.svg --pid $(pgrep -f uvicorn) --duration 30
```

### C.5 Network Trace & Latency Breakdown
```bash
# == Request Latency Breakdown via curl (timing details) ==
curl -w "\n\
  time_namelookup:  %{time_namelookup}s\n\
  time_connect:     %{time_connect}s\n\
  time_appconnect:  %{time_appconnect}s\n\
  time_pretransfer: %{time_pretransfer}s\n\
  time_redirect:    %{time_redirect}s\n\
  time_starttransfer: %{time_starttransfer}s\n\
  time_total:       %{time_total}s\n" \
  -o /dev/null -s http://localhost:8008/api/v1/supply/predictions/ensemble

# == Simulate Frontend Request Pattern ==
python scripts/simulate_frontend_pattern.py \
  --endpoints leaderboard,manifest,ensemble,physical \
  --interval 5 \
  --duration 60 \
  --output output/traces/frontend_pattern_trace.json
```

---

## D. HIPOTESIS AWAL & METODE VERIFIKASI

### D1. Hipotesis: Cache Miss Menyebabkan Latency Tinggi pada Repeated Requests
**Evidence dari Temuan:**  
- AUTO_ANALYSIS_REPORT Sec 4.1 menyebut "No caching layer" sebagai bottleneck #1  
- Forecast requests memuat artifacts setiap kali tanpa cache  
- Auth middleware decode JWT tanpa cache token  
- Dashboard KPI recompute penuh setiap query  

**Metode Verifikasi:**
1. **A/B Test:** Implement Redis cache → bandingkan latency p95 sebelum/after  
   ```bash
   # Before: Capture baseline (100 requests)
   for i in {1..100}; do
     curl -o /dev/null -s -w "%{time_total}\n" http://localhost:8008/api/v1/supply/leaderboard
   done > output/ab_test/baseline_latency.txt
   
   # After: Enable cache, repeat test
   # ...
   # Compare:
   python -c "
   import numpy as np
   b = np.loadtxt('output/ab_test/baseline_latency.txt')
   a = np.loadtxt('output/ab_test/cached_latency.txt')
   print(f'Baseline p95: {np.percentile(b,95):.3f}s, Cached p95: {np.percentile(a,95):.3f}s')
   print(f'Improvement: {(1 - np.percentile(a,95)/np.percentile(b,95))*100:.1f}%')
   "
   ```
2. **RCA:** Capture request trace dengan timing detail → identifikasi bottleneck stage
3. **Counter-evidence:** Jika latency tidak improved signifikan → fokus ke bottleneck lain (DB query, serialization)

### D2. Hipotesis: SQLite Single-Writer Jadi Bottleneck pada Write-Heavy Operations
**Evidence dari Temuan:**  
- Weather ingest, audit trail, precooling results semuanya write ke SQLite  
- SQLite WAL mode membantu read concurrency, tapi write tetap serial  
- AUTO_ANALYSIS_REPORT Sec 4.1 merekomendasikan PostgreSQL migration  

**Metode Verifikasi:**
1. **Load Test:** Simulasi concurrent write operations  
   ```bash
   python scripts/concurrent_write_test.py \
     --endpoint /api/v1/weather/aws/ingest \
     --concurrency 5,10,20,50 \
     --requests 100 \
     --output output/reports/concurrent_write_report.json
   ```
2. **RCA:** Monitor SQLite lock contention:  
   ```bash
   # Enable SQLite lock trace (via PRAGMA or strace)
   strace -e trace=file -p $(pgrep -f uvicorn) 2>&1 | grep -i "sqlite\|journal\|lock" > logs/sqlite_lock_trace.log
   ```
3. **Replay Simulation:** Rekam production traffic → replay dengan SQLite vs PostgreSQL  
4. **Counter-evidence:** Jika write throughput >1000 ops/sec tetap OK → SQLite mungkin sufficient untuk current scale

### D3. Hipotesis: Ensemble Row Count Mismatch (1096 vs 1066) Menyebabkan Bias Perbandingan Model
**Evidence dari Temuan:**  
- Report 6D: Ensemble 1096 valid rows, candidate models 1066 rows  
- Selisih 30 rows (~2.7%) bisa memengaruhi metrics fairness  
- Row alignment issue bisa berasal dari date range atau NaN handling  

**Metode Verifikasi:**
1. **RCA:** Analisis row-by-row alignment  
   ```bash
   python scripts/analyze_row_alignment.py \
     --ensemble supply_forecasting/artifacts/predictions/ensemble_predictions_total.csv \
     --candidates output/tmp/*/predictions_total.csv \
     --output output/reports/row_alignment_analysis.json
   ```
2. **Re-run Metrics:** Force semua model ke 1066 rows → compare metrics delta  
   ```bash
   python scripts/recompute_metrics_aligned.py \
     --rows 1066 \
     --output output/reports/metrics_aligned_1066.json
   ```
3. **A/B Test:** Bandingkan ranking sebelum vs sesudah alignment  
4. **Counter-evidence:** Jika ranking tidak berubah → mismatch tidak signifikan

### D4. Hipotesis: Feature Leakage pada Rolling Features untuk Time-Series Models
**Evidence dari Temuan:**  
- DETAILED_MODULE_ANALYSIS Sec 3 menyebut "off-by-one bugs" sebagai risiko  
- Rolling features (7-day, 30-day) bisa menggunakan future data jika tidak di-shift  
- Dampak: metrics terlihat lebih baik dari reality  

**Metode Verifikasi:**
1. **RCA:** Audit kode feature engineering  
   ```bash
   # Cek implementasi rolling features
   grep -n "rolling\|shift\|\.shift\|iloc" supply_forecasting/features.py
   
   # Cek apakah ada future leakage dalam test set
   python scripts/audit_feature_leakage.py \
     --feature-set supply_forecasting/features.py \
     --data supply_forecasting/artifacts/training_data.csv \
     --output output/reports/leakage_audit.json
   ```
2. **Replay Simulation:** Re-train dengan strict time-series cross-validation  
   ```bash
   python scripts/train_with_purged_cv.py \
     --model ensemble \
     --embargo 7 \
     --output output/reports/purged_cv_metrics.json
   ```
3. **A/B Test:** Bandingkan metrics sebelum vs sesudah purge  
4. **Counter-evidence:** Jika metrics tidak berubah signifikan → leakage minimal

### D5. Hipotesis: Model Candidate Performance Gap (Ensemble RMSE 0.29 vs Bi-LSTM 26.9) Menandakan Masalah Fundamental
**Evidence dari Temuan:**  
- Report 6D ranking: Ensemble Total RMSE = 0.2947, Bi-LSTM = 26.9164  
- Gap ~91x — ini sangat besar untuk model forecasting  
- EnsembleWeightedAverage memiliki R² = 0.9999 (hampir sempurna)  

**Metode Verifikasi:**
1. **RCA:** Investigasi apakah Ensemble menggunakan data leakage (misal: predicted vs actual overlap)  
   ```bash
   python scripts/audit_ensemble_data_leakage.py \
     --ensemble supply_forecasting/artifacts/predictions/ensemble_predictions_total.csv \
     --actual data/actual_supply_2024.csv \
     --output output/reports/ensemble_leakage_audit.json
   ```
2. **Replay Simulation:** Validasi ensemble dengan blocked time-series CV  
   ```bash
   python scripts/validate_ensemble_independent.py \
     --method purged_cv \
     --test-years 2024 \
     --output output/reports/ensemble_independent_validation.json
   ```
3. **A/B Test:** Bandingkan ensemble vs single models pada out-of-sample data eksklusif  
4. **Counter-evidence:** Jika ensemble tetap superior dengan margin reasonable → gap legitimate (weighted average of diverse models bisa sangat akurat jika base models baik)

### D6. Hipotesis: Demand Forecasting Tidak Siap Karena Data Gap Fundamental
**Evidence dari Temuan:**  
- Report 7A: Hanya 24 rows data demand, tidak bisa training  
- Tidak ada canonical demand dataset  
- Tidak ada train/validation/test split  
- Risiko overfitting sangat tinggi jika dipaksakan  

**Metode Verifikasi:**
1. **RCA:** Investigasi sumber data demand alternatif  
   ```bash
   # Cek apakah ada data demand di database
   python scripts/investigate_demand_sources.py \
     --check-db \
     --check-csv \
     --check-api \
     --output output/reports/demand_source_audit.json
   ```
2. **Rekomendasi:** Draft data contract untuk demand forecasting  
   ```bash
   # Generate demand data contract template
   python scripts/generate_demand_contract.py \
     --min-rows 10000 \
     --resolution hourly \
     --output docs/demand_data_contract.md
   ```
3. **Counter-evidence:** Jika ada data demand tersembunyi di DB/file lain → reevaluate readiness

---

## E. BATASAN ANALISIS & ASUMSI

### E.1 Data Gaps (Data Gap)
| # | Gap | Dampak | Mitigasi |
|---|-----|--------|----------|
| G1 | **Demand dataset tidak ada**: hanya 24 rows live_demand.csv | Tidak bisa training demand forecasting | Kumpulkan data demand historis minimal 2-3 tahun |
| G2 | **GRU artifacts unavailable**: training pipeline gagal | GRU tidak bisa dievaluasi atau dibandingkan | Debug GRU training; sementara excluded dari ranking |
| G3 | **Actual supply data terbatas**: hanya 2022-2024 untuk validation | Validasi out-of-sample pendek | Extend actual data collection period |
| G4 | **Weather data coverage**: hanya AWS, belum multi-source | Forecast akurasi bergantung pada satu sumber weather | Integrasi sumber weather alternatif (BMKG, OpenWeather) |
| G5 | **Tidak ada data building physics**: envelope, thermal mass | Precooling model mungkin oversimplified | Integrasi building simulation (EnergyPlus, Modelica) |
| G6 | **Tidak ada occupancy data**: jadwal, event | Demand forecast tidak bisa capture occupancy pattern | Tambahkan occupancy sensor/proxy data |

### E.2 Environment Constraints (Environment Constraint)
| # | Constraint | Dampak | Workaround |
|---|-----------|--------|------------|
| E1 | **CPU-only training**: tanpa GPU (CUDA/MPS) | Training time 5-20x lebih lambat | Gunakan model sederhana untuk iterasi cepat; simpan GPU untuk final training |
| E2 | **SQLite production**: bukan PostgreSQL | Write bottleneck, no replication | Migrasi ke PostgreSQL; sementara WAL mode + connection pooling |
| E3 | **Container memory limit**: 4GB default | OOM risk untuk model besar | Monitor memory; restrict model complexity; `colima start --memory 8` |
| E4 | **Single instance deployment**: no horizontal scaling | Tidak bisa handle traffic spike | Implementasi task queue + worker pool |
| E5 | **No GPU passthrough in Docker**: macOS limitation | GPU training tidak bisa di-container | Training host-native; inference di-container |
| E6 | **No secrets manager**: .env file only | Security risk untuk production | HashiCorp Vault atau AWS Secrets Manager |

### E.3 Methodological Assumptions (Asumsi Metodologis)
| # | Asumsi | Risiko jika Salah | Validasi |
|---|--------|-------------------|----------|
| A1 | **Rolling features tidak leakage**: shift(1) sudah cukup | Future info bisa bocor ke training | Audit kode features.py + purged CV |
| A2 | **Ensemble weights stabil**: weights dari historical data berlaku untuk future | Weight decay bisa menurunkan akurasi | Periodik re-weighting; monitoring weight drift |
| A3 | **Weather features representatif**: AWS data cukup untuk forecasting | Missing micro-climate effects | Bandingkan forecast error dengan dan tanpa weather features |
| A4 | **Train/test split temporal**: data 2006-2021 train, 2022-2024 test | Distribution shift tidak terdeteksi | Monitor prediction error trend per bulan|
| A5 | **Scaling konsisten**: scaler fit di training set saja | Test set scaling mismatch | Verifikasi scaler transform pipeline |
| A6 | **Missing values MCAR**: NaN random, tidak bias | Systematic NaN bisa bias-kan model | Analisis missing pattern per kolom |

### E.4 Scope Limitations (Batasan Lingkup)
| # | Batasan | Alasan | Dampak |
|---|---------|--------|--------|
| S1 | **Analisis hanya backend**: frontend tidak di-audit secara detail | Focus scope | Performance dari sisi frontend (Dash callbacks) tidak ter-cover |
| S2 | **No security penetration test**: hanya static analysis | Keterbatasan tools | Vulnerability mungkin tidak terdeteksi |
| S3 | **No load test execution**: hanya rekomendasi | Belum ada infrastructure | Real-world performance belum terukur |
| S4 | **Model evaluation static**: metrics pada historical data saja | Tidak ada A/B production test | Real-world performance bisa berbeda |
| S5 | **Database schema audit terbatas**: hanya SQLite | Tidak ada PostgreSQL comparison | Migration path belum teruji |

---

## F. PRIORITAS INVESTIGASI

### Prioritas 1 — Critical (Segera)
```
1. [D5] Ensemble vs Candidate Gap RCA          → Minggu 1
2. [D1] Demand Data Source Investigation        → Minggu 1
3. [P1] Cache Layer Implementation             → Minggu 1-2
4. [P2] SQLite Write Bottleneck Load Test      → Minggu 2
5. [D3] Row Alignment Mismatch RCA             → Minggu 2
```

### Prioritas 2 — High (1-2 Bulan)
```
6. [D4] Feature Leakage Audit                   → Minggu 3-4
7. [P3] Auth Middleware Optimization            → Minggu 3-4
8. [I1] CI/CD Pipeline Setup                    → Minggu 4-6
9. [I2] Prometheus + Grafana Monitoring         → Minggu 4-6
10. [I6] Secrets Manager Implementation         → Minggu 5-6
```

### Prioritas 3 — Medium (2-4 Bulan)
```
11. [P5] GPU Training Integration               → Bulan 2-3
12. [P6] Pipeline Parallelization               → Bulan 2-3
13. [C1] Monolithic Factory Refactor            → Bulan 3-4
14. [C2-C5] Documentation Gap Fill              → Bulan 3-4
15. [I3] Load Testing Suite                     → Bulan 3-4
```

---

## G. INVESTIGASI TEMPLATE REPORT

Gunakan template berikut untuk setiap investigasi yang dilakukan:

```markdown
# INVESTIGASI REPORT: [Nama Hipotesis]

## Hipotesis
[Pernyataan hipotesis]

## Method
[Deskripsi metode verifikasi yang digunakan]

## Data Collection
- Tool: [tool name]
- Duration: [waktu eksekusi]
- Sample size: [jumlah data]

## Results
[Hasil analisis — tabel, grafik, statistik]

## Root Cause
[Kesimpulan root cause jika teridentifikasi]

## Rekomendasi
[Action items berdasarkan hasil]

## Status
[ ] OPEN
[ ] IN PROGRESS
[ ] RESOLVED — [tanggal]
[ ] WONT FIX — [alasan]
```

---

## H. REFERENSI DOKUMEN TERKAIT

| Dokumen | Keterangan |
|---------|-----------|
| `docs/AUTO_ANALYSIS_REPORT.md` | Analisis kode otomatis (AST, dependency graph) |
| `COMPREHENSIVE_CODE_ANALYSIS.md` | Analisis arsitektur, modul, bottleneck |
| `DETAILED_MODULE_ANALYSIS.md` | Analisis fungsi per modul (120+ fungsi) |
| `EXECUTIVE_SUMMARY.md` | Ringkasan eksekutif & action plan |
| `VALIDATION_REPORT.md` | Laporan validasi sistem (26 endpoint, dependencies) |
| `docs/report_6d_candidate_model_ranking_audit.md` | Ranking model candidate (6D) |
| `docs/report_6e_candidate_promotion_readiness_study.md` | Studi kesiapan promosi (6E) |
| `docs/report_6f_promotion_safety_checklist_rollback_plan.md` | Safety checklist & rollback plan (6F) |
| `docs/report_7a_demand_forecasting_readiness_audit.md` | Audit kesiapan demand forecasting (7A) |
| `docs/report_7b_rekomendasi_investigasi_mendalam.md` | **Dokumen ini** |

---

**End of Report — Bagian 7: Rekomendasi Langkah Investigasi Mendalam**
